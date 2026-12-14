// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Dropdown } from "@hezhijie0327/zjdesign";
import type { AiSourceMeta } from "@hezhijie0327/zjdesign/ai";
import { OverviewCard } from "@hezhijie0327/zjdesign/ai";
import { cn, PAGER_BTN, PAGER_BTN_ON } from "@hezhijie0327/zjdesign/styles";
import { ChevronLeft, ChevronRight, FlaskConical, Pause, Play, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AiSearchRunSection } from "@/features/ai/engine/AiSearchRunSection.tsx";
import { AI_OVERVIEW_SCENARIOS } from "@/features/ai/engine/debug/overview.ts";
import { DEBUG_SCENARIOS } from "@/features/ai/engine/debug/scenarios.ts";
import type { AiOverviewDebugScenario, DebugScenario } from "@/features/ai/engine/debug/types.ts";
import type { Core } from "@/features/ai/engine/runModel.ts";
import { SteerQueueLab } from "@/features/ai/engine/SteerQueueLab.tsx";
import { applyEvent, emptyRun } from "@/features/ai/engine/timeline.ts";
import { useT } from "@/lib/i18n/instance.ts";

/**
 * The AI debug stage (`/zjsearch/debug/thread`) -- the AI
 * features' UNIVERSAL SIMULATOR.  Each scenario is a wire-event SCRIPT
 * replayed through the REAL fold (`applyEvent`) and rendered by the REAL
 * run section; the transport controls scrub the event timeline: drag to
 * any moment, step event-by-event, pause anywhere -- every intermediate
 * state (pending rows, mid-stream sections, the outline growing) is a
 * freezable QA surface.  A new tool row, wire event or state ships with
 * a fixture here; if the simulator can't show it, the UI can't render it.
 */

const NO_FX = { archive: () => {}, memoryOp: () => {}, now: () => Date.now() };
const TICK_MS = 220;

function fold(scenario: DebugScenario, events: Array<Record<string, unknown>>, upto: number): Core {
  let core: Core = {
    phase: "streaming",
    runs: [emptyRun(1, scenario.q, scenario.mode)],
    sources: [],
    error: null,
    threadId: "debug",
  };
  events.slice(0, upto).forEach((event) => {
    core = applyEvent(core, event, NO_FX);
  });
  return core;
}

