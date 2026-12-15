# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The theme's ONE BM25 ranking core.

Every ranking leg in the fork composes here -- the classic page's
``bm25_reranker`` plugin, the AI Search feed's cascade
(:py:func:`searx.zjsearch.ai.tasks.search.rank.bm25_order`), the run
corpus's retrieval and the ``/zjsearch/suggest`` endpoint: the CJK
tokenizer, the title-weight rule, the bm25s scoring call and the weighted
reciprocal-rank fusion live in this module, so a retune (a token rule, a
fusion constant) is ONE edit.

The composition contract: callers build each document's token bag with
:py:func:`doc_tokens`, then ask :py:func:`bm25_rank` for the fused order
-- BM25 dominant at :data:`BM25_WEIGHT`, the caller's own order at
:data:`BASE_WEIGHT`, plus any extra legs/weights the caller adds after it
(the AI feed's engine-score prior).  A ``None`` answer means BM25 had no
signal and the caller's order stands untouched: ranking noise must never
shuffle results.
"""

from __future__ import annotations

import re
import typing as t

import bm25s

TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u2e80-\u9fff\uff00-\uffef]")
"""CJK-aware tokenization: each CJK character counts on its own (word
boundaries do not exist in han text), latin/digit runs stay words -- the
same rule the theme's client-side embedder uses."""

TITLE_WEIGHT = 2
"""Title tokens are repeated this many times in the indexed document (a
match in the title is worth more than one in the body)."""

RRF_K = 60
"""RRF constant (the standard value from Cormack et al.) -- dampens the
head of the rankings before fusion."""

BM25_WEIGHT = 1.0
"""The BM25 leg's RRF weight: text relevance dominates the fusion."""

BASE_WEIGHT = 0.25
"""The base (caller) order's RRF weight: it breaks BM25 ties and keeps
multi-source consensus alive in the tail."""


def result_field(result: t.Any, field: str, default: t.Any = None) -> t.Any:
    """One field of a SearXNG result, safe across both result shapes:
    ``MainResult`` is a msgspec Struct (bracket access, no ``.get``),
    ``LegacyResult`` is a dict.  Unset fields return the default -- the
    ranking consumers (the classic plugin and the AI feed) read titles,
    snippets and scores through here instead of hand-rolling the shapes."""
    try:
        value = result[field]
    except (KeyError, IndexError, TypeError):
        return getattr(result, field, default)
    return default if value is None else value


def cjk_tokenize(text: str) -> list[str]:
    """The token list of one text (lowercased, CJK-aware)."""
    return [match.group() for match in TOKEN_RE.finditer(text.lower())]


def doc_tokens(title: str, *body: str) -> list[str]:
    """One document's token bag: the title tokens repeated
    :data:`TITLE_WEIGHT` times, then the body parts' tokens in order."""
    title_tokens = " ".join(cjk_tokenize(title))
    body_tokens = " ".join(token for part in body for token in cjk_tokenize(part))
    return cjk_tokenize(" ".join([title_tokens] * TITLE_WEIGHT + [body_tokens]))


def rrf(rankings: t.Sequence[t.Sequence[int]], weights: t.Sequence[float], k: int = RRF_K) -> list[int]:
    """Weighted reciprocal rank fusion: score(doc) = Σ weight_i / (k +
    rank_i).  Ties resolve toward the earlier (dominant) ranking via the
    stable sort."""
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, doc in enumerate(ranking):
            scores[doc] = scores.get(doc, 0.0) + weight / (k + rank + 1)
    return sorted(scores.keys(), key=lambda doc: scores[doc], reverse=True)


def bm25_rank(
    query: str,
    corpus: t.Sequence[t.Sequence[str]],
    extra_legs: t.Sequence[t.Sequence[int]] = (),
    extra_weights: t.Sequence[float] = (),
) -> list[int] | None:
    """The fused order of the documents that carry text, or ``None`` when
    BM25 has no signal (no query token, fewer than two text documents, or
    no matching term at all -- the caller's order then stands).

    The fused ranking is weighted RRF over the BM25 order (weight
    :data:`BM25_WEIGHT`), the caller's base order (every document with a
    token bag, :data:`BASE_WEIGHT`) and the caller's extra legs/weights in
    order.  Text-less documents are not ranked (they keep the caller's
    seat when it appends them)."""
    if len(corpus) < 2:
        return None
    query_tokens = cjk_tokenize(query)
    if not query_tokens:
        return None
    non_empty = [index for index, tokens in enumerate(corpus) if tokens]
    if len(non_empty) < 2:
        return None
    retriever = bm25s.BM25()
    retriever.index(list(corpus))
    scores = retriever.get_scores(query_tokens)
    if float(scores.max()) <= 0:
        return None
    bm25_ranking = sorted(non_empty, key=lambda index: float(scores[index]), reverse=True)
    legs: list[t.Sequence[int]] = [bm25_ranking, non_empty, *extra_legs]
    weights: list[float] = [BM25_WEIGHT, BASE_WEIGHT, *extra_weights]
    return rrf(legs, weights, RRF_K)