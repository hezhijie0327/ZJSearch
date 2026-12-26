# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search executor: the WORKER POOL -- real instance searches.

:class:`GatherMixin` runs one round's ``search_web`` jobs on a small
thread pool -- the REAL ``SearchWithPlugins`` webapp path (plugins,
preferences and the site operators included); each settlement compiles
the compact ``[n]`` feed block and yields the feature events for the
wire protocol.  The browse tool is the serialized session lane
(open -> read) -- it never rides this pool."""

import concurrent.futures
import json
import logging
import threading
import time
import typing as t
from urllib.parse import urlsplit

from msgspec import to_builtins

from searx.extended_types import sxng_request
from searx.search import SearchWithPlugins
from searx.utils import html_to_text
from searx.webadapter import get_search_query_from_webapp
from searx.zjsearch.ai.tools.browse import read as reader
from searx.zjsearch.ai.tools import mcp
from searx.zjsearch.ai.tasks.search.feed import (
    RESULTS_CAP,
    build_search_feed,
    display_only_results,
    serialize_results,
)
from searx.zjsearch.ai.tools import search_more
from searx.zjsearch.store.services import reads as store_reads
from searx.zjsearch.ai.llm.decision import features as decision_features
from searx.zjsearch.ranking import result_field
from searx.zjsearch.ai.tasks.search.rank import (
    RERANK_HEAD,
    diverse_order,
    rerank_doc,
    rerank_order,
)

logger = logging.getLogger(__name__)


_ANSWER_FEED_MAX = 8
"""Plugin instant answers per search carried into the feed and the wire:
EVERY answer the classic page shows enters the lane -- rich widgets
(weather, translations) included.  The cap is a pathological-run guard,
not a product decision."""

_ANSWER_FEED_CHARS = 600
"""One plugin answer's feed cap (the stock card's text form fits)."""

_ANSWER_FACTS_CHARS = 400
"""One direct answer's STRUCTURED values flattened onto its feed line: the
panel shows open/high/low, 52-week bounds, market cap, ... -- the model
must read the values it is asked to cite, not only the summary text.
Chart series (ranges/range_bounds) stay out; they are the widget's, not
facts."""

_FACT_SKIP_KEYS = frozenset({"kind", "ranges", "range_bounds", "symbol"})
"""Payload keys that never ride the flattened facts: the lane kind (the
line already carries it), the chart series and the weather symbol (a
data-URL icon, not a value)."""

SEARCH_ADMISSION_SLOTS = 8
"""How many searches fan out to the engines at once, PROCESS-WIDE: the
lead's pool and every subagent's pool draw on the same admission, so a
delegation burst never turns into dozens of simultaneous searches (each
one is itself ~90 engine requests).  A search over the cap queues and
runs in its turn -- its wait is part of the row's wall time."""

_SEARCH_ADMISSION = threading.BoundedSemaphore(SEARCH_ADMISSION_SLOTS)


def _answer_facts(data: t.Any) -> str:
    """A direct answer's structured payload as one ``key=value`` line: the
    panel's VALUES, flattened (nested structures skipped -- the widgets'
    own shape), capped.  Empty for a payload-less answer."""
    if not isinstance(data, dict):
        return ""
    parts: list[str] = []
    for key, value in data.items():
        if key in _FACT_SKIP_KEYS or value is None:
            continue
        if isinstance(value, bool):
            parts.append(f"{key}={'yes' if value else 'no'}")
        elif isinstance(value, (int, float)):
            parts.append(f"{key}={value}")
        elif isinstance(value, str):
            text = " ".join(value.split())
            if text:
                parts.append(f"{key}={text[:80]}")
        elif isinstance(value, list) and value and all(isinstance(item, (str, int, float)) for item in value):
            parts.append(f"{key}=" + "/".join(str(item) for item in value[:6]))
        elif isinstance(value, dict):
            # ONE nested level: the weather payload's current.* values
            # (temp/feels_like/humidity/...) are panel facts, not a
            # widget-private blob; deeper structures (forecasts, chart
            # series) stay out
            for sub_key, sub_value in value.items():
                if sub_key in _FACT_SKIP_KEYS or sub_value is None:
                    continue
                if isinstance(sub_value, bool):
                    parts.append(f"{key}.{sub_key}={'yes' if sub_value else 'no'}")
                elif isinstance(sub_value, (int, float)):
                    parts.append(f"{key}.{sub_key}={sub_value}")
                elif isinstance(sub_value, str):
                    sub_text = " ".join(sub_value.split())
                    if sub_text:
                        parts.append(f"{key}.{sub_key}={sub_text[:80]}")
    return ", ".join(parts)[:_ANSWER_FACTS_CHARS]


