# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The wire protocol v2: timeline operations as NDJSON, one CLOSED event
set.  The loop mutates the run's timeline; every mutation is one event
here -- the client is a dumb renderer with zero reconstruction heuristics.

Events (``e`` is the closed discriminator; anything else is a protocol
bug and :py:func:`encode` refuses it):

======================  ===================================================
``open``                a timeline entry starts: ``{id, kind: research|
                        write, round}`` -- think/narration deltas hang off
                        the id; a research entry's calls hang off it too.
``think``               reasoning delta for entry ``id`` (timeline
                        material, never the answer).
``say``                 narration delta for entry ``id`` (a research
                        turn's own prose -- the intent line).
``calls``               entry ``id``'s tool calls (all pending):
                        ``items`` are the display rows.
``call``                ONE call settled: ``{id, call, status, ...}``
                        (n/ms/chars/text/result/preview per tool kind).
                        ``browse`` rows add ``page`` {url,title},
                        ``snapshot`` (the fresh outline) and ``img``
                        (the volatile frame jpeg -- the client strips
                        it before persisting, the reading pane of the
                        ``read`` action is ``text``/``chars`` as
                        usual).
``close``               entry ``id`` is final: ``{id, ms, first_ms?,
                        gen_ms?, tok?, think?, say?, answer?}`` -- ``ms``
                        is the entry's whole wall time (a research
                        entry's includes its tool round), ``first_ms``
                        the time to its first relayed output (absent
                        when the entry never spoke), ``gen_ms`` the
                        SUMMED generation windows (first delta to turn
                        end, per turn -- tool rounds excluded) and
                        ``tok`` the turns' canonical usage sum
                        ``{in, out, cached?, thoughts?}`` -- the tok/s
                        pair the client renders (out / gen_ms), and the
                        text channels carry the entry's
                        WHOLE text: the durable boundary (think / say /
                        answer deltas are live-only in the store and the
                        journal -- a replay reads the text off the close).
``phase``               the run's macro stage: ``{name: plan|
                        research|write}`` -- the timeline's one
                        coarse spine (Qwen Deep Research's phase
                        design); micro-activity stays with the entries.
``decisions``           the run's DECISION RESULTS (framework gates +
                        model-initiated evaluate), one batch per
                        round: ``{round, items: [{purpose, question,
                        target, answer, ms}]}`` -- the sources rail's
                        Decisions card; ``answer`` is the RAW model
                        answer (verdicts + probabilities) for
                        click-through.
``tasks``               the task card's AUTHORITATIVE snapshot.
``findings``           the findings ledger's AUTHORITATIVE snapshot
                        (``items``: the facts so far) -- what the
                        researcher recorded as established.
``sources``             the global [n] registry's new/updated entries.
``answer``              the writer's answer delta (its OWN buffer --
                        narration never mixes in).
``ask``                 the clarify gate / mid-research ask_user:
                        ``{intro, questions}`` -- the run settles
                        ``awaiting``.
