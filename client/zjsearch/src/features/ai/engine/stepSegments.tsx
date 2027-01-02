// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Button, Collapse } from "@hezhijie0327/zjdesign";
import { type AiSourceMeta, type CitationMap, ThinkPane } from "@hezhijie0327/zjdesign/ai";
import { inlineMdHtml } from "@hezhijie0327/zjdesign/markdown";
import { META_TOGGLE } from "@hezhijie0327/zjdesign/styles";
import { Brain, Check, ChevronDown, Compass, FoldVertical, Lightbulb, LoaderCircle } from "lucide-react";
import { memo, useMemo, useState } from "react";
import { ToolRow } from "@/features/ai/engine/calls/ToolRow.tsx";
import { useThinkMarkdownProps } from "@/features/ai/engine/thinkMarkdown.ts";
import type { AiSearchCall, AiSearchRun, AiSearchSource, AiSearchStep } from "@/features/ai/engine/useAiSearch.ts";
import { useT } from "@/lib/i18n/instance.ts";

/** Collapsed run-title preview: three lines of text-3xl/leading-tight
    (30px × 1.25 ≈ 37.5px).  Matches the boot ghost's `line-clamp-3` and the
    static skeleton's `.zjs-boot-ai-title` clamp so the handover never
    shifts; deep-research briefs pasted as prompts read as a preview +
    expand chip instead of wall-to-wall 30px text. */

const CallRow = memo(function CallRow({
  call,
  sources,
  stepEntry,
  stepRound,
  agent,
  onCite,
}: {
  call: AiSearchCall;
  sources: AiSearchSource[];
  stepEntry: number | undefined;
  stepRound: number;
  agent: string | undefined;
  onCite?: (n: number) => void;
}) {
  // KNOWN [n]s a call names resolve into the row's results: a re-search
  // whose hits were all already-numbered emits no new sources (its dupes
  // ARE its results), and an evaluate call points at gathered sources by
  // number (the by-reference lane: the row shows what was judged)
  const results = useMemo(
    () =>
      sources.filter((source) =>
        // the AUTHORITATIVE lanes (a plugin's instant answer / an
        // engine's entity infobox) render as the row's ANSWER BOX above
        // -- never as result cards in the strip, which would duplicate
        // the same fact as a fake page card
        source.kind
          ? false
          : // PRIMARY: the producing batch's turn -- but the first
            // delegation pass's child turns share the lead's entry-id
            // numbers, so the agent key discriminates alongside (this
            // step's agent: undefined = lead), and ONE batch may settle
            // SEVERAL calls (a multi-search round, calculate beside
            // search_web) -- without the callId every row in the batch
            // joined the whole batch's sources and rendered the same
            // strip.  FALLBACK: the (agent, round, callId) triple for
            // replays whose sources predate the turn stamp
            source.turn !== undefined
            ? source.turn === stepEntry && (source.agent ?? "lead") === (agent ?? "lead") && source.callId === call.id
            : (source.agent ?? "lead") === (agent ?? "lead") && source.round === stepRound && source.callId === call.id,
      ),
    [sources, stepEntry, stepRound, agent, call.id],
  );
  const merged = useMemo(() => {
    const named = [...(call.dupes ?? []), ...(call.refs ?? [])]
      .map((n) => sources.find((source) => source.n === n))
      .filter((source): source is AiSearchSource => Boolean(source))
      .filter((dup) => !results.some((result) => result.n === dup.n));
    return [...results, ...named];
  }, [call.dupes, call.refs, sources, results]);
  return <ToolRow call={call} onCite={onCite} results={merged} />;
});

/** The living task list (the update_plan tool maintains it): a STATUS-ONLY
    card -- one colored mark per state (pending dot, active ping, done
    check, uncovered warning), a done/total counter in the header.  How
    each subtask was researched is the research process timeline's job;
    this card never expands. */

