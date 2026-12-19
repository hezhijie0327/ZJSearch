// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { NotFound } from "@hezhijie0327/zjdesign";
import type { AiSourceMeta } from "@hezhijie0327/zjdesign/ai";
import { SendButton } from "@hezhijie0327/zjdesign/chat";
import { TipTapEditor } from "@hezhijie0327/zjdesign/editor";
import { animateScroll } from "@hezhijie0327/zjdesign/hooks";
import { cn, ICON_BTN, SCROLLBAR_NONE } from "@hezhijie0327/zjdesign/styles";
import { FastForward, MessageCircleQuestion } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BootDocTitle, BootProse, BootRunBody } from "@/components/BootGhosts.tsx";
import { HelpModal } from "@/components/HelpModal.tsx";
import { Shell } from "@/components/Shell.tsx";
import { AiSearchRunSection } from "@/features/ai/engine/AiSearchRunSection.tsx";
import { AttachmentPicker } from "@/features/ai/engine/AttachmentPicker.tsx";
import { DepthControls, parseDepthMode } from "@/features/ai/engine/depth.tsx";
import { composeGapsFollowup } from "@/features/ai/engine/ledger.ts";
import { takeOverviewHandoff } from "@/features/ai/engine/overviewHandoff.ts";
import type { AiSearchAttachment, AiSearchRun } from "@/features/ai/engine/runModel.ts";
import { SteerChips } from "@/features/ai/engine/SteerChips.tsx";
import { type AiSearchMode, useAiSearch } from "@/features/ai/engine/useAiSearch.ts";
import { useAiSteer } from "@/features/ai/engine/useAiSteer.ts";
import { useComposerDock } from "@/lib/composerDock.ts";
import { focusSearchInput, type HotkeyTarget, useHotkeys } from "@/lib/hotkeys.ts";
import { themeLocaleTag, useLocale, useT } from "@/lib/i18n/instance.ts";
import { useRouter } from "@/lib/router.tsx";
import { useSettings } from "@/lib/settings.ts";
import type { AiThreadPageData } from "@/lib/types.ts";
import { useSendKeyBehavior, useSendKeyLabels } from "@/lib/useSendKey.ts";
import { useWheelForwarding } from "@/lib/wheelChain.ts";

// the debug stage LAZY-loads behind the `debug` thread id: its fixture catalog is
// ~1,500 lines of QA-only data that otherwise rides EVERY real thread
// visit in the page chunk (the stage itself is a QA surface, never a
// user path)
const AiDebugStage = lazy(() =>
  import("@/features/ai/engine/AiDebugStage.tsx").then((m) => ({ default: m.AiDebugStage })),
);

/** The standalone AI conversation page (`/thread/<uuid>`):
    the thread is
    restored from the SERVER's store (its event log -- the store is the
    only storage) and follow-ups append to it.  A missing store entry
    renders the empty state. */

/** The page entry: the literal `debug` thread id (/debug/thread)
    diverts to the AI debug stage (the UI's own audit surface -- fixture
    wire-event scripts through the real fold + renderers, no server
    surface, no tokens).  The divert lives on a HOOKLESS wrapper so the
    impl's hook order is unconditional. */
const EMPTY_META: AiSourceMeta[] = [];

export function AiThreadPage({ data }: { data: AiThreadPageData }) {
  if (data.thread === "debug") {
    return (
      <Shell globals={data.globals}>
        {/* the SAME horizontal geometry as the real thread page's main
            below: a fixed-measure container, so layouts tuned on the debug
            stage hold on the live page (a shrink-to-fit main drifts with
            the content -- research vs report read as a width change) */}
        {/* the debug stage is a fixed-height shell at lg (hero-shell
            pattern): the transport bar and the steer lab stay put, the run
            section scrolls INSIDE, so the rail's sticky constraint reaches
            the scroller's end and the lab input never scrolls away */}
        <main className="mx-auto w-full max-w-3xl flex-1 px-4 pt-6 sm:px-6 lg:max-w-[68rem] xl:max-w-[72rem] lg:mb-[-3.5rem] lg:flex lg:flex-none lg:h-[calc(100vh-3.5rem-1px)] lg:flex-col lg:overflow-hidden">
          <Suspense
            fallback={
              <div aria-busy="true" className="mt-4 space-y-5">
                <BootDocTitle />
                <BootProse />
              </div>
            }
          >
            <AiDebugStage />
          </Suspense>
        </main>
      </Shell>
    );
  }
  return <AiThreadPageImpl data={data} />;
}