_WEATHER_ITEM_JINJA_IMPORT = '{%- from "zjsearch/data/macros.html" import weather_item with context -%}'
_WEATHER_ITEM_TEMPLATE = _WEATHER_ITEM_JINJA_IMPORT + "{{ weather_item(item, answer) }}"
"""One weather item through the classic page's OWN serialization
(macros.html's ``_weather_item``): the client's WeatherAnswer reads
temp_c/location_name/..., so the AI wire must not use raw
``to_builtins`` (the upstream structs carry temperature.value objects)."""


def _weather_item(item: t.Any, answer: t.Any) -> dict[str, t.Any]:
    # import-outside-toplevel: flask is only needed at settlement time
    # (the caller already holds the cloned request context)
    import flask  # pylint: disable=import-outside-toplevel

    rendered = flask.render_template_string(_WEATHER_ITEM_TEMPLATE, item=item, answer=answer)
    return json.loads(rendered)


def _weather_forecast_text(forecasts: list[t.Any]) -> str:
    """The card's DAILY strip as one line (date, condition, hi/lo): the
    full weather card shows many days, and the model must read the same
    days the user sees.  Hourly slots fold into their date."""
    days: dict[str, dict[str, t.Any]] = {}
    for item in forecasts:
        if not isinstance(item, dict):
            continue
        date = str(item.get("date_iso") or "")
        if not date:
            continue
        row = days.setdefault(date, {"hi": None, "lo": None, "condition": ""})
        temp = item.get("temp_c")
        if isinstance(temp, (int, float)):
            row["hi"] = temp if row["hi"] is None else max(row["hi"], temp)
            row["lo"] = temp if row["lo"] is None else min(row["lo"], temp)
        if not row["condition"]:
            row["condition"] = str(item.get("condition") or "")
    parts = []
    for date, row in days.items():
        hi = f"{round(row['hi'])}" if row["hi"] is not None else "?"
        lo = f"{round(row['lo'])}" if row["lo"] is not None else "?"
        parts.append(f"{date} {row['condition']} {hi}/{lo}°C".strip())
    return "; ".join(parts)[:400]


def _translations_text(data: dict[str, t.Any]) -> str:
    """The compact translations card's content as one line: the first
    translation plus the definitions/synonyms/examples it leads with."""
    items = data.get("translations") or []
    if not items:
        return ""
    first = items[0] or {}
    text = " ".join(str(first.get("text") or "").split())
    if not text:
        return ""
    parts = [text]
    if first.get("transliteration"):
        parts.append(f"({first['transliteration']})")
    definitions = [str(item) for item in (first.get("definitions") or [])[:4] if str(item).strip()]
    if definitions:
        parts.append("definitions: " + " / ".join(definitions))
    synonyms = [str(item) for item in (first.get("synonyms") or [])[:6] if str(item).strip()]
    if synonyms:
        parts.append("synonyms: " + ", ".join(synonyms))
    examples = [str(item) for item in (first.get("examples") or [])[:2] if str(item).strip()]
    if examples:
        parts.append("examples: " + " | ".join(examples))
    return " ".join(parts)


_INFOBOX_FEED_MAX = 2
"""Entity infoboxes per search carried into the feed and the wire."""


