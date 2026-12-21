// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { ClampReveal, Collapse, formatDuration, RunHeader } from "@hezhijie0327/zjdesign";
import type { AiSourceMeta, AiTranslate } from "@hezhijie0327/zjdesign/ai";
import {
  AiRunFooter,
  AiSearchSources,
  AiSearchSourcesSkeleton,
  AnswerToc,
  applyLocalCiteNumbers,
  BrowserMirrorSection,
  buildAnswerMarkdown,
  buildCitationMap,
  buildReportMarkdown,
  ClarifyArchiveCard,
  ClarifyGate,
  citedSourceNumbers,
  citedSourceRows,
  citeToLinks,
  DecisionsCard,
  DeckView,
  DocumentView,
  FindingsCard,
  GapsCard,
  haltText,
  MarkdownAnswer,
  PhaseStrip,
  TaskCard,
  ThinkScroll,
  useCopyToast,
} from "@hezhijie0327/zjdesign/ai";
import { animateScroll, scrollIntoViewAnimated, useExitPresence, useImgFallback } from "@hezhijie0327/zjdesign/hooks";
import { inlineMdHtml } from "@hezhijie0327/zjdesign/markdown";
import { LightboxViewer } from "@hezhijie0327/zjdesign/media";
import { Tape } from "@hezhijie0327/zjdesign/paper";
import { printDocument } from "@hezhijie0327/zjdesign/print";
import {
  CHIP_ACCENT,
  CHIP_BTN,
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
  CHIP_OUTLINE_SM,
  CHIP_OUTLINE_SM_IDLE,
  cn,
  META_TOGGLE,
  SCROLLBAR_NONE,
  STATUS_CHIP,
} from "@hezhijie0327/zjdesign/styles";
import {
  Brain,
  ChevronDown,
  CircleStop,
  Copy,
  CornerDownRight,
  Gauge,
  LayoutGrid,
  ListEnd,
  LoaderCircle,
  Paperclip,
  PenLine,
  Play,
  Printer,
  RefreshCw,
  Repeat2,
  Share2,
  Sparkles,
  Telescope,
  Waypoints,
  Zap,
} from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AttachmentPreview } from "@/features/ai/engine/AttachmentPreview.tsx";
import { centerScrollTop, flashCard } from "@/features/ai/engine/citationFlash.ts";
/** Collapsed run-title preview: three lines of text-3xl/leading-tight
    (30px × 1.25 ≈ 37.5px).  Matches the boot ghost's `line-clamp-3` and the
    static skeleton's `.zjs-boot-ai-title` clamp so the handover never
    shifts; deep-research briefs pasted as prompts read as a preview +
    expand chip instead of wall-to-wall 30px text. */
import type { ReportTemplate, TemplateShape } from "@/features/ai/engine/reportTemplates.ts";
import { StepSegment } from "@/features/ai/engine/stepSegments.tsx";
import {
  ActiveStructureCard,
  OutputStructureCard,
  RunDeleteButton,
  StructureIdentityCard,
} from "@/features/ai/engine/structureCards.tsx";
import type { AiControlState, AiSearchCall, AiSearchRun } from "@/features/ai/engine/useAiSearch.ts";
import { useT } from "@/lib/i18n/instance.ts";

const RUN_TITLE_PREVIEW_PX = 113;

/**
 * One threaded Q&A section of the AI Search page: the question as a
 * heading, the collapsible Research box (the CHRONOLOGICAL step timeline
 * -- collapsible think segment, lightbulb-marked conclusion line, and
 * EXPANDABLE tool-call rows: a settled row with results opens a swipe
 * strip of that search's result cards), then the ANSWER+TWO-COLUMN body:
 * the flowing cited synthesis (with inline image groups) and the run's
 * Related questions keep the reading measure on the left while the run's
 * own source cards ride a sticky right rail from lg (stacked below on
 * narrow screens).  The FIRST section of the thread carries the large
 * page title; follow-up sections lead with a smaller heading behind a
 * thread divider.
 */

/** One tool-call row: status + query/url + result/char count, EXPANDABLE --
    a search row reveals its raw arguments (debug: exactly what the model
    passed) plus its result cards, a page read reveals the READING PANE
    (the crawled content itself).  The per-tool rows live in `calls/`;
    this is only the tool → row dispatch (an unknown tool falls through to
    the search-shaped row).  Memoized with the per-call merge INSIDE: the
    per-delta re-render of the steps tree re-invokes this map for every
    row, and the merge must not hand ToolRow a fresh array each time (a
    fresh `results` would defeat ToolRow's memo -- the write turn's
    per-token deltas would re-render every settled row, the audit
    round's hot-tree finding, 2026-11). */

function ElapsedTimer({ startedAt, endedAt }: { startedAt: number; endedAt: number | null }) {
  const t = useT();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (endedAt !== null) {
      return;
    }
    const timer = window.setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      window.clearInterval(timer);
    };
  }, [endedAt]);
  const label = t("ai_elapsed_prefix", { time: formatDuration((endedAt ?? now) - startedAt) });
  return <span className="ms-auto shrink-0 tabular-nums text-xs text-ink-3">{label}</span>;
}

/** The clarify gate's question card: the run waits for the user's
    direction -- chips pick the options, one free-text line adds nuance,
    and the skip link researches without answers. */