function ThinkSegment({
  step,
  open,
  live,
  sourceMeta,
  citationMap,
  onCite,
}: {
  step: Extract<AiSearchStep, { kind: "think" }>;
  open: boolean;
  /** true while this segment's think stream is still growing */
  live: boolean;
  sourceMeta: AiSourceMeta[];
  citationMap: CitationMap;
  onCite?: (n: number) => void;
}) {
  const t = useT();
  const [forced, setForced] = useState<boolean | null>(null);
  const expanded = forced ?? open;
  const markdownProps = useThinkMarkdownProps(sourceMeta, citationMap, onCite);
  return (
    <div className="animate-fade-in">
      <Button
        aria-expanded={expanded}
        className={`${META_TOGGLE} text-xs`}
        onClick={() => {
          setForced(!expanded);
        }}
        type="button"
        variant="bare"
      >
        <Brain aria-hidden="true" className="size-3 shrink-0" />
        {t("ai_thinking")}
        <ChevronDown aria-hidden="true" className={`size-3 transition-transform ${expanded ? "rotate-180" : ""}`} />
      </Button>
      <Collapse className={expanded ? "mt-1" : ""} open={expanded}>
        <ThinkPane active={live && expanded} {...markdownProps} text={step.text} />
      </Collapse>
    </div>
  );
}

/** The SUBAGENT row: folded to ONE line (title + live meta), the
    mini-timeline (the delegation header + the child's own think/call
    stream) opens on click -- the read-row fold doctrine, one level
    deeper.  The expanded pane sits on the machine-voice ground; the
    digest arrives as the delegation call's own tool result beside it. */