/** The thread page's resume ghost (page-private): while the async resume
    reads the store (the per-tab mirror may miss; the server log is the fallback)
    the main column rendered BLANK -- a shared thread link read as dead.
    It mirrors AiSearchRunSection's zero-event state through the SAME
    boot-ghost blocks the server shell boots with (BootRunBody: run head +
    the 188px sources rail), so the store → real swap never changes shape. */
function ThreadGhost() {
  const t = useT();
  return (
    <div aria-busy="true" className="mt-4 animate-fade-up">
      {/* the resume window has no query text yet (the store restores it) —
          one muted line names the wait: attach probe → journal replay */}
      <p className="mb-3 text-xs text-ink-3">{t("thread_resuming")}</p>
      <BootRunBody />
    </div>
  );
}

function AiThreadPageImpl({ data }: { data: AiThreadPageData }) {
  const globals = data.globals;
  const t = useT();
  const { navigate, search } = useRouter();
  const uiLocale = useLocale();
  const aiLang = themeLocaleTag(uiLocale || globals.locale || "en");
  const aiSearch = useAiSearch(globals.ai_search);
  const [followupQuery, setFollowupQuery] = useState("");
  const [sendKey, setSendKey] = useSendKeyBehavior();
  const sendKeyLabels = useSendKeyLabels();
  const followupFormRef = useRef<HTMLFormElement>(null);
  const composerDockRef = useRef<HTMLDivElement>(null);
  // the fixed workspace's inner scroller — also the wheel landline: wheel
  // over the rail, the gutter or the blank page margin forwards here (the
  // locked window would swallow it); lg only, the hook self-gates below it
  const scrollRef = useRef<HTMLDivElement | null>(null);
  // identity anchors for the per-run citation meta (see runSourceMetas):
  // the last runs array and the meta arrays it produced
  const runSourceMetaRuns = useRef<AiSearchRun[]>([]);
  const runSourceMetaOut = useRef<AiSourceMeta[][]>([]);
  useWheelForwarding(true, () => scrollRef.current);
  const [followupAttachments, setFollowupAttachments] = useState<AiSearchAttachment[]>([]);
  const [researchMode, setResearchMode] = useState<AiSearchMode>("balanced");
  // the cross-run citation locate: a chip naming another run's source
  // routes here to the owning section (see onCite below)
  const [citeRequest, setCiteRequest] = useState<{ runNo: number; n: number; seq: number } | null>(null);
  const citeSeq = useRef(0);
  // the page title IS the research title (the run's question heading) --
  // the same first-line/80-char rule the results page title uses
  const threadQuestion = aiSearch.runs[0]?.q ?? "";
  useEffect(() => {
    const line = (threadQuestion.split("\n", 1)[0] || threadQuestion).trim();
    if (!line) {
      return;
    }
    const plain = line
      .replace(/[*_`#>~]/g, "")
      .replace(/\s+/g, " ")
      .trim();
    const title = plain.length > 80 ? `${plain.slice(0, 80).trimEnd()}…` : plain;
    document.title = `${title} - ${globals.instance_name}`;
  }, [threadQuestion, globals.instance_name]);
  // the composer adopts the thread's own depth once runs exist: continue/
  // retry/followup submit researchMode, so it must match the dropdown's
  // display (a thread URL carries no mode param -- the balanced default
  // would silently downgrade a report thread's next run)
  const lastRunMode = aiSearch.runs[aiSearch.runs.length - 1]?.mode;
  useEffect(() => {
    // the overview tier is not a follow-up depth: its thread continues on
    // the balanced default (the dropdown's own vocabulary)
    if (lastRunMode && lastRunMode !== "overview") {
      setResearchMode(lastRunMode);
    }
  }, [lastRunMode]);

  // restore once per page instance (the router remounts pages per payload);
  // the resume is ASYNC now (it reads the server log when this tab's mirror
  // misses) -- the not-found gate waits for it
  const restored = useRef(false);
  const [resuming, setResuming] = useState(true);
  useEffect(() => {
    if (restored.current) {
      return;
    }
    restored.current = true;
    aiSearch.resume(data.thread).finally(() => {
      setResuming(false);
    });
    // no dependency array on purpose: the guard ref fires it once
  });

  // the overview card's follow-up: the classic page handed off the thread
  // + question -- once the replay settles (the overview is run 1), fire
  // the native follow-up (run 2) with the store's own history
  const followupHandoffFired = useRef(false);
  useEffect(() => {
    if (resuming || aiSearch.phase !== "done" || followupHandoffFired.current) {
      return;
    }
    const handoff = takeOverviewHandoff(data.thread);
    if (!handoff) {
      return;
    }
    followupHandoffFired.current = true;
    // the overview composer's picks ride along: its depth becomes THIS
    // run's depth (validated -- anything unknown falls back to balanced),
    // its staged attachments fire as the run's manual attachments
    void aiSearch.followup(
      handoff.q,
      aiLang,
      handoff.mode ? parseDepthMode(handoff.mode) : researchMode,
      "",
      handoff.attachments ?? [],
    );
  });
  // a follow-up appends its run section: bring the new question into view
  const runsCount = aiSearch.runs.length;
  const seenRuns = useRef(0);
  // anchor on the heading row: the section's border-t + pt-8 (and the
  // previous run's tail above it) must stay OUT of the viewport.  THE
  // SCROLL TARGET IS THE PAGE'S ONE SCROLLER (scrollRef) directly --
  // scrollIntoViewAnimated walks every scrollable ancestor, and the
  // extra leg overshot the anchor under the NavBar.
  const scrollRunIntoView = (runNo: number) => {
    const section = document.getElementById(`ai-run-${runNo}`);
    const head = section?.querySelector<HTMLElement>("[data-ai-run-head]") ?? section;
    const box = scrollRef.current;
    if (!head || !box) {
      return;
    }
    // re-ALIGN after the tween: the async timeline keeps settling behind
    // it (fonts, citations, the rail's cards), and a settle shift above
    // the anchor would leave it drifting under the NavBar
    const align = () => {
      const delta = head.getBoundingClientRect().top - box.getBoundingClientRect().top;
      if (Math.abs(delta) > 2) {
        animateScroll(box, { top: box.scrollTop + delta });
      }
    };
    align();
    requestAnimationFrame(() => requestAnimationFrame(align));
    window.setTimeout(align, 350);
    window.setTimeout(align, 800);
  };
  // no dependency array on purpose: the guard ref fires it on growth only
  useEffect(() => {
    const appended = runsCount > seenRuns.current;
    seenRuns.current = runsCount;
    if (!appended || runsCount < 2) {
      return;
    }
    scrollRunIntoView(runsCount);
  });
  // the #run-N hash (a library sub-topic click rides it): the navigate
  // remounts this page, and once the async resume has rendered the
  // timeline the hash's run section scrolls its heading into view -- the
  // library's "open at the sub-topic" contract
  const hashSeen = useRef("");
  useEffect(() => {
    if (resuming || !hasThread || hashSeen.current === location.hash) {
      return;
    }
    const n = /^#run-(\d+)$/.exec(location.hash)?.[1];
    if (!n) {
      hashSeen.current = location.hash;
      return;
    }
    // the timeline renders with the resume -- until the run section exists
    // the consumption is NOT recorded, the next render retries
    const section = document.getElementById(`ai-run-${n}`);
    if (!section) {
      return;
    }
    scrollRunIntoView(Number.parseInt(n, 10));
    hashSeen.current = location.hash;
  });

  useComposerDock(composerDockRef, aiSearch.phase !== "idle" && aiSearch.phase !== "error");

  const onRunFallback = useCallback(() => {
    // the failed thread falls back to a classic search of its first question
    const first = aiSearch.runs[0]?.q;
    if (first) {
      search({ q: first });
    }
  }, [aiSearch.runs, search]);

  const submitFollowup = (): void => {
    const value = followupQuery.trim();
    if (!value || aiSearch.phase !== "done") {
      return;
    }
    setFollowupQuery("");
    aiSearch.followup(value, aiLang, researchMode, "", followupAttachments);
    setFollowupAttachments([]);
  };

  // the composer's guide lane (same dual-mode contract as the results
  // page): while the run streams, the input steers it
  const steering = aiSearch.phase === "streaming";
  const steer = useAiSteer(aiSearch);
  // one submit body for the composer's form and its Enter key — `preempt`
  // only means something while steering (the in-flight turn is cut and the
  // run continues on the steered course)
  const sendFollowup = (preempt = false) => {
    if (steering) {
      const value = followupQuery.trim();
      if (!value) {
        return;
      }
      setFollowupQuery("");
      steer.send(value, preempt);
      return;
    }
    submitFollowup();
  };
  const hasThread = aiSearch.runs.length > 0;
  // citation chips of run N resolve against that run's own sources. IDENTITY
  // STABILITY IS THE POINT: the runs array is rebuilt by every NDJSON chunk,
  // but settled run OBJECTS keep identity — when a run object is unchanged
  // its meta array is REUSED, so a settled section's memo holds and its
  // markdown is not re-parsed per chunk (ResultsPage's runSourceMetas
  // pattern, the per-run non-cumulative variant).
  const runSourceMetas = useMemo(() => {
    const prevRuns = runSourceMetaRuns.current;
    const prevMetas = runSourceMetaOut.current;
    const out: AiSourceMeta[][] = [];
    aiSearch.runs.forEach((run, index) => {
      if (prevRuns[index] === run && prevMetas[index]) {
        out[index] = prevMetas[index];
      } else {
        out[index] = run.sources.map((source) => ({
          favicon: source.favicon ?? "",
          // a direct answer has no site: its engine stands in
          // the chip panel's label slot
          domain: source.kind === "answer" ? (source.engines?.[0] ?? "") : (source.netloc ?? ""),
          // the global registry n: citedSourceRows matches by it
          n: source.n,
          kind: source.kind === "answer" ? ("answer" as const) : undefined,
          t: source.title,
          u: source.url,
        })) as AiSourceMeta[];
      }
    });
    runSourceMetaRuns.current = aiSearch.runs;
    runSourceMetaOut.current = out;
    return out;
  }, [aiSearch.runs]);
  // the not-found empty state only shows AFTER the resume attempt resolved
  const showMissing = !resuming && !hasThread;

  // "?" opens the shortcuts help, `i`/`/` focus the composer; the
  // result-navigation keys have nothing to act on here (AI-only page)
  const [helpOpen, setHelpOpen] = useState(false);
  const settings = useSettings();
  const hotkeyTarget: HotkeyTarget = {
    move: () => {},
    open: () => {},
    yank: () => {},
    page: () => {},
    focusSearch: focusSearchInput,
  };
  useHotkeys(settings.hotkeys, hotkeyTarget, () => {
    setHelpOpen((open) => !open);
  });

  return (
    <Shell globals={globals} hideFooter>
      {/* lg fixed workspace: the viewport below the nav is the app frame —
          the left column scrolls inside, the right rail fills its own
          full-height scroller beside it, and the composer rides the
          column's foot (sticky only while the content overflows).  The
          footer is pulled up over the remaining strip (lg:mb-[-3.5rem] ≥
          the footer's height) so the document never scrolls as a page. */}
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-44 pt-6 sm:px-6 lg:max-w-[68rem] xl:max-w-[72rem] lg:flex lg:flex-none lg:h-[calc(100dvh-3.5rem-1px-env(safe-area-inset-top))] lg:flex-col lg:overflow-hidden lg:pb-0 lg:pt-4">
        {resuming ? (
          <ThreadGhost />
        ) : hasThread ? (
          <div
            className={`mt-4 space-y-8 lg:mt-0 lg:min-h-0 lg:flex-1 lg:overflow-y-auto ${SCROLLBAR_NONE}`}
            ref={scrollRef}
          >
            {aiSearch.runs.map((run, index) => (
              <AiSearchRunSection
                isFirst={index === 0}
                isLast={index === aiSearch.runs.length - 1}
                key={run.runNo}
                live={index === aiSearch.runs.length - 1 && aiSearch.phase === "streaming"}
                locateRequest={citeRequest && citeRequest.runNo === run.runNo ? citeRequest : null}
                onCite={(n) => {
                  // a chip this run never gathered: the thread's registry
                  // numbers sources ACROSS runs, so the card lives in the
                  // owning run's rail -- hand the locate to that section
                  // (its cap/filter expansion runs there)
                  const owner = aiSearch.runs.find((item) => item.sources.some((source) => source.n === n));
                  if (!owner) {
                    return;
                  }
                  citeSeq.current += 1;
                  setCiteRequest({ runNo: owner.runNo, n, seq: citeSeq.current });
                }}
                onClearTemplate={() => aiSearch.clearTemplate()}
                onContinue={() => {
                  aiSearch.continue(aiLang, "");
                }}
                onDeleteRun={(runNo) => aiSearch.deleteRun(runNo)}
                onFallback={onRunFallback}
                onGapsFollowup={(gaps) => {
                  // the open-gaps card's continue-research action: a
                  // follow-up run on the run's open gaps (the thread ledger
                  // hands them over)
                  setFollowupQuery("");
                  aiSearch.followup(composeGapsFollowup(gaps, t("ai_gaps_followup_body")), aiLang, researchMode);
                }}
                onRegenerate={() => {
                  // in-place re-run of the last run -- the same semantic the
                  // takeover's regenerate action carries (the button was a
                  // silent no-op here once)
                  aiSearch.retry(aiLang, researchMode, "");
                }}
                onRelated={(question) => {
                  setFollowupQuery("");
                  aiSearch.followup(question, aiLang, researchMode);
                }}
                onSetShape={(shape) => aiSearch.setShape(shape)}
                onSetTemplate={(template) => aiSearch.setTemplate(template)}
                onStop={() => {
                  aiSearch.stop();
                }}
                onSubmitClarify={(text) => {
                  aiSearch.submitClarify(text, aiLang, researchMode);
                }}
                onWrap={() => {
                  aiSearch.wrap();
                }}
                pendingControl={index === aiSearch.runs.length - 1 ? aiSearch.control : null}
                run={run}
                sourceMeta={runSourceMetas[index] ?? EMPTY_META}
              />
            ))}
            {aiSearch.phase !== "idle" && aiSearch.phase !== "error" ? (
              // Perplexica's floating follow-up, the takeover page's composer
              // in the thread page's own measure (no fog scrim -- it washed
              // out short content underneath)
              <div
                className="sticky bottom-[calc(1rem+env(safe-area-inset-bottom))] z-10 lg:me-[22rem] xl:me-[26rem]"
                ref={composerDockRef}
              >
                <form
                  aria-label={steering ? t("ai_steer_placeholder") : t("ai_search_followup")}
                  className={`overflow-hidden rounded-2xl border bg-surface shadow-card transition-colors focus-within:border-accent ${
                    steering ? "border-accent/60" : "border-line"
                  }`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    sendFollowup();
                  }}
                  ref={followupFormRef}
                >
                  {/* the ask composer rides the package realtime editor:
                      markdown lifts in place while typing; Enter submits
                      (boundary steer while streaming), Shift+Enter stays a
                      newline while idle and rides the preempt lane while
                      steering; IME composition owns Enter */}
                  <TipTapEditor
                    className="border-0 focus-within:border-transparent"
                    label={steering ? t("ai_steer_placeholder") : t("ai_search_followup")}
                    maxHeight="12rem"
                    onChange={setFollowupQuery}
                    onKeyDownCapture={(event) => {
                      if (event.nativeEvent.isComposing || event.key !== "Enter") {
                        return;
                      }
                      const sends = sendKey === "shift-enter-send" ? event.shiftKey : !event.shiftKey;
                      if (!sends) {
                        return;
                      }
                      event.preventDefault();
                      event.stopPropagation();
                      sendFollowup(event.shiftKey);
                    }}
                    placeholder={steering ? t("ai_steer_placeholder") : t("ai_search_followup")}
                    value={followupQuery}
                  />
                  <div className="px-5 pb-4">
                    <SteerChips chips={steer.chips} onReorder={steer.reorder} onRetract={steer.retract} />
                    <div className={`mt-3 flex items-center gap-2 ${steering ? "justify-end" : "justify-between"}`}>
                      {steering ? null : (
                        <DepthControls
                          mode={researchMode}
                          onChange={(value) => {
                            setResearchMode(value);
                          }}
                        />
                      )}
                      <div className="flex items-center gap-2">
                        <AttachmentPicker
                          disabled={aiSearch.phase !== "done"}
                          items={followupAttachments}
                          onChange={setFollowupAttachments}
                        />
                        {steering ? (
                          <button
                            aria-label={t("ai_steer_send")}
                            className={cn(ICON_BTN, "text-accent hover:bg-accent-soft hover:text-accent")}
                            disabled={!followupQuery.trim()}
                            onClick={() => {
                              sendFollowup(true);
                            }}
                            title={t("ai_steer_send")}
                            type="button"
                          >
                            <FastForward aria-hidden="true" className="size-4" />
                          </button>
                        ) : null}
                        <SendButton
                          disabled={!followupQuery.trim() || (steering ? false : aiSearch.phase !== "done")}
                          labels={{ send: steering ? t("ai_steer_send") : t("ai_search_followup") }}
                          onSend={() => {
                            followupFormRef.current?.requestSubmit();
                          }}
                          onSendKeyChange={setSendKey}
                          sendKey={sendKey}
                          sendKeyLabels={sendKeyLabels}
                        />
                      </div>
                    </div>
                  </div>
                </form>
              </div>
            ) : null}
          </div>
        ) : showMissing ? (
          <NotFound
            actionLabel={t("back_to_search")}
            className="pb-12 pt-16"
            description={t("knowledge_thread_not_found_hint")}
            icon={<MessageCircleQuestion className="size-7" />}
            onAction={() => {
              navigate("/");
            }}
            title={t("knowledge_thread_not_found")}
          />
        ) : null}
      </main>
      <HelpModal ai layout={settings.hotkeys} onClose={() => setHelpOpen(false)} open={helpOpen} />
    </Shell>
  );
}
