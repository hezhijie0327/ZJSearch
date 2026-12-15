# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The theme's ONE BM25 ranking core.

Every ranking leg in the fork composes here -- the classic page's
``bm25_reranker`` plugin, the AI Search feed's cascade
(:py:func:`searx.zjsearch.ai.tasks.search.rank.bm25_order`), the run
corpus's retrieval and the ``/api/v1/suggest`` endpoint: the tokenizer,
the fielded BM25 scoring and the weighted reciprocal-rank fusion live in
this module, so a retune (a token rule, a field weight, a fusion
constant) is ONE edit.

The composition contract: callers build each document's TWO token fields
with :py:func:`doc_fields`, then ask :py:func:`bm25_rank` for the fused
order -- the fielded BM25 order (body dominant, title a boost) at
:data:`BM25_WEIGHT`, the caller's own order at :data:`BASE_WEIGHT`, plus
any extra legs/weights the caller adds after it (the AI feed's
engine-score prior), scaled per document by the caller's
``doc_weights`` (the freshness prior).  A ``None`` answer means BM25 had
no signal and the caller's order stands untouched: ranking noise must
never shuffle results.
"""

from __future__ import annotations

import datetime
import logging
import re
import typing as t

import bm25s

from searx.utils import html_to_text

logging.getLogger("bm25s").setLevel(logging.WARNING)
"""bm25s logs "Building index from tokens" at DEBUG on every ``index()``,
and this core builds one per query -- two lines per search in an info
level deployment.  Our own ranking logs carry the signal; the library
stays quiet below WARNING."""

TOKEN_RE = re.compile(r"[\u2e80-\u2fff\u3040-\u9fff]+|[^\W\u2e80-\u2fff\u3040-\u9fff]+")
"""Two token families: CJK runs (``U+3000-303F`` -- the CJK punctuation
block -- split out on purpose, so a punctuation mark never joins a run) and every
other script's word runs (Unicode ``\\w`` minus the CJK ranges).  A CJK
run is then expanded by :py:func:`cjk_tokenize` into unigrams AND
bigrams; other scripts stay whole words.  Punctuation (Unicode category
``P``) matches neither branch and never enters a bag."""

CJK_RE = re.compile(r"[\u2e80-\u2fff\u3040-\u9fff]")
"""One CJK character -- the classifier that tells a run which family it
belongs to."""

BM25_K1 = 1.2
"""Term-frequency saturation.  The Lucene default; the 1.5 of bm25s'
own default rewards repetition more than short snippets warrant."""

BM25_B = 0.5
"""Length normalization.  Deliberately below the usual 0.75: the indexed
text is an engine SNIPPET (100-300 chars), where length differences are
mostly truncation policy, not document shape -- 0.75 punishes a longer
snippet for being longer, which is not a signal."""

BM25_METHOD = "lucene"
"""The bm25s scoring variant.  ``lucene`` and ``robertson`` share the SAME
term-frequency component (bm25s implements lucene's as robertson's); they
differ in IDF: lucene's ``log(1 + ratio)`` stays POSITIVE for every term,
while robertson clips a term's IDF to zero once it appears in more than
half the collection -- in a search's merged set (a classic page sees
EVERY engine's results; the AI feed ranks a bounded candidate pool) that
silently removes a common query term from scoring.  The delta-based variants (``bm25l``, ``bm25+``)
were built for long documents: their constant delta adds score unrelated
to term frequency, which a 100-300 char snippet cannot use."""

TITLE_FIELD_WEIGHT = 1.5
"""The title field's share of the combined relevance score (each field's
scores are divided by that field's own maximum first, so the weights are
comparable).  Above the body's 1.0: a headline STATES what the page is
about, a snippet mentions it -- and the old rule (repeating title tokens
in one bag) had the same intent.  Not higher: keyword-stuffed headlines
are a real spam shape."""

BODY_FIELD_WEIGHT = 1.0
"""The body (snippet) field's share of the combined relevance score."""

RRF_K = 60
"""RRF constant (the standard value from Cormack et al.) -- dampens the
head of the rankings before fusion."""

BM25_WEIGHT = 1.0
"""The BM25 leg's RRF weight: text relevance dominates the fusion."""

BASE_WEIGHT = 0.25
"""The base (caller) order's RRF weight: it breaks BM25 ties and keeps
multi-source consensus alive in the tail."""

PHRASE_BOOST = 1.05
"""Score multiplier when the query appears as ONE continuous string in the
result's title or snippet.  A bag of words cannot see adjacency: English
``machine learning`` scores the same on "machine learning guide" and
"machine safety ... learning curve".  The boost is deliberately small --
a phrase hit is a tie-breaker, not a relevance verdict -- and CJK queries
already carry PART of this signal through cross-word bigrams: a
two-character term's cross-word pair only exists when its characters sit
adjacent."""

FRESHNESS_WEIGHT = 0.08
"""The newest page's score multiplier: its fused score is multiplied by
``1 + FRESHNESS_WEIGHT``.  Older pages fade linearly to the multiplier
1.0 (neutral -- never a penalty).  RRF scores are flat, so this ceiling
is worth roughly FIVE places: a page from today can climb over a close
call, never over a clearly better match.  The owner's call: newer is not
automatically better -- a standing prior, no query-intent branch, and an
undated page stays exactly where relevance put it."""

