// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { EmptyState } from "@hezhijie0327/zjdesign";
import { MarkdownEditor } from "@hezhijie0327/zjdesign/editor";
import { scrollIntoViewAnimated, useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { MessageCircleQuestion, Zap } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { BootRunBody } from "@/components/BootGhosts.tsx";
import { HelpModal } from "@/components/HelpModal.tsx";
import { SubmitCircle } from "@/components/SearchBox.tsx";
import { Shell } from "@/components/Shell.tsx";
import type { AiSourceMeta } from "@/features/aiAnswer/aiOverview.ts";
import { focusSearchInput, type HotkeyTarget, useHotkeys } from "@/features/hotkeys.ts";
import { AiSearchRunSection } from "@/features/results/aiSearch/AiSearchRunSection.tsx";
import { AttachmentPicker } from "@/features/results/aiSearch/AttachmentPicker.tsx";
import { DepthControls } from "@/features/results/aiSearch/depth.tsx";
import { composeGapsFollowup } from "@/features/results/aiSearch/ledger.ts";
import type { AiSearchAttachment } from "@/features/results/aiSearch/runModel.ts";
import { SteerChips } from "@/features/results/aiSearch/SteerChips.tsx";
import { type AiSearchMode, useAiSearch } from "@/features/results/aiSearch/useAiSearch.ts";
import { useAiSteer } from "@/features/results/aiSearch/useAiSteer.ts";
import { themeLocaleTag, useLocale, useT } from "@/lib/i18n.ts";
import { useRouter } from "@/lib/router.tsx";
import { useSettings } from "@/lib/settings.ts";
import { PAPER_STRIP } from "@/lib/styles.ts";
import type { AiThreadPageData } from "@/lib/types.ts";

// the debug stage LAZY-loads behind the `debug` thread id: its fixture catalog is
// ~1,500 lines of QA-only data that otherwise rides EVERY real thread
// visit in the page chunk (the stage itself is a QA surface, never a
// user path)
const AiDebugStage = lazy(() =>
  import("@/features/results/aiSearch/AiDebugStage.tsx").then((m) => ({ default: m.AiDebugStage })),
);

/** The standalone AI conversation page (`/zjsearch/ask/thread/<uuid>`):
    the thread is
    restored from the browser's storage (the ONLY storage it has -- the
    server endpoint stays stateless) and follow-ups append to it.  A missing
    store entry (another browser, quota eviction) renders the empty state. */

/** The page entry: the literal `debug` thread id (/zjsearch/debug/thread)
    diverts to the AI debug stage (the UI's own audit surface -- fixture
    wire-event scripts through the real fold + renderers, no server
    surface, no tokens).  The divert lives on a HOOKLESS wrapper so the
    impl's hook order is unconditional. */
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
        <main className="mx-auto w-full max-w-3xl flex-1 px-4 pt-6 sm:px-6 lg:max-w-[68rem] xl:max-w-[72rem] lg:mb-[-3.5rem] lg:flex lg:flex-none lg:h-[calc(100vh-3.5rem)] lg:flex-col lg:overflow-hidden">
          <Suspense
            fallback={
              <div aria-busy="true" className="mt-4 space-y-5">
                <span className="zjs-skeleton block h-9 w-72 max-w-full" />
                <span className="zjs-skeleton block h-24 w-full" />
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
    reads the store (the per-tab mirror may miss; PGlite is the fallback)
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
  const [followupAttachments, setFollowupAttachments] = useState<AiSearchAttachment[]>([]);
  const [researchMode, setResearchMode] = useState<AiSearchMode>("balanced");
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
  // the resume is ASYNC now (it may read PGlite when this tab's mirror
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
    const raw = window.sessionStorage.getItem("zjs-overview-thread");
    if (!raw) {
      return;
    }
    let handoff: { q: string; thread: string } | null = null;
    try {
      handoff = JSON.parse(raw) as { q: string; thread: string };
    } catch {
      handoff = null;
    }
    if (!handoff || handoff.thread !== data.thread) {
      window.sessionStorage.removeItem("zjs-overview-thread");
      return;
    }
    followupHandoffFired.current = true;
    window.sessionStorage.removeItem("zjs-overview-thread");
    void aiSearch.followup(handoff.q, aiLang, researchMode);
  });
  // a follow-up appends its run section: bring the new question into view
  const runsCount = aiSearch.runs.length;
  const seenRuns = useRef(0);
  // no dependency array on purpose: the guard ref fires it on growth only
  useEffect(() => {
    const appended = runsCount > seenRuns.current;
    seenRuns.current = runsCount;
    if (!appended || runsCount < 2) {
      return;
    }
    const el = document.getElementById(`ai-run-${runsCount}`);
    if (el) {
      scrollIntoViewAnimated(el, "start");
    }
  });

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
  // the not-found empty state only shows AFTER the resume attempt resolved
  const showMissing = !resuming && !hasThread;

  // "?" opens the shortcuts help, `i`/`/` focus the composer; the
  // result-navigation keys have nothing to act on here (AI-only page)
  const [helpOpen, setHelpOpen] = useState(false);
  const { render: renderHelp, closing: helpClosing } = useExitPresence(helpOpen);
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
    <Shell globals={globals}>
      {/* the lg tail: main's old pb-44 moved into the last run's column
          (the rail's sticky runway -- see AiSearchRunSection) and the
          footer pulled up over that empty zone (lg:mb-[-3.5rem] ≥ the
          footer's height), so the sticky rail's constraint reaches the
          document's end and the rail never rides up near the bottom */}
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-44 pt-6 sm:px-6 lg:max-w-[68rem] xl:max-w-[72rem] lg:pb-0 lg:mb-[-3.5rem]">
        {resuming ? (
          <ThreadGhost />
        ) : hasThread ? (
          <div className="mt-4 space-y-8">
            {aiSearch.runs.map((run, index) => (
              <AiSearchRunSection
                isFirst={index === 0}
                isLast={index === aiSearch.runs.length - 1}
                key={run.runNo}
                live={index === aiSearch.runs.length - 1 && aiSearch.phase === "streaming"}
                onCite={(n) => {
                  // locate the cited source card in this run's grid (the
                  // takeover's jump language, scoped to the thread page).
                  // The lg rail is its own scroll container AND an absolute
                  // full-height column that contributes no page height --
                  // the WINDOW cannot scroll its content into view, so the
                  // card centers by the rail's own scrollTop (a static
                  // mobile rail falls back to the page scroll)
                  const root = document.getElementById(`ai-run-${run.runNo}`);
                  const card = root?.querySelector<HTMLElement>(`[data-ai-n="${n}"]`);
                  const rail = root?.parentElement?.querySelector("aside");
                  if (!card) {
                    return;
                  }
                  const flash = () => {
                    card.removeAttribute("data-ai-flash");
                    void card.offsetWidth;
                    card.setAttribute("data-ai-flash", "");
                    window.setTimeout(() => card.removeAttribute("data-ai-flash"), 1900);
                  };
                  if (rail && rail.scrollHeight > rail.clientHeight) {
                    const railRect = rail.getBoundingClientRect();
                    const cardRect = card.getBoundingClientRect();
                    rail.scrollTop += cardRect.top - railRect.top - railRect.height / 2 + cardRect.height / 2;
                    flash();
                    return;
                  }
                  scrollIntoViewAnimated(card, "center");
                  flash();
                }}
                onClearTemplate={() => aiSearch.clearTemplate()}
                onContinue={() => {
                  aiSearch.continue(aiLang, researchMode, "");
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
                run={run}
                sourceMeta={
                  run.sources.map((source) => ({
                    favicon: source.favicon ?? "",
                    domain: source.netloc ?? "",
                    // the global registry n: citedSourceRows matches by it
                    n: source.n,
                    t: source.title,
                    u: source.url,
                  })) as AiSourceMeta[]
                }
              />
            ))}
            {aiSearch.phase !== "idle" && aiSearch.phase !== "error" ? (
              // Perplexica's floating follow-up, the takeover page's composer
              // in the thread page's own measure (no fog scrim -- it washed
              // out short content underneath)
              <div className="sticky bottom-6 z-10 lg:me-[22rem] xl:me-[26rem]">
                <form
                  aria-label={steering ? t("ai_steer_placeholder") : t("ai_search_followup")}
                  className={`overflow-hidden rounded-2xl border bg-surface shadow-card transition-colors focus-within:border-accent ${
                    steering ? "border-accent/60" : "border-line"
                  }`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    sendFollowup();
                  }}
                >
                  {/* the ask composer rides the package markdown editor:
                      the toolbar wraps the selection (bold / italic / code /
                      lists) for quick MD edits; Enter submits (boundary
                      steer while streaming), Shift+Enter stays a newline
                      while idle and rides the preempt lane while steering;
                      IME composition owns Enter */}
                  <MarkdownEditor
                    autoGrow
                    className="border-0 focus-within:border-transparent"
                    label={steering ? t("ai_steer_placeholder") : t("ai_search_followup")}
                    onChange={setFollowupQuery}
                    onKeyDown={(event) => {
                      if (event.nativeEvent.isComposing || event.key !== "Enter") {
                        return;
                      }
                      if (event.shiftKey && !steering) {
                        return;
                      }
                      event.preventDefault();
                      sendFollowup(event.shiftKey);
                    }}
                    placeholder={steering ? t("ai_steer_placeholder") : t("ai_search_followup")}
                    textareaClassName="text-base"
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
                            className="grid size-9 place-items-center rounded-full text-accent transition-colors hover:bg-accent-soft disabled:pointer-events-none disabled:opacity-40"
                            disabled={!followupQuery.trim()}
                            onClick={() => {
                              sendFollowup(true);
                            }}
                            title={t("ai_steer_send")}
                            type="button"
                          >
                            <Zap aria-hidden="true" className="size-4" />
                          </button>
                        ) : null}
                        <SubmitCircle
                          disabled={!followupQuery.trim() || (steering ? false : aiSearch.phase !== "done")}
                          label={steering ? t("ai_steer_send") : t("ai_search_followup")}
                          send
                        />
                      </div>
                    </div>
                  </div>
                </form>
              </div>
            ) : null}
          </div>
        ) : showMissing ? (
          // the empty-state contract: the notice sits on the family paper
          // ground (torn note + two tape corners via PaperEmpty) — the one
          // gold PAPER_STRIP, same action language as the 404
          <EmptyState
            className="mt-24"
            heading="h1"
            icon={<MessageCircleQuestion />}
            line={t("knowledge_thread_not_found_hint")}
            title={t("knowledge_thread_not_found")}
          >
            <button
              className={`${PAPER_STRIP} -rotate-1 px-4 py-2 text-accent-contrast [--strip:var(--accent-strong)] hover:[--strip:var(--accent-strong-hover)]`}
              onClick={() => {
                navigate("/");
              }}
              type="button"
            >
              {t("back_to_search")}
            </button>
          </EmptyState>
        ) : null}
      </main>
      {renderHelp ? (
        <HelpModal ai closing={helpClosing} layout={settings.hotkeys} onClose={() => setHelpOpen(false)} />
      ) : null}
    </Shell>
  );
}
