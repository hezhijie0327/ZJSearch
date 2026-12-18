# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The suggestions SERVICE: config, fan-out, merge, ranking, signing.

The provider layer (:py:mod:`searx.zjsearch.suggestions.providers`) answers
rows; this module owns the logic a suggest query runs through:

- the ``zjsearch.suggestions`` settings block (the AI blocks' shape);
- the ASYNC provider fan-out: every configured provider runs on the
  shared pool, the request waits at most ``timeout`` seconds and merges
  whatever answered (a slow or dead provider never holds the dropdown);
- the dedupe/merge (one row per suggestion, the richer metadata wins);
- the BM25 + RRF ranking (:py:func:`searx.zjsearch.ranking.bm25_rank`,
  the fork's one ranking core -- BM25 dominates, the merge order breaks
  ties) and the ``top`` cap;
- the /image_proxy signing (the raw thumbnail host never reaches the
  client when the image_proxy preference is on).

The request-context glue (``RawTextQuery`` for the bang lane, the user's
preferences) lives here too, so the route stays a parse-and-jsonify shell.
With no ``providers`` configured the service answers the user's own
``autocomplete`` preference (the classic single backend, plain rows): the
theme degrades to the stock behaviour instead of going silent.
"""

import concurrent.futures
import json
import logging
import time
import typing as t
from urllib.parse import urlencode

import flask

from searx import settings
from searx.extended_types import sxng_request
from searx.query import RawTextQuery
from searx.webutils import new_hmac
from searx.zjsearch.ai.core.config import zj_block
from searx.zjsearch.ranking import bm25_rank, doc_fields
from searx.zjsearch.suggestions import providers

logger = logging.getLogger(__name__)

TOP_ROWS = 10
"""Default ``top``: the rows the ranked answer keeps."""

MIN_CHARS = 0
"""Default ``min``: the query chars before the providers are asked.  0 =
the theme answers from the first character (the stock ``autocomplete_min``
floor does not apply -- this block IS the theme's own knob)."""

FANOUT_TIMEOUT = 1.2
"""Default ``timeout``: the seconds the request waits for the providers --
the dropdown answers with what arrived, a slow provider is left behind."""

ADDRESS_BAR_BUDGET = 0.35
"""The browser address-bar lane's total budget (seconds): Firefox aborts
remote suggestions after 500 ms by default (``browser.search.suggest.timeout``),
Safari's timer is similar, and Chromium drops suggestions whose query no
longer matches the input -- the server side must answer well inside that
window, network round-trip included."""

ADDRESS_BAR_GRACE = 0.15
"""How long the address-bar lane keeps merging providers after the first
one answered rows: long enough for the fast fan-out, short enough to stay
inside :py:data:`ADDRESS_BAR_BUDGET`."""

MAX_PROVIDERS = 8
"""The fan-out cap (one worker each on the shared pool)."""

_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_PROVIDERS, thread_name_prefix="zjs-suggest")
"""The provider pool: a module-level executor, because a per-request one
would spin threads per keystroke and a timed-out fetch cannot be killed --
the pool bounds the concurrency, the future is simply left behind."""


def cfg() -> dict[str, t.Any]:
    """The ``zjsearch.suggestions`` block, normalized: the provider names
    (a comma string is tolerated), the ``top`` row cap and the fan-out
    ``timeout``.  The MERGE/RANK order is not configurable -- every answer
    rides the same BM25 + RRF recipe."""
    block = zj_block("suggestions")
    names = block.get("providers") or []
    if isinstance(names, str):
        names = [name.strip() for name in names.split(",")]
    try:
        top = int(block.get("top") or TOP_ROWS)
    except (TypeError, ValueError):
        top = TOP_ROWS
    try:
        timeout = float(block.get("timeout") or FANOUT_TIMEOUT)
    except (TypeError, ValueError):
        timeout = FANOUT_TIMEOUT
    try:
        min_chars = int(block.get("min") or MIN_CHARS)
    except (TypeError, ValueError):
        min_chars = MIN_CHARS
    return {
        "providers": [str(name).strip() for name in names if str(name).strip()][:MAX_PROVIDERS],
        "top": max(1, min(top, 25)),
        "timeout": max(0.2, min(timeout, 5.0)),
        "min": max(0, min(min_chars, 10)),
    }


def _fetch_all(
    names: list[str],
    query: str,
    locale: str,
    timeout: float,
    grace: float | None = None,
) -> list[tuple[str, list[providers.Row]]]:
    """Fan the providers out on the shared pool and collect what answered
    within the budget, in the configured provider order.  One provider's
    failure (or a missed deadline) never silences the others.

    ``grace`` caps the wait once the first provider delivered rows: the
    address-bar lane passes one so a hanging provider cannot hold the
    answer past the browser's own suggestion timeout."""
    # every provider -- the single-provider case too -- rides the pool under
    # the budget: a synchronous fast path held the request thread up to the
    # provider's own timeout (7.5 s on the stock clients, ~6x the budget)
    futures = {_POOL.submit(providers.fetch, name, query, locale): name for name in names}
    fetched: list[tuple[str, list[providers.Row]]] = []
    pending = set(futures)
    deadline = time.monotonic() + timeout
    first_rows_at: float | None = None
    while pending:
        limit = deadline
        if first_rows_at is not None and grace is not None:
            limit = min(limit, first_rows_at + grace)
        wait_for = limit - time.monotonic()
        if wait_for <= 0:
            break
        done, pending = concurrent.futures.wait(
            pending, timeout=wait_for, return_when=concurrent.futures.FIRST_COMPLETED
        )
        if not done:
            break
        for future in done:
            name = futures[future]
            try:
                rows = future.result()
            except Exception:  # pylint: disable=broad-except
                logger.exception("suggestions: provider %r failed", name)
                continue
            fetched.append((name, rows))
            # a fast failure/empty answer must not start the grace window:
            # otherwise a provider that errored instantly would cut off the
            # healthy ones still about to answer
            if rows and first_rows_at is None:
                first_rows_at = time.monotonic()
    for future in pending:
        logger.info("suggestions: provider %r did not answer in time", futures[future])
        future.cancel()
    order = {name: index for index, name in enumerate(names)}
    fetched.sort(key=lambda item: order[item[0]])
    return fetched


def _proxy(url: str) -> str:
    """The signed /image_proxy URL (the stock image_proxify contract): the
    raw host passes through only when the image_proxy preference is off."""
    if url.startswith("//"):
        url = "https:" + url
    if not sxng_request.preferences.get_value("image_proxy"):
        return url
    signature = new_hmac(settings["server"]["secret_key"], url.encode())
    return flask.url_for("image_proxy") + "?" + urlencode({"url": url.encode(), "h": signature})


def _merge(fetched: list[tuple[str, list[providers.Row]]]) -> list[providers.Row]:
    """One row per suggestion across the providers (case-insensitive text):
    the first provider owns the seat, a later provider's richer metadata
    (title/subtitle/img) upgrades it in place."""
    merged: dict[str, providers.Row] = {}
    order: list[str] = []
    for _name, rows in fetched:
        for row in rows:
            key = row["text"].casefold()
            existing = merged.get(key)
            if existing is None:
                merged[key] = row
                order.append(key)
                continue
            for field in ("title", "subtitle", "img"):
                if not existing.get(field) and row.get(field):
                    existing[field] = row[field]
    return [merged[key] for key in order]


def _shape(raw: RawTextQuery, prefix: str, rows: list[providers.Row]) -> list[providers.Row]:
    """One provider's rows after the bang/full-query transform and the
    bare-echo filter (the entity echo carries metadata, so it stays).
    ``changeQuery`` mutates the RawTextQuery -- it runs strictly after
    every fetch."""
    shaped: list[providers.Row] = []
    for row in rows:
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        row["text"] = raw.changeQuery(text).getFullQuery()
        # the bare echo of the typed query adds nothing -- unless it is an
        # entity row (Google's typed entity carries title/img)
        if row["text"].casefold() == prefix.casefold() and not row.get("title"):
            continue
        shaped.append(row)
    return shaped


def _rank_rows(prefix: str, rows: list[providers.Row]) -> list[providers.Row]:
    """The BM25 + RRF order (the shared ranking core); text-less rows keep
    a seat after the fused ones."""
    fields = [
        doc_fields(str(row.get("title") or ""), str(row.get("text") or ""), str(row.get("subtitle") or ""))
        for row in rows
    ]
    texts = [f"{row.get('title') or ''} {row.get('text') or ''} {row.get('subtitle') or ''}" for row in rows]
    ranked = bm25_rank(
        prefix,
        [title for title, _body in fields],
        [body for _title, body in fields],
        texts=texts,
    )
    if ranked is None:
        return rows
    ranked.extend(index for index in range(len(rows)) if index not in ranked)
    return [rows[index] for index in ranked]


def _prepare(rows: list[providers.Row], config: dict[str, t.Any]) -> list[providers.Row]:
    """The row cap + the /image_proxy signing, on COPIES: the accumulator
    keeps the raw rows (a signed URL must never be signed twice)."""
    prepared: list[providers.Row] = []
    for row in rows[: config["top"]]:
        out = dict(row)
        img = str(out.get("img") or "")
        if img:
            out["img"] = _proxy(img)
        else:
            out.pop("img", None)
        prepared.append(out)
    return prepared


def _settle(raw: RawTextQuery, prefix: str, fetched: list[tuple[str, list[providers.Row]]]) -> list[providers.Row]:
    """The merged, BM25-ranked rows of the fetched providers."""
    return _rank_rows(prefix, _merge([(name, _shape(raw, prefix, rows)) for name, rows in fetched]))


def suggest(
    query: str,
    *,
    budget: float | None = None,
    grace: float | None = None,
) -> dict[str, t.Any]:
    """The endpoint's JSON answer: ``{"q": prefix, "items": rows}``.

    ``budget`` caps the configured fan-out timeout and ``grace`` caps the
    wait after the first provider answers rows -- the browser address-bar
    lane uses both to stay inside the browser's own suggestion deadline."""
    query = query.strip()
    if not query:
        return {"q": "", "items": []}

    prefs = sxng_request.preferences
    raw = RawTextQuery(query, prefs.engines.get_disabled())
    prefix = raw.getQuery()
    if not prefix:
        return {"q": "", "items": []}

    if raw.autocomplete_list:
        # the bang completion lane: the typed query names a category/engine
        # with its own completion list, exactly like /autocompleter
        return {
            "q": prefix,
            "items": [{"text": raw.get_autocomplete_full_query(text)} for text in raw.autocomplete_list],
        }

    config = cfg()
    if len(prefix) < config["min"]:
        # the deployment's own floor (default 0: answer from the first char)
        return {"q": prefix, "items": []}
    names = config["providers"] or [str(prefs.get_value("autocomplete") or "")]
    names = [name for name in names if name]
    if not names:
        return {"q": prefix, "items": []}

    timeout = config["timeout"] if budget is None else min(config["timeout"], budget)
    fetched = _fetch_all(names, prefix, str(prefs.get_value("language")), timeout, grace)
    return {"q": prefix, "items": _prepare(_settle(raw, prefix, fetched), config)}


def _event(name: str, rows: list[providers.Row]) -> str:
    return json.dumps({"e": name, "items": rows}, ensure_ascii=False) + "\n"


def suggest_stream(query: str) -> t.Iterator[str]:
    """The NDJSON stream: one ``batch`` per provider as it answers (the
    merged rows so far -- the first paint is the fastest provider, not the
    slowest), then the BM25-ranked ``ranked`` list, then ``done``.  A
    provider that misses the budget simply never contributes."""
    query = query.strip()
    if not query:
        yield _event("ranked", [])
        yield _event("done", [])
        return

    prefs = sxng_request.preferences
    raw = RawTextQuery(query, prefs.engines.get_disabled())
    prefix = raw.getQuery()
    if not prefix:
        yield _event("ranked", [])
        yield _event("done", [])
        return

    if raw.autocomplete_list:
        items: list[providers.Row] = [
            {"text": raw.get_autocomplete_full_query(text)} for text in raw.autocomplete_list
        ]
        yield _event("batch", items)
        yield _event("ranked", items)
        yield _event("done", [])
        return

    config = cfg()
    if len(prefix) < config["min"]:
        yield _event("ranked", [])
        yield _event("done", [])
        return
    names = config["providers"] or [str(prefs.get_value("autocomplete") or "")]
    names = [name for name in names if name]
    if not names:
        yield _event("ranked", [])
        yield _event("done", [])
        return

    locale = str(prefs.get_value("language"))
    fetched: list[tuple[str, list[providers.Row]]] = []

    # every provider (the single-provider default too) rides the pool
    # under the same budget -- the old one-provider fast path ran inline on
    # the request thread and ignored the timeout
    futures = {_POOL.submit(providers.fetch, name, prefix, locale): name for name in names}
    seen: set[str] = set()
    last_signature: tuple[str, ...] | None = None
    try:
        for future in concurrent.futures.as_completed(futures, timeout=config["timeout"]):
            name = futures[future]
            seen.add(name)
            try:
                fetched.append((name, _shape(raw, prefix, future.result())))
            except Exception:  # pylint: disable=broad-except
                logger.exception("suggestions: provider %r failed", name)
                continue
            merged = _merge(fetched)
            signature = tuple(str(row.get("text") or "") for row in merged)
            if signature == last_signature:
                # a provider whose rows all dedupe away: no repaint
                continue
            last_signature = signature
            yield _event("batch", _prepare(merged, config))
    except concurrent.futures.TimeoutError:
        for future, name in futures.items():
            if name not in seen:
                logger.info("suggestions: provider %r missed the %.1fs budget", name, config["timeout"])
            if not future.done():
                future.cancel()
    # the deadline edge: a provider that answered while the budget
    # expired still joins the final ranking
    for future, name in futures.items():
        if name in seen or future.cancelled() or not future.done():
            continue
        try:
            fetched.append((name, _shape(raw, prefix, future.result())))
        except Exception:  # pylint: disable=broad-except
            logger.exception("suggestions: provider %r failed", name)

    yield _event("ranked", _prepare(_rank_rows(prefix, _merge(fetched)), config))
    yield _event("done", [])