FRESHNESS_WINDOW_DAYS = 365.0
"""The freshness window -- the engine's own largest ``time_range``
(``year``): a page published inside it carries a bonus that fades
linearly to zero at the window's edge, and anything older is ranked on
relevance alone.  One year, not a distribution tail: the signal exists
to lift current pages, not to tilt every old page differently."""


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
    """The token list of one text (lowercased, CJK-aware).

    A CJK run contributes its characters as unigrams AND its adjacent
    pairs as bigrams -- a four-character term yields its four characters
    plus its three pairs.  The unigrams keep recall (any character
    matches), the bigrams carry the two-character semantics a single han
    character cannot: one lone character is nearly meaningless in a bag,
    a pair is not.  Every other script's run stays one word."""
    tokens: list[str] = []
    for match in TOKEN_RE.finditer(text.lower()):
        chunk = match.group()
        if CJK_RE.match(chunk[0]):
            tokens.extend(chunk)
            tokens.extend(chunk[index : index + 2] for index in range(len(chunk) - 1))
        else:
            tokens.append(chunk)
    return tokens


def plain_text(text: str) -> str:
    """The tokenizable form of one field: markup stripped and entities
    decoded.  Engine snippets carry highlight tags (``<b>``, ``<span
    class=...>``) whose names would otherwise enter the token bag as
    words; plain text takes the fast path untouched."""
    if "<" not in text and "&" not in text:
        return text
    return html_to_text(text)


def phrase_pattern(query: str) -> re.Pattern | None:
    """The compiled pattern for a continuous-match test, or ``None`` for a
    query too short to be meaningful (one character).  An ASCII query gets
    lookarounds instead of ``\\b`` (``\\b`` is unreliable at a CJK
    boundary): ``cat`` must not match inside ``category``.  A CJK query
    needs no boundary -- the characters themselves are the word."""
    needle = " ".join(query.split()).casefold()
    if len(needle) < 2:
        return None
    escaped = re.escape(needle)
    if needle.isascii():
        return re.compile(r"(?<![0-9a-z])" + escaped + r"(?![0-9a-z])")
    return re.compile(escaped)


def phrase_hits(query: str, texts: t.Sequence[str]) -> dict[int, float]:
    """``{document index: PHRASE_BOOST}`` for the documents whose text
    contains the query as one continuous string (markup stripped first --
    a highlighted ``<b>...</b>`` fragment must still match the phrase)."""
    pattern = phrase_pattern(query)
    if pattern is None:
        return {}
    hits: dict[int, float] = {}
    for index, text in enumerate(texts):
        # whitespace is normalized on BOTH sides: the query's runs collapse
        # in phrase_pattern, and a snippet's newline must not break a
        # phrase the same page could hold on one line
        if pattern.search(" ".join(plain_text(text).casefold().split())):
            hits[index] = PHRASE_BOOST
    return hits


def doc_fields(title: str, *body: str) -> tuple[list[str], list[str]]:
    """One document's TWO token fields: ``(title_tokens, body_tokens)``.
    The fields are scored separately and combined by weight
    (:data:`TITLE_FIELD_WEIGHT` / :data:`BODY_FIELD_WEIGHT`) -- repeating
    the title inside one bag (the old rule) coupled the title's weight to
    the length normalization, so a long headline was penalized twice.
    Every field is :py:func:`plain_text`-cleaned first."""
    title_tokens = cjk_tokenize(plain_text(title))
    body_tokens = cjk_tokenize(" ".join(plain_text(part) for part in body))
    return title_tokens, body_tokens


def rrf(
    rankings: t.Sequence[t.Sequence[int]],
    weights: t.Sequence[float],
    k: int = RRF_K,
    doc_weights: t.Mapping[int, float] | None = None,
) -> list[int]:
    """Weighted reciprocal rank fusion: score(doc) = Σ weight_i / (k +
    rank_i).  ``doc_weights`` multiplies the FUSED score per document --
    the seat for a continuous signal (freshness), which a rank-only leg
    cannot express.  Ties resolve toward the earlier (dominant) ranking
    via the stable sort."""
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, doc in enumerate(ranking):
            scores[doc] = scores.get(doc, 0.0) + weight / (k + rank + 1)
    if doc_weights:
        for doc in scores:
            scores[doc] *= doc_weights.get(doc, 1.0)
    return sorted(scores.keys(), key=lambda doc: scores[doc], reverse=True)


def published_ts(result: t.Any) -> float | None:
    """One result's publication instant as a unix timestamp, or ``None``
    when it carries no usable date.  Handles both shapes: the parsed
    ``datetime`` (MainResult) and the ISO string a serialized payload
    carries; a naive value is read as UTC, the same rule
    ``advanced_search_syntax`` applies to its date filters."""
    value = result_field(result, "publishedDate")
    if isinstance(value, datetime.datetime):
        when = value if value.tzinfo else value.replace(tzinfo=datetime.timezone.utc)
        return when.timestamp()
    if isinstance(value, str) and value:
        try:
            when = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return (when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)).timestamp()
    return None


