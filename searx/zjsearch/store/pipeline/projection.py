# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The server-side run projection: wire events -> the knowledge store.

The run executes on the server and the store is the server's, so the
settle can no longer wait for a browser to come back and POST it.  This
module consumes the SAME wire event stream the client renders and owns
every derived write:

- the run's event log (``run_events``), written live in debounced batches
  -- the run's STRUCTURE: text deltas are live-only, each entry's whole
  text rides its ``close`` (the durable boundary);
- the reader's full-text archive and the upload's extracted documents;
- the ``memory`` mutations the model emits and the settled run's open gaps;
- the ``ctx`` resume checkpoints (a client-less run stays continuable);
- the terminal settle (runs / items / citations / tags);
- the primer consolidation and the LLM tag-normalization kick.

ONE projection per attempt, fed by the driver thread (research runs) or
the request thread (the short clarify / single-write streams); every
write is fail-open -- a broken projection must never take the run down.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import typing as t

from searx.zjsearch.auth import service as auth_service
from searx.zjsearch.store.pipeline import primers as primer_service
from searx.zjsearch.store.pipeline import tags as tag_service
from searx.zjsearch.store.services import reads as read_service
from searx.zjsearch.store.services import settle as settle_service
from searx.zjsearch.store.services import writes as write_service

logger = logging.getLogger(__name__)

MAX_BUFFERED_EVENTS = 64
"""One append batch's cap (the client's old 1.5s debounce, in event
terms too: a thinking burst must not turn into one INSERT per delta)."""

FLUSH_SECONDS = 1.5

_SKIP_LOG = frozenset(("ctx", "attachment", "think", "say", "answer"))
"""The events that never enter the replay log: ``ctx`` and
``attachment`` are storage-only (the client intercepts them before its
fold for the same reason), and the text DELTAS are live-only -- the
DURABLE BOUNDARY is the entry's ``close``, which carries the whole text
(a run's log is its structure, not its tokens: a balanced run used to
log about 30,000 rows, 99 percent of them deltas)."""

_WORK: "queue.Queue[tuple[str, t.Callable[[], None]]]" = queue.Queue()
_WORKER: threading.Thread | None = None
_WORK_LOCK = threading.Lock()


def _kick_worker() -> None:
    global _WORKER  # pylint: disable=global-statement
    with _WORK_LOCK:
        if _WORKER is not None and _WORKER.is_alive():
            return
        _WORKER = threading.Thread(target=_work_loop, daemon=True, name="zjsearch-store-writer")
        _WORKER.start()


def _work_loop() -> None:
    while True:
        account, job = _WORK.get()
        try:
            # the deferred write runs on THIS worker thread: the submitter's
            # account rides along, or the rows would land on the shared one
            auth_service.run_as(account, job)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: deferred write failed", exc_info=True)
        finally:
            _WORK.task_done()


def _defer(job: t.Callable[[], None]) -> None:
    _WORK.put((auth_service.capture(), job))
    _kick_worker()


def _now_ms() -> float:
    return float(int(time.time() * 1000))


def _lead(event: dict[str, t.Any]) -> bool:
    return str(event.get("agent") or "lead") in ("", "lead")


