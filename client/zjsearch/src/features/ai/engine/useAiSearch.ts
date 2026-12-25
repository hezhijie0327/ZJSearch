// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { openWireStream, WireStreamError } from "@hezhijie0327/zjdesign/hooks";
import { useEffect, useRef, useState } from "react";
import { parseDepthMode } from "@/features/ai/engine/depth.tsx";
import { continueBrief } from "@/features/ai/engine/ledger.ts";
import type { ReportTemplate, TemplateShape } from "@/features/ai/engine/reportTemplates.ts";
import type { AiSearchAttachment, AiSearchMode, AiSearchRun, Core, EntryIndex } from "@/features/ai/engine/runModel.ts";
import { createRunStreamConsumer, REATTACH_PROBE_MS, type ResumePayload } from "@/features/ai/engine/runStream.ts";
import { applyEvent, emptyRun, interruptPending, LATE_KINDS, settle } from "@/features/ai/engine/timeline.ts";
import { apiPath, errorMessage, fetchJson, HttpError } from "@/lib/http.ts";
import { loadThreadAttachments } from "@/lib/kb/attachments.ts";
import { deleteRunData, loadRunCtx, loadRunHost, loadThreadEvents } from "@/lib/kb/events.ts";
import { newThreadId } from "@/lib/kb/shared.ts";
import type { RunKeepalive } from "@/lib/keepalive.ts";
import type { AiCapability } from "@/lib/types.ts";

/**
 * AI Search client state (POST /api/v1/ask, NDJSON timeline ops) --
 * THREADED: every question (the initial one and each follow-up) appends a
 * run section to the page instead of replacing it.
 *
 * This file is the HOOK: the state owner, the stream consumer and the
 * storage bridge.  The wire-event fold itself (applyEvent + the run/call/
 * source types) lives in timeline.ts; the ledger helpers (plan/findings/
 * clarify grammar) live in ledger.ts -- the public surface is unchanged:
 * everything below re-exports what the rest of the app imports from here.
 *
 * The SERVER owns the timeline: every wire event is a closed-set timeline
 * operation (framework/wire.py).  This hook APPENDS; it reconstructs
 * nothing.  Follow-ups (`followup(q)`) append a new run to the thread: the
 * prior Q&A travels as conversation history and the global [n] numbering
 * continues after the existing sources (sources_base).
 */

/** THE SUBMIT-POSTS-IMMEDIATELY BUDGET: the knowledge store's boot (wasm compile,
    election, DDL) must never hold the run's POST hostage.  The two
    pre-POST store reads (the attachment inheritance and the recall
    snapshot) race this budget -- a warm store answers in milliseconds and
    never trips it; a cold one degrades to a recall-less POST exactly like
    the error path already tolerates (the server registers no
    recall_history tool, the metadata fields stay empty) while the boot
    continues in the background for the run's own recording.  The raced
    work is NEVER cancelled: pgPromise memoizes, so the next submit finds
    the store warm. */
const RECALL_BUDGET_MS = 1200;

/** Race `work` against a budget; the budget (or a work error) yields
    `fallback`.  The loser keeps running. */
async function withBudget<T>(work: Promise<T>, fallback: T, budgetMs = RECALL_BUDGET_MS): Promise<T> {
  const guarded = work.catch(() => fallback);
  let timer: ReturnType<typeof setTimeout> | undefined;
  const budget = new Promise<T>((resolve) => {
    timer = setTimeout(() => resolve(fallback), budgetMs);
  });
  try {
    return await Promise.race([guarded, budget]);
  } finally {
    clearTimeout(timer);
  }
}

export type {
  AiAskQuestion,
  AiSearchCall,
  AiSearchMode,
  AiSearchPhase,
  AiSearchRun,
  AiSearchSource,
  AiSearchStep,
} from "@/features/ai/engine/runModel.ts";
export type { applyEvent } from "@/features/ai/engine/timeline.ts";

const IDLE: Core = {
  phase: "idle",
  runs: [],
  sources: [],
  error: null,
  threadId: "",
};

/** The server-pending control plane restored after a reload: the
    guide-lane steer queue (delivery order) and the output-structure
    pick (template and/or shape flip) waiting for the write boundary. */
export interface AiControlState {
  steers: string[];
  template: ReportTemplate | null;
  shape: TemplateShape | "direct" | null;
}

const EMPTY_CONTROL: AiControlState = { steers: [], template: null, shape: null };

/** Normalize the server's sanitized template payload back to the
    picker's ReportTemplate shape. */
function normalizeControlTemplate(raw: unknown): ReportTemplate | null {
  if (!raw || typeof raw !== "object") {
    return null;
  }
  const obj = raw as { name?: unknown; id?: unknown; shape?: unknown; sections?: unknown };
  if (!Array.isArray(obj.sections)) {
    return null;
  }
  const sections = obj.sections
    .filter((section): section is Record<string, unknown> => Boolean(section) && typeof section === "object")
    .map((section) => ({
      title: String(section.title ?? "").trim(),
      brief: String(section.brief ?? "").trim(),
      key_questions: Array.isArray(section.key_questions)
        ? section.key_questions.map((question) => String(question))
        : [],
      optional: Boolean(section.optional),
    }))
    .filter((section) => section.title);
  if (!sections.length) {
    return null;
  }
  const name = String(obj.name ?? "").trim() || "Template";
  return {
    id: String(obj.id ?? "").trim() || `pending-${name}`,
    name,
    shape: obj.shape === "deck" ? "deck" : "report",
    sections,
  };
}

export interface AiSearchState extends Core {
  /** server-pending controls (steer queue + structure pick), restored on
      reload; empty when no live host answered */
  control: AiControlState;
  start(
    q: string,
    lang: string,
    mode?: AiSearchMode,
    searchLanguage?: string,
    attachments?: AiSearchAttachment[],
    template?: ReportTemplate,
  ): void;
  followup(
    q: string,
    lang: string,
    mode?: AiSearchMode,
    searchLanguage?: string,
    attachments?: AiSearchAttachment[],
  ): void;
  /** answer the awaiting run's clarify questions (null = skip) and start
      its research on the SAME run */
  submitClarify(text: string | null, lang: string, mode?: AiSearchMode, searchLanguage?: string): void;
  /** the report rail's output-structure control: ONE pending template the
      write boundary consumes (research phase only -- the writer follows
      its sections as the binding skeleton) */
  setTemplate(template: ReportTemplate): Promise<boolean>;
  /** the rail's shape flip (report|deck, research phase only): ONE
      pending shape the write boundary honors AND a canonical steer notice
      that adapts the researcher's remaining rounds (both server-composed).
      null = the direct-answer pick: every pending deliverable signal
      withdraws on EVERY run (a route outline included) and the boundary
      defers to the single write. */
  setShape(shape: TemplateShape | null): Promise<boolean>;
  /** withdraw a previously-picked template (the free options of the
      unified picker): the write boundary consumes nothing */
  clearTemplate(): Promise<boolean>;
  /** delete ONE run from the thread -- its event log, head row, runctx
      checkpoint and attachments leave the store and the timeline folds
      the section out (the stray extra run a legacy continue spawned) */
  deleteRun(runNo: number): void;
  /** re-run the last run IN PLACE (the failed box's retry / regenerate) */
  retry(lang: string, mode?: AiSearchMode, searchLanguage?: string): void;
  /** continue an INTERRUPTED research IN PLACE (the failed box's continue
      button):
      the dead attempt's stored conversation replays as the request's
      context -- same run, same timeline, numbering continues; a
      checkpoint-less run falls back to a fresh run seeded with the
      findings */
  continue(lang: string, searchLanguage?: string): void;
  /** restore a stored thread; false when the id is unknown.  The SHARE
      lane hands the replay rows in pre-loaded (the public content POST --
      no store auth, no journal recovery, every run sweeps dead). */
  resume(
    threadId: string,
    share?: {
      events: Array<{ runId: string; n: number; event: unknown; at: number }>;
      attachments: Map<string, AiSearchAttachment[]>;
    },
  ): Promise<boolean>;
  stop(): void;
  /** steer the LIVE run: guide = inject at the next round boundary;
      preempt = interrupt the in-flight turn and inject immediately.
      Resolves false when the run host rejects it (unknown run, steer
      queue full) -- the composer flips its pending chip to not-sent. */
  steer(text: string, preempt?: boolean): Promise<boolean>;
  /** the steer chips' drag order: permute the host's guide lane so the
      head lands at the next boundary first.  Resolves false on a stale
      queue view (a steer drained mid-drag) -- the caller reverts. */
  reorderSteer(texts: string[]): Promise<boolean>;
  /** withdraw a still-pending steer from the run host's guide queue / preempt
      slot (resolves false only when the control call itself failed) */
  retractSteer(text: string): Promise<boolean>;
  /** wrap-up: end the research gracefully and let the writer answer from
      the material gathered */
  wrap(): void;
  reset(): void;
}