export function AiDebugStage() {
  const t = useT();
  const [scenarioId, setScenarioId] = useState(DEBUG_SCENARIOS[0]?.id ?? "full");
  /** how many events are applied; Infinity = the settled final state */
  const [count, setCount] = useState<number>(Number.POSITIVE_INFINITY);
  const [playing, setPlaying] = useState(false);
  const scenario: DebugScenario =
    DEBUG_SCENARIOS.find((item) => item.id === scenarioId) ?? (DEBUG_SCENARIOS[0] as DebugScenario);
  /** null = the clarify gate has not been answered yet; "" = skipped */
  const [clarifyTranscript, setClarifyTranscript] = useState<string | null>(null);
  const events = useMemo(
    () => [
      ...scenario.events,
      ...(scenario.clarifyTail && clarifyTranscript !== null ? scenario.clarifyTail(clarifyTranscript) : []),
    ],
    [scenario, clarifyTranscript],
  );
  const total = events.length;
  const at = Math.min(Number.isFinite(count) ? count : total, total);
  const core = useMemo(() => fold(scenario, events, count), [scenario, events, count]);

  // the replay resumes from the scrubber's position; pressing play on the
  // final state restarts from the top
  // biome-ignore lint/correctness/useExhaustiveDependencies: at/count are read ONCE at effect start (the resume point); the interval owns the ticking, re-running on every tick would restart it
  useEffect(() => {
    if (!playing) {
      return;
    }
    let i = at >= total ? 0 : at;
    setCount(i);
    const timer = window.setInterval(() => {
      i += 1;
      setCount(i);
      if (i >= total) {
        window.clearInterval(timer);
        setPlaying(false);
      }
    }, TICK_MS);
    return () => {
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- at/count are read ONCE at effect start (the resume point); the interval owns the rest
  }, [playing, events, total]);

  const seek = useCallback(
    (next: number) => {
      setPlaying(false);
      setCount(Math.max(0, Math.min(next, total)));
    },
    [total],
  );
  const step = useCallback(
    (delta: number) => {
      setPlaying(false);
      setCount(Math.max(0, Math.min((Number.isFinite(count) ? count : total) + delta, total)));
    },
    [count, total],
  );
  const pick = useCallback((id: string) => {
    setScenarioId(id);
    setCount(Number.POSITIVE_INFINITY);
    setPlaying(false);
    setClarifyTranscript(null);
  }, []);
  /** the clarify card's submit/skip: apply the transcript and replay the
      continuation (real semantics -- a new research pass on the SAME run) */
  const answerClarify = useCallback(
    (transcript: string) => {
      if (!scenario.clarifyTail) {
        return;
      }
      setClarifyTranscript(transcript);
      setCount(scenario.events.length);
      setPlaying(true);
    },
    [scenario],
  );

  const run = core.runs[core.runs.length - 1];
  const meta: AiSourceMeta[] = useMemo(
    () =>
      core.sources.map((source) => ({
        favicon: source.favicon,
        domain: source.kind === "answer" ? (source.engines?.[0] ?? "") : source.netloc,
        kind: source.kind === "answer" ? ("answer" as const) : undefined,
        t: source.title,
        u: source.url,
      })),
    [core.sources],
  );
  const lastKind = at > 0 ? String(scenario.events[at - 1]?.e ?? "") : "—";

  if (!run) {
    return null;
  }
  return (
    // fixed-height shell at lg (the page main bounds this root): transport
    // bar on top, the steer lab pinned at the bottom as the permanent input,
    // the run section scrolling between them -- the rail's sticky constraint
    // ends at the scroller's bottom, so it never rides up.  The aside
    // override re-fits the rail to the scroller's own viewport.
    <div className="mx-auto flex w-full max-w-6xl flex-col px-4 sm:px-6 lg:h-full lg:min-h-0 lg:[&_aside]:lg:top-0 lg:[&_aside]:lg:h-[calc(100vh-24rem)]">
      <div className="sticky top-[calc(3.5rem+env(safe-area-inset-top))] z-10 -mx-4 mb-5 border-b border-line bg-bg/90 px-4 py-2.5 backdrop-blur-md sm:-mx-6 sm:px-6 lg:sticky lg:top-0 lg:shrink-0">
        {/* ONE compact row: the brand, the scenario picker (a dropdown -- the
            old 14-pill wall wrapped six lines), and the event transport */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex shrink-0 items-center gap-1.5 text-sm font-semibold text-ink">
            <FlaskConical aria-hidden="true" className="size-4 text-accent" />
            {t("ai_debug_stage")}
          </span>
          <Dropdown
            ariaLabel={t("ai_debug_stage")}
            onChange={(value) => {
              pick(value);
            }}
            options={DEBUG_SCENARIOS.map((item) => ({
              hint: item.label,
              label: item.name,
              value: item.id,
            }))}
            value={scenarioId}
            variant="boxed"
          />
          {/* the EVENT TRANSPORT: scrub the wire timeline like a video -- any
              intermediate state is a freezable QA surface */}
          <div className="ml-auto flex items-center gap-2">
            <button
              aria-label={t("ai_debug_restart")}
              className={`grid size-7 shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-surface-2/50 hover:text-ink ${playing ? "text-accent" : ""}`}
              onClick={() => {
                pick(scenario.id);
              }}
              title={t("ai_debug_restart")}
              type="button"
            >
              <RotateCcw aria-hidden="true" className="size-3.5" />
            </button>
            <button
              aria-label={t("ai_debug_step_back")}
              className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-surface-2/50 hover:text-ink"
              onClick={() => {
                step(-1);
              }}
              title={t("ai_debug_step_back")}
              type="button"
            >
              <ChevronLeft aria-hidden="true" className="size-4" />
            </button>
            <button
              aria-label={playing ? t("ai_debug_pause") : t("ai_debug_play")}
              className={cn(
                PAGER_BTN,
                "size-8 shrink-0",
                playing ? PAGER_BTN_ON : "border border-line bg-surface text-ink-2 hover:text-ink",
              )}
              onClick={() => {
                setPlaying(!playing);
              }}
              title={playing ? t("ai_debug_pause") : t("ai_debug_play")}
              type="button"
            >
              {playing ? (
                <Pause aria-hidden="true" className="size-3.5" />
              ) : (
                <Play aria-hidden="true" className="size-3.5" />
              )}
            </button>
            <button
              aria-label={t("ai_debug_step_fwd")}
              className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-surface-2/50 hover:text-ink"
              onClick={() => {
                step(1);
              }}
              title={t("ai_debug_step_fwd")}
              type="button"
            >
              <ChevronRight aria-hidden="true" className="size-4" />
            </button>
            <input
              aria-label={t("ai_debug_timeline")}
              className="zj-range min-w-0 flex-1"
              max={total}
              min={0}
              onChange={(event) => {
                seek(Number(event.target.value));
              }}
              type="range"
              value={at}
            />
            <span className="shrink-0 font-mono text-xs tabular-nums text-ink-3">
              {at}/{total} · {lastKind}
            </span>
          </div>
        </div>
      </div>
      {/* the internal scroller: the run section (and the rail with it) --
          nothing below it inside here, so the constraint never binds */}
      <div className="lg:min-h-0 lg:flex-1 lg:overflow-y-auto lg:overscroll-contain">
        <AiSearchRunSection
          isFirst
          isLast
          live={core.phase === "streaming"}
          onClearTemplate={() => Promise.resolve(true)}
          onContinue={() => {
            pick(scenario.id);
          }}
          onRegenerate={() => {
            pick(scenario.id);
          }}
          onSetShape={(shape) => {
            // the same stub for the shape segment: the flip's local mirror
            // (pending note + re-filtered list) and the direct-answer pick's
            // face flip are QA-able without a host (null = the direct pick;
            // its withdrawal is accepted on EVERY run now, so resolving ok
            // mirrors the real host on every shape too)
            void shape;
            return Promise.resolve(true);
          }}
          onSetTemplate={() => {
            // the simulator has no run host behind the pick: resolving ok
            // lets the output-structure card's picked state (preview rows + the
            // settle note) be QA'd here, where every report run's most
            // consequential control lives
            return Promise.resolve(true);
          }}
          onSubmitClarify={(text) => answerClarify(text ?? "")}
          run={run}
          sourceMeta={meta}
        />
      </div>
      <div className="lg:shrink-0 lg:pb-14 lg:pt-2">
        <SteerQueueLab />
      </div>
    </div>
  );
}

/** The AI Overview debug stage's surface (/zjsearch/debug/overview):
    the REAL OverviewCard fed by fixture raw-text streams -- the chunks
    replay exactly what the wire would stream (think markers, markdown
    answer, the trailing run-meta sentinel), the transport scrubs any
    mid-stream state, and the fixture's sources ride the card's citation
    chips.  The card's habitat is the results column, so the host keeps
    its reading measure. */
export function AiOverviewDebugStage() {
  const t = useT();
  const [scenarioId, setScenarioId] = useState(AI_OVERVIEW_SCENARIOS[0]?.id ?? "");
  const [count, setCount] = useState<number>(Number.POSITIVE_INFINITY);
  const [playing, setPlaying] = useState(false);
  const scenario: AiOverviewDebugScenario =
    AI_OVERVIEW_SCENARIOS.find((item) => item.id === scenarioId) ??
    (AI_OVERVIEW_SCENARIOS[0] as AiOverviewDebugScenario);
  const total = scenario.chunks.length;
  const at = Math.min(Number.isFinite(count) ? count : total, total);
  const text = useMemo(() => scenario.chunks.slice(0, at).join(""), [scenario, at]);
  const phase: "streaming" | "done" | "error" = at < total ? "streaming" : scenario.phase;

  // biome-ignore lint/correctness/useExhaustiveDependencies: at/count are read ONCE at effect start (the resume point); the interval owns the ticking, re-running on every tick would restart it
  useEffect(() => {
    if (!playing) {
      return;
    }
    let i = at >= total ? 0 : at;
    setCount(i);
    const timer = window.setInterval(() => {
      i += 1;
      setCount(i);
      if (i >= total) {
        window.clearInterval(timer);
        setPlaying(false);
      }
    }, 260);
    return () => {
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- at/count are read ONCE at effect start (the resume point); the interval owns the rest
  }, [playing, total]);

  const seek = (next: number): void => {
    setPlaying(false);
    setCount(Math.max(0, Math.min(next, total)));
  };
  const pick = (id: string): void => {
    setScenarioId(id);
    setCount(Number.POSITIVE_INFINITY);
    setPlaying(false);
  };

  const state = {
    phase,
    query: scenario.q,
    text,
    threadId: "",
    steps: scenario.steps ?? [],
    open: true,
    error: phase === "error" ? (scenario.error ?? "error") : null,
    start: () => {
      pick(scenario.id);
    },
    toggle: () => {},
    regenerate: () => {
      pick(scenario.id);
    },
    reset: () => {},
  };
  const lastChunk = at > 0 ? `chunk ${at}` : "—";

  return (
    <div className="mx-auto w-full max-w-3xl px-4 sm:px-6">
      <div className="sticky top-[calc(3.5rem+env(safe-area-inset-top))] z-10 -mx-4 mb-5 border-b border-line bg-bg/90 px-4 py-3 backdrop-blur-md sm:-mx-6 sm:px-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-1.5 text-sm font-semibold text-ink">
            <FlaskConical aria-hidden="true" className="size-4 text-accent" />
            {t("ai_debug_overview")}
          </span>
          {AI_OVERVIEW_SCENARIOS.map((item) => (
            <button
              aria-pressed={item.id === scenarioId}
              className={`rounded-full border px-3 py-1 text-[13px] transition-colors ${
                item.id === scenarioId
                  ? "border-accent-strong bg-accent-soft font-medium text-accent"
                  : "border-line text-ink-3 hover:text-ink"
              }`}
              key={item.id}
              onClick={() => {
                pick(item.id);
              }}
              type="button"
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="mt-2.5 flex items-center gap-2">
          <button
            aria-label={t("ai_debug_restart")}
            className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-surface-2/50 hover:text-ink"
            onClick={() => {
              pick(scenario.id);
            }}
            title={t("ai_debug_restart")}
            type="button"
          >
            <RotateCcw aria-hidden="true" className="size-3.5" />
          </button>
          <button
            aria-label={t("ai_debug_step_back")}
            className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-surface-2/50 hover:text-ink"
            onClick={() => {
              seek(at - 1);
            }}
            title={t("ai_debug_step_back")}
            type="button"
          >
            <ChevronLeft aria-hidden="true" className="size-4" />
          </button>
          <button
            aria-label={playing ? t("ai_debug_pause") : t("ai_debug_play")}
            className={cn(
              PAGER_BTN,
              "size-8 shrink-0",
              playing ? PAGER_BTN_ON : "border border-line bg-surface text-ink-2 hover:text-ink",
            )}
            onClick={() => {
              setPlaying(!playing);
            }}
            title={playing ? t("ai_debug_pause") : t("ai_debug_play")}
            type="button"
          >
            {playing ? (
              <Pause aria-hidden="true" className="size-3.5" />
            ) : (
              <Play aria-hidden="true" className="size-3.5" />
            )}
          </button>
          <button
            aria-label={t("ai_debug_step_fwd")}
            className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-surface-2/50 hover:text-ink"
            onClick={() => {
              seek(at + 1);
            }}
            title={t("ai_debug_step_fwd")}
            type="button"
          >
            <ChevronRight aria-hidden="true" className="size-4" />
          </button>
          <input
            aria-label={t("ai_debug_timeline")}
            className="zj-range min-w-0 flex-1"
            max={total}
            min={0}
            onChange={(event) => {
              seek(Number(event.target.value));
            }}
            type="range"
            value={at}
          />
          <span className="shrink-0 font-mono text-xs tabular-nums text-ink-3">
            {at}/{total} · {lastChunk}
          </span>
        </div>
      </div>
      <div className="space-y-3">
        <OverviewCard q={scenario.q} sourceMeta={scenario.sources} state={state} />
        {scenario.sources.length > 0 ? (
          <p className="text-xs text-ink-3">
            {scenario.sources.length} fixture sources riding the card's citation chips
          </p>
        ) : null}
      </div>
    </div>
  );
}
