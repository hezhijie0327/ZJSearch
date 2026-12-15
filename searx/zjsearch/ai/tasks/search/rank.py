# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search: the ``search_web`` feed's ranking cascade.

Bocha's two-stage ranking cascade applied to the live web results the
researcher's feed is cut from: :py:func:`bm25_order` fuses the engines'
order with BM25 text relevance (the classic page's ``bm25_reranker``
plugin shares its tokenizer and fusion -- one source of truth), then
:py:func:`rerank_order` re-scores the head with the deployment's rerank
provider (``llm.rerank`` -- ``zjsearch.rerank``, ``sdk`` picks the
wire).  Ranking happens BEFORE the reveal, never as a model tool: the
model cannot ask for a rerank of results it was never shown, so the
cascade is mechanical infrastructure like Bocha's Semantic Reranker
stage.  Every stage fails open -- no signal or any error leaves the
previous order standing.  The PROVIDER legs (the Cohere-shaped HTTP wire
and the native DashScope TextReRank) live in :py:mod:`llm.rerank`;
this module is the strategy."""

import logging
import typing as t

from searx.zjsearch.ai.llm import embed as embed_service
from searx.zjsearch.ai.llm import rerank as rerank_service
from searx.zjsearch.ranking import bm25_rank, doc_tokens, result_field

logger = logging.getLogger(__name__)

RERANK_HEAD = 30
"""How many BM25-ranked results the rerank model re-scores -- a reranker
is a head-precision instrument; the tail keeps its BM25 order behind it.
30 (of the 30-result engine fan-out) = the WHOLE head rides the
cross-encoder."""

RERANK_SNIPPET_CHARS = 400
"""The per-document text sent to the rerank model: title + snippet head
(the same shape the feed line carries -- the model ranks what the model
will read)."""


def bm25_order(query: str, results: list[t.Any]) -> list[int] | None:
    """The BM25 leg: ``results`` ranked by text relevance through the
    shared ranking core (:py:mod:`searx.zjsearch.ranking`), RRF-fused with
    the engine order.  Returns a FULL permutation (text-less results keep
    their engine order at the tail) or ``None`` when there is nothing to
    rank: fewer than two documents with text, no query tokens, zero
    signal."""
    if len(results) < 2:
        return None
    corpus_tokens = [
        doc_tokens(str(result_field(result, "title", "")), str(result_field(result, "content", ""))) for result in results
    ]
    # the engines' own score as a THIRD RRF leg (a cheap authority prior:
    # searx aggregates engine weights into result.score -- text relevance
    # still dominates, the prior only breaks text ties toward the engines'
    # consensus).  Fail-open: results without scores (or without text)
    # simply don't join.
    scored = [
        index
        for index, tokens in enumerate(corpus_tokens)
        if tokens and float(result_field(results[index], "score", 0) or 0) > 0
    ]
    extra_legs: list[list[int]] = []
    extra_weights: list[float] = []
    if len(scored) >= 2:
        extra_legs.append(sorted(scored, key=lambda index: -float(result_field(results[index], "score", 0) or 0)))
        extra_weights.append(0.4)
    fused = bm25_rank(query, corpus_tokens, extra_legs, extra_weights)
    if fused is None:
        return None
    ranked = set(fused)
    return fused + [index for index in range(len(results)) if index not in ranked]


def rerank_doc(result: t.Any) -> str:
    """One result's document text for the rerank model."""
    title = str(result_field(result, "title", "") or "")
    content = str(result_field(result, "content", "") or "")
    return f"{title} - {content[:RERANK_SNIPPET_CHARS]}"


def rerank_order(query: str, docs: list[str], account: t.Any = None) -> tuple[list[int] | None, int]:
    """The rerank-model leg (POLICY): the deployment's rerank provider
    (``llm.rerank`` -- ``zjsearch.rerank``, ``sdk`` picks the wire)
    re-scores ``docs`` against ``query``.  RETURNS ``(order, tokens)`` --
    ``order`` maps rank position -> doc index (a full permutation:
    results the provider dropped trail in their incoming order) and
    ``tokens`` is the billed prompt-token count for the run's account
    (0 when the response carries none).  ``(None, 0)`` on any skip -- the
    feature unconfigured, fewer than two docs -- and the engine order
    stands (fail-open)."""
    if len(docs) < 2:
        return None, 0
    return rerank_service.rerank(query, docs, account=account)


# ---------------------------------------------------------------- funnel
# v5's third model joins the cascade: EMBEDDING prunes near-duplicates
# (the one signal a cross-encoder cannot see -- similarity IS its score).
# The per-candidate DECISION gate that once followed was removed with the
# sources_gate feature -- ranking is mechanical, the decision model's
# quality judgments live where the model can invoke them.  Every stage
# fails open.


def diverse_order(
    docs: list[str], threshold: float, account: t.Any = None
) -> tuple[list[int] | None, list[list[float]]]:
    """The embedding diversity stage: near-duplicate results (syndicated
    copies, reworded aggregators) cluster away -- a document survives only
    when its best cosine against the ALREADY-KEPT heads stays under
    ``threshold``.  RETURNS ``(kept, vectors)``: the kept indices in
    incoming (rerank) order AND the per-doc vectors aligned to ``docs`` --
    the same embeds the cross-search dup gate reuses at zero cost.
    ``(None, [])`` on any skip/failure (unconfigured embedding, empty
    vectors -- the unpruned order stands, the dup gate stays inert)."""
    if len(docs) < 2:
        return None, []
    try:
        batch = embed_service.run_batch(docs, timeout=8.0, account=account)
        if not batch:
            return None, []
        vectors = batch[0]
        if len(vectors) != len(docs) or not vectors[0]:
            return None, []
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch_rank: diversity stage failed: %s", exc)
        return None, []
    kept: list[int] = []
    reps: list[list[float]] = []
    for index, vector in enumerate(vectors):
        if all(embed_service.cosine(vector, rep) < threshold for rep in reps):
            kept.append(index)
            reps.append(vector)
    return kept, vectors