class GatherMixin:  # pylint: disable=no-member, too-few-public-methods
    """The pool, the search/page settlements and the ranking cascade
    (the composed Searches state's members are inherent to the mixin
    pattern)."""

    def _search_one(
        self,
        query: str,
        category: str,
        time_range: str,
        include: list[str],
        exclude: list[str],
    ) -> list[t.Any]:
        """One real instance search -- the webapp path with a synthesized
        form (user preferences apply: safesearch, engines; the page's
        result language filter applies via ``search_language``).  The site
        filters travel as ``site:``/``-site:`` operators in the query: the
        advanced_search_syntax plugin strips them from the engine query and
        enforces them authoritatively on every result.  Runs in a worker
        thread inside a COPIED request context (the executor submits it
        wrapped in ``copy_current_request_context``): SearchWithPlugins
        stores the request proxy and ``search()`` copies the context again
        for each of its engine threads."""
        parts = [f"site:{host}" for host in include] + [f"-site:{host}" for host in exclude]
        if parts:
            query = f"{query} {' '.join(parts)}"
        form = {"q": query, "categories": category}
        if time_range:
            form["time_range"] = time_range
        if self.search_language:
            form["language"] = self.search_language
        search_query, _raw, _unknown, _notoken, _locale = get_search_query_from_webapp(self.prefs, form)
        search_obj = SearchWithPlugins(search_query, sxng_request, self.user_plugins)
        with _SEARCH_ADMISSION:
            return search_obj.search()

    def _known_dupes(self, items: list[t.Any], entries: list[dict[str, t.Any]]) -> list[int]:
        """A RE-search whose hits are all already-numbered produces no new
        entries -- the row would promise (12) with nothing to show and no
        way to expand.  The KNOWN [n]s of this search's already-seen hits
        ride the settle as ``dupes``: the client resolves them against the
        run's registry and the row still expands to the result cards (the
        same pages, their existing numbers)."""
        new_urls = {str(entry.get("url") or "") for entry in entries}
        dupes: list[int] = []
        for item in items:
            url = str(item.get("url") or "")
            if not url or url in new_urls:
                continue
            known_n = self.reg.known(reader.normalize_url(url))
            if known_n and known_n not in dupes:
                dupes.append(known_n)
            if len(dupes) >= 12:
                break
        return dupes

    def _ranked(self, query: str, raw: list[t.Any]) -> tuple[list[t.Any], dict[int, list[float]], dict[str, t.Any]]:
        """One search's results through the MODEL stages, on the
        container's own order: the engines already ranked their hits and
        SearXNG merged them by consensus, so the AI feed does NOT re-rank
        locally -- the rerank model re-scores the head (the one extra
        ordering pass) and embedding diversity prunes the near-duplicate
        syndications.  Every stage fails open into the previous order
        (rank.py); the rerank model's token usage joins the run's account
        (the settle carries it as ``usage.rerank``).  RETURNS
        ``(ranked_results, head_vectors, quality)``: the diversity stage's
        embeds keyed by RETURNED-list position (the cross-search dup
        gate's material at zero extra cost) and ``dup_ratio`` (the
        rewrite-advice note's input).  (The per-candidate decision gate
        that once ordered by answer evidence was removed with the
        sources_gate feature -- ranking is mechanical; the decision
        model's judgments live where the model invokes them.)"""
        try:
            order = list(range(len(raw)))
            head = order[:RERANK_HEAD]
            if len(head) >= 2:
                sub_order, _tokens = rerank_order(query, [rerank_doc(raw[i]) for i in head], account=self.account)
                if sub_order is not None:
                    order = [head[i] for i in sub_order] + order[RERANK_HEAD:]
            # ── the funnel's last stage: embedding diversity ──
            ranked_head = order[:RERANK_HEAD]
            kept, vectors = diverse_order(
                [rerank_doc(raw[i]) for i in ranked_head],
                float(decision_features("diversity").get("cosine", 0.92)),
                account=self.account,
            )
            head_vectors: dict[int, list[float]] = {}
            dup_ratio = None
            if kept is not None:
                dup_ratio = 1.0 - (len(kept) / len(ranked_head)) if ranked_head else None
                order = [ranked_head[i] for i in kept] + order[RERANK_HEAD:]
                for pos, index in enumerate(kept):
                    head_vectors[pos] = vectors[index]
            return [raw[i] for i in order], head_vectors, {"dup_ratio": dup_ratio}
        except Exception:  # pylint: disable=broad-except
            # one odd result shape must never take the round's remaining
            # settlements down with it -- the engine order stands
            logger.exception("zjsearch_ask_search: re-ranking failed -- keeping the engine order")
            return raw, {}, {"dup_ratio": None}

    def _finish(  # pylint: disable=too-many-locals, too-many-branches, too-many-statements
        self,
        rnd: int,
        idx: int,
        query: str,
        category: str,
        dedup_key: str,
        fut: "concurrent.futures.Future[t.Any]",
        started: float,
        feeds: list[str | None],
    ) -> t.Iterator[tuple[str, t.Any]]:
        ms = int((time.monotonic() - started) * 1000)
        try:
            container, raw, head_vectors, quality = fut.result()
            # The answers travel in ONE shape to both AI surfaces (the
            # research wire and the overview context): kind + text + engine,
            # so the client renders the same answer with the same surface on
            # either side, only the layout size differs.
            answers_wire: list[dict[str, t.Any]] = []
            plugin_answers: list[str] = []
            for answer in container.answers:
                template = str(getattr(answer, "template", "") or "")
                payload = getattr(answer, "data", None)
                kind = ""
                data: dict[str, t.Any] | None = None
                # weather / translations carry their payload as template
                # FIELDS, not under .data: lift both into the one wire shape
                # (weather through the classic page's OWN macro -- the client
                # reads temp_c/location_name/...) so either AI surface draws
                # the same component the results page does.
                if template == "answer/weather.html":
                    kind = "weather"
                    try:
                        data = {
                            "service": str(getattr(answer, "service", "") or ""),
                            "current": _weather_item(getattr(answer, "current"), answer),
                            # the classic card's forecast strip is built
                            # from EVERY forecast -- no wire cap (the
                            # full card must keep its days)
                            "forecasts": [
                                _weather_item(item, answer) for item in (getattr(answer, "forecasts", None) or [])
                            ],
                        }
                    except (TypeError, AttributeError, ValueError):
                        data = None
                elif template == "answer/translations.html":
                    kind = "translations"
                    try:
                        # every translation rides: the full card lists them
                        # all (definitions/examples included)
                        data = {
                            "translations": [
                                to_builtins(item) for item in (getattr(answer, "translations", None) or [])
                            ]
                        }
                    except (TypeError, AttributeError):
                        data = None
                elif isinstance(payload, dict) and payload:
                    kind = str(payload.get("kind") or "")
                    data = payload
                # EVERY answer enters the lane, text field or not: a rich
                # widget without one (weather, translations) gets the same
                # summary its compact panel leads with.
                text = " ".join(str(getattr(answer, "answer", "") or "").split())
                if not text and kind == "weather" and data:
                    current = data.get("current") or {}
                    text = " ".join(str(current.get("summary") or "").split())
                    if not text:
                        bits = [
                            str(current.get("location_name") or ""),
                            f"{current.get('temp_c')}°C" if current.get("temp_c") is not None else "",
                            str(current.get("condition") or ""),
                        ]
                        text = " ".join(bit for bit in bits if bit)
                    days = _weather_forecast_text(data.get("forecasts") or [])
                    if days:
                        text = f"{text} | forecast: {days}"
                elif not text and kind == "translations" and data:
                    text = _translations_text(data)
                elif not text and data:
                    text = _answer_facts(data)
                if not text:
                    continue
                plugin_answers.append(text)
                if len(answers_wire) < _ANSWER_FEED_MAX:
                    answers_wire.append(
                        {
                            "kind": kind,
                            "text": text[:_ANSWER_FEED_CHARS],
                            "engine": str(getattr(answer, "engine", "") or ""),
                            **({"data": data} if data else {}),
                        }
                    )
            # the ENGINES' entity infoboxes (wikipedia summaries, attributes):
            # upstream routes them to container.infoboxes -- they never enter
            # get_ordered_results(), so without this lane neither the model
            # nor the client ever saw them
            infoboxes_wire: list[dict[str, t.Any]] = []
            for box in container.infoboxes[:_INFOBOX_FEED_MAX]:
                title = " ".join(str(box.get("infobox") or "").split())[:200]
                body = " ".join(html_to_text(str(box.get("content") or "")).split())[:_ANSWER_FEED_CHARS]
                if not title and not body:
                    continue
                url = ""
                for entry in box.get("urls") or []:
                    candidate = str((entry or {}).get("url") or "").strip()
                    if candidate:
                        url = candidate[:300]
                        break
                netloc = urlsplit(url).netloc if url else ""
                favicon = ""
                if netloc:
                    # pylint: disable=import-outside-toplevel
                    from searx import webapp

                    favicon = webapp.favicons.favicon_url(netloc) or ""
                infoboxes_wire.append(
                    {
                        "title": title,
                        "content": body,
                        "url": url,
                        "netloc": netloc,
                        "favicon": favicon,
                    }
                )
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch_ask_search: search %d/%d failed: %r", rnd, idx, exc)
            feed_text = "error: the search failed"
            feeds[idx - 1] = feed_text
            yield (
                "call",
                {
                    "call": idx,
                    "status": "error",
                    "n": 0,
                    "ms": ms,
                    "feed": feed_text[:800],
                },
            )
            return
        # the dedup mark lands on COMPLETION, never at plan time: a query
        # whose engines errored stays retryable (an executed query -- empty
        # or not -- is honestly remembered; its outcome is in the feed)
        self.reg.note_query(dedup_key, query)
        try:
            # the ranking cascade already ran on the pool worker (see
            # _run_in_ctx) -- the drain just serializes the settled feed
            dup_gate: dict[str, t.Any] | None = None
            # the cross-search semantic dup gate reuses the diversity
            # stage's embeds: a candidate whose vector clears the threshold
            # against an already-fed source never mints a [n]
            if head_vectors:
                dup_gate = {
                    "vectors": head_vectors,
                    "threshold": float(decision_features("diversity").get("cosine", 0.92)),
                    "dropped": [],
                }
            # THE AUTHORITATIVE LANES ARE SOURCES: every direct answer and
            # entity infobox mints (or re-finds, by its text identity) its
            # own [n] -- the model cites them like any result, and the
            # client's rail lists them as cards.  Lanes mint BEFORE this
            # search's results so the feed's lead lines read in number
            # order; a re-search of the same fact reuses its [n].
            for answer in answers_wire:
                key = "answer:" + str(answer["text"])[:200]
                lane_n = self.reg.known_lane(key)
                if lane_n is None:
                    lane_n = self.reg.mint()
                    self.reg.note_lane(key, lane_n)
                answer["n"] = lane_n
            for box in infoboxes_wire:
                key = "infobox:" + str(box["title"] or box["content"])[:200]
                lane_n = self.reg.known_lane(key)
                if lane_n is None:
                    lane_n = self.reg.mint()
                    self.reg.note_lane(key, lane_n)
                box["n"] = lane_n
            items = serialize_results(raw, query)
            feed_block, entries = build_search_feed(self.reg, query, category, items, dup_gate=dup_gate)
            # the hits past the feed window: DISPLAY-ONLY for the client's
            # result strip -- no [n], never fed, never citable
            more_results = display_only_results(self.reg, items)
            # THE SEARCH ARCHIVE: the full ranked list rides search_more --
            # the key is the model's own query text (whitespace-normalized),
            # FIFO past the cap
            archive_key = " ".join(str(query).split())
            self.search_archive[archive_key] = {
                "category": category,
                "items": list(items),
            }
            if len(self.search_archive) > search_more.ARCHIVE_CAP:
                for stale in list(self.search_archive)[: len(self.search_archive) - search_more.ARCHIVE_CAP]:
                    del self.search_archive[stale]
            # the SOURCE NOTES lane: the host-bound facts (source
            # credibility / usage judgments) for the hosts this search
            # actually touched -- once per run per note, the conversation
            # keeps them from here
            notes_line = self._source_notes_feed(items)
            if notes_line:
                feed_block = notes_line + "\n" + feed_block
            # the query-quality feedback loop ("failure becomes information"
            # at the query layer): a no-signal or duplicate-dominated search
            # tells the model to REPHRASE instead of repeating the angle --
            # the cascade's own statistics are the evidence here
            if not items and not plugin_answers and not infoboxes_wire:
                # the explicit ZERO verdict, distinct from the no-signal
                # note below (which also fires for results without textual
                # signal): the model must know the engine found NOTHING so
                # it rewrites the query instead of re-reading an empty page
                feed_block += """\

(search result: this query returned ZERO results -- rewrite it:
different keywords, another language, another category, or drop a
filter; never repeat it verbatim -- the duplicate guard will refuse)"""
            elif (dup_ratio := quality.get("dup_ratio")) is not None and dup_ratio > 0.6:
                feed_block += f"""\

(search quality: {int(round(dup_ratio * 100))}% of this query's head
results were near-duplicate syndications of pages already in hand --
approach from another angle or change language)"""
            # the PLUGINS' instant answers ride the same feed block: the
            # stock/calculate/time answerers' output is exactly the kind
            # of direct fact the researcher should quote -- without this
            # the plugins' work was computed and silently dropped
            # (a `$AAPL` search answered 0 results and the model starved)
            # the entity infoboxes join them (same authoritative lane);
            # BOTH lanes ride the settle's wire fields too -- everything
            # the model receives, the client renders
            lead_lines: list[str] = []
            if answers_wire:
                lead_lines.append(
                    "Direct answers (from this instance's plugins -- authoritative facts, cite their [n]):"
                )
                for answer in answers_wire:
                    facts = _answer_facts(answer.get("data"))
                    lead_lines.append(
                        f"[{answer['n']}] "
                        + (f"({answer['engine']}) " if answer.get("engine") else "")
                        + str(answer["text"])[:_ANSWER_FEED_CHARS]
                        + (f" | values: {facts}" if facts else "")
                    )
            if infoboxes_wire:
                lead_lines.append(
                    "Entity infoboxes (from this instance's engines -- authoritative facts, cite their [n]):"
                )
                lead_lines += [
                    f"[{box['n']}] " + (f"{box['title']}: " if box["title"] else "") + str(box["content"])
                    for box in infoboxes_wire
                ]
            if lead_lines:
                block = feed_block.split("\n")
                feed_block = "\n".join(block[:1] + lead_lines + block[1:])
        except Exception as exc:  # pylint: disable=broad-except
            # one malformed result must never unwind _dispatch's settlement
            # loop -- THIS call degrades to an error row, the round's
            # remaining calls still settle (the loop's own catch is the
            # last resort, and it kills the whole batch)
            logger.warning("zjsearch_ask_search: search %d/%d settlement failed: %r", rnd, idx, exc)
            feed_text = "error: the search failed"
            feeds[idx - 1] = feed_text
            yield (
                "call",
                {
                    "call": idx,
                    "status": "error",
                    "n": 0,
                    "ms": ms,
                    "feed": feed_text[:800],
                },
            )
            return
        if items or plugin_answers or infoboxes_wire:
            # an answer-only search ($AAPL) IS productive: without this the
            # stall detector would punish exactly the plugin-blessed queries
            self.round_new_hits += 1
        for entry in entries:
            entry["round"] = rnd
            entry["id"] = idx
            # the minting agent's key: the client's result-strip join keys
            # on (agent, round, call id) -- the pairs collide across the
            # lead and the subagents sharing this registry
            entry["agent"] = getattr(self, "agent_key", "lead")
        feeds[idx - 1] = feed_block
        self.feed.append(feeds[idx - 1])
        self.feed_chars += len(feeds[idx - 1])
        for entry in entries:
            self.corpus.add(
                f"{entry.get('title', '')}\n{entry.get('content', '')}",
                ref_n=int(entry.get("n") or 0),
                title=str(entry.get("title") or "")[:160],
                url=str(entry.get("url") or ""),
                kind="result",
            )
        # the lane facts join the run corpus too: a report section packs
        # its material from the corpus, so a [n] the writer may cite must
        # be retrievable there
        for answer in answers_wire:
            facts = _answer_facts(answer.get("data"))
            self.corpus.add(
                str(answer["text"]) + (f"\nvalues: {facts}" if facts else ""),
                ref_n=int(answer["n"]),
                title=str(answer.get("engine") or ""),
                kind="answer",
            )
        for box in infoboxes_wire:
            self.corpus.add(
                str(box["content"]),
                ref_n=int(box["n"]),
                title=str(box["title"] or "")[:160],
                url=str(box.get("url") or ""),
                kind="infobox",
            )
        # the task card's coverage tracking with the REAL titles: the
        # matched subtask goes active/done and the fresh [n] numbers ride
        # it as provenance (the card's per-subtask source count)
        if self.coverage.task_list:
            titles = [str(entry.get("title") or "") for entry in entries]
            self.coverage.track(query, titles, [int(entry["n"]) for entry in entries])
        for entry in entries:
            n = int(entry.get("n") or 0)
            if n:
                self.entries[n] = {
                    "title": str(entry.get("title") or ""),
                    "snippet": str(entry.get("content") or "")[:500],
                }
        dupes = self._known_dupes(items, entries)
        if dup_gate and dup_gate["dropped"]:
            # the semantic dup gate's matched [n]s join the exact-url ones:
            # the row expands to where the duplicated stories already live
            dupes = list(dict.fromkeys(list(dupes) + dup_gate["dropped"]))[:12]
        # the lane cards for the client rail: the same facts the feed's
        # numbered lead lines carried, one source entry each.  The answer
        # lane has no url -- the text IS the source; an infobox carries
        # the first link its box offered when there is one
        lane_entries: list[dict[str, t.Any]] = []
        for slot, answer in enumerate(answers_wire):
            text = str(answer["text"])
            lane_entries.append(
                {
                    "n": int(answer["n"]),
                    "round": rnd,
                    "id": idx,
                    "agent": getattr(self, "agent_key", "lead"),
                    "kind": "answer",
                    # the answer's position in the call's direct_answers lane
                    # -- the client joins the card back to the full payload
                    "slot": slot,
                    "title": text[:200],
                    "url": "",
                    "netloc": "",
                    "favicon": "",
                    "content": text[:500],
                    "engines": [str(answer["engine"])] if answer.get("engine") else [],
                }
            )
        for box in infoboxes_wire:
            # the infobox is an ENGINE ANSWER with a source url: its card
            # reads as a result (favicon + title link + snippet), so the
            # favicon resolves through the classic channel like a result's
            lane_entries.append(
                {
                    "n": int(box["n"]),
                    "round": rnd,
                    "id": idx,
                    "agent": getattr(self, "agent_key", "lead"),
                    "kind": "infobox",
                    "title": str(box["title"] or box["content"])[:200],
                    "url": str(box.get("url") or ""),
                    "netloc": str(box.get("netloc") or ""),
                    "favicon": str(box.get("favicon") or ""),
                    "content": str(box["content"])[:500],
                }
            )
        yield (
            "call",
            {
                "call": idx,
                "status": "ok",
                "n": len(items),
                "ms": ms,
                "feed": feed_block[:800],
                # every settlement carries the debug contract: the search
                # rows were the one holdout (their bug pane fell back to
                # the 800-char feed head)
                "raw": feed_block[:50_000],
                **({"dupes": dupes} if dupes else {}),
                # the visible lanes: the plugin answers and the entity
                # infoboxes the feed carried (the client's answer box
                # renders exactly what the model was given)
                **({"direct_answers": answers_wire} if answers_wire else {}),
                **({"infoboxes": infoboxes_wire} if infoboxes_wire else {}),
                # the whole result set the count names: everything past the
                # feed window rides the settlement for the row's strip
                **({"more_results": more_results} if more_results else {}),
            },
        )
        if lane_entries or entries:
            # the cross-session badge: how many PAST runs cited each url
            # (one grouped store query; the current run has no citations
            # yet, so the count is genuinely historical)
            if entries:
                try:

                    counts = store_reads.past_ref_counts([str(entry.get("url") or "") for entry in entries])
                    for entry in entries:
                        refs = counts.get(str(entry.get("url") or ""))
                        if refs:
                            entry["pastRefs"] = int(refs)
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.warning("zjsearch_ask_search: past-ref counts failed", exc_info=True)
            yield ("sources", {"items": lane_entries + entries})

    def _run_in_ctx(
        self,
        query: str,
        category: str,
        time_range: str,
        include: list[str],
        exclude: list[str],
    ):
        """One search inside a CLONED request context (a fresh
        RequestContext per job -- see ``state._search_ctx`` for why the
        shared context cannot be pushed concurrently).  The RANKING
        CASCADE rides the job too (rerank -> embed diversity is pure
        network/work, no flask): one worker's rerank leg overlaps
        the other searches' engine round-trips instead of serializing
        the settlement drain -- k same-batch completions used to pay
        k x ~28s of driver-thread cascade BEFORE the second search's
        row could even settle."""
        if self._search_ctx is None:
            container = self._search_one(query, category, time_range, include, exclude)
            return self._rank_job(query, container)
        # pylint: disable=import-outside-toplevel
        from flask.ctx import RequestContext

        app, environ, request_obj = self._search_ctx
        with RequestContext(app, environ, request=request_obj):
            container = self._search_one(query, category, time_range, include, exclude)
            return self._rank_job(query, container)

    def _rank_job(
        self, query: str, container: t.Any
    ) -> tuple[t.Any, list[t.Any], dict[int, list[float]], dict[str, t.Any]]:
        """The settlement-time ranking stage on the pool worker: the
        container's raw output, re-ordered by the engines' own score, then
        the model stages (rank.py).  ``get_ordered_results`` returns the
        PAGE's order -- score first, then its same-category display
        clustering -- and that grouping is a block-layout heuristic the
        feed has no use for: it would let a lower-scored page overtake a
        higher one, and slicing before the re-sort could drop the true
        head.  Pure python (no flask), and every stage fails open -- a
        failure here raises like the engine round itself would (the
        settlement's error path)."""
        ordered = container.get_ordered_results()
        raw = sorted(
            ordered,
            key=lambda result: float(result_field(result, "score", 0) or 0),
            reverse=True,
        )[:RESULTS_CAP]
        ranked, head_vectors, quality = self._ranked(query, raw)
        return container, ranked, head_vectors, quality

    def _run_browse_job(self, call: dict[str, t.Any], wire_id: int, feeds: list[str | None]):
        """One browse action consumed to its events on a pool worker --
        the session lock serializes the actions among themselves while
        the round's searches run beside them.  The settlements touch the
        flask request/app context (favicons, pretty urls), so the worker
        rides its OWN cloned request context (the search job's pattern).
        Returns ``(events, gathered)`` -- the generator's StopIteration
        value carries the gathered flag."""
        gen = self._browser_call(call, wire_id, feeds)
        events: list[tuple[str, t.Any]] = []
        while True:
            try:
                events.append(next(gen))
            except StopIteration as stop:
                return events, (stop.value or False)

    def _finish_browse(
        self,
        rnd: int,
        wire_id: int,
        fut: "concurrent.futures.Future[t.Any]",
        started: float,
        feeds: list[str | None],
    ) -> t.Iterator[tuple[str, t.Any]]:
        """Re-yield one pooled browse job's stored events in order, then
        fold its gathered flag into the round (the stall detector counts
        it like an inline settlement)."""
        ms = int((time.monotonic() - started) * 1000)
        try:
            events, gathered = fut.result()
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch_ask_search: browse %d/%d failed: %r", rnd, wire_id, exc)
            feed_text = f"error: {str(exc)[:300] or type(exc).__name__}"
            feeds[wire_id - 1] = feed_text
            yield (
                "call",
                {"call": wire_id, "status": "error", "ms": ms, "feed": feed_text[:800]},
            )
            return False
        yield from events
        return bool(gathered)

    def _dispatch(  # pylint: disable=too-many-locals
        self,
        pool: concurrent.futures.ThreadPoolExecutor,
        rnd: int,
        search_jobs: list[tuple[int, str, str, str, list[str], list[str], str]],
        browse_jobs: list[tuple[int, dict[str, t.Any]]],
        feeds: list[str | None],
        mcp_jobs: list[tuple[int, str]] | None = None,
        eval_jobs: list[tuple[int, dict[str, t.Any]]] | None = None,
    ) -> t.Iterator[tuple[str, t.Any]]:
        # the settlements' serialization touches the flask request/app
        # context (favicons, pretty urls, proxified images) -- the driver
        # thread has neither.  ONE cloned RequestContext held for the
        # whole drain: the drain is single-threaded (no token-stack
        # interleaving), the per-job worker clones are separate objects
        # (safe), and the held request context also carries the app
        # context its push installs.
        if self._search_ctx is not None:
            # pylint: disable=import-outside-toplevel
            from flask.ctx import RequestContext

            app, environ, request_obj = self._search_ctx
            with RequestContext(app, environ, request=request_obj):
                yield from self._dispatch_ctx(pool, rnd, search_jobs, browse_jobs, feeds, mcp_jobs, eval_jobs)
            return
        yield from self._dispatch_ctx(pool, rnd, search_jobs, browse_jobs, feeds, mcp_jobs, eval_jobs)

    def _dispatch_ctx(  # pylint: disable=too-many-locals
        self,
        pool: concurrent.futures.ThreadPoolExecutor,
        rnd: int,
        search_jobs: list[tuple[int, str, str, str, list[str], list[str], str]],
        browse_jobs: list[tuple[int, dict[str, t.Any]]],
        feeds: list[str | None],
        mcp_jobs: list[tuple[int, str]] | None = None,
        eval_jobs: list[tuple[int, dict[str, t.Any]]] | None = None,
    ) -> t.Iterator[tuple[str, t.Any]]:
        futures: dict[concurrent.futures.Future, tuple[str, int, tuple[t.Any, ...]]] = {}
        for (
            wire_id,
            query,
            category,
            time_range,
            include,
            exclude,
            dedup_key,
        ) in search_jobs:
            # each job CLONES a fresh flask RequestContext from the
            # template (same request/environ, PRIVATE token stack): the
            # search path needs a request context per worker, and pushing
            # the SHARED context from concurrent pool workers interleaves
            # its token stack (every other search died with "token was
            # created in a different Context").
            futures[pool.submit(self._run_in_ctx, query, category, time_range, include, exclude)] = (
                "search",
                wire_id,
                (query, category, dedup_key, time.monotonic()),
            )
        for wire_id, call in browse_jobs:
            # the session's own lock serializes browse actions among
            # themselves -- beside them, this round's searches run free
            futures[pool.submit(self._run_browse_job, call, wire_id, feeds)] = (
                "browse",
                wire_id,
                (call, time.monotonic()),
            )
        for wire_id, tool_name, mcp_args in mcp_jobs or []:
            futures[pool.submit(self._run_mcp_job, tool_name, mcp_args)] = (
                "mcp",
                wire_id,
                (tool_name, time.monotonic()),
            )
        for wire_id, payload in eval_jobs or []:
            futures[pool.submit(self._run_eval_job, payload)] = (
                "eval",
                wire_id,
                (payload, time.monotonic()),
            )
        pending = dict(futures)
        # no batch wall clock: every queued call gets to run and every
        # engine request carries its own per-request timeout, which is
        # what bounds a batch -- the user's stop button is the only control
        while pending:
            done, _not_done = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
            for fut in done:
                kind, wire_id, args = pending.pop(fut)
                if kind == "browse":
                    call, started = args
                    gathered = yield from self._finish_browse(rnd, wire_id, fut, started, feeds)
                    if gathered:
                        self.round_gathered = True
                    continue
                if kind == "mcp":
                    tool_name, started = args
                    yield from self._finish_mcp(tool_name, wire_id, fut, started, feeds)
                    continue
                if kind == "eval":
                    payload, started = args
                    yield from self._finish_evaluate(wire_id, payload, fut, started, feeds)
                    continue
                query, category, dedup_key, started = args
                yield from self._finish(rnd, wire_id, query, category, dedup_key, fut, started, feeds)

    def _run_mcp_job(self, tool_name: str, mcp_args: dict[str, t.Any]) -> tuple[str, bool]:
        """One MCP tool call on a pool worker -- each call is an
        independent network round trip on the shared loop, so the calls
        run beside this round's searches (and beside each other) instead
        of serializing the scan loop.  Returns ``(feed, productive)``."""
        feed = mcp.call_mcp_tool_sync(tool_name, mcp_args)
        return feed, not feed.startswith("error:")

    def _finish_mcp(
        self,
        tool_name: str,
        wire_id: int,
        fut: "concurrent.futures.Future[t.Any]",
        started: float,
        feeds: list[str | None],
    ) -> t.Iterator[tuple[str, t.Any]]:
        """Settle one pooled MCP call: an MCP settlement is material like
        a page read -- it counts as the round's fresh progress (the stall
        detector is web-hit-driven and would otherwise read a productive
        MCP-only round as stalled)."""
        ms = int((time.monotonic() - started) * 1000)
        try:
            feed, productive = fut.result()
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch_ask_search: mcp call %d failed: %r", wire_id, exc)
            feed, productive = f"error: {str(exc)[:300] or type(exc).__name__}", False
        if productive:
            self.round_new_hits += 1
        feeds[wire_id - 1] = feed
        # progressive disclosure: the row's preview is the head of
        # what came back (the full text rode the feed to the model)
        yield (
            "call",
            {
                "call": wire_id,
                "status": "ok",
                "preview": feed[:600],
                "ms": ms,
                "feed": feed[:800],
                "raw": feed[:50_000],
            },
        )