function AiSearchRunSectionImpl({
  run,
  isFirst,
  isLast,
  live,
  sourceMeta,
  onCite,
  onRegenerate,
  onContinue,
  onFallback,
  onRelated,
  onGapsFollowup,
  onStop,
  onWrap,
  onSetTemplate,
  onClearTemplate,
  onSetShape,
  onDeleteRun,
  onSubmitClarify,
  onShare,
  pendingControl,
  locateRequest,
}: {
  run: AiSearchRun;
  isFirst: boolean;
  isLast: boolean;
  /** true while THIS run is the one streaming */
  live: boolean;
  /** server-pending controls restored after a reload (structure pick) */
  pendingControl?: AiControlState | null;
  /** a citation chip from ANOTHER run in the thread (the global registry
      numbers sources across runs): this run owns the card, so the host
      routes the locate here -- same expand + center + flash as a chip */
  locateRequest?: { n: number; seq: number } | null;
  /** citation-chip meta: the thread's sources up to and including this run */
  sourceMeta: AiSourceMeta[];
  onCite?: (index: number) => void;
  onRegenerate?: () => void;
  /** continue an INTERRUPTED research IN PLACE (the failed box's primary
      action when research gathered material -- the same run's stored
      conversation replays as the request's context) */
  onContinue?: () => void;
  onFallback?: () => void;
  /** a Related question was picked: start a follow-up run */
  onRelated?: (question: string) => void;
  /** the open-questions card's continue-research action: launch a follow-up run on this
      run's open gaps (the host composes the message) */
  onGapsFollowup?: (gaps: { q: string }[]) => void;
  onStop?: () => void;
  /** the report rail's output-structure control (research phase only) */
  onSetTemplate?: (template: ReportTemplate) => Promise<boolean>;
  /** withdraw a previously-picked template (the picker's free options) */
  onClearTemplate?: () => Promise<boolean>;
  /** the report rail's shape flip (report | deck | null = the
      direct-answer pick, research phase only): the server pairs the
      pending write-boundary shape with a canonical steer notice that
      adapts the researcher's remaining rounds; null withdraws every
      pending deliverable signal (a route-outline run rejects it) */
  onSetShape?: (shape: TemplateShape | null) => Promise<boolean>;
  /** delete THIS run (storage + timeline fold) -- settled runs only */
  onDeleteRun?: (runNo: number) => void;
  /** Wrap-up: the run finishes its round and the writer answers from the
      material gathered (the graceful end beside the hard stop) */
  onWrap?: () => void;
  /** the awaiting run's clarify card was answered (null = skipped) */
  onSubmitClarify?: (text: string | null) => void;
  /** open the share dialog (the whole thread's public read-only link):
      the share capability gates the prop -- the last run's [retry|copy|
      print|share] footer row renders the chip only when it exists */
  onShare?: () => void;
}) {
  const t = useT();
  const copyToast = useCopyToast();
  const [researchForced, setResearchForced] = useState<boolean | null>(null);
  // the writer's reasoning toggle (the OverviewCard pattern): the think
  // block stays ABOVE the answer for the run's whole life -- expanded
  // while the think streams, folded once the answer takes over, still
  // re-openable after the settle (never folded back into the research
  // record); the manual override wins over the auto behaviour, and a
  // re-run drops it so the new think follows the auto pattern again
  const [writeThinkForced, setWriteThinkForced] = useState<boolean | null>(null);
  // the citation-locate flow: an [n] click (answer chip, gallery tile,
  // findings-fact chip) EXPANDS the sources cap and forces the card past
  // the list's filter, then scrolls the target source card into view
  // inside the rail's own scroll and flashes it -- the cap and the filter
  // must never eat a citation
  const [locate, setLocate] = useState<{ n: number; seq: number } | null>(null);
  const [sourcesExpanded, setSourcesExpanded] = useState(false);
  const [findingsExpanded, setFindingsExpanded] = useState(false);
  const [gapsExpanded, setGapsExpanded] = useState(false);
  const locateSeq = useRef(0);
  /** the attached image being viewed fullscreen (index into run.attachments) */
  const [viewAttachment, setViewAttachment] = useState<number | null>(null);
  /** the attached DOCUMENT being previewed (index into run.attachments) */
  const [viewFile, setViewFile] = useState<number | null>(null);
  // the exit-presence window: a dismissal plays the preview's fade-out
  // instead of snapping it out of the DOM (the lightbox contract)
  const { render: previewMounted, closing: previewClosing } = useExitPresence(viewFile !== null, 160);
  /** the rendered answer document (the 🖨 print action's clone source) */
  const answerBodyRef = useRef<HTMLDivElement | null>(null);
  // THE RUN PAGE SPEAKS GLOBAL: the rail's #n source cards sit right
  // beside the answer document, so body chips render the run's registry
  // numbers 1:1 -- an IDENTITY map over the known sources (phantom [n]s
  // stay unlinked verbatim; a chip's number IS the rail card's number).
  // The document-local [1..N] first-citation renumbering stays with the
  // SELF-CONTAINED surfaces (knowledge inspector, markdown exports).
  const citationMap = useMemo(() => {
    const knownNs = new Set(sourceMeta.map((source) => source.n).filter((n): n is number => Number.isInteger(n)));
    // possibly EMPTY == the old undefined: citeToLinks renders the same
    // verbatim global chips, citedSourceRows just yields no rows
    const map = new Map<number, number>();
    for (const n of [...knownNs].sort((a, b) => a - b)) {
      map.set(n, n);
    }
    return map;
  }, [sourceMeta]);
  const handleCite = (n: number) => {
    // a cited [n] this run never gathered (a past-research recall, a
    // previous run's numbering) has no rail card -- the page-level
    // handler takes it (opens the recalled page)
    if (!run.sources.some((source) => source.n === n)) {
      onCite?.(n);
      return;
    }
    locateSeq.current += 1;
    setLocate({ n, seq: locateSeq.current });
    // ONLY the sources list opens -- its [n] cards are the locate target.
    // The findings and gaps caps used to open with it: both sit ABOVE the
    // sources in the rail, so their reveal shifted the very card the scroll
    // was measured against (and a plan chip unfolding twenty facts reads as
    // a glitch); their own chips stay the only way to open them
    setSourcesExpanded(true);
  };
  // the cross-run citation locate: the host forwards a chip whose n lives
  // in THIS run's rail (a later run's answer citing an earlier source);
  // the same cap expansion + locate flow as an in-run chip click
  useEffect(() => {
    if (!locateRequest) {
      return;
    }
    setSourcesExpanded(true);
    setLocate({ n: locateRequest.n, seq: locateRequest.seq });
  }, [locateRequest]);
  useEffect(() => {
    if (!locate) {
      return;
    }
    // setTimeout, not rAF: the expansion must mount the card first, and a
    // jammed/starved compositor (occluded tab, in-app webview) never fires
    // rAF -- a timer always does (clamped, but it fires).  The scroll goes
    // through the rail's own scrollTop; the page scroll is the fallback.
    //
    // TIMED PASSES, not a single shot: the sources list is a CapList whose
    // expansion runs through Collapse (0fr -> 1fr over dur-base, after the
    // 120ms rAF-fallback gate) -- at 60ms the card's geometry is still
    // mid-expand, so a card past the cap would be measured short.  The early
    // pass gives instant feedback; the later passes re-center as the layout
    // settles.
    const passes: Array<{ delay: number; flash: boolean }> = [
      { delay: 60, flash: true },
      { delay: 220, flash: false },
      { delay: 450, flash: false },
      { delay: 750, flash: false },
    ];
    const aim = (flash: boolean) => {
      const root = document.getElementById(`ai-run-${run.runNo}`);
      const card = root?.querySelector<HTMLElement>(`[data-ai-n="${locate.n}"]`);
      // the rail's SCROLL container is the inner [data-ai-rail] flex column:
      // the <aside> itself is the lg:h-0 sticky wrapper since the pinned-rail
      // TOC commit, so scrolling it was a no-op
      const rail = root?.querySelector<HTMLElement>("[data-ai-rail]");
      if (!card) {
        return;
      }
      const target = centerScrollTop(rail, card);
      if (target !== null) {
        animateScroll(rail as HTMLElement, { top: target });
      } else {
        scrollIntoViewAnimated(card, "center");
      }
      if (flash) {
        flashCard(card);
      }
    };
    const timers = passes.map(({ delay, flash }) => window.setTimeout(() => aim(flash), delay));
    return () => {
      for (const timer of timers) {
        window.clearTimeout(timer);
      }
    };
  }, [locate, run.runNo]);
  const streaming = run.status === "streaming" && live;
  // a re-run reuses this section: drop the manual fold so the new think
  // follows the auto behaviour again (the OverviewCard reset pattern)
  useEffect(() => {
    if (streaming) {
      setWriteThinkForced(null);
    }
  }, [streaming]);
  // the sources the ANSWER actually cites wear the same dashed frame the
  // AI Overview draws on the classic page (data-ai-cited in base.css)
  const citedSet = useMemo(() => new Set(citedSourceNumbers(run.answer)), [run.answer]);
  // THE ANSWER LANES' STRUCTURED PAYLOADS: a direct-answer source card
  // draws the SAME panel the search row shows -- every value included --
  // joined back through the call's direct_answers[slot] so the payload
  // rides the wire once (the settlement), never duplicated per source
  const answerPanels = useMemo(() => {
    const panels = new Map<number, { kind?: string; text: string; data?: Record<string, unknown> }>();
    if (!run.sources.some((source) => source.kind === "answer")) {
      return panels;
    }
    const calls: Array<{ call: AiSearchCall; entry?: number; round: number }> = [];
    for (const step of run.steps) {
      if (step.kind === "calls") {
        for (const call of step.calls) {
          calls.push({ call, entry: step.entry, round: step.round });
        }
      } else if (step.kind === "sub") {
        for (const inner of step.inner) {
          if (inner.kind === "calls") {
            for (const call of inner.calls) {
              calls.push({ call, entry: inner.entry, round: inner.round });
            }
          }
        }
      }
    }
    for (const source of run.sources) {
      if (source.kind !== "answer" || typeof source.slot !== "number") {
        continue;
      }
      const hit =
        calls.find(
          ({ call, entry, round }) =>
            call.id === source.callId && (source.turn !== undefined ? entry === source.turn : round === source.round),
        ) ?? calls.find(({ call }) => call.id === source.callId);
      const answer = hit?.call.direct_answers?.[source.slot];
      if (answer) {
        panels.set(source.n, { kind: answer.kind, text: answer.text, data: answer.data });
      }
    }
    return panels;
  }, [run.sources, run.steps]);
  const totalCalls = run.steps.reduce((sum, step) => sum + (step.kind === "calls" ? step.calls.length : 0), 0);
  // the round counter (round N): the executed steps' count -- while a
  // round streams, its calls step already exists, so N names the round
  // in flight
  const roundCount = run.steps.filter((step) => step.kind === "calls").length;
  // the process timeline is the record of how the report was made: OPEN
  // through the research phase, FOLDED the moment the writer takes over
  // (the phase(write) flip -- the answer/report becomes the focus, the
  // record is one click away) -- an explicit user toggle always wins
  const researchOpen =
    researchForced ??
    ((streaming && run.answer === "" && run.stage !== "write" && !run.direct) ||
      (run.status === "awaiting" && run.ask !== null));
  // the WRITE phase's reasoning: with the research box folded, the writer's
  // think stream would flow into an invisible pane and the run reads as
  // frozen ("nothing is moving").  Keyed on the write turn's OPEN, not
  // the phase event: the wire can deliver either first, and the
  // direct/wrap paths skip the phase spine entirely.  The writer's thinks
  // are every think step AFTER the last research calls step (a round is
  // think→calls; what follows the final settle is the write turn's --
  // reports may reopen entries per section, so the steps JOIN).
  // writeThinkFrom is that boundary: everything at/after it is the write
  // turn's material.  The write OPEN event stamps its entry id (writeEntry)
  // -- the exact first step the writer owns, so a reattach mid-write (the
  // open event never re-fires) still splits at the right place; the
  // legacy last-calls fallback covers replays predating the stamp.
  const writeThinkFrom = (() => {
    if (run.writeEntry !== undefined) {
      const index = run.steps.findIndex((step) => "entry" in step && step.entry === run.writeEntry);
      if (index >= 0) {
        return index;
      }
    }
    if (!run.wrappingUp) {
      return run.steps.length;
    }
    let lastCalls = -1;
    run.steps.forEach((step, index) => {
      if (step.kind === "calls") {
        lastCalls = index;
      }
    });
    return lastCalls + 1;
  })();
  const writeThinkText = run.steps
    .slice(writeThinkFrom)
    .filter((step) => step.kind === "think")
    .map((step) => step.text)
    .join("\n\n");
  // the process record renders the RESEARCH turns only: the write turn's
  // think steps live in the standalone thinking toggle below (the
  // machine-voice content never folds back into the research-process
  // record) -- left in, an expanded process box shows the SAME text
  // twice, once per surface.
  const researchSteps = run.steps.filter((step, index) => !(index >= writeThinkFrom && step.kind === "think"));
  // expanded while the think streams, folded once the answer starts
  // arriving, re-openable after the settle (the toggle never leaves).
  // The outline shapes show it only SETTLED: while a report/deck writes,
  // the document itself is the progress surface and an expanded think
  // pane above it would fight it for the column.
  const writeThinkVisible = run.wrappingUp && writeThinkText.trim() !== "" && (!run.outline || !streaming);
  const writeThinkOpen = writeThinkForced ?? (streaming && !run.answer);
  // a settled run without an answer is a FAILURE the user must see (the
  // writer can degrade to an empty/fence-only stream after a full
  // research phase -- silent nothing reads as a hung page), EXCEPT when
  // the user's own stop button cut the run
  const failed = run.status === "error" || (run.status === "done" && !run.stopped && !run.answer.trim());
  const awaiting = run.status === "awaiting" && run.ask !== null;

  // the run's research-mode chip: the composer's depth choice, always
  // visible on the run (the phase strip shows WHERE, this shows HOW deep)
  // the mode chip's icon + label: the depth dropdown's own vocabulary
  const ModeGlyph =
    run.mode === "speed" ? Zap : run.mode === "balanced" ? Gauge : run.mode === "overview" ? Sparkles : Telescope;
  const modeLabel = t(
    run.mode === "speed"
      ? "mode_speed"
      : run.mode === "balanced"
        ? "mode_balanced"
        : run.mode === "overview"
          ? "mode_overview"
          : "mode_deep",
  );
  // this run's follow-up suggestions, rendered TWICE by breakpoint: inside
  // the column at lg -- its height extends the rail's sticky constraint
  // (a block hanging after the row would push the pinned rail up through
  // the page's last viewport, see the last-run column runway) -- and after
  // the row below lg, keeping the stacked order answer → actions → sources
  // → related unchanged
  const relatedBlock =
    run.related.length > 0 && onRelated ? (
      <section aria-label={t("related")}>
        {/* the shared module header (RunHeader): icon 4.5 + text-base
            semibold, the same voice as every rail card */}
        <RunHeader icon={Repeat2} title={t("related")} />
        <div className="mt-3">
          {run.related.map((question, i) => (
            <div key={i}>
              <div className="h-px bg-line" />
              <button
                className="group flex w-full items-center justify-between gap-3 py-2 text-left"
                onClick={() => {
                  onRelated?.(question);
                }}
                type="button"
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <CornerDownRight
                    aria-hidden="true"
                    className="size-3.5 shrink-0 text-ink-3 transition-colors group-hover:text-accent"
                  />
                  <span className="text-control leading-relaxed text-ink-2 transition-colors group-hover:text-accent">
                    {question}
                  </span>
                </span>
              </button>
            </div>
          ))}
        </div>
      </section>
    ) : null;
  return (
    <section
      aria-busy={streaming}
      aria-label={run.q}
      className={`animate-fade-up ${isFirst ? "" : "border-t border-line pt-8"}`}
      id={`ai-run-${run.runNo}`}
    >
      {/* the run's TWO-COLUMN workspace starts at the title: the rail's
          sticky containing block reaches the run's top, so a full-height
          rail starts with the heading instead of overflowing the viewport
          bottom by the heading's offset. */}
      <div className="relative lg:flex lg:items-start lg:justify-between lg:gap-8">
        <div className="min-w-0 flex-1 space-y-5 lg:max-w-3xl">
          {/* data-ai-run-head is the sub-topic jump's anchor (the library's
              #run-N lands here): anchoring on the section itself would
              leave its border-t + pt-8 -- and the PREVIOUS run's tail --
              visible above the heading */}
          <div className="group/run flex items-start justify-between gap-3" data-ai-run-head="">
            {/* the question heading -- text-3xl, the takeover page's run title
            tier (ResultsPage h1 + the boot ghost mirror it at 3xl) -- with
            the run's RESEARCH MODE beside it (the composer's depth choice:
            speed/balanced/deep; a report/deck birth reads as its deep
            tier) so the current mode is always visible on the run.
            ClampReveal caps it at three lines: a pasted multi-KB brief
            must not wall the whole page behind its own title. */}
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <div className="min-w-0 flex-1">
                <ClampReveal
                  buttonClassName="-ms-1 mt-1 inline-flex min-h-6 items-center gap-1 px-2 text-xs text-ink-3 transition-colors hover:text-ink"
                  previewPx={RUN_TITLE_PREVIEW_PX}
                  scrimClassName="from-bg"
                >
                  <h2
                    className="break-words font-medium leading-tight text-ink text-3xl"
                    dangerouslySetInnerHTML={{ __html: inlineMdHtml(run.q) }}
                    dir="auto"
                  />
                </ClampReveal>
              </div>
              {run.mode ? (
                <span
                  className={cn(CHIP_OUTLINE_SM, CHIP_OUTLINE_SM_IDLE, "shrink-0 px-2")}
                  title={t(
                    run.mode === "speed"
                      ? "mode_speed_desc"
                      : run.mode === "balanced"
                        ? "mode_balanced_desc"
                        : "mode_deep_desc",
                  )}
                >
                  <ModeGlyph aria-hidden="true" className="size-3" />
                  {modeLabel}
                </span>
              ) : null}
            </div>
            {/* the ROOT run anchors the thread (every later run is its
            sub-topic) -- it is not deletable; killing the whole thread is
            the knowledge directory's delete */}
            {onDeleteRun && !streaming && !isFirst ? (
              <RunDeleteButton onConfirm={() => onDeleteRun(run.runNo)} />
            ) : null}
          </div>

          {/* the run's macro-stage spine: the RUN's own line under the title --
          it covers write/verify which live outside the research box, so it
          must not read as part of the collapsible */}
          <PhaseStrip
            stage={run.stage}
            state={
              run.status === "streaming"
                ? "streaming"
                : run.status === "awaiting"
                  ? "awaiting"
                  : run.stopped
                    ? "stopped"
                    : failed
                      ? "error"
                      : "done"
            }
          />

          {/* the clarify modal floats OVER the page -- PORTALed to the body:
          the run section's animate-fade-up leaves a residual transform and
          a fixed child of a transformed ancestor positions (and clips)
          against THAT box, not the viewport.  FULL dialog contract: the
          run blocks on these questions, so focus moves in and is trapped
          (useDialogFocus), Escape means skip, the scrim fades (never
          pops). */}
          {viewAttachment !== null && run.attachments?.some((attachment) => attachment.kind === "image")
            ? createPortal(
                <LightboxViewer
                  initialIndex={Math.max(
                    0,
                    run.attachments.slice(0, viewAttachment).filter((attachment) => attachment.kind === "image").length,
                  )}
                  items={run.attachments
                    .filter((attachment) => attachment.kind === "image")
                    .map((attachment) => ({
                      alt: attachment.name ?? t("attach_files"),
                      kind: "img" as const,
                      src: attachment.data ?? "",
                    }))}
                  labels={{
                    close: t("lightbox.close"),
                    next: t("lightbox.next"),
                    prev: t("lightbox.prev"),
                    zoomIn: t("lightbox.zoomIn"),
                    zoomOut: t("lightbox.zoomOut"),
                  }}
                  onClose={() => setViewAttachment(null)}
                />,
                document.body,
              )
            : null}
          {previewMounted && viewFile !== null && run.attachments?.[viewFile]
            ? createPortal(
                <AttachmentPreview
                  attachment={run.attachments[viewFile]}
                  closing={previewClosing}
                  onClose={() => setViewFile(null)}
                />,
                document.body,
              )
            : null}

          <ClarifyGate ask={run.ask} onSubmit={onSubmitClarify} open={awaiting && run.ask !== null} />

          {/* research: think stream + intent + parallel tool calls */}
          <section aria-busy={streaming} aria-label={t("ai_search_process")}>
            <div className="flex flex-wrap items-center gap-2 px-1">
              <Waypoints
                aria-hidden="true"
                className={`size-4.5 shrink-0 ${streaming ? "animate-pulse text-ink-2" : "text-ink-3"}`}
              />
              <button
                aria-expanded={researchOpen}
                className="inline-flex min-h-6 items-center gap-1.5 text-base font-semibold text-ink transition-colors hover:text-ink-2"
                onClick={() => {
                  setResearchForced(!researchOpen);
                }}
                type="button"
              >
                {t("ai_search_process")}
                <ChevronDown
                  aria-hidden="true"
                  className={`size-4 transition-transform ${researchOpen ? "rotate-180" : ""}`}
                />
              </button>
              {/* the research shape at a glance (morphic/Vane carry a step
                  count in the collapsed label too) */}
              {totalCalls > 0 ? (
                <span className={STATUS_CHIP}>{t("ai_search_calls_count", { n: String(totalCalls) })}</span>
              ) : null}
              <ElapsedTimer endedAt={run.endedAt} startedAt={run.startedAt} />
              {streaming && roundCount > 0 ? (
                <span className={cn(STATUS_CHIP, "tabular-nums")}>
                  {t("ai_phase_round", { n: String(roundCount) })}
                </span>
              ) : null}
              {streaming ? (
                <>
                  {onWrap ? (
                    <button
                      aria-label={t("ai_wrap_up")}
                      className={`${CHIP_BTN} shrink-0`}
                      onClick={onWrap}
                      title={t("ai_wrap_up")}
                      type="button"
                    >
                      <ListEnd className="size-3.5" />
                    </button>
                  ) : null}
                  <button
                    aria-label={t("stop")}
                    className={`${CHIP_BTN} shrink-0`}
                    onClick={onStop}
                    title={t("stop")}
                    type="button"
                  >
                    <CircleStop className="size-3.5" />
                  </button>
                </>
              ) : null}
            </div>
            {/* the macro-stage spine: visible even when the timeline folds --
            this is the orientation element for a ~10-minute deep run */}
            <Collapse className={researchOpen ? "mt-3" : ""} open={researchOpen}>
              <div className="break-words rounded-xl bg-surface-2/40 p-1.5">
                {researchSteps.map((step, index) => (
                  <StepSegment
                    index={index}
                    isLast={index === researchSteps.length - 1}
                    key={`${step.kind}-${index}`}
                    run={run}
                    step={step}
                    streaming={streaming}
                  />
                ))}
                {streaming && !researchSteps.length ? (
                  <p className="px-1 py-1 text-xs text-ink-3">{t("ai_search_thinking_plan")}</p>
                ) : null}
              </div>
            </Collapse>
          </section>
          {/* the writer's reasoning: the OverviewCard toggle language --
              a header row that stays above the answer/document for the
              run's whole life (expanded live while the think streams,
              folded once the answer takes over, re-openable after the
              settle -- the machine-voice content never folds back into
              the research-process record).  Report/deck runs surface it at the
              document's top once SETTLED; while they write, the document
              is the progress surface. */}
          {writeThinkVisible ? (
            <div className="zjs-print-hide mt-2">
              <button
                aria-expanded={writeThinkOpen}
                className={`${META_TOGGLE} text-xs`}
                onClick={() => {
                  setWriteThinkForced(!writeThinkOpen);
                }}
                type="button"
              >
                <Brain aria-hidden="true" className="size-3 shrink-0" />
                {t("ai_thinking")}
                <ChevronDown
                  aria-hidden="true"
                  className={`size-3.5 transition-transform ${writeThinkOpen ? "rotate-180" : ""}`}
                />
              </button>
              <Collapse className={writeThinkOpen ? "mt-1" : ""} open={writeThinkOpen}>
                <ThinkScroll active={streaming && !run.answer} text={writeThinkText} />
              </Collapse>
            </div>
          ) : null}
          {/* THE one write-turn progress line: the silence cover from the
              write-open (or a direct run's start) until the first answer
              delta -- the think block above only exists once think text
              streams, and the streaming answer itself is the progress
              after.  The budget wrap-up (the wrap-up directive took the
              tools away and the complete answer is being rewritten,
              partial prose discarded) rides the same line -- wrappingUp
              is set either way.  The REPORT shape renders no line: its
              progress surface is the document itself (the TOC's
              per-section spinners and the N/M counter); a spinner here
              would read as a stalled run. */}
          {streaming && !run.answer && (run.wrappingUp || run.direct) && !run.outline ? (
            <p className="flex items-center gap-1.5 text-xs text-ink-3">
              <LoaderCircle aria-hidden="true" className="size-3 shrink-0 animate-spin" />
              {t("ai_answer_writing")}
            </p>
          ) : null}

          {/* synthesis */}

          {/* zjs-answer-body: PrintView's strip keeps the citation chips
              (buttons) that live inside it — they are report content */}
          {run.answer ? (
            // the CONTENT tier: the family editorial voice (DESIGN.md §5.1)
            // -- serif at the long-form scale (§4, the fluid .prose root:
            // 16px @320 → 17px desktop cap), the blog prose rhythm
            <div className="zjs-answer-body zjs-prose text-ink" ref={answerBodyRef}>
              {run.outline && run.deck && run.sections && Object.keys(run.sections).length > 0 ? (
                <DeckView
                  meta={sourceMeta}
                  onCite={handleCite}
                  outline={run.outline}
                  sections={run.sections ?? {}}
                  settled={!streaming}
                />
              ) : run.outline && run.sections && Object.keys(run.sections).length > 0 ? (
                <DocumentView
                  meta={sourceMeta}
                  onCite={handleCite}
                  run={{
                    galleries: run.galleries,
                    outline: run.outline,
                    runNo: run.runNo,
                    sections: run.sections,
                    sectionThink: run.sectionThink,
                  }}
                  settled={!streaming}
                  stamp={run.endedAt}
                />
              ) : (
                <MarkdownAnswer
                  figureLightbox
                  galleries={run.galleries}
                  markdown={citeToLinks(run.answer, citationMap)}
                  meta={citedSourceRows(citationMap, sourceMeta)}
                  onCite={(local) => {
                    // the identity map: a chip's number IS the rail card's
                    handleCite(local);
                  }}
                  settled={!streaming}
                />
              )}
            </div>
          ) : null}
          {!streaming && isLast && run.answer ? (
            <div className="flex items-center gap-1">
              {/* [retry | copy | print] -- twin ghost circles + the paper
                  action: the fill is HOVER feedback only (a persistent disc
                  reads as a selected state).  The 🖨 print rides HERE too
                  now (the same printDocument pipeline the knowledge
                  inspector uses) -- the report is a deliverable and the
                  user asked for paper at the surface that produced it. */}
              {onRegenerate ? (
                <button
                  aria-label={t("regenerate")}
                  className={CHIP_BTN}
                  onClick={onRegenerate}
                  title={t("regenerate")}
                  type="button"
                >
                  <RefreshCw className="size-3.5" />
                </button>
              ) : null}
              <button
                aria-label={t("copy")}
                className={CHIP_BTN}
                onClick={() => {
                  // THE COPY IS THE SELF-CONTAINED EXPORT: the raw stored
                  // answer carries the run's global registry numbers --
                  // exactly the litter the export exists to strip.  The
                  // builders renumber the body [1..N] in first-citation
                  // order and append the matching source tail (the same
                  // document the knowledge page exports).
                  const exportSources = run.sources
                    .filter((source) => Number.isInteger(source.n))
                    .map((source) => ({ n: source.n as number, title: source.title || source.url, url: source.url }));
                  // the unified write's fallback (the print texts' twin): a
                  // report whose per-section buffers stayed empty is a
                  // single-write document -- the answer carries the whole
                  // markdown (H1 + sections), the plain answer builder fits
                  const sectionTexts =
                    run.outline?.sections.map((section) => run.sections?.[section.id] ?? "").filter(Boolean) ?? [];
                  const md =
                    run.outline && sectionTexts.length > 0
                      ? buildReportMarkdown(
                          {
                            title: run.outline.title,
                            subtitle: run.outline.subtitle,
                            sections: run.outline.sections.map((section) => ({
                              title: section.title,
                              text: run.sections?.[section.id] ?? "",
                            })),
                            sources: exportSources,
                          },
                          { sources: t("knowledge_inspector_sources") },
                        )
                      : buildAnswerMarkdown(run.outline?.title || run.q.slice(0, 120), run.answer, exportSources, {
                          sources: t("knowledge_inspector_sources"),
                        });
                  copyToast(md);
                }}
                title={t("copy")}
                type="button"
              >
                <Copy className="size-3.5" />
              </button>
              <button
                aria-label={t("print")}
                className={CHIP_BTN}
                onClick={() => {
                  const el = answerBodyRef.current;
                  if (!el) {
                    return;
                  }
                  // THE PAPER IS SELF-CONTAINED: the screen's chips speak
                  // global (the rail matches), but the paper renumbers its
                  // body to [1..N] in first-citation order and the tail
                  // follows the SAME document-local map -- [1] up top is
                  // exactly the tail's first row.  The rewrite runs on the
                  // CLONE (the live screen keeps its global chips).
                  // THE UNIFIED WRITE: a post-single-writer report/deck run
                  // streams the WHOLE document as answer deltas -- the
                  // outline is the TOC's structure record and the
                  // per-section buffers stay empty (the render gate above
                  // already falls back to MarkdownAnswer).  The texts take
                  // the same ladder: per-section bodies while they exist
                  // (stored records' replays), the answer document
                  // otherwise.
                  const sectionTexts = run.outline
                    ? run.outline.sections.map((section) => run.sections?.[section.id] ?? "").filter(Boolean)
                    : [];
                  const texts = sectionTexts.length > 0 ? sectionTexts : [run.answer];
                  const knownNs = new Set(
                    sourceMeta.map((source) => source.n).filter((n): n is number => Number.isInteger(n)),
                  );
                  const printMap = buildCitationMap(texts, knownNs.size > 0 ? knownNs : undefined);
                  const clone = el.cloneNode(true) as HTMLElement;
                  applyLocalCiteNumbers(clone, printMap);
                  printDocument({
                    brand: "ZJSearch",
                    // a report carries its own H1 (the injected heading
                    // would print it twice); a single-write answer takes
                    // the question as its title line
                    heading: run.outline ? null : run.q.slice(0, 120),
                    hint: t("print_hint_webview"),
                    closeLabel: t("print_close"),
                    sources: citedSourceRows(printMap, run.sources).map((source) => ({
                      n: source.local,
                      title: source.title || source.url,
                      // a URL-less lane source (a direct answer) has no
                      // site -- its engine names the tail row instead
                      netloc: source.netloc || source.engines?.[0] || "",
                    })),
                    sourcesLabel: t("knowledge_inspector_sources"),
                    source: clone,
                    title: run.outline?.title || run.q,
                  });
                }}
                title={t("print")}
                type="button"
              >
                <Printer className="size-3.5" />
              </button>
              {onShare ? (
                <button
                  aria-label={t("share_title")}
                  className={CHIP_BTN}
                  onClick={onShare}
                  title={t("share_title")}
                  type="button"
                >
                  <Share2 className="size-3.5" />
                </button>
              ) : null}
            </div>
          ) : null}
          {/* the run's meta line at the END of the output (lobehub's
              message footer): model + tokens + transport outcome */}
          {!streaming && !failed ? (
            <AiRunFooter
              finish={run.finish ?? null}
              haltReason={run.haltReason ?? null}
              model={run.model ?? null}
              usage={run.usage ?? null}
            />
          ) : null}
          {/* a USER-STOPPED run keeps its checkpoint (the user may reverse
              the stop) but wears NO red failed box -- the quiet continue
              pill IS the reversal entry point; without it the checkpoint
              was unreachable from the UI.  THE SAME PILL covers the
              writer-died-without-output case: a run that gathered real
              material but produced NO answer has no [retry|copy|print]
              footer (those require an answer) and no failed box (it did
              not fail) -- "regenerate with the writer" resumes the stored
              conversation straight into the write (the research survives,
              only the writing re-runs). */}
          {!streaming && !failed && !run.answer.trim() && totalCalls > 0 && isLast && onContinue ? (
            <div className="mt-1">
              <button className={CHIP_ACCENT} onClick={onContinue} type="button">
                {run.stopped ? (
                  <Play aria-hidden="true" className="size-3.5" />
                ) : (
                  <PenLine aria-hidden="true" className="size-3.5" />
                )}
                {run.stopped ? t("ai_continue_research") : t("ai_regen_write")}
              </button>
            </div>
          ) : null}

          {/* the failed box acts on THE LAST run only (continue/regenerate
              target core.runs[end] -- on an earlier run they were a
              misleading silent no-op; a mid-thread failure is history) */}
          {failed && isLast ? (
            // the failure notice on the family paper ground (DESIGN.md §7):
            // a torn note pinned by two tape corners, the actions riding it
            <div className="relative -rotate-[0.35deg]">
              <Tape className="w-20 bg-accent-soft/80" corner="start" seed={`failed-${run.runNo}-a`} />
              <Tape className="w-16 bg-accent-soft/60" corner="end" seed={`failed-${run.runNo}-b`} />
              <div className="paper-note px-4 py-3 text-xs text-danger">
                <p className="font-medium">{t("ai_search_failed")}</p>
                {run.error ? (
                  <p className="mt-1 break-words text-danger/80" dir="auto">
                    {haltText(run.error, t as unknown as AiTranslate)}
                  </p>
                ) : null}
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  {/* an INTERRUPTED research keeps its ledger: continue resumes
                      THE SAME RUN in place -- the stored conversation replays
                      as the request's context, numbering and findings stay,
                      the researcher continues the open ledger items (the
                      primary action whenever this run actually gathered
                      material) */}
                  {onContinue && !run.answer.trim() && totalCalls > 0 ? (
                    <button className={CHIP_ACCENT} onClick={onContinue} type="button">
                      <Play aria-hidden="true" className="size-3.5" />
                      {t("ai_continue_research")}
                    </button>
                  ) : null}
                  {/* a transient failure (gateway hiccup, rate limit, a
                      wrong model id that has since been fixed) is worth one
                      click to re-run -- the retry re-asks the SAME question
                      as a fresh run; the share page omits the callback, so
                      a visitor's failed replay is notice-only */}
                  {onRegenerate ? (
                    <button
                      className={`${CHIP_OUTLINE} ${onContinue && !run.answer.trim() && totalCalls > 0 ? CHIP_OUTLINE_IDLE : CHIP_OUTLINE_ACTIVE}`}
                      onClick={onRegenerate}
                      type="button"
                    >
                      <RefreshCw aria-hidden="true" className="size-3.5" />
                      {t("regenerate")}
                    </button>
                  ) : null}
                  {onFallback ? (
                    <button className={`${CHIP_OUTLINE} ${CHIP_OUTLINE_IDLE}`} onClick={onFallback} type="button">
                      <LayoutGrid aria-hidden="true" className="size-3.5" />
                      {t("ai_search_try_classic")}
                    </button>
                  ) : null}
                </div>
              </div>
            </div>
          ) : null}
          {relatedBlock ? <div className="hidden lg:block">{relatedBlock}</div> : null}
        </div>

        {/* this run's own source cards -- the evidence behind the
            answer; the sticky right rail from lg, stacked below it on
            narrow screens (the run hides the slot entirely when it can
            never get content: a settled no-source run) */}
        {run.sources.length > 0 || streaming ? (
          /* EVERY run pins its rail, so the thread page's rail always
             shows the run the viewport is in (scroll into the next
             question and its rail replaces the old one -- the page-level
             "locked to the current topic" feel).  THE ASIDE IS THE
             SCROLLER ITSELF (real height + overflow): the old h-0
             wrapper kept the sticky element at zero height, whose
             overflowing full-height child never left the viewport when
             the section scrolled past -- every pinned rail bled over the
             next run's rail (the original last-run-only pin).  An
             element with real height is pushed out for real; lg:bg-bg +
             z-10 keep the hand-off between two rails clean. */
          <aside
            className={`mt-5 w-full lg:sticky lg:top-0 lg:z-10 lg:mt-0 lg:flex lg:h-[calc(100dvh-5.5rem-env(safe-area-inset-top))] lg:w-80 lg:shrink-0 lg:flex-col lg:self-start lg:overflow-y-auto lg:bg-bg lg:pe-0.5 xl:w-96 ${SCROLLBAR_NONE}`}
            data-ai-rail=""
          >
            {/* the rail's own scrollbar is HIDDEN (the drawer's contract):
                the fixed-height scroller is the cite-locate lane's surface,
                and the full answer cards make it overflow often -- a
                visible track beside the paper cards read as page chrome */}
            {/* FIXED-HEIGHT SCROLLER, not a max-h: flex children never
                shrink below their content, so a capped aside only clips
                its paint -- the bottom sat unreachable under the floating
                follow-up box.  The rail owns THE scroll; every section is
                an ordinary block (cap-4 each), and the pb-44 keeps the
                last card reachable above the follow-up box. */}
            {(() => {
              const mirror: AiSearchRun["browser"] =
                run.browser ?? Object.values(run.browserSessions ?? {}).find((item) => item.img) ?? null;
              return mirror ? <BrowserMirrorSection sessions={run.browserSessions} view={mirror} /> : null;
            })()}
            {/* the settled report's outline: rail navigation for the long
                answer (the deck face has no longform markdown to outline) */}
            {!run.deck && run.answer ? (
              <>
                {/* desktop: the rail card. phones: the floating trigger —
                    the rail stacks below a full screen of report and would
                    bury the outline after the body. */}
                {/* desktop: the rail card pinned at the rail's top while
                      the rest of the rail scrolls beneath it (bg-bg masks
                      the passing cards) — the outline never scrolls away */}
                <div className="hidden lg:sticky lg:top-0 lg:z-10 lg:block lg:shrink-0 lg:bg-bg lg:pb-2">
                  <AnswerToc className="mb-0" markdown={run.answer} scopeRef={answerBodyRef} />
                </div>
                {/* the floating variant portals to the body — the desktop
                    hiding rides ITS className, not a wrapper (a portaled
                    node escapes hidden ancestors) */}
                <AnswerToc
                  className="bottom-[calc(var(--zjs-composer-h,0px)+1.75rem+env(safe-area-inset-bottom))] lg:hidden"
                  markdown={run.answer}
                  scopeRef={answerBodyRef}
                  variant="floating"
                />
              </>
            ) : null}
            {/* the output-structure card lives through EVERY run's whole
                life now (all three tiers can flip the deliverable -- the
                model's set_deliverable and the reader's pick share one
                write-boundary lane), and the structure is FIXED once the
                writer takes over: before that the card is the run-time
                pick (the write boundary is the last chance to re-mint --
                research streaming and the clarify wait alike); from the
                write boundary on it is read-only -- the outline landed
                (the active structure's identity face + status rows) or
                the single-write fallback runs without one (the shape
                identity alone).  EVERY settled record keeps the card: a
                shaped run wears its report/deck identity, a plain run
                wears the direct-answer face -- the structure section is
                the run's format record, never a hole. */}
            {(() => {
              const shapeSignal = run.mode === "report" || run.mode === "deck";
              const live = streaming || run.status === "awaiting";
              if (run.outline) {
                return <ActiveStructureCard deck={run.deck === true} outline={run.outline} />;
              }
              if (live && run.stage !== "write" && onSetTemplate) {
                return (
                  <OutputStructureCard
                    onClearTemplate={() => onClearTemplate?.() ?? Promise.resolve(false)}
                    onPick={onSetTemplate}
                    onSetShape={onSetShape}
                    restoredShape={pendingControl?.shape ?? null}
                    restoredTemplate={pendingControl?.template ?? null}
                    shape={run.mode === "report" || run.mode === "deck" ? run.mode : null}
                  />
                );
              }
              return <StructureIdentityCard deck={run.mode === "deck"} direct={!shapeSignal} />;
            })()}
            {run.attachments?.length ? (
              <section aria-label={t("ai_attach_section")} className="mb-5">
                <RunHeader count={run.attachments.length} icon={Paperclip} title={t("ai_attach_section")} />
                <div className="mt-3 flex flex-wrap gap-2">
                  {run.attachments.map((attachment, index) =>
                    attachment.kind === "file" ? (
                      <button
                        className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-line bg-surface px-2 py-1.5 text-[13px] text-ink-2 transition-colors hover:border-accent"
                        key={index}
                        onClick={() => {
                          setViewFile(index);
                        }}
                        title={t("ai_attach_preview")}
                        type="button"
                      >
                        {attachment.name}
                        {attachment.bytes ? (
                          <span className="font-mono text-ink-3">
                            {attachment.bytes < 1024
                              ? `${attachment.bytes}B`
                              : `${Math.max(1, Math.round(attachment.bytes / 1024))}K`}
                          </span>
                        ) : null}
                      </button>
                    ) : (
                      <button
                        aria-label={attachment.name ?? t("attach_files")}
                        className="group relative block cursor-zoom-in overflow-hidden rounded-lg border border-line"
                        key={index}
                        onClick={() => {
                          setViewAttachment(index);
                        }}
                        type="button"
                      >
                        <AttachmentThumb attachment={attachment} />
                      </button>
                    ),
                  )}
                </div>
              </section>
            ) : null}
            {run.clarify !== undefined ? <ClarifyArchiveCard clarify={run.clarify} /> : null}
            <DecisionsCard decisions={run.decisions ?? []} />
            {run.plan.length > 0 ? (
              <TaskCard live={run.status === "streaming"} onCiteN={handleCite} plan={run.plan} />
            ) : null}
            {(run.findings ?? []).length > 0 ? (
              <FindingsCard
                expanded={findingsExpanded}
                findings={run.findings ?? []}
                onCiteN={handleCite}
                onToggleExpanded={setFindingsExpanded}
              />
            ) : null}
            {(run.gaps ?? []).length > 0 ? (
              <GapsCard
                expanded={gapsExpanded}
                gaps={run.gaps ?? []}
                onCiteN={handleCite}
                onFollowup={onGapsFollowup}
                onToggleExpanded={setGapsExpanded}
              />
            ) : null}
            {run.sources.length > 0 ? (
              <AiSearchSources
                answers={answerPanels}
                cited={citedSet}
                expanded={sourcesExpanded}
                locateN={locate?.n ?? null}
                onFilter={() => {
                  setLocate(null);
                }}
                onToggleExpanded={setSourcesExpanded}
                sources={run.sources}
              />
            ) : (
              // the aside only mounts with sources or a live stream, so the
              // only face here is the streaming skeleton (a settled
              // no-source run hides the slot entirely)
              <AiSearchSourcesSkeleton />
            )}
          </aside>
        ) : null}

        {/* the MOBILE face of the related block (the lg copy rides the
            column above): the stacked order still reads answer → actions
            → sources → related */}
        {relatedBlock ? <div className="lg:hidden">{relatedBlock}</div> : null}
      </div>
    </section>
  );
}