function SubSegment({
  index,
  run,
  step,
  streaming,
  sourceMeta,
  citationMap,
  onCite,
}: {
  index: number;
  run: AiSearchRun;
  step: Extract<AiSearchStep, { kind: "sub" }>;
  streaming: boolean;
  sourceMeta: AiSourceMeta[];
  citationMap: CitationMap;
  onCite?: (n: number) => void;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const live = streaming && step.status === "active";
  const okCalls = step.inner.reduce(
    (acc, inner) => acc + (inner.kind === "calls" ? inner.calls.filter((call) => call.status === "ok").length : 0),
    0,
  );
  return (
    <div className={index > 0 ? "mt-2" : ""}>
      <Button
        aria-expanded={open}
        className="flex w-full items-center gap-1.5 rounded-lg px-1 py-1 text-start transition-colors hover:bg-surface-2/50"
        onClick={() => {
          setOpen(!open);
        }}
        type="button"
        variant="bare"
      >
        {live ? (
          <LoaderCircle aria-hidden="true" className="size-3.5 shrink-0 animate-spin text-accent" />
        ) : (
          <span className="grid size-3.5 shrink-0 place-items-center">
            <Check aria-hidden="true" className="size-3 text-ok" />
          </span>
        )}
        <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-ink-2" dir="auto">
          {step.title || step.objective.slice(0, 48)}
        </span>
        <span className="shrink-0 text-xs tabular-nums text-ink-3">
          {live ? t("ai_sub_running") : t("ai_sub_done", { n: String(okCalls) })}
        </span>
        <ChevronDown
          aria-hidden="true"
          className={`size-3.5 shrink-0 text-ink-3 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </Button>
      <Collapse className={open ? "mt-1" : ""} open={open}>
        <div className="ms-4 rounded-lg border border-line/70 bg-surface-2/30 p-2">
          {step.objective ? (
            <p className="px-1 pb-1 text-xs leading-relaxed text-ink-3" dir="auto">
              <span className="font-medium text-ink-2">{t("ai_sub_brief")}:</span> {step.objective}
            </p>
          ) : null}
          {step.inner.map((inner, innerIdx) => (
            <StepSegment
              agent={step.agent}
              citationMap={citationMap}
              index={innerIdx}
              isLast={innerIdx === step.inner.length - 1}
              key={`${inner.kind}-${innerIdx}`}
              onCite={onCite}
              run={run}
              sourceMeta={sourceMeta}
              step={inner}
              streaming={live}
            />
          ))}
          {!step.inner.length ? <p className="px-1 py-1 text-xs text-ink-3">{t("ai_search_thinking_plan")}</p> : null}
        </div>
      </Collapse>
    </div>
  );
}

/** The compaction separator: the moment the research context shed its
    weight (micro: old page bodies cleared; auto/reactive: summarized +
    state re-injected).  A summary-generating compaction carries the
    generated digest, so the line turns into a toggle that opens the
    summary text under it (a micro pass has no summary -- plain line). */
function CompactSegment({
  index,
  step,
  sourceMeta,
  citationMap,
  onCite,
}: {
  index: number;
  step: Extract<AiSearchStep, { kind: "compact" }>;
  sourceMeta: AiSourceMeta[];
  citationMap: CitationMap;
  onCite?: (n: number) => void;
}) {
  const t = useT();
  const markdownProps = useThinkMarkdownProps(sourceMeta, citationMap, onCite);
  const [open, setOpen] = useState(false);
  const label =
    step.trigger === "micro"
      ? t("ai_compact_micro_line", { pre: String(step.pre), post: String(step.post) })
      : t("ai_compact_line", {
          pre: String(step.pre),
          post: String(step.post),
          rounds: String(step.summarized),
        });
  const summary = String(step.summary ?? "").trim();
  if (!summary) {
    return (
      <div className={`flex items-center gap-1.5 px-1 ${index > 0 ? "mt-1.5" : ""}`}>
        <FoldVertical aria-hidden="true" className="size-3 shrink-0 text-ink-3" />
        <span aria-hidden="true" className="h-px min-w-4 flex-1 bg-line/60" />
        <p className="py-0.5 text-xs text-ink-3" dir="auto">
          {label}
        </p>
      </div>
    );
  }
  return (
    <div className={index > 0 ? "mt-1.5" : ""}>
      <Button
        aria-expanded={open}
        className="group flex w-full items-center gap-1.5 px-1 py-0.5 text-start"
        onClick={() => {
          setOpen(!open);
        }}
        title={t("ai_compact_summary")}
        type="button"
        variant="bare"
      >
        <FoldVertical aria-hidden="true" className="size-3 shrink-0 text-ink-3" />
        <span aria-hidden="true" className="h-px min-w-4 flex-1 bg-line/60" />
        <span className="text-xs text-ink-3 transition-colors group-hover:text-ink" dir="auto">
          {label}
        </span>
        <ChevronDown
          aria-hidden="true"
          className={`size-3 shrink-0 text-ink-3 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </Button>
      <Collapse className={open ? "mt-1" : ""} open={open}>
        <ThinkPane active={false} {...markdownProps} text={summary} />
      </Collapse>
    </div>
  );
}

export function StepSegment({
  index,
  run,
  step,
  streaming,
  isLast,
  agent,
  sourceMeta,
  citationMap,
  onCite,
}: {
  index: number;
  run: AiSearchRun;
  step: AiSearchStep;
  streaming: boolean;
  sourceMeta: AiSourceMeta[];
  citationMap: CitationMap;
  onCite?: (n: number) => void;
  /** the LAST segment of the enclosing list -- the live think pane's
      auto-open.  Top-level callers compare against run.steps; a sub
      row's callers MUST compare against the CHILD's inner list (the
      lead's step count says nothing about the child stream) */
  isLast?: boolean;
  /** the enclosing sub row's agent key (top-level steps omit it) -- the
      result-strip join resolves the row's OWN agent's registry slice */
  agent?: string;
}) {
  const t = useT();
  if (step.kind === "think") {
    const liveThink = streaming && (isLast ?? index === run.steps.length - 1);
    return (
      <div className={index > 0 ? "mt-2" : ""}>
        <ThinkSegment
          citationMap={citationMap}
          live={liveThink}
          // ONLY the LIVE segment opens by default (the reasoning you are
          // watching); every other segment -- earlier rounds AND the whole
          // run once settled -- stays folded behind its one-click toggle
          // (a dozen open think panes read as a wall of machine voice)
          onCite={onCite}
          open={liveThink}
          sourceMeta={sourceMeta}
          step={step}
        />
      </div>
    );
  }
  if (step.kind === "clarify") {
    // the confirmed direction OPENS the process record: the questions the
    // clarify gate asked and the answers that steered the research --
    // parsed from the same "1. Question<sep>Answer" lines the rail segment
    // shows (how this report's direction was decided)
    return (
      <div className={`flex items-start gap-1.5 px-1 ${index > 0 ? "mt-1.5" : ""}`}>
        <Compass aria-hidden="true" className="mt-1 size-3 shrink-0 text-ink-3" />
        <div className="min-w-0 flex-1 py-0.5">
          <p className="text-[13px] font-medium text-ink-2">{t("ai_clarify_summary")}</p>
          <ul className="mt-0.5 space-y-0.5">
            {step.pairs.map((pair, pi) => (
              <li className="text-xs leading-relaxed text-ink-2" dir="auto" key={pi}>
                <span className="text-ink-3">
                  {pair.q}
                  {t("ai_clarify_pair_sep")}
                </span>
                {pair.a}
              </li>
            ))}
          </ul>
        </div>
      </div>
    );
  }
  if (step.kind === "steer") {
    // the user's live course correction: a quote line in the record (WHERE
    // the run changed direction and why); a discarded steer (the write
    // phase had closed the guide lane) reads dimmed with the undelivered mark
    return (
      <div className={`flex items-start gap-1.5 px-1 ${index > 0 ? "mt-1.5" : ""}`}>
        <Compass
          aria-hidden="true"
          className={`mt-1 size-3 shrink-0 ${step.status === "discarded" ? "text-ink-3/50" : "text-accent"}`}
        />
        <p
          className={`py-0.5 text-[13px] leading-relaxed ${
            step.status === "discarded" ? "text-ink-3 line-through decoration-ink-3/40" : "font-medium text-ink-2"
          }`}
          dir="auto"
        >
          {step.text}
          {step.status === "discarded" ? (
            <span className="ms-1.5 text-xs text-ink-3 no-underline">{t("ai_steer_undelivered")}</span>
          ) : null}
        </p>
      </div>
    );
  }
  if (step.kind === "compact") {
    return (
      <CompactSegment citationMap={citationMap} index={index} onCite={onCite} sourceMeta={sourceMeta} step={step} />
    );
  }
  if (step.kind === "sub") {
    return (
      <SubSegment
        citationMap={citationMap}
        index={index}
        onCite={onCite}
        run={run}
        sourceMeta={sourceMeta}
        step={step}
        streaming={streaming}
      />
    );
  }
  if (step.kind === "intent") {
    return (
      <div className={`flex items-start gap-1.5 px-1 ${index > 0 ? "mt-1.5" : ""}`}>
        <Lightbulb aria-hidden="true" className="mt-1 size-3 shrink-0 text-ink-3" />
        <p
          className="py-0.5 text-[13px] leading-relaxed text-ink-2"
          dangerouslySetInnerHTML={{ __html: inlineMdHtml(step.text) }}
          dir="auto"
        />
      </div>
    );
  }
  return (
    <div className={`flex flex-col gap-0.5 ${index > 0 ? "mt-1.5" : ""}`}>
      {step.calls.map((call) => (
        <CallRow
          agent={agent}
          call={call}
          key={`${step.round}-${call.id}`}
          onCite={onCite}
          sources={run.sources}
          stepEntry={step.entry}
          stepRound={step.round}
        />
      ))}
    </div>
  );
}

/** Live research duration ("researched X s" while running, "researched X s"
    settled): ticks once a second off the run's own clock -- the honest
    substitute for the removed time budgets (the stop button is the
    control, the elapsed time is the visibility). */