``steer``               a USER STEERING of the live run: ``{text,
                        delivery: guide|preempt, status:
                        drained|discarded}`` -- emitted when the message
                        actually reaches the lead (drained: injected at
                        the round boundary or via preempt) or visibly
                        dies (discarded: the write phase had already
                        opened).  The pending state lives client-side.
                        A CONTROL-endpoint steer may carry extra
                        structured fields spread on top (the
                        direct-answer pick's ``shape: "direct"`` -- the
                        client's replay-stable output-shape reversal).
``gallery``             a validated inline image group
                        ``{items: [{u, n}]}``.
``browser``             the interactive browser session's MIRROR frame:
                        ``{url, title, img, w, h, wait_left?}`` -- live
                        while a ``browse`` call is pending (the
                        frames double as the stream's heartbeats); the
                        client renders them in the rail's browser card
                        and strips ``img`` before persisting.
``related``             follow-up question suggestions.
``memory``              a memory mutation the CLIENT executes against
                        its store: ``{op: save|update|reinforce|forget,
                        kind: fact|procedure|lesson|gap, id?, content, old?,
                        state?, host?}`` -- saves land active (mined
                        procedures ``provisional``), a reinforce grows
                        the stored row's weight, an update replaces a
                        changed fact's wording, a forget removes it; a
                        save carrying ``host`` is a SITE recipe (the
                        browse lane replays it on that site).
``ctx``                 STORAGE-ONLY resume checkpoint: ``{round,
                        messages}`` -- the researcher's EXACT message
                        list at the round boundary, replayed verbatim
                        when a dead process's run is continued (the
                        SERVER's store owns the checkpoint).  The
                        projection persists it out-of-log (one upserted
                        row, never appended to the evt log) and no
                        renderer ever reads it.
``attachment``          STORAGE-ONLY attachment conversion receipt:
                        ``{items: [{name, mime, text}]}`` -- the
                        markdown the server's converter extracted from
                        the request's file attachments (the client
                        ships bytes, only the server can read PDFs or
                        Office documents).  The client upserts each
                        item into the knowledge base as a document row
                        (the attachment table alone keeps only the raw
                        bytes), never into the evt log, and never
                        renders it.
``compact``             the research conversation was COMPACTED at the
                        round boundary: ``{round, trigger: micro|auto|
                        reactive, pre, post, summarized, kept, summary?}``
                        (token estimates before/after, rounds summarized /
                        preserved verbatim; ``summary`` is the generated
                        digest text on auto/reactive, absent on micro and
                        the mechanical emergency).  micro clears old
                        page-read bodies locally; auto/reactive re-inject a
                        ``<compacted_context>`` user message (summary +
                        the authoritative state block).  Renders as a
                        separator line with the summary expandable under
                        it.
``outline``             the REPORT/DECK mode's document skeleton,
                        AUTHORITATIVE snapshot: ``{title, subtitle,
                        template?, shape?, sections: [{id, title,
                        brief, status}]}`` -- status speaks the closed
                        ``pending | writing | done | failed`` alphabet
                        (failed = the section's stream died; the rewrite
                        lane re-streams it).
``section``             ONE report section's markdown delta:
                        ``{id, t}`` -- the client's per-section buffer
                        appends; a delta carrying ``reset: true``
                        REPLACES the buffer (the citation gate's
                        rewrite, a CONTINUE's re-synthesis, the
                        post-settle rewrite lane).  A dead section's
                        gap placeholder rides ``failed: true``.  A delta
                        carrying ``think: true`` is the section's
                        REASONING stream instead of its body (the writer
                        relays it so the pane never sits silent through
                        the model's thinking turn); the client keeps it
                        as the section's retained thinking disclosure,
                        and it NEVER enters the answer/body buffers --
                        reset is tracked per channel (the first think
                        delta resets the think buffer, the first content
                        delta resets the body).
``settle``              the terminal state: ``{status: done|awaiting|
                        error, finish, usage, model, halt,
                        halt_reason}``.  ``halt`` is human-facing prose
                        (or one of the legacy machine keys the client's
                        i18n map renders); ``halt_reason`` is the closed
                        machine key naming WHY a guard ended the
                        research early (``stalled | time_budget |
                        round_budget | loop_detected`` -- client i18n;
                        null when the run ended on its own); a research
                        run's settle also carries ``timing``
                        ``{startup_ms, research_ms, write_ms}`` (the
                        driver's phase marks).  After it, only
                        ``related`` / ``memory`` may follow (the
                        follow-up box must not wait for the related
                        fallback completion) -- plus the ONE sanctioned
                        exception, the section REWRITE lane's
                        outline/section tail a settled report emits when
                        a failed section re-streams.
======================  ===================================================
"""

import typing as t

from searx.zjsearch.ai.core import wire_format as core_wire

EVENTS = core_wire.EVENTS
"""The closed event alphabet -- defined once in the core leaf
(:py:mod:`core.wire_format`), re-exported here as the protocol\'s home."""


def encode(event: dict[str, t.Any]) -> str:
    """One wire line: JSON + newline, with the closed-set check (a misspelled
    event is a programming error, not a silent client no-op).  Re-exported
    from the core leaf -- see :py:mod:`core.wire_format`."""
    return core_wire.encode(event)


def settle(
    status: str,
    finish: str | None = None,
    usage: dict[str, t.Any] | None = None,
    model: str | None = None,
    halt: str | None = None,
    halt_reason: str | None = None,
) -> dict[str, t.Any]:
    """The terminal event's payload (the loop emits exactly one).
    ``halt_reason`` is the closed machine key for a guard-caused early
    end of the research (see the module docstring's settle row)."""
    return {
        "e": "settle",
        "status": status,
        "finish": finish,
        "usage": usage,
        "model": model,
        "halt": halt,
        "halt_reason": halt_reason,
    }