def freshness_weights(
    results: t.Sequence[t.Any], now: datetime.datetime | None = None
) -> dict[int, float]:
    """Per-document score multipliers from the publication date: today's
    page gets ``1 + FRESHNESS_WEIGHT``, the bonus fades LINEARLY to 1.0
    across :data:`FRESHNESS_WINDOW_DAYS`, anything older carries none,
    and an undated page is absent from the map (the caller's ``get`` then
    yields 1.0).  A future date (clock skew) clamps to the full bonus.
    The signal is continuous on purpose -- "how much newer" matters, not
    "whose rank is first", so a page from yesterday clearly beats last
    month's."""
    reference = (now or datetime.datetime.now(datetime.timezone.utc)).timestamp()
    weights: dict[int, float] = {}
    for index, result in enumerate(results):
        ts = published_ts(result)
        if ts is None:
            continue
        age_days = (reference - ts) / 86400.0
        if age_days <= 0:
            weights[index] = 1.0 + FRESHNESS_WEIGHT
            continue
        if age_days >= FRESHNESS_WINDOW_DAYS:
            continue
        weights[index] = 1.0 + FRESHNESS_WEIGHT * (1.0 - age_days / FRESHNESS_WINDOW_DAYS)
    return weights


def _field_scores(corpus: t.Sequence[t.Sequence[str]], query_tokens: list[str]) -> list[float]:
    """One field's raw BM25 score per document.  An all-empty field scores
    zero everywhere; empty documents inside a populated field are indexed
    under a placeholder token that no query can match, so bm25s' length
    statistics stay valid."""
    if not any(corpus):
        return [0.0] * len(corpus)
    indexed = [tokens or ["\x00"] for tokens in corpus]
    retriever = bm25s.BM25(k1=BM25_K1, b=BM25_B, method=BM25_METHOD)
    retriever.index(indexed)
    return [float(score) for score in retriever.get_scores(query_tokens)]


def _scale(scores: t.Sequence[float]) -> list[float]:
    """Divide a field's scores by that field's own maximum, so two fields
    with different score ranges combine on one scale (the best body match
    and the best title match both weigh 1.0 before the field weights
    apply)."""
    top = max(scores) if scores else 0.0
    if top <= 0:
        return [0.0] * len(scores)
    return [score / top for score in scores]


def bm25_rank(
    query: str,
    titles: t.Sequence[t.Sequence[str]],
    bodies: t.Sequence[t.Sequence[str]],
    extra_legs: t.Sequence[t.Sequence[int]] = (),
    extra_weights: t.Sequence[float] = (),
    doc_weights: t.Mapping[int, float] | None = None,
    texts: t.Sequence[str] | None = None,
) -> list[int] | None:
    """The fused order of the documents that carry text, or ``None`` when
    BM25 has no signal (no query token, fewer than two text documents, or
    no matching term at all -- the caller's order then stands).

    Scoring is FIELDED: the title and body are indexed separately, each
    field's scores are scaled by its own maximum, and the combined score
    is ``TITLE_FIELD_WEIGHT * title + BODY_FIELD_WEIGHT * body``.  The
    fused ranking is weighted RRF over that BM25 order (weight
    :data:`BM25_WEIGHT`), the caller's base order (every document with a
    token bag, :data:`BASE_WEIGHT`) and the caller's extra legs/weights
    in order.  Text-less documents are not ranked (they keep the caller's
    seat when it appends them)."""
    if len(titles) < 2 or len(bodies) != len(titles):
        return None
    query_tokens = cjk_tokenize(query)
    if not query_tokens:
        return None
    non_empty = [index for index, (title, body) in enumerate(zip(titles, bodies)) if title or body]
    if len(non_empty) < 2:
        return None
    title_scores = _scale(_field_scores(titles, query_tokens))
    body_scores = _scale(_field_scores(bodies, query_tokens))
    combined = [
        TITLE_FIELD_WEIGHT * title_score + BODY_FIELD_WEIGHT * body_score
        for title_score, body_score in zip(title_scores, body_scores)
    ]
    if max(combined) <= 0:
        return None
    bm25_ranking = sorted(non_empty, key=lambda index: combined[index], reverse=True)
    legs: list[t.Sequence[int]] = [bm25_ranking, non_empty, *extra_legs]
    weights: list[float] = [BM25_WEIGHT, BASE_WEIGHT, *extra_weights]
    multipliers: dict[int, float] = dict(doc_weights or {})
    if texts is not None:
        for index, boost in phrase_hits(query, texts).items():
            multipliers[index] = multipliers.get(index, 1.0) * boost
    # a prior (freshness, phrase) only rides a document the text leg
    # actually matched: a result that scored zero must not climb on
    # recency alone -- otherwise a brand-new irrelevant page outranks an
    # older partial match somewhere in the flat tail of the fusion
    multipliers = {
        index: weight for index, weight in multipliers.items() if 0 <= index < len(combined) and combined[index] > 0
    }
    return rrf(legs, weights, RRF_K, multipliers or None)