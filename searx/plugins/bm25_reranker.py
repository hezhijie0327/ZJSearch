# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
# pylint: disable=missing-module-docstring

from __future__ import annotations

import logging
import typing as t

from flask_babel import gettext

from searx.results import calculate_score
from searx.zjsearch.ranking import bm25_rank, doc_fields, freshness_weights, result_field

from . import Plugin, PluginCfg, PluginInfo

if t.TYPE_CHECKING:
    from searx.extended_types import SXNG_Request  # pylint: disable=ungrouped-imports
    from searx.search import SearchWithPlugins

logger = logging.getLogger("searx.plugins.bm25_reranker")


def _get_positions(result: t.Any) -> list[int]:
    positions = result_field(result, "positions", [])
    return positions if positions else [1]


class SXNGPlugin(Plugin):
    """Rerank the merged results by BM25 text relevance (bm25s), fused
    with the engines' own ranking through reciprocal rank fusion.

    The tokenizer, the title weight and the fusion live in
    :py:mod:`searx.zjsearch.ranking` (the fork's one ranking core); this
    plugin is the classic page's adapter -- it reads the result fields,
    ranks and rewrites the positions."""

    id = "bm25_reranker"

    def __init__(self, plg_cfg: PluginCfg) -> None:
        super().__init__(plg_cfg)
        self.info = PluginInfo(
            id=self.id,
            name=gettext("BM25 Reranker"),
            description=gettext("Reranks search results using BM25 text relevance scoring with RRF fusion."),
            preference_section="general",
        )

    def post_search(self, request: SXNG_Request, search: SearchWithPlugins) -> None:
        """Runs after the engine fan-out and BEFORE the result container
        closes: rewriting each result's ``positions`` here feeds the score
        formula (``weight / position``), so the final order blends the
        engines' ranking with BM25's text relevance.  Results without any
        text keep their engine order."""
        results_map = search.result_container.main_results_map
        if len(results_map) < 2:
            return None
        query = search.search_query.query
        if not query or not query.strip():
            return None
        try:
            self._rerank(query, list(results_map.values()))
        except Exception:  # pylint: disable=broad-except
            logger.exception("BM25 reranking failed -- keeping the engine order")
        return None

    def _rerank(self, query: str, results: list[t.Any]) -> None:
        # corpus: one pre-tokenized document per result (title weighted);
        # the shared core answers None when BM25 has no signal, so the
        # engines' order stands untouched
        # the engines' aggregate ranking is the BASE leg's order -- the
        # container's own score (multi-engine hits, early positions), NOT
        # the map's arrival order, which is merely whichever engine
        # answered first
        ordered = sorted(results, key=self._engine_score, reverse=True)
        titles: list[list[str]] = []
        bodies: list[list[str]] = []
        texts: list[str] = []
        for result in ordered:
            title_text = str(result_field(result, "title", "") or "")
            content_text = str(result_field(result, "content", "") or "")
            title, body = doc_fields(title_text, content_text)
            titles.append(title)
            bodies.append(body)
            texts.append(f"{title_text} {content_text}")
        # recency: a continuous multiplier on the fused score -- the
        # newer the page, the higher it rides, capped at a weak bonus
        fused = bm25_rank(query, titles, bodies, doc_weights=freshness_weights(ordered), texts=texts)
        if fused is None:
            return None
        for new_position, result_index in enumerate(fused, start=1):
            result = ordered[result_index]
            n_positions = max(len(_get_positions(result)), 1)
            result["positions"] = [new_position] * n_positions
        logger.debug("BM25 reranked %d results for: %s", len(fused), query[:50])
        return None

    @staticmethod
    def _engine_score(result: t.Any) -> float:
        """The container's own score for one result: engine weights, the
        multi-engine bonus and the engine-internal positions, summed the
        way ``ResultContainer.close`` does it."""
        return calculate_score(result, getattr(result, "priority", None))
