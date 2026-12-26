// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type {
  AiCapability,
  OverviewPhase,
  OverviewSourceSeed,
  OverviewState,
  OverviewStep,
} from "@hezhijie0327/zjdesign/ai";
import { useEffect, useRef, useState } from "react";
import { apiPath, errorMessage, fetchJson, fetchStream } from "@/lib/http.ts";
import { newThreadId } from "@/lib/kb/shared.ts";

/** ResultsPage-level state: the trigger chip lives in the results meta row,
    the card at the top of the answers area — one hook owns the stream so
    both stay in sync.  Same abort discipline everywhere: the controller is
    captured at start, aborted on unmount / re-ask / collapse, and every
    settled callback re-checks the signal. */
export function useOverview(capability: AiCapability | undefined, lang: string): OverviewState {
  const [phase, setPhase] = useState<OverviewPhase>("idle");
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [threadId, setThreadId] = useState("");
  const [steps, setSteps] = useState<OverviewStep[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  /** the stream reached its settle: the late tail (extractor tags) still
      drains server-side; an unmount after this point must NOT abort the
      client reader */
  const settledRef = useRef(false);
  const lastAskRef = useRef<{ context: string; images: string[]; q: string; sources: OverviewSourceSeed[] } | null>(
    null,
  );

  useEffect(
    () => () => {
      if (!settledRef.current) {
        abortRef.current?.abort();
      }
    },
    [],
  );

  const start = (q: string, context: string, images: string[] = [], sources: OverviewSourceSeed[] = []) => {
    if (!capability) {
      return;
    }
    abortRef.current?.abort();
    settledRef.current = false;
    lastAskRef.current = { context, images, q, sources };
    const controller = new AbortController();
    abortRef.current = controller;
    // THE OVERVIEW IS A RUN: it rides the search route's "overview" tier
    // and the server stores it like one, so the thread page resumes the
    // conversation and a follow-up is the native run 2.
    const tid = newThreadId();
    setThreadId(tid);
    setPhase("streaming");
    setText("");
    setSteps([]);
    setError(null);
    setOpen(true);
    let accumulated = "";
    let thinkOpen = false;
    let lineBuffer = "";
    let genOut = 0;
    let genMs = 0;
    let meta: { finish: string | null; model: string | null; usage: unknown; tokensPerSecond?: number | null } = {
      finish: null,
      model: null,
      usage: null,
    };
    const consume = (line: string) => {
      if (!line) {
        return;
      }
      let event: Record<string, unknown>;
      try {
        event = JSON.parse(line) as Record<string, unknown>;
      } catch {
        return;
      }
      const kind = event.e;
      if (kind === "think") {
        if (!thinkOpen) {
          accumulated += "<think>";
          thinkOpen = true;
        }
        accumulated += String(event.t ?? "");
      } else if (kind === "answer") {
        if (thinkOpen) {
          accumulated += "</think>";
          thinkOpen = false;
        }
        accumulated += String(event.t ?? "");
      } else if (kind === "settle") {
        if (thinkOpen) {
          accumulated += "</think>";
          thinkOpen = false;
        }
        meta = {
          finish: (event.finish as string | null) ?? null,
          model: (event.model as string | null) ?? null,
          usage: event.usage ?? null,
          tokensPerSecond: genMs > 0 && genOut > 0 ? genOut / (genMs / 1000) : null,
        };
        accumulated += `\n<<<zjs-meta:${JSON.stringify(meta)}>>>`;
        settledRef.current = true;
        // THE SETTLE IS THE CARD'S TERMINAL STATE (the AI search fold's
        // rule): the answer is complete here -- the stream's late tail
        // (title pass / related fallback / memory extraction) is server
        // work that holds the connection open for seconds more; riding it
        // left the finished card stuck in the streaming shape.
        if (!controller.signal.aborted) {
          setText(accumulated);
          setPhase("done");
        }
      } else if (kind === "close") {
        const tok = (event.tok ?? {}) as Record<string, unknown>;
        const out = Number(tok.out) || 0;
        const ms = Number(event.gen_ms) || 0;
        if (out > 0 && ms > 0) {
          genOut += out;
          genMs += ms;
        }
      } else if (kind === "calls") {
        const items = (event.items as Array<Record<string, unknown>>) ?? [];
        setSteps((prev) => [
          ...prev,
          ...items.map((item) => ({
            id: Number(item.id) || 0,
            tool: String(item.tool ?? ""),
            label: String(item.url || item.q || item.tool || ""),
            status: "pending",
          })),
        ]);
      } else if (kind === "call") {
        const callId = Number(event.call) || 0;
        const status = String(event.status ?? "ok");
        setSteps((prev) => prev.map((step) => (step.id === callId ? { ...step, status } : step)));
      }
    };
    void (async () => {
      // TWO-PHASE ADMISSION: the POST only admits the run (202 + its
      // key); the answer streams off the attach endpoint's first
      // subscription.  request_id is the idempotency key
      const admitted = await fetchJson<{ run_key?: string }>(apiPath("/runs"), {
        body: JSON.stringify({
          clarify_state: "skipped",
          context,
          images,
          lang,
          mode: "overview",
          q,
          sources,
          thread: tid,
          tk: capability.tk,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          request_id: crypto.randomUUID(),
        }),
        headers: { "Content-Type": "application/json" },
        method: "POST",
      });
      const runKey = String(admitted?.run_key ?? "");
      if (!runKey) {
        throw new Error("the run admission carried no run key");
      }
      return fetchStream(
        apiPath(`/runs/${encodeURIComponent(runKey)}/stream`),
        { tk: capability.tk, run_key: runKey, after_seq: 0 },
        (chunk) => {
          lineBuffer += chunk;
          const lines = lineBuffer.split("\n");
          lineBuffer = lines.pop() ?? "";
          for (const line of lines) {
            consume(line);
          }
          if (!controller.signal.aborted) {
            // synchronous ordered commit: keeps text and the phase:"done" flip
            // in one lane (StreamingMarkdown's useStreamReveal smooths visuals)
            setText(accumulated);
          }
        },
        controller.signal,
      );
    })()
      .then(() => {
        consume(lineBuffer);
        if (!controller.signal.aborted) {
          setText(accumulated);
          setPhase("done");
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          const message = errorMessage(err);
          setError(message);
          setPhase(accumulated ? "done" : "error");
        }
      });
  };

  const regenerate = () => {
    const last = lastAskRef.current;
    if (last && phase !== "streaming") {
      start(last.q, last.context, last.images, last.sources);
    }
  };

  const toggle = (q: string, context: string, images?: string[], sources?: OverviewSourceSeed[]) => {
    if (phase === "idle" || phase === "error") {
      start(q, context, images, sources);
      return;
    }
    if (phase === "streaming") {
      // collapse mid-stream: keep what already arrived as the settled
      // content — re-opening shows it without a refetch.  Stopping before
      // the first byte is a user stop, not an error: reset the entry.
      abortRef.current?.abort();
      setPhase(text ? "done" : "idle");
      setOpen((prev) => !prev);
      return;
    }
    setOpen((prev) => !prev);
  };

  const reset = () => {
    abortRef.current?.abort();
    lastAskRef.current = null;
    setPhase("idle");
    setText("");
    setSteps([]);
    setError(null);
    setOpen(false);
  };

  return {
    error,
    open,
    phase,
    query: lastAskRef.current?.q ?? "",
    start,
    steps,
    text,
    threadId,
    toggle,
    regenerate,
    reset,
  };
}