export function useAiSearch(capability: AiCapability | undefined): AiSearchState {
  const [core, setCore] = useState<Core>(IDLE);
  const [controlState, setControlState] = useState<AiControlState>(EMPTY_CONTROL);
  const abortRef = useRef<AbortController | null>(null);
  // the conversation identity rides a ref: start() mints it synchronously
  // and beginRun (called right after) must POST the NEW id, not the stale
  // state's
  const threadIdRef = useRef("");
  // the CURRENT run's server-side handle (the run host's X-Zjs-Run-Id
  // response header): the reattach key for a dropped connection -- the
  // same run continues from the server buffer, never a restart.  Reset
  // per beginRun (the clarify / no-research streams carry no host).
  const runKeyRef = useRef("");
  // the live run's answer language -- the shape flip's steer wording is
  // composed server-side in this language
  const langRef = useRef("");
  // the continue path's re-entry guard (the double-click race)
  const continuingRef = useRef(false);
  const entryIndexRef = useRef<Map<number, EntryIndex>>(new Map());
  // the current run's recalled-refs badge map (set at beginRun, read by
  // the sources fold)
  // the run host's seq watermarks, PER RUN id: the highest wire seq each
  // run has folded, shared by its main stream, every attach AND the
  // section rewrite so replays and live tails dedup against one
  // monotonic guard per handle.  beginRun deletes the run's entry (a
  // fresh handle's seqs from 1; a continued run mints a NEW handle).
  const seqWatermarkRef = useRef<Map<string, number>>(new Map());
  // the last wire line's wall clock + the live keepalive verdict (the
  // stream watchdog's inputs) and the wait_user window flag (the
  // watchdog stands down while the run legitimately blocks on the user)
  const lastEventAtRef = useRef(0);
  const beatOkAtRef = useRef(0);
  const waitWindowRef = useRef(false);
  // one browser state pull at a time (a busy session answers slow; the
  // poll must never stack captures behind a long model action)
  const browserSyncInFlightRef = useRef(false);
  const settledRef = useRef(false);
  // B-3: a continue-path stop that raced a dead network -- the resumed
  // run's header time re-sends it once (the network that delivered the
  // headers evidently works)
  const pendingStopRef = useRef<string | null>(null);
  // the in-flight POST has not returned its headers yet -- the watchdog
  // stands down (the PRE-STREAM gate phase can legitimately sit ~280s
  // silent: clarify/outline gates + the depth probe each carry their own
  // server-side bound, and the server's own prime deadline is 300s --
  // aborting pre-header would kill a healthy run BEFORE its run key
  // reached the client, leaving no reattach path at all)
  const awaitingHeadersRef = useRef(false);
  const heartbeatRef = useRef<RunKeepalive | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  /** The wire fold for ONE run, shared by the main stream and every
      attach: the host seq guard is the HOOK-level watermark (a replay
      and a live tail racing two connections dedup against one
      monotonic counter), the watchdog's inputs update here. */
  const makeApply = (threadId: string, runNo: number) => {
    const runId = `${threadId}:${runNo}`;
    return (raw: Record<string, unknown>) => {
      const seq = typeof raw.seq === "number" ? raw.seq : 0;
      if (seq) {
        const seen = seqWatermarkRef.current.get(runId) ?? 0;
        if (seq <= seen) {
          return;
        }
        seqWatermarkRef.current.set(runId, seq);
      }
      lastEventAtRef.current = Date.now();
      // the wait_user window: the mirror frame's wait_left marks the run
      // legitimately blocked on the user -- the watchdog stands down
      // (the mirror event WITHOUT wait_left retires the window)
      if (raw.e === "browser") {
        waitWindowRef.current = raw.wait_left !== undefined;
      }
      const event: Record<string, unknown> = { ...raw };
      // the wire seq STAYS on the persisted row: a reloaded page recomputes
      // the run's server-seq watermark from the stored rows (the reload
      // recovery's after_seq -- without it a journal/attach replay cannot
      // dedup against what the pre-reload session already folded)
      if (event.e === "settle") {
        settledRef.current = true;
      }
      // STORAGE-ONLY events are the server projection's: the ctx
      // checkpoint, the attachment receipt and the recall answer never
      // reach the renderer (a replay tolerates them, a live stream drops
      // them here)
      if (event.e === "ctx" || event.e === "attachment" || event.e === "recall") {
        return;
      }
      const update = (prev: Core): Core => {
        // LATE wire events (related/memory/tags/usage) trail the settle
        // BY DESIGN -- the settled phases must still fold them (the
        // fallback suggestions render live, memory saves persist BEFORE
        // settleRun, tags park on the run, the gates correction lands);
        // everything else after the settle is dropped.  The fold targets
        // THIS run (the rewrite of a non-last run must land on its own
        // run, not the thread's last) -- for the live stream the two are
        // the same run and the guard changes nothing.
        if (prev.phase !== "streaming" && prev.phase !== "awaiting" && !LATE_KINDS.has(String(event.e ?? ""))) {
          return prev;
        }
        return applyEvent(prev, event, Date.now, runNo);
      };
      // Commit EVERY wire event synchronously in strict arrival order.
      // NEVER wrap these functional `prev.phase`-guarded updates in
      // startTransition: React commits an urgent `settle` FIRST and replays
      // skipped TransitionLane updaters on the post-settle `phase: "done"`
      // state, where the guard above would drop all buffered answer/think
      // deltas. Visual pacing belongs to StreamingMarkdown/useStreamReveal
      // downstream, never to reordering the authoritative reducer queue.
      setCore(update);
    };
  };

  const consumeRunStream = createRunStreamConsumer({
    capability,
    seqWatermarkRef,
    settledRef,
    lastEventAtRef,
    abortRef,
    awaitingHeadersRef,
    runKeyRef,
    heartbeatRef,
    beatOkAtRef,
    waitWindowRef,
    makeApply,
  });

  const beginRun = (
    q: string,
    lang: string,
    history: Array<{ q: string; a: string }>,
    sourcesBase: number,
    mode: AiSearchMode,
    searchLanguage: string,
    runNo: number,
    clarify?: { state: "answered" | "skipped"; text: string },
    attachments?: AiSearchAttachment[],
    template?: ReportTemplate,
    resume?: ResumePayload,
    threadLedger?: { facts: string[]; gaps: string[] },
  ) => {
    if (!capability) {
      return;
    }
    runKeyRef.current = "";
    continuingRef.current = false;
    setControlState(EMPTY_CONTROL);
    // a NEW run's host seqs from 1: the watermark resets with it (an
    // attach on the SAME handle continues the sequence -- only beginRun
    // resets).  A continued run mints a NEW handle for the same runNo,
    // so the delete covers both.
    seqWatermarkRef.current.delete(`${threadIdRef.current}:${runNo}`);
    waitWindowRef.current = false;
    beatOkAtRef.current = 0;
    // the shape-flip control's steer wording follows the RUN language
    // (the server composes the notice) -- remembered from beginRun
    langRef.current = lang;
    const controller = new AbortController();
    abortRef.current?.abort();
    abortRef.current = controller;
    const threadId = threadIdRef.current;
    entryIndexRef.current = new Map();
    const signal = controller.signal;
    // the run row, the attachment bytes and the event log are the SERVER
    // projection's: the POST below is the only input
    // an UPLOADED attachment travels as its id (the server owns the bytes
    // and rebuilds the model payload); an inline one -- a legacy state or a
    // failed upload's text fallback -- keeps shipping its data
    const wireAttachments: Array<{
      id?: string;
      kind: "image" | "file";
      mime: string;
      name?: string;
      bytes?: number;
      data?: string;
    }> = (attachments ?? []).map(({ id, kind, mime, name, bytes, data }) =>
      id ? { id, kind, mime, name } : { kind, mime, name, bytes, data },
    );
    void (async () => {
      // the run's knowledge context (active memories, site notes, the past
      // sources/topics, the uploaded file heads and the episodes) is
      // assembled SERVER-SIDE from the store; the POST carries only the
      // conversation input and the run's own options
      if (signal.aborted) {
        return;
      }
      const body = {
        tk: capability.tk,
        q,
        lang,
        // the browser's IANA zone: the server's <today> anchors to the
        // USER'S clock (a UTC server's Friday night is the CST user's
        // Saturday); the server falls back to its own clock when absent
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        // the UI's "report"/"deck" depths are the wire's deep mode + the
        // output-shape flag (the server's SEARCH_MODES stay the three
        // research depths; deck is the report machinery on the slide
        // contract -- the two flags are mutually exclusive)
        mode: mode === "report" || mode === "deck" ? "deep" : mode,
        report: mode === "report" ? true : undefined,
        deck: mode === "deck" ? true : undefined,
        template: (mode === "report" || mode === "deck") && template ? template : undefined,
        // the CONTINUE replay: the dead attempt's conversation rides the
        // request body -- the server rebuilds its loop state from it
        resume,
        attachments: wireAttachments.length ? wireAttachments : undefined,
        history,
        sources_base: sourcesBase,
        search_language: searchLanguage,
        clarify_state: clarify?.state ?? "ask",
        clarifications: clarify?.text ?? "",
        thread: threadId || undefined,
        // the thread ledger: the earlier runs' established facts + open
        // gaps (the sub-topic contract -- build on, never re-research)
        thread_ledger: threadLedger,
        // the store-backed knowledge lanes are the server's
        live_recall: true,
        run_no: runNo,
      };
      // the consumption machinery (the seq guard, the stream watchdog,
      // the reattach ladder, the heartbeat, the background kicks) is the
      // hook's shared consumeRunStream -- the probe path of continueRun
      // rides the exact same machinery
      try {
        // TWO-PHASE ADMISSION: the POST only admits the run (202 + its key,
        // no model call waits behind it); the stream is the attach
        // endpoint's first subscription.  request_id is the idempotency
        // key -- a resend of an admission whose answer never arrived is
        // answered with the SAME run, so one network retry is safe
        const admit = () =>
          fetchJson<{ run_key?: string }>(apiPath("/runs"), {
            body: JSON.stringify({ ...body, request_id: crypto.randomUUID() }),
            headers: { "Content-Type": "application/json" },
            method: "POST",
          });
        let admitted: { run_key?: string };
        try {
          admitted = await admit();
        } catch (error) {
          if (!(error instanceof TypeError)) throw error;
          admitted = await admit();
        }
        runKeyRef.current = String(admitted?.run_key ?? "");
        if (!runKeyRef.current) {
          throw new Error("the run admission carried no run key");
        }
        const outcome = await consumeRunStream(
          threadId,
          runNo,
          apiPath(`/runs/${encodeURIComponent(runKeyRef.current)}/stream`),
          { tk: capability.tk, run_key: runKeyRef.current, after_seq: 0 },
          () => {
            // B-3: the continue path's pre-POST stop raced a dead network?
            // these headers prove the network is back -- re-send once
            if (pendingStopRef.current && capability) {
              const stale = pendingStopRef.current;
              pendingStopRef.current = null;
              void fetchJson(apiPath(`/runs/${runKeyRef.current}/control`), {
                body: JSON.stringify({ tk: capability.tk, run_key: stale, action: "stop" }),
                headers: { "Content-Type": "application/json" },
                method: "POST",
              }).catch(() => {});
            }
          },
        );
        if (signal.aborted) {
          return;
        }
        if (!outcome.settled) {
          // a stream that ends WITHOUT a settle (server restart, the
          // attach ladder exhausted) settles locally -- no run hangs
          // pending forever; an HttpError's own message is the honest text
          const message =
            outcome.error instanceof HttpError || outcome.error instanceof WireStreamError
              ? errorMessage(outcome.error)
              : "the AI stream ended without settling";
          setCore((prev) =>
            prev.phase === "streaming" ? settle({ ...prev, runs: [...prev.runs] }, { error: message }, false) : prev,
          );
        }
      } catch (error) {
        if (signal.aborted) {
          return;
        }
        const message = errorMessage(error);
        // a death AFTER the settle (the late tail: related/memory/tags riding
        // the same stream) must not demote the COMPLETED run to a failure --
        // the local settle below is for runs that never settled
        setCore((prev) =>
          prev.phase === "streaming" || prev.phase === "awaiting" ? settle(prev, { error: message }, false) : prev,
        );
      }
    })();
  };

  const start = (
    q: string,
    lang: string,
    mode: AiSearchMode = "balanced",
    searchLanguage = "",
    attachments?: AiSearchAttachment[],
    template?: ReportTemplate,
  ) => {
    if (!capability) {
      return;
    }
    threadIdRef.current = newThreadId();
    setCore((prev) => ({
      ...applyEvent(
        { ...prev, threadId: threadIdRef.current },
        { e: "client.start", q, runNo: 1, mode, startedAt: Date.now() },
      ),
      threadId: threadIdRef.current,
    }));
    beginRun(q, lang, [], 0, mode, searchLanguage, 1, undefined, attachments, template);
    // the LIVE run shows the staged bytes immediately (the event log only
    // carries metadata; the table owns the bytes for the replay path)
    const staged = (attachments ?? []).filter((item) => item.data);
    if (staged.length) {
      setCore((prev) => {
        const runs = [...prev.runs];
        const last = runs[runs.length - 1];
        if (last) {
          runs[runs.length - 1] = { ...last, attachments: staged };
        }
        return { ...prev, runs };
      });
    }
  };

  const followup = async (
    q: string,
    lang: string,
    mode: AiSearchMode = "balanced",
    searchLanguage = "",
    attachments?: AiSearchAttachment[],
  ) => {
    if (core.phase !== "done" || !q.trim()) {
      return;
    }
    const runNo = core.runs.length + 1;
    // THE THREAD CONTRACT: every later run is a sub-topic of the first --
    // (a) the prior runs' findings ledger + open gaps ride as the
    // thread_ledger (the researcher builds on them instead of
    // re-researching), and (b) FILE attachments attached earlier in the
    // thread ride along (a domain framework pinned once covers every
    // run) until manually removed from THIS run's picker.
    const seen = new Set<string>();
    const facts = core.runs
      .flatMap((run) => run.findings ?? [])
      .filter((fact) => fact.status === "active" && fact.text && !seen.has(fact.text))
      .map((fact) => {
        seen.add(fact.text);
        return fact.text;
      })
      .slice(0, 40);
    const gaps = core.runs
      .flatMap((run) => run.gaps ?? [])
      .filter((gap) => gap.status === "open" && gap.q && !seen.has(gap.q))
      .map((gap) => {
        seen.add(gap.q);
        return gap.q;
      })
      .slice(0, 12);
    const threadLedger = facts.length || gaps.length ? { facts, gaps } : undefined;
    let merged = attachments;
    // SUBMIT-POSTS-IMMEDIATELY: the attachment inheritance races the same
    // budget -- a
    // cold store skips the inherited files for THIS run (the manual
    // attachments still ride; nothing is lost from the store)
    const prior = await withBudget(
      loadThreadAttachments(threadIdRef.current).catch(() => null),
      null,
    );
    if (prior) {
      const manual = new Set((attachments ?? []).map((item) => item.name ?? ""));
      const inherited: AiSearchAttachment[] = [];
      for (const rows of prior.values()) {
        for (const row of rows) {
          if (row.kind !== "file" || !row.name || manual.has(row.name)) {
            continue;
          }
          if (inherited.some((item) => item.name === row.name)) {
            continue;
          }
          inherited.push(row);
        }
      }
      merged = inherited.length ? [...inherited.slice(0, 6), ...(attachments ?? [])] : attachments;
    }
    beginRun(
      q.trim(),
      lang,
      core.runs.map((run) => ({ q: run.q, a: run.answer })),
      core.sources.length,
      mode,
      searchLanguage,
      runNo,
      undefined,
      merged,
      undefined,
      undefined,
      threadLedger,
    );
    setCore((prev) => ({
      ...prev,
      phase: "streaming",
      runs: [
        ...prev.runs,
        { ...emptyRun(runNo, q.trim(), mode), attachments: (merged ?? []).filter((item) => item.data) },
      ],
    }));
  };

  const submitClarify = (text: string | null, lang: string, mode: AiSearchMode = "balanced", searchLanguage = "") => {
    if (core.phase !== "awaiting") {
      return;
    }
    const last = core.runs[core.runs.length - 1];
    if (!last) {
      return;
    }
    // prior ANSWERED runs travel as history; the awaiting run has none
    beginRun(
      last.q,
      lang,
      core.runs.slice(0, -1).map((run) => ({ q: run.q, a: run.answer })),
      core.sources.length,
      mode,
      searchLanguage,
      last.runNo,
      { state: text === null ? "skipped" : "answered", text: text ?? "" },
    );
    setCore((prev) => applyEvent(prev, { e: "client.clarify", text: text ?? "", startedAt: Date.now(), mode }));
  };

  const retry = (lang: string, mode: AiSearchMode = "balanced", searchLanguage = "") => {
    if (core.phase !== "done" && core.phase !== "error") {
      return;
    }
    const last = core.runs[core.runs.length - 1];
    if (!last) {
      return;
    }
    // THE WRITER-REGEN ROUTE: a run that already gathered material (a
    // report/deck outline, a partial or full answer, the write stage)
    // regenerates through the WRITER -- the stored conversation rides
    // back (write_direct) and the writer re-runs over it (the server
    // rehydrates the corpus/feed from the replayed tool results).  A
    // research-phase failure holds none of these and keeps the fresh
    // re-run below.
    if (last.outline || last.answer || last.stage === "write") {
      continueRun(lang, searchLanguage, true);
      return;
    }
    beginRun(
      last.q,
      lang,
      core.runs.slice(0, -1).map((run) => ({ q: run.q, a: run.answer })),
      core.sources.length,
      mode,
      searchLanguage,
      last.runNo,
      last.clarify ? { state: "answered", text: last.clarify } : undefined,
    );
    setCore((prev) =>
      applyEvent(prev, { e: "client.retry", clarify: last.clarify ?? "", startedAt: Date.now(), mode }),
    );
  };

  /** Continue an INTERRUPTED research (the failed box's continue button): the
      SAME run resumes in place -- the dead attempt's ctx checkpoint (its
      EXACT conversation) rides the request back and the server rebuilds
      its loop state from it (the [n] registry reseeds from the stored
      sources, the timeline ids continue via entry/round bases).  The
      run's OWN mode carries (the dropdown's current pick must not
      convert an interrupted report into a balanced answer).  A run
      without a checkpoint (predating the feature) falls back to the old
      contract: a new run seeded with the findings as the clarified
      direction. */
  const continueRun = (lang: string, searchLanguage = "", forceWrite = false) => {
    if (core.phase !== "done" && core.phase !== "error") {
      return;
    }
    if (continuingRef.current) {
      return; // the click is async (the ctx load) -- the phase check alone
      // lets a double-click race a second POST of the same resume payload
    }
    const last = core.runs[core.runs.length - 1];
    if (!last) {
      return;
    }
    const runId = `${threadIdRef.current}:${last.runNo}`;
    // NO material gate here: a RESEARCH-phase interruption (no outline, no
    // answer) is the continue contract's namesake case -- the checkpoint
    // resumes it in place below, and a checkpoint-less run (predating the
    // feature, or dead before its first round boundary) takes the legacy
    // fallback.  A silent no-op here stranded the failed box's and the
    // stopped pill's primary action (the buttons show on totalCalls > 0,
    // which a called-but-unanswered research satisfies).
    continuingRef.current = true;
    // the continue path resumes THE RUN's own shape
    const mode: AiSearchMode = last.mode;
    void (async () => {
      // THE ATTACH PROBE comes first: the failed box can mean the client
      // gave up while the server run lived on (research runs LINGER --
      // the run kept writing, sometimes to a real finish the client
      // never saw).  A successful probe RE-SUBSCRIBES to that handle:
      // the buffer replays from the last seen seq and the live tail
      // follows -- a mid-write death completes the very report it was
      // writing, no restart.  A 404 (server restart, swept TTL) or a
      // dead network falls through to the ctx-replay restart below; a
      // stopped run skips the probe (its handle was told to stop -- the
      // reverse-stop path replays).
      const staleKey = runKeyRef.current;
      if (staleKey && capability && last.status === "error" && !last.stopped) {
        setCore((prev) => applyEvent(prev, { e: "client.reattach", runNo: last.runNo, startedAt: Date.now() }));
        const outcome = await consumeRunStream(
          threadIdRef.current,
          last.runNo,
          apiPath(`/runs/${runKeyRef.current}/stream`),
          {
            tk: capability.tk,
            run_key: staleKey,
            after_seq: seqWatermarkRef.current.get(`${threadIdRef.current}:${last.runNo}`) ?? 0,
          },
          () => {
            // the reattached stream continues the run; rehydrate the live
            // browser session and pending controls too
            void syncBrowserState(last.runNo);
            void syncRunControl(staleKey);
          },
          REATTACH_PROBE_MS,
        ).catch((error: unknown) => ({ settled: false, error, attachError: error as unknown }));
        if (outcome.settled) {
          continuingRef.current = false;
          return;
        }
        const probeError = (outcome.attachError ?? outcome.error) as unknown;
        const handleGone =
          (probeError instanceof HttpError && probeError.status === 404) ||
          (probeError instanceof WireStreamError && probeError.status === 404);
        if (!handleGone) {
          // the probe failed on the network (or its ladder ran out): the
          // handle may still be alive -- stop it BEFORE the resumed run
          // starts (two researchers on one question is pure waste).  The
          // stop itself rides the same dead network: the RESUMED run's
          // header time re-sends it once (pendingStopRef).
          pendingStopRef.current = staleKey;
          void fetchJson(apiPath(`/runs/${runKeyRef.current}/control`), {
            body: JSON.stringify({ tk: capability.tk, run_key: staleKey, action: "stop" }),
            headers: { "Content-Type": "application/json" },
            method: "POST",
          }).catch(() => {});
        }
      }
      const stored = await loadRunCtx(runId).catch((error) => {
        console.warn("zjs: runctx load failed", error);
        return null;
      });
      if (!stored) {
        console.info("zjs: no resume checkpoint for", runId, "-- legacy continue");
        continueLegacy(lang, mode, searchLanguage);
        return;
      }
      let entryBase = 0;
      let roundBase = 0;
      for (const step of last.steps) {
        const withEntry = step as { entry?: number };
        entryBase = Math.max(entryBase, Number(withEntry.entry) || 0);
        const withRound = step as { round?: number };
        roundBase = Math.max(roundBase, Number(withRound.round) || 0);
      }
      // the evt-log numbering floor: without this the fresh tab's counters
      // restart at 1 and every resumed event silently collides with the
      // stored rows (ON CONFLICT DO NOTHING) -- the resume streamed and
      // replayed as nothing
      const resume: ResumePayload = {
        messages: stored,
        sources: core.sources
          .filter((source) => source.url && source.n > 0)
          .map((source) => ({ n: source.n, url: source.url, title: source.title })),
        entry_base: entryBase,
        round_base: roundBase,
        // died inside the writer (or an explicit writer-regen): the resumed
        // run skips re-research and steers straight back into the write
        // (the server's note swap + the corpus/feed rehydration from the
        // replayed tool results)
        write_direct: forceWrite || last.stage === "write",
      };
      if ((mode === "report" || mode === "deck") && last.outline?.sections.length) {
        // the interrupted report/deck's TOC travels back: the server
        // restores it instead of re-minting a different skeleton mid-thread
        // (the template name rides along -- the output-structure card keeps
        // its identity face across the resume)
        resume.outline = {
          title: last.outline.title,
          subtitle: last.outline.subtitle,
          template: last.outline.template,
          sections: last.outline.sections.map((section) => ({ title: section.title, brief: section.brief })),
        };
      }
      beginRun(
        last.q,
        lang,
        [],
        core.sources.length,
        mode,
        searchLanguage,
        last.runNo,
        // clarify answered-EMPTY: if the server later rejects the stored
        // conversation (schema drift, oversize) the fallback is a fresh
        // run WITHOUT re-opening the clarify gate -- the run already
        // passed it once
        { state: "answered", text: "" },
        undefined,
        undefined,
        resume,
      );
      setCore((prev) => applyEvent(prev, { e: "client.resume", runNo: last.runNo, mode, startedAt: Date.now() }));
    })();
  };

  /** The pre-checkpoint fallback: a NEW run that inherits the ledger the
      old way -- the findings travel as the confirmed <clarified> block. */
  const continueLegacy = (lang: string, mode: AiSearchMode, searchLanguage: string) => {
    const last = core.runs[core.runs.length - 1];
    if (!last) {
      return;
    }
    const runNo = core.runs.length + 1;
    const text = continueBrief(last.q, last.findings ?? [], last.gaps ?? []);
    beginRun(
      last.q,
      lang,
      core.runs.map((run) => ({ q: run.q, a: run.answer })),
      core.sources.length,
      mode,
      searchLanguage,
      runNo,
      {
        state: "answered",
        text,
      },
    );
    setCore((prev) => ({ ...prev, phase: "streaming", runs: [...prev.runs, emptyRun(runNo, last.q, mode)] }));
  };

  /** Low-level control POST addressed to an explicit runKey (never reads a
      possibly-replaced ref mid-flight). */
  const postControlTo = async (
    runKey: string,
    action: string,
    extra: Record<string, unknown> = {},
  ): Promise<boolean> => {
    if (!runKey || !capability) {
      return false;
    }
    try {
      const out = await fetchJson<{ ok: boolean }>(apiPath(`/runs/${runKey}/control`), {
        body: JSON.stringify({ tk: capability.tk, run_key: runKey, action, ...extra }),
        headers: { "Content-Type": "application/json" },
        method: "POST",
      });
      return Boolean(out.ok);
    } catch {
      return false;
    }
  };

  /** Bridge the pre-header window: `phase` flips to "streaming" optimistically
      before response headers deliver X-Zjs-Run-Id (after preflight gates).
      While the composer already invites steering (or the user clicks Stop),
      hold the control intent until the host key lands -- guarded by the
      CURRENT stream controller's identity so a superseded/new run can never
      be steered or stopped by an older run's delayed intent. */
  const waitForRunKey = (isCurrent: () => boolean, timeoutMs: number): Promise<string> =>
    new Promise((resolve) => {
      if (runKeyRef.current) {
        resolve(runKeyRef.current);
        return;
      }
      const deadline = Date.now() + timeoutMs;
      const timer = window.setInterval(() => {
        if (!isCurrent()) {
          window.clearInterval(timer);
          resolve("");
          return;
        }
        if (runKeyRef.current) {
          window.clearInterval(timer);
          resolve(runKeyRef.current);
          return;
        }
        if (Date.now() >= deadline) {
          window.clearInterval(timer);
          resolve("");
        }
      }, 100);
    });

  /** The run host's ONE control plane call (stop / steer / preempt /
      wrap / template / shape): every inbound lane posts through here --
      the action payload varies, the transport never does.  Resolves to
      the endpoint's `ok` (false when no live handle answers). */
  const control = async (action: string, extra: Record<string, unknown> = {}): Promise<boolean> => {
    return postControlTo(runKeyRef.current, action, extra);
  };

  const stop = () => {
    // the run host keeps runs alive past the connection: stopping is an
    // INSTRUCTION now, not a broken pipe (the hosted run sees the flag at its
    // next event slice / round boundary). UI folds client.stop IMMEDIATELY;
    // if clicked before X-Zjs-Run-Id headers arrived, hold local abort for
    // a short bounded grace so the server handle gets stop instead of
    // lingering invisibly and burning tokens.
    const controller = abortRef.current;
    setCore((prev) => applyEvent(prev, { e: "client.stop" }));
    if (runKeyRef.current) {
      void postControlTo(runKeyRef.current, "stop");
      controller?.abort();
      return;
    }
    void waitForRunKey(() => abortRef.current === controller, 4000).then((key) => {
      if (key) {
        void postControlTo(key, "stop");
      }
      controller?.abort();
    });
  };

  const steer = (text: string, preempt = false): Promise<boolean> => {
    const value = text.trim();
    if (!value) {
      return Promise.resolve(false);
    }
    if (runKeyRef.current) {
      return postControlTo(runKeyRef.current, preempt ? "preempt" : "steer", { text: value });
    }
    // pre-header window: queue the steer intent until this run's key arrives
    const controller = abortRef.current;
    if (!controller || controller.signal.aborted) {
      return Promise.resolve(false);
    }
    return waitForRunKey(() => abortRef.current === controller && !controller.signal.aborted, 20_000).then((key) =>
      key ? postControlTo(key, preempt ? "preempt" : "steer", { text: value }) : false,
    );
  };

  /** The steer chips' drag order: permute the host's guide lane so the
      head lands at the next boundary first.  False on a stale queue view
      (a steer drained mid-drag) -- the caller reverts its local order. */
  const reorderSteer = (texts: string[]): Promise<boolean> => {
    if (!texts.length) {
      return Promise.resolve(false);
    }
    return control("reorder", { texts });
  };

  const retractSteer = async (text: string): Promise<boolean> => {
    const value = text.trim();
    if (!value) {
      return Promise.resolve(false);
    }
    const ok = await control("retract", { text: value });
    if (ok) {
      // keep the local restored-queue snapshot in sync so the rehydration
      // effect never re-adds the withdrawn chip
      setControlState((prev) => ({ ...prev, steers: prev.steers.filter((item) => item !== value) }));
    }
    return ok;
  };

  const setTemplate = (template: ReportTemplate): Promise<boolean> => control("template", { template });

  const setShape = (shape: TemplateShape | null): Promise<boolean> =>
    control("shape", { shape: shape ?? "direct", lang: langRef.current });

  const clearTemplate = (): Promise<boolean> => {
    // the unified picker's free options: withdraw a previously-picked
    // template (the write boundary consumes nothing -- the free outline
    // stands)
    return control("template");
  };

  const deleteRun = (runNo: number) => {
    const tid = threadIdRef.current;
    // storage first (the evt rows are the replay truth), then the fold
    void deleteRunData(tid, runNo);
    setCore((prev) => applyEvent(prev, { e: "client.delete_run", runNo }));
  };

  const wrap = () => {
    void control("wrap");
  };

  const reset = () => {
    abortRef.current?.abort();
    setControlState(EMPTY_CONTROL);
    setCore(IDLE);
  };

  /** Rehydrate the live browser session after a reload: its frames ride
      the volatile run stream (replays strip the JPEGs) and the session
      outlives the page, so one state pull restores the mirror/takeover
      frame, its tab strip and the wait_user countdown while the stream
      reattaches for the live tail.  Fail-open: the stream stays truth. */
  const syncBrowserState = async (runNo: number): Promise<void> => {
    if (!capability || browserSyncInFlightRef.current) {
      return;
    }
    browserSyncInFlightRef.current = true;
    try {
      const out = await fetchJson<{
        active?: boolean;
        frame?: Record<string, unknown> | null;
        sessions?: Record<string, Record<string, unknown>>;
      }>(apiPath("/browser"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tk: capability.tk, type: "state", session: "lead" }),
      });
      const frames: Array<[string, Record<string, unknown>]> = [];
      if (out.frame) {
        frames.push(["lead", out.frame]);
      }
      for (const [sid, frame] of Object.entries(out.sessions ?? {})) {
        if (sid !== "lead" && frame && typeof frame === "object") {
          frames.push([sid, frame]);
        }
      }
      if (!frames.length) {
        waitWindowRef.current = false;
        return;
      }
      waitWindowRef.current = out.frame?.wait_left !== undefined;
      setCore((prev) => {
        const target = prev.runs.find((item) => item.runNo === runNo);
        if (!target || (target.status !== "streaming" && target.status !== "awaiting")) {
          return prev;
        }
        let next = prev;
        for (const [sid, frame] of frames) {
          next = applyEvent(next, { ...frame, e: "browser", agent: sid }, Date.now, runNo);
        }
        return next;
      });
    } catch {
      // the state pull is best-effort; the live stream remains the truth
    } finally {
      browserSyncInFlightRef.current = false;
    }
  };

  /** Rehydrate the pending control plane after a reload: the guide-lane
      steer queue and the structure pick survive on the run host while the
      page does not.  Fail-open (no host / old server = empty state). */
  const syncRunControl = async (runKey: string): Promise<void> => {
    if (!capability || !runKey) {
      return;
    }
    try {
      const out = await fetchJson<{
        ok?: boolean;
        steers?: unknown;
        template?: unknown;
        shape?: unknown;
      }>(apiPath(`/runs/${encodeURIComponent(runKey)}/control`), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tk: capability.tk, run_key: runKey, action: "state" }),
      });
      if (runKeyRef.current !== runKey) {
        return;
      }
      const shape =
        out.shape === "direct" ? "direct" : out.shape === "report" || out.shape === "deck" ? out.shape : null;
      setControlState({
        steers: Array.isArray(out.steers) ? out.steers.map((steer) => String(steer)).filter(Boolean) : [],
        template: normalizeControlTemplate(out.template),
        shape,
      });
    } catch {
      // best-effort: the live stream remains the truth
    }
  };

  /** The DEFINITIVE end of reload recovery: the host is gone and the
      journal has no settle -- the optimistic streaming run falls back to
      the interrupted state (pending calls sweep, pending outline
      sections fail, the dead mirror unmounts). */
  const interruptedAfterReload = (runNo: number): void => {
    waitWindowRef.current = false;
    setControlState(EMPTY_CONTROL);
    setCore((prev) => {
      const idx = prev.runs.findIndex((item) => item.runNo === runNo);
      if (idx < 0) {
        return prev;
      }
      const target = prev.runs[idx];
      if (target?.status !== "streaming") {
        return prev;
      }
      const dead: AiSearchRun = {
        ...target,
        status: "done",
        ask: null,
        browser: null,
        browserSessions: {},
        ...(target.outline
          ? {
              outline: {
                ...target.outline,
                sections: target.outline.sections.map((section) =>
                  section.status === "done" || section.status === "failed"
                    ? section
                    : { ...section, status: "failed" as const },
                ),
              },
            }
          : {}),
      };
      const runs = prev.runs.map((item, index) => (index === idx ? dead : item));
      return { ...prev, runs: interruptPending(runs), phase: "done" };
    });
  };

  /** The store-empty fallback of the reload recovery: the browser's copy
      of the thread is gone (cleared, degraded store, another origin) --
      but the SERVER knows the thread uuid.  The journal's thread index
      resolves the run and its whole wire log replays from zero (the
      leading meta line seeds the timeline the events fold into). */
  const recoverFromJournal = async (threadId: string): Promise<boolean> => {
    if (!capability) {
      return false;
    }
    const controller = new AbortController();
    abortRef.current?.abort();
    abortRef.current = controller;
    threadIdRef.current = threadId;
    let seeded = false;
    let runKey = "";
    // the replayed run's TRUE ordinal rides the meta line (the journal's
    // thread index returns the thread's LATEST run -- hardcoding 1
    // presented a replayed run 3 of 3 as run 1); pre-meta replays keep
    // the fallback
    let runNo = 1;
    let apply = makeApply(threadId, runNo);
    const wrapped = (raw: Record<string, unknown>) => {
      if (!seeded && raw.journal) {
        const meta = raw.journal as { run_key?: unknown; q?: unknown; mode?: unknown; run_no?: unknown };
        runKey = String(meta.run_key ?? "");
        const q = String(meta.q ?? "");
        const mode = parseDepthMode(meta.mode == null ? null : String(meta.mode));
        const metaRunNo = Number(meta.run_no);
        if (Number.isInteger(metaRunNo) && metaRunNo > 0) {
          runNo = metaRunNo;
        }
        apply = makeApply(threadId, runNo);
        runKeyRef.current = runKey;
        seqWatermarkRef.current.set(`${threadId}:${runNo}`, 0);
        entryIndexRef.current = new Map();
        settledRef.current = false;
        setCore((prev) => {
          const next = applyEvent({ ...prev, threadId }, { e: "client.start", q, runNo, mode, startedAt: Date.now() });
          return { ...next, phase: "streaming", threadId };
        });
        seeded = true;
        return;
      }
      if (seeded) {
        apply(raw);
      }
    };
    await openWireStream(apiPath("/runs/journal"), {
      body: { tk: capability.tk, thread: threadId, after_seq: 0 },
      signal: controller.signal,
      onEvent: wrapped as (event: Record<string, unknown>) => void,
    }).catch(() => {});
    if (!seeded || controller.signal.aborted) {
      return seeded;
    }
    void syncBrowserState(runNo);
    void syncRunControl(runKeyRef.current);
    if (settledRef.current) {
      return true;
    }
    // the journal is the live shadow's snapshot UP TO NOW: a run still
    // executing keeps going on its host handle -- attach for the tail
    const afterSeq = seqWatermarkRef.current.get(`${threadId}:${runNo}`) ?? 0;
    await consumeRunStream(
      threadId,
      runNo,
      apiPath(`/runs/${runKeyRef.current}/stream`),
      { tk: capability.tk, run_key: runKeyRef.current, after_seq: afterSeq },
      undefined,
      REATTACH_PROBE_MS,
    ).catch(() => {});
    return true;
  };

  const resume = async (
    threadId: string,
    share?: {
      events: Array<{ runId: string; n: number; event: unknown; at: number }>;
      attachments: Map<string, AiSearchAttachment[]>;
    },
  ): Promise<boolean> => {
    // the replay: the thread's event log folds through the SAME reducer the
    // live stream used -- a stored run and a live run hit one renderer.
    // The SHARE lane hands the rows in pre-loaded (the public content POST
    // -- the token IS the credential): no store auth, no journal recovery,
    // and every run sweeps dead -- a visitor replays, they never reattach.
    const events = share ? share.events : await loadThreadEvents(threadId).catch(() => []);
    if (!events.length) {
      // the local replay has nothing: ask the SERVER -- the journal's
      // thread index matches the uuid in the url
      return share ? false : recoverFromJournal(threadId);
    }
    abortRef.current?.abort();
    threadIdRef.current = threadId;
    let core: Core = { ...IDLE, threadId };
    for (const entry of events) {
      core = applyEvent(core, entry.event as Record<string, unknown>, () => entry.at);
    }
    if (!core.runs.length) {
      return false;
    }
    // the attachments' BYTES load from the server store (the event log
    // carries metadata only) -- a replayed run re-shows what was attached
    const attachmentsByRun = share ? share.attachments : await loadThreadAttachments(threadId).catch(() => new Map());
    const runsWithAttach = core.runs.map((run) => {
      const rows = attachmentsByRun.get(`${threadId}:${run.runNo}`);
      return rows?.length ? { ...run, attachments: rows } : run;
    });
    core = { ...core, runs: runsWithAttach };
    // the evt-log numbering floor rides the replay: a follow-up run
    // started in THIS tab after a reload appends after the stored rows,
    // never from 1 (the resume path's seq-collision fix, replay side).
    // The WIRE seq watermark seeds here too -- the continue path's attach
    // probe reads it as after_seq; a tab that never streamed the run
    // (reload, second tab) would otherwise probe from 0 and re-fold the
    // host's whole buffer (doubled deltas, duplicated evt rows).
    for (const run of core.runs) {
      const runId = `${threadId}:${run.runNo}`;
      let wireSeq = 0;
      for (const entry of events) {
        if (entry.runId !== runId) {
          continue;
        }
        const evt = entry.event as { seq?: unknown; e?: unknown } | null;
        if (String(evt?.e ?? "").startsWith("client.")) {
          // an attempt bootstrap (start / clarify / retry / resume) opens
          // a FRESH host handle whose wire seq restarts at 1 -- accumulating
          // across it kept a previous attempt's larger seq as the watermark
          // and made the new handle's early events look already seen
          wireSeq = 0;
          continue;
        }
        const seq = evt?.seq;
        if (typeof seq === "number" && seq > wireSeq) {
          wireSeq = seq;
        }
      }
      seqWatermarkRef.current.set(runId, wireSeq);
    }
    // normalize: an interrupted run is a done run with interrupted call
    // rows; an awaiting clarify never survives a reload; a mirror that
    // outlived its stream is DEAD (the live card must not render on a
    // replay, let alone auto-open a takeover for a run that is over);
    // and an outline section still pending/writing at replay end is a
    // DEAD section (the settle guard's replay twin -- its terminal
    // snapshot never arrived) -- failed, so the TOC never spins forever.
    // EXCEPTION: the last run still marked streaming may be LIVE on the
    // server actually being worked on (reload recovery probes the host
    // right below) -- it keeps its pending rows and streaming state until
    // the probe proves the host gone, never pre-emptively sweeping them
    // to interrupted while the server is still working.
    const last = core.runs[core.runs.length - 1];
    // the share lane replays ONLY what the log holds -- a run still
    // streaming on the server is the interrupted face here (a visitor
    // refreshes later for the real ending), never a host probe
    const live = !share && last?.status === "streaming";
    // the clarify gate / ask_user PARK is a server-settled awaiting state
    // whose ask event is in the stored log: the card CAN come back (the
    // next submit carries clarify_state=answered and the server treats
    // the run as its clarify continuation) -- dropping it on reload left
    // a recoverable question lost
    const awaiting = !share && last?.status === "awaiting" && last.ask !== null;
    const normalizeDead = (run: AiSearchRun): AiSearchRun => ({
      ...run,
      status: run.status === "streaming" || run.status === "awaiting" ? ("done" as const) : run.status,
      ask: null,
      browser: null,
      browserSessions: {},
      ...(run.outline
        ? {
            outline: {
              ...run.outline,
              sections: run.outline.sections.map((section) =>
                section.status === "done" || section.status === "failed"
                  ? section
                  : { ...section, status: "failed" as const },
              ),
            },
          }
        : {}),
    });
    const sweepRun = (run: AiSearchRun): AiSearchRun => interruptPending([run])[0] ?? run;
    const runs = live
      ? core.runs.map((run, index) =>
          index === core.runs.length - 1
            ? { ...run, ask: null, browser: null, browserSessions: {} }
            : sweepRun(normalizeDead(run)),
        )
      : awaiting
        ? core.runs.map((run, index) =>
            index === core.runs.length - 1
              ? sweepRun({ ...run, browser: null, browserSessions: {} })
              : sweepRun(normalizeDead(run)),
          )
        : interruptPending(core.runs.map(normalizeDead));
    setCore({ ...core, runs, phase: live ? "streaming" : awaiting ? "awaiting" : "done", error: null });
    // THE RELOAD RECOVERY: a run that was IN FLIGHT at the disconnect
    // gets its true ending back -- probe the host (still live? the
    // reattach replays the missed tail), fall through to the journal
    // (the settled tail across restarts / past the terminal TTL), and
    // only then accept the interrupted state.  An awaiting clarify / ask
    // keeps its ask card above (the stored ask event rides the replay,
    // the next submit is its continuation); only the live stream needs
    // the host probe.
    if (live && last) {
      settledRef.current = false;
      waitWindowRef.current = false;
      void recoverAfterReload(threadId, last, events);
    }
    return true;
  };

  /** The reload recovery's ladder: the live host first (attach -- a
      background run may still be researching), then the journal (the
      run settled unattended).  Both consume through the shared fold, so
      the interrupted run wakes up live and completes in place; both
      missing leaves the interrupted state as it was (the continue path's
      business).  Runs whose stored rows predate the wire-seq persistence
      cannot be recovered -- there is no dedup base for a replay. */
  const recoverAfterReload = (
    threadId: string,
    run: { runNo: number },
    events: Array<{ runId: string; event: unknown }>,
  ) => {
    if (!capability) {
      return;
    }
    const runId = `${threadId}:${run.runNo}`;
    let afterSeq = 0;
    let sawUnsequenced = false;
    for (const entry of events) {
      if (entry.runId !== runId) {
        continue;
      }
      const evt = entry.event as { seq?: unknown; e?: unknown } | null;
      if (String(evt?.e ?? "").startsWith("client.")) {
        // the latest bootstrap marker restarts the host handle's seq at 1
        afterSeq = 0;
        continue;
      }
      if (typeof evt?.seq === "number") {
        if (evt.seq > afterSeq) {
          afterSeq = evt.seq;
        }
      } else {
        // a pre-2026-10 row: the wire seq was stripped -- a replay has
        // no dedup base against the already-folded rows
        sawUnsequenced = true;
      }
    }
    void (async () => {
      const runKey = await loadRunHost(runId).catch(() => null);
      if (!runKey || sawUnsequenced) {
        interruptedAfterReload(run.runNo);
        return;
      }
      // wake the run up: the fold's phase guard drops events on a done
      // phase, and the run must render live while the tail streams
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      threadIdRef.current = threadId;
      runKeyRef.current = runKey;
      seqWatermarkRef.current.set(runId, afterSeq);
      settledRef.current = false;
      setCore((prev) => ({
        ...prev,
        phase: "streaming",
        runs: prev.runs.map((item) =>
          item.runNo === run.runNo && item.status === "done" ? { ...item, status: "streaming" as const } : item,
        ),
      }));
      // the browser session outlives the stream: pull its current frame +
      // wait window once so the mirror/takeover is operable immediately
      void syncBrowserState(run.runNo);
      void syncRunControl(runKey);
      const giveUp = () => {
        if (!controller.signal.aborted) {
          interruptedAfterReload(run.runNo);
        }
      };
      const outcome = await consumeRunStream(
        threadId,
        run.runNo,
        apiPath(`/runs/${runKeyRef.current}/stream`),
        { tk: capability.tk, run_key: runKey, after_seq: afterSeq },
        undefined,
        REATTACH_PROBE_MS,
      ).catch((error: unknown) => ({ settled: false, error, attachError: error as unknown }));
      if (outcome.settled || controller.signal.aborted) {
        return;
      }
      const probeError = (outcome.attachError ?? outcome.error) as unknown;
      if (!(probeError instanceof HttpError) || probeError.status !== 404) {
        // the network failed with the host MAYBE still alive: back to
        // the interrupted state -- the continue path owns the retry
        giveUp();
        return;
      }
      // the host is gone (restart / swept TTL): the journal is the last
      // copy of the true ending
      const journalled = await consumeRunStream(
        threadId,
        run.runNo,
        apiPath(`/runs/${runKeyRef.current}/journal`),
        { tk: capability.tk, run_key: runKey, after_seq: afterSeq },
        undefined,
        REATTACH_PROBE_MS,
      ).catch(() => ({ settled: false }));
      if (!journalled.settled) {
        giveUp();
      }
    })();
  };

  // THE BROWSER CONTROL CONTINUITY: the browser session is a server-side
  // live lane whose frames ride the volatile run stream -- a dropped
  // network or a buffered browse batch must not take the takeover away
  // while the run is still executing.  While a run streams, pull the
  // session state on a slow beat (and on reconnect/visibility return):
  // the state pull rehydrates the mirror frame + wait_user countdown
  // even when the stream is briefly gone; skip the beat while wait_user
  // frames are themselves arriving (they already refresh every ~2s).
  const syncBrowserStateRef = useRef(syncBrowserState);
  syncBrowserStateRef.current = syncBrowserState;
  const lastRun = core.runs[core.runs.length - 1];
  const streamRunNo = core.phase === "streaming" && lastRun ? lastRun.runNo : null;
  useEffect(() => {
    if (streamRunNo === null || !capability) {
      return;
    }
    const tick = () => {
      if (document.visibilityState !== "visible") {
        return;
      }
      if (waitWindowRef.current && Date.now() - lastEventAtRef.current < 4000) {
        return;
      }
      void syncBrowserStateRef.current(streamRunNo);
    };
    const timer = setInterval(tick, 2500);
    window.addEventListener("online", tick);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", tick);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [streamRunNo, capability]);

  return {
    ...core,
    control: controlState,
    start,
    followup,
    submitClarify,
    resume,
    retry,
    continue: continueRun,
    stop,
    steer,
    reorderSteer,
    retractSteer,
    setTemplate,
    setShape,
    clearTemplate,
    deleteRun,
    wrap,
    reset,
  };
}