/**
 * Memoized against the NDJSON stream: every chunk rebuilds the runs array,
 * but only the LAST run object is recreated — settled sections keep their
 * `run`/`sourceMeta` identity and skip re-render (a settled section's
 * markdown would otherwise re-parse on every live chunk).  The callback
 * props are event handlers only, so they are deliberately excluded from
 * the comparison.
 */
/** The attachment strip's image thumb (per-item state): dead bytes swap
    to the mime glyph -- the strip's own empty shape, honest at 64px. */
function AttachmentThumb({ attachment }: { attachment: { data?: string; mime: string; name?: string } }) {
  const [failed, markFailed] = useImgFallback(attachment.data);
  return failed ? (
    <span className="grid h-16 w-16 place-items-center bg-surface-2/50 text-xs text-ink-3">
      {attachment.mime.replace("image/", "")}
    </span>
  ) : (
    <img alt={attachment.name ?? ""} className="h-16 w-16 object-cover" onError={markFailed} src={attachment.data} />
  );
}

export const AiSearchRunSection = memo(
  AiSearchRunSectionImpl,
  (prev, next) =>
    prev.run === next.run &&
    prev.sourceMeta === next.sourceMeta &&
    prev.isFirst === next.isFirst &&
    prev.isLast === next.isLast &&
    prev.live === next.live &&
    prev.pendingControl === next.pendingControl &&
    prev.locateRequest === next.locateRequest,
);