class RunProjection:
    """One run attempt's store projection.  ``feed`` is called exactly
    once per published wire event (the merged settle included)."""

    def __init__(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        thread_id: str,
        run_no: int,
        q: str,
        mode: str,
        started_at: float | None = None,
        attachments: list[dict[str, t.Any]] | None = None,
        seed_sources: list[dict[str, t.Any]] | None = None,
        clarify: str = "",
        clarify_state: str = "",
        resumed: bool = False,
    ) -> None:
        self.thread_id = thread_id
        self.run_no = run_no
        self.run_id = f"{thread_id}:{run_no}"
        self.q = q
        self.mode = mode or ""
        self.started_at = float(started_at or _now_ms())
        self.attachments = attachments or []
        self.clarify = clarify or ""
        self.clarify_state = clarify_state or ""
        self.resumed = resumed
        self.sources: dict[int, dict[str, t.Any]] = {}
        for position, item in enumerate(seed_sources or []):
            number = int(item.get("n") or position + 1)
            if number > 0 and (item.get("url") or item.get("kind") in ("answer", "infobox")):
                self.sources[number] = {**item, "n": number}
        self.answer_parts: list[str] = []
        self.sections: dict[str, str] = {}
        self.section_think: dict[str, str] = {}
        self.outline: dict[str, t.Any] | None = None
        self.plan: list[dict[str, t.Any]] = []
        self.findings: list[dict[str, t.Any]] = []
        self.gaps: list[dict[str, t.Any]] = []
        self.tags: list[str] = []
        self.stages: list[str] = []
        self.pending_calls: dict[tuple[int, int], dict[str, t.Any]] = {}
        self.calls: dict[tuple[int, int], dict[str, t.Any]] = {}
        self.usage: dict[str, t.Any] | None = None
        self.status: str | None = None
        self.model: str | None = None
        self.finish: str | None = None
        self.halt: str | None = None
        self._answer_fallback = ""
        self._settled = False
        self._settled_at: float | None = None
        self._dirty = False
        self._abandoned = False
        self._seq = 0
        self._buffer: list[dict[str, t.Any]] = []
        self._last_flush = time.monotonic()
        # the open entries and their live text: the log carries the text on
        # ``close``, and a driver death closes them with what they said
        self.open_entries: dict[int, dict[str, list[str]]] = {}
        self.write_entry: int | None = None

    # ------------------------------------------------------------ lifecycle

    def open(self) -> None:
        """Write the run row + the replay bootstrap, save the uploads.
        The bootstrap marker tells a replay whether this attempt appends a
        run (``client.start``) or rewrites an existing run in place."""
        try:
            prior = settle_service.run_status(self.run_id)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: the run status read failed", exc_info=True)
            prior = None
        if self.resumed:
            kind = "resume"
        elif self.clarify_state in ("answered", "skipped") and prior == "awaiting":
            kind = "clarify"
        elif prior is not None:
            kind = "retry"
        else:
            kind = "start"
        try:
            if kind == "retry":
                settle_service.reset_run_attempt(self.run_id)
            write_service.start_run(
                {
                    "threadId": self.thread_id,
                    "runNo": self.run_no,
                    "q": self.q,
                    "mode": self.mode,
                    "startedAt": self.started_at,
                },
                reset=kind == "retry",
            )
            if kind == "resume":
                self._seed_resume()
            attachments = [
                {
                    "kind": str(item.get("kind") or "file"),
                    "mime": str(item.get("mime") or ""),
                    "name": str(item.get("name") or ""),
                    "bytes": int(item.get("bytes") or 0),
                }
                for item in self.attachments
            ]
            payload = {
                "e": {
                    "start": "client.start",
                    "clarify": "client.clarify",
                    "retry": "client.retry",
                    "resume": "client.resume",
                }[kind],
                "q": self.q,
                "runNo": self.run_no,
                "mode": self.mode,
                "startedAt": self.started_at,
            }
            if kind in ("clarify",):
                payload["text"] = self.clarify
            elif kind == "retry":
                payload["clarify"] = self.clarify
            if attachments:
                payload["attachments"] = attachments
            self._seq = settle_service.next_event_seq(self.run_id)
            self._write_event(payload, None)
            self._flush()
            raw = [item for item in self.attachments if item.get("data")]
            if raw:
                write_service.save_attachments(self.thread_id, self.run_id, raw)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: run projection open failed", exc_info=True)

    def _seed_resume(self) -> None:
        state = read_service.stored_run(self.run_id)
        if not state:
            return
        self._answer_fallback = str(state.get("answer") or "")
        self.tags = list(state.get("tags") or [])
        self.plan = list(state.get("plan") or [])
        self.sections = dict(state.get("sections") or {})
        self.section_think = dict(state.get("section_think") or {})
        for source in state.get("sources") or []:
            number = int(source.get("n") or 0)
            if number > 0:
                self.sources[number] = dict(source)
        report = state.get("report")
        if isinstance(report, dict):
            self.outline = {
                "title": report.get("title") or "",
                "subtitle": report.get("subtitle") or "",
                "deck": bool(report.get("deck")),
                "sections": report.get("sections") or [],
            }

    def abandon(self) -> None:
        """The request was superseded (the multimodal 502 retry): drop the
        buffered lines and never settle THIS attempt -- the retry reuses
        the run id."""
        self._abandoned = True
        self._buffer.clear()

    def feed(self, event: dict[str, t.Any], seq: int | None = None) -> None:
        if self._abandoned:
            return
        # the replay row lands BEFORE the fold: a malformed event must
        # still be replayable (the old client appended first too)
        if event.get("e") not in _SKIP_LOG:
            try:
                self._write_event(event, seq)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch store: the event-log write failed", exc_info=True)
        try:
            self._fold(event)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: the event fold failed", exc_info=True)
        try:
            kind = event.get("e")
            if kind == "settle":
                self._settle()
            elif kind == "tags":
                self._dirty = True
                if self._settled:
                    self._settle()
            elif kind == "usage" and self._settled:
                settle_service.update_run_usage(self.run_id, self.usage)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: the settle write failed", exc_info=True)

    def finalize(self) -> None:
        """The attempt is over: settle whatever happened (a stream that
        died before its terminal event settles as an error), then run the
        derived post-settle work."""
        if self._abandoned:
            return
        try:
            self._flush()
            if not self._settled:
                self._close_open_entries()
                synthetic = {
                    "e": "settle",
                    "status": "error",
                    "halt": "the run ended before its terminal event",
                }
                self._fold(synthetic)
                self._write_event(synthetic, None)
                self._settle()
            elif self._dirty:
                self._settle()
            self._post_settle()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: run projection finalize failed", exc_info=True)

    # ---------------------------------------------------------------- fold

    def _fold_entry(self, kind: str, event: dict[str, t.Any]) -> bool:
        """The entry bookkeeping behind the durable boundary: an ``open``
        starts the entry's live text channels, a think / say delta joins
        them (the deltas themselves are never logged), a ``close`` ends
        them.  Returns whether the event was consumed here."""
        entry = int(event.get("id") or 0)
        if kind == "open" and entry > 0:
            self.open_entries[entry] = {"think": [], "say": [], "answer": []}
            if event.get("kind") == "write":
                self.write_entry = entry
            return True
        if kind in ("think", "say"):
            self._live_text(entry, kind).append(str(event.get("t") or ""))
            return True
        if kind == "close":
            self.open_entries.pop(entry, None)
            return True
        return False

    def _live_text(self, entry: int, channel: str) -> list[str]:
        """An open entry's live text channel (the close carries it)."""
        texts = self.open_entries.get(entry)
        return texts[channel] if texts is not None else []

    def _close_open_entries(self) -> None:
        """A driver that died mid-entry leaves its entries open: the log
        gets a ``close`` carrying whatever text they had streamed -- the
        deltas are live-only in the log, so without it the partial text
        would be lost."""
        for entry, texts in self.open_entries.items():
            close: dict[str, t.Any] = {"e": "close", "id": entry}
            for channel, parts in texts.items():
                if parts:
                    close[channel] = "".join(parts)
            self._write_event(close, None)
        self.open_entries.clear()

    def _fold(self, event: dict[str, t.Any]) -> None:
        kind = str(event.get("e") or "")
        if self._fold_entry(kind, event):
            return
        if kind == "phase":
            name = str(event.get("name") or "")
            if name and (not self.stages or self.stages[-1] != name):
                self.stages.append(name)
        elif kind == "answer":
            delta = str(event.get("t") or "")
            self.answer_parts.append(delta)
            if self.write_entry is not None:
                self._live_text(self.write_entry, "answer").append(delta)
        elif kind == "section":
            self._fold_section(event)
        elif kind == "outline":
            raw = event.get("sections")
            if isinstance(raw, list) and raw:
                self.outline = {
                    "title": str(event.get("title") or ""),
                    "subtitle": str(event.get("subtitle") or ""),
                    "deck": str(event.get("shape") or "") == "deck",
                    "template": str(event.get("template") or "") or None,
                    "sections": raw,
                }
        elif kind == "plan":
            items = event.get("items")
            if isinstance(items, list):
                self.plan = [item for item in items if isinstance(item, dict)]
        elif kind == "findings":
            items = event.get("items")
            gaps = event.get("gaps")
            if isinstance(items, list):
                self.findings = [item for item in items if isinstance(item, dict)]
            if isinstance(gaps, list):
                self.gaps = [item for item in gaps if isinstance(item, dict)]
        elif kind == "sources":
            self._fold_sources(event)
        elif kind == "calls":
            self._fold_calls(event)
        elif kind == "call":
            self._fold_call(event)
        elif kind == "tags":
            items = event.get("items")
            if isinstance(items, list):
                self.tags = [str(tag) for tag in items if str(tag).strip()][:12]
        elif kind == "usage":
            gates = event.get("gates")
            if isinstance(gates, dict):
                if self.usage is None:
                    self.usage = {"input": 0, "output": 0}
                self.usage["gates"] = gates
        elif kind == "settle":
            self.status = str(event.get("status") or "done")
            self.model = str(event.get("model") or "") or None
            self.finish = str(event.get("finish") or "") or None
            self.halt = str(event.get("halt") or "") or None
            usage = event.get("usage")
            if isinstance(usage, dict):
                self.usage = usage
        elif kind == "title":
            text = str(event.get("text") or "").strip()
            if text:
                try:
                    settle_service.apply_run_title(self.thread_id, text, self.run_no)
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.warning("zjsearch store: the late title failed", exc_info=True)
        elif kind == "memory":
            self._fold_memory(event)
        elif kind == "ctx":
            messages = event.get("messages")
            if isinstance(messages, list):
                # THE CHECKPOINT ENVELOPE (v2): the conversation plus the
                # resume-by-reference material -- the dead attempt's id
                # spaces, the serialized subagent registry, the pending
                # steers -- so the SERVER rebuilds the continue payload
                # from the store alone (the client sends a reference, not
                # a two-megabyte transcript; the boot-time auto-resume has
                # no client at all).  v1 rows stored the bare array.
                envelope: dict[str, t.Any] = {
                    "v": 2,
                    "messages": messages,
                    "entry_base": event.get("entry_base") if isinstance(event.get("entry_base"), int) else 0,
                    "round_base": event.get("round_base") if isinstance(event.get("round_base"), int) else 0,
                    "subagents": event.get("subagents") if isinstance(event.get("subagents"), dict) else {},
                    "steers": event.get("steers") if isinstance(event.get("steers"), list) else [],
                }
                try:
                    write_service.save_resume(self.run_id, self.thread_id, context=envelope)
                except Exception:  # pylint: disable=broad-except
                    logger.warning("zjsearch store: the ctx checkpoint failed", exc_info=True)
        elif kind == "attachment":
            items = event.get("items")
            if isinstance(items, list):
                docs = [item for item in items if isinstance(item, dict) and str(item.get("text") or "").strip()]
                if docs:
                    _defer(lambda: settle_service.archive_attachment_documents(self.thread_id, self.run_id, docs))

    def _fold_section(self, event: dict[str, t.Any]) -> None:
        section_id = str(event.get("id") or "")
        delta = str(event.get("t") or "")
        if not section_id or not delta:
            return
        if event.get("think") is True:
            previous = self.section_think.get(section_id, "")
            self.section_think[section_id] = delta if event.get("reset") is True else previous + delta
            return
        previous = self.sections.get(section_id, "")
        self.sections[section_id] = delta if event.get("reset") is True else previous + delta

    def _fold_sources(self, event: dict[str, t.Any]) -> None:
        for item in event.get("items") or []:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            kind = str(item.get("kind") or "")
            if not url and kind not in ("answer", "infobox"):
                continue
            try:
                number = int(item.get("n") or 0)
            except (TypeError, ValueError):
                number = 0
            if number <= 0:
                continue
            merged = dict(self.sources.get(number, {}))
            for key, value in item.items():
                if value is None or value == "":
                    continue
                # identity/card fields keep their FIRST value (a re-emission
                # upgrades only what the first pass left empty); content
                # keeps the LONGER text
                if key in ("title", "url", "host", "netloc", "favicon") and merged.get(key):
                    continue
                if key == "content" and len(str(merged.get("content") or "")) >= len(str(value)):
                    continue
                merged[key] = value
            merged.setdefault("title", "")
            if not merged.get("host"):
                merged["host"] = str(merged.get("netloc") or "")
            self.sources[number] = merged

    def _fold_calls(self, event: dict[str, t.Any]) -> None:
        if not _lead(event):
            return
        try:
            entry = int(event.get("id") or 0)
        except (TypeError, ValueError):
            entry = 0
        round_no = int(event.get("round") or 0)
        for item in event.get("items") or []:
            if not isinstance(item, dict):
                continue
            try:
                call_id = int(item.get("id") or 0)
            except (TypeError, ValueError):
                call_id = 0
            if call_id > 0:
                self.pending_calls[(entry, call_id)] = {
                    **item,
                    "entry": entry,
                    "round": round_no,
                }

    def _fold_call(self, event: dict[str, t.Any]) -> None:
        # subagent rows live in the child timeline; their reading material
        # still archives, but they never join the lead's call inventory
        if not _lead(event):
            self._archive_call(event)
            return
        try:
            entry = int(event.get("id") or 0)
            call_id = int(event.get("call") or 0)
        except (TypeError, ValueError):
            entry = call_id = 0
        if call_id <= 0:
            return
        key = (entry, call_id)
        pending = self.pending_calls.get(key, {})
        status = str(event.get("status") or "error")
        label = str(pending.get("q") or pending.get("url") or pending.get("label") or pending.get("tool") or "")
        self.calls[key] = {
            "id": f"{entry}-{call_id}" if entry else str(call_id),
            "tool": str(pending.get("tool") or event.get("tool") or "call"),
            "round": int(pending.get("round") or 0) or None,
            "label": label[:300],
            "text": str(event.get("text") or event.get("preview") or ""),
            "status": status,
        }
        if str(pending.get("tool") or "") == "set_deliverable" and status == "ok":
            shape = str(pending.get("q") or "")
            if not shape:
                args = pending.get("args")
                shape = str(args.get("shape") or "") if isinstance(args, dict) else ""
            if shape in ("report", "deck"):
                self.mode = shape
        self._archive_call(event)

    def _archive_call(self, event: dict[str, t.Any]) -> None:
        text = str(event.get("text") or "")
        if text:
            url = str(event.get("url") or "")
            if url.startswith("http"):
                title = next(
                    (
                        str(item.get("title") or "")
                        for item in self.sources.values()
                        if str(item.get("url") or "") == url
                    ),
                    "",
                )
                _defer(lambda: write_service.archive_document({"url": url, "title": title, "body": text}))
        for step in event.get("steps") or []:
            if not isinstance(step, dict):
                continue
            sections = step.get("sections")
            if isinstance(sections, list):
                for section in sections:
                    if not isinstance(section, dict):
                        continue
                    sec_url = str(section.get("url") or "")
                    sec_text = str(section.get("text") or "")
                    if sec_text and sec_url.startswith("http"):
                        sec_title = str(section.get("title") or "")
                        _defer(
                            lambda u=sec_url, tt=sec_title, tx=sec_text: write_service.archive_document(
                                {"url": u, "title": tt, "body": tx}
                            )
                        )
                continue
            step_url = str(step.get("url") or "")
            step_text = str(step.get("text") or "")
            if step_text and step_url.startswith("http"):
                step_title = str(step.get("title") or "")
                _defer(
                    lambda u=step_url, tt=step_title, tx=step_text: write_service.archive_document(
                        {"url": u, "title": tt, "body": tx}
                    )
                )

    def _fold_memory(self, event: dict[str, t.Any]) -> None:
        op = str(event.get("op") or "save")
        content = str(event.get("content") or "")
        memory_id = str(event.get("id") or "")

        def apply() -> None:
            if op == "save" and content:
                write_service.save_memory(
                    {
                        "content": content,
                        "kind": str(event.get("kind") or "fact"),
                        "origin": "model",
                        "state": str(event.get("state") or "active"),
                        "host": event.get("host"),
                        "tags": event.get("tags"),
                    }
                )
            elif op == "update" and memory_id and content:
                write_service.update_memory(memory_id, content)
            elif op == "reinforce" and memory_id:
                write_service.reinforce_memory(memory_id)
            elif op == "forget" and memory_id:
                write_service.forget_memory(memory_id)

        _defer(apply)

    # --------------------------------------------------------------- writes

    def _write_event(self, event: dict[str, t.Any], seq: int | None) -> None:
        kind = event.get("e")
        if kind == "browser" or (kind == "call" and event.get("img") and event.get("shot") is not True):
            data = {key: value for key, value in event.items() if key != "img"}
        else:
            data = dict(event)
        self._seq += 1
        data["seq"] = seq if seq is not None else self._seq
        self._buffer.append({"n": self._seq, "data": data, "occurredAt": _now_ms()})
        if len(self._buffer) >= MAX_BUFFERED_EVENTS or (time.monotonic() - self._last_flush) >= FLUSH_SECONDS:
            self._flush()

    def _flush(self) -> None:
        if not self._buffer:
            self._last_flush = time.monotonic()
            return
        batch = self._buffer
        self._buffer = []
        self._last_flush = time.monotonic()
        try:
            write_service.append_events(self.run_id, batch)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: the event-log append failed", exc_info=True)

    def _answer(self) -> str:
        if self.answer_parts:
            return "".join(self.answer_parts)
        if self.outline and self.sections:
            order = [
                str(section.get("id") or "")
                for section in self.outline.get("sections") or []
                if isinstance(section, dict)
            ]
            return "\n\n".join(self.sections[key] for key in order if self.sections.get(key))
        if self.sections:
            return "\n\n".join(text for text in self.sections.values() if text)
        return self._answer_fallback

    def _settle(self) -> None:
        if self._abandoned or self.status is None:
            return
        self._flush()
        if self._settled_at is None:
            self._settled_at = _now_ms()
        report = None
        if self.outline:
            raw_sections = [section for section in self.outline.get("sections") or [] if isinstance(section, dict)]
            streamed = bool(self.sections)
            sections = []
            for section in raw_sections:
                status = str(section.get("status") or "")
                if status not in ("done", "failed"):
                    status = "failed" if streamed else "done"
                sections.append({**section, "status": status})
            report = {
                "title": self.outline.get("title") or "",
                "subtitle": self.outline.get("subtitle") or "",
                "deck": bool(self.outline.get("deck")),
                "sections": sections,
            }
            if self.outline.get("template"):
                report["template"] = self.outline["template"]
        # never-settled rows become `interrupted`, never vanish
        for (entry, call_id), pending in self.pending_calls.items():
            if (entry, call_id) in self.calls:
                continue
            label = str(pending.get("q") or pending.get("url") or pending.get("label") or pending.get("tool") or "")
            self.calls[(entry, call_id)] = {
                "id": f"{entry}-{call_id}" if entry else str(call_id),
                "tool": str(pending.get("tool") or "call"),
                "round": int(pending.get("round") or 0) or None,
                "label": label[:300],
                "text": "",
                "status": "interrupted",
            }
        payload = {
            "threadId": self.thread_id,
            "runNo": self.run_no,
            "q": self.q,
            "status": self.status,
            "mode": self.mode,
            "model": self.model,
            "answer": self._answer(),
            "usage": self.usage,
            "phases": self.stages,
            "sections": {"texts": self.sections, "think": self.section_think},
            "report": report,
            "sources": [self.sources[number] for number in sorted(self.sources)],
            "tags": self.tags,
            "findings": self.findings,
            "clarify": self.clarify,
            "plan": self.plan,
            "calls": [self.calls[key] for key in sorted(self.calls)],
            "startedAt": self.started_at,
            "settledAt": self._settled_at,
        }
        settle_service.settle_run(payload)
        self._settled = True
        self._dirty = False

    def _post_settle(self) -> None:
        if self.status == "done" and self.tags and self._answer().strip():
            try:
                primer_service.consolidate_primer(self.q, self._answer(), self.tags)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.warning("zjsearch store: the primer consolidation failed", exc_info=True)
        try:
            tag_service.kick_tag_normalize()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("zjsearch store: the tag normalization kick failed", exc_info=True)


def open_projection(  # pylint: disable=too-many-arguments
    thread_id: str,
    run_no: int,
    q: str,
    mode: str,
    started_at: float | None = None,
    attachments: list[dict[str, t.Any]] | None = None,
    seed_sources: list[dict[str, t.Any]] | None = None,
    clarify: str = "",
    clarify_state: str = "",
    resumed: bool = False,
) -> RunProjection | None:
    """Build + open the run's projection; ``None`` when the store is not
    configured or the identity is unusable (the run itself is never held
    hostage by its shadow)."""
    from searx.zjsearch.store import config  # pylint: disable=import-outside-toplevel

    if not thread_id or run_no <= 0 or not config.configured():
        return None
    projection = RunProjection(
        thread_id,
        run_no,
        q,
        mode,
        started_at,
        attachments,
        seed_sources,
        clarify,
        clarify_state,
        resumed,
    )
    projection.open()
    return projection
