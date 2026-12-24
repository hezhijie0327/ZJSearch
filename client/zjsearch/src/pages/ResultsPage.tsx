// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Alert, Pagination } from "@hezhijie0327/zjdesign";
import {
  type AiSourceMeta,
  aiSourceMeta,
  answerFacts,
  buildAiContext,
  citedSourceNumbers,
  collectAiImages,
  OverviewCard,
  OverviewTrigger,
  splitAnswerStream,
  useCopyToast,
} from "@hezhijie0327/zjdesign/ai";
import { Wordmark } from "@hezhijie0327/zjdesign/brand";
import { animateScroll, scrollIntoViewAnimated } from "@hezhijie0327/zjdesign/hooks";
import { BackToTop } from "@hezhijie0327/zjdesign/layout";
import {
  Answers,
  CacheUrlProvider,
  CalculatorAnswer,
  Corrections,
  DebugPanels,
  detectResultsLayout,
  InfiniteScrollSentinel,
  Infobox,
  NoResults,
  ResultSkeleton,
  ResultsSettingsProvider,
  ResultsView,
  Sidebar,
  SuggestionsBox,
  tryEvaluateExpression,
} from "@hezhijie0327/zjdesign/results";
import { SCROLLBAR_NONE } from "@hezhijie0327/zjdesign/styles";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { HelpModal } from "@/components/HelpModal.tsx";
import { Link } from "@/components/Link.tsx";
import { SearchBox } from "@/components/SearchBox.tsx";
import { CategoryTabs, type FilterValues, SearchFilters } from "@/components/SearchControls.tsx";
import { HeaderActions, Shell } from "@/components/Shell.tsx";
import { AiBootGhost } from "@/features/ai/engine/AiBootGhost.tsx";
import { AiSearchRunSection } from "@/features/ai/engine/AiSearchRunSection.tsx";
import { flashCard } from "@/features/ai/engine/citationFlash.ts";
import { parseDepthMode } from "@/features/ai/engine/depth.tsx";
import { FollowUpComposer } from "@/features/ai/engine/FollowUpComposer.tsx";
import { composeGapsFollowup } from "@/features/ai/engine/ledger.ts";
import { OverviewFollowup } from "@/features/ai/engine/OverviewFollowup.tsx";
import { writeOverviewHandoff } from "@/features/ai/engine/overviewHandoff.ts";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import { scrollRunHeadIntoView } from "@/features/ai/engine/runScroll.ts";
import { type AiSearchMode, type AiSearchRun, useAiSearch } from "@/features/ai/engine/useAiSearch.ts";
import { useAiSteer } from "@/features/ai/engine/useAiSteer.ts";
import { useOverview } from "@/features/ai/engine/useOverview.ts";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { useComposerDock } from "@/lib/composerDock.ts";
import { readCookie } from "@/lib/cookies.ts";
import { focusSearchInput, useHotkeys } from "@/lib/hotkeys.ts";
import { themeLocaleTag, useLocale, useT } from "@/lib/i18n/instance.ts";
import { recallPages } from "@/lib/kb/recall.ts";
import { threadUrl } from "@/lib/kb/shared.ts";
import { useRouter } from "@/lib/router.tsx";
import { buildSearchUrl, fetchSearchPage, parseSearchUrl, shareableSearchUrl } from "@/lib/searchParams.ts";
import { useHasPlugin, useSettings } from "@/lib/settings.ts";
import type { AnswerData, ResultItem, SearchPageData } from "@/lib/types.ts";
import { useSendKeyBehavior, useSendKeyLabels } from "@/lib/useSendKey.ts";
import { useWheelForwarding } from "@/lib/wheelChain.ts";

/** stable empty set: the derived aiCited must not churn the apply effect
    when the marks are invalidated (a fresh identity per render would) */
const EMPTY_AI_CITED: ReadonlySet<number> = new Set();

/** stable empty citation meta: the `?? []` fallback of the per-run meta
    must keep its identity or the section memo would defeat itself */
const EMPTY_META: AiSourceMeta[] = [];

/** A structured answer's compact-panel content as the overview's context
    text: weather, translations and any future third-party payload carry
    no `answer` field, but the model must read what the card shows --
    the generic fallback flattens whatever scalar values the payload has. */
function overviewAnswerText(entry: AnswerData): { text: string; data?: Record<string, unknown> } | null {
  if ("answer" in entry && entry.answer.trim()) {
    return {
      text: entry.answer,
      data: "data" in entry && entry.data ? (entry.data as Record<string, unknown>) : undefined,
    };
  }
  if (entry.template === "answer/weather.html") {
    const current = entry.current;
    const condition =
      current.summary ||
      [current.temp_c != null ? `${current.temp_c}°C` : "", current.condition].filter(Boolean).join(", ");
    const bits = [
      current.location_name,
      condition,
      current.feels_like != null ? `feels_like ${current.feels_like}°C` : "",
      current.wind ? `wind ${current.wind}${current.wind_speed != null ? ` ${current.wind_speed} km/h` : ""}` : "",
      current.humidity != null ? `humidity ${current.humidity}%` : "",
      current.pressure != null ? `pressure ${current.pressure} hPa` : "",
    ];
    // the card's DAILY strip rides the context too: date, condition,
    // hi/lo -- the model reads the same days the user sees
    const days = new Map<string, { hi: number; lo: number; condition: string }>();
    for (const slot of entry.forecasts) {
      if (!slot.date_iso) {
        continue;
      }
      const row = days.get(slot.date_iso) ?? { hi: slot.temp_c, lo: slot.temp_c, condition: slot.condition };
      row.hi = Math.max(row.hi, slot.temp_c);
      row.lo = Math.min(row.lo, slot.temp_c);
      days.set(slot.date_iso, row);
    }
    if (days.size > 0) {
      bits.push(
        `forecast: ${[...days]
          .map(([date, row]) => `${date} ${row.condition} ${Math.round(row.hi)}/${Math.round(row.lo)}°C`)
          .join("; ")}`,
      );
    }
    return {
      text: bits.filter(Boolean).join(" "),
      data: { service: entry.service, current, forecasts: entry.forecasts } as Record<string, unknown>,
    };
  }
  if (entry.template === "answer/translations.html") {
    const first = entry.translations[0];
    if (!first) {
      return null;
    }
    const parts = [first.text];
    if (first.transliteration) {
      parts.push(`(${first.transliteration})`);
    }
    if (first.definitions.length > 0) {
      parts.push(`definitions: ${first.definitions.slice(0, 4).join(" / ")}`);
    }
    if (first.synonyms.length > 0) {
      parts.push(`synonyms: ${first.synonyms.slice(0, 6).join(", ")}`);
    }
    if (first.examples.length > 0) {
      parts.push(`examples: ${first.examples.slice(0, 2).join(" | ")}`);
    }
    return { text: parts.join(" "), data: { translations: entry.translations } as Record<string, unknown> };
  }
  if ("data" in entry && entry.data) {
    const facts = answerFacts(entry.data as Record<string, unknown>);
    return facts ? { text: facts, data: entry.data as Record<string, unknown> } : null;
  }
  return null;
}

export function ResultsPage({ data }: { data: SearchPageData }) {
  const t = useT();
  const copyToast = useCopyToast();
  const { navigate, search, loading, error, href } = useRouter();
  const { openOverlay } = useOverlay();
  const hasPlugin = useHasPlugin();
  const infiniteScroll = hasPlugin("infiniteScroll");

  const globals = data.globals;
  const [selectedCategories, setSelectedCategories] = useState<string[]>(
    data.selected_categories.length > 0 ? data.selected_categories : [globals.default_category],
  );
  useEffect(() => {
    setSelectedCategories(data.selected_categories.length > 0 ? data.selected_categories : [globals.default_category]);
  }, [data, globals.default_category]);

  // the URL is the source of truth for the active filter values
  // biome-ignore lint/correctness/useExhaustiveDependencies: URL is the source of truth
  const urlParams = useMemo(() => {
    try {
      return parseSearchUrl(new URL(window.location.href));
    } catch {
      return null;
    }
  }, [href]);

  // one literal for the URL→filter mapping so init and re-sync cannot drift
  const filterValuesFrom = (): FilterValues => ({
    language: urlParams?.language ?? data.current_language ?? globals.language,
    time_range: urlParams?.time_range ?? data.time_range ?? "",
    safesearch: urlParams?.safesearch ?? globals.safesearch,
    search_language: data.search_language,
  });

  const [filterValues, setFilterValues] = useState<FilterValues>(filterValuesFrom);
  // the AI output language follows the ACTIVE UI language (the i18n
  // runtime's locale — the server preference alone can be a stale default
  // while the UI actually renders in the browser language)
  const uiLocale = useLocale();
  // the AI reply language as a RESOLVED catalog tag (zh-CN | en): the raw
  // locale falls back like the UI does, server-side stays a data table
  const aiLang = themeLocaleTag(uiLocale || globals.locale || "en");
  const overview = useOverview(globals.ai_overview, aiLang);
  // AI Search mode: the [classic|AI] switch writes `ai=1` into the URL; the
  // panel leads the results column and auto-runs once the results settle
  const aiSearchCap = globals.ai_search;
  const aiModeRaw = urlParams?.ai === true || globals.ai_mode === true;
  const aiMode = aiModeRaw && Boolean(aiSearchCap);
  const aiSearch = useAiSearch(aiSearchCap);

  // re-sync filters after any navigation (back/forward, payload change);
  // a new search invalidates the Quick Answer and its citation marks
  // biome-ignore lint/correctness/useExhaustiveDependencies: URL is the source of truth
  useEffect(() => {
    setFilterValues(filterValuesFrom());
    // the research depth re-reads the URL too: back/forward between
    // searches with different `mode` params must restore the picker
    setResearchMode(parseDepthMode(urlParams?.mode));
    overview.reset();
    aiSearch.reset();
    aiSearchRan.current = false;
    aiOverviewRan.current = false;
    setAiMarks(null);
  }, [href]);

  const settings = useSettings();
  const [helpOpen, setHelpOpen] = useState(false);
  const [hotkeysSelected, setHotkeysSelected] = useState(-1);
  const listRef = useRef<HTMLDivElement | null>(null);
  // the cross-run citation locate: a chip naming another run's source
  // routes here to the owning section (see onRunCite below)
  const [citeRequest, setCiteRequest] = useState<{ runNo: number; n: number; seq: number } | null>(null);
  const citeSeq = useRef(0);
  // the fixed workspace's wheel landline: wheel over the rail, the gutter
  // or the blank page margin forwards to the answer column (the locked
  // window would swallow it) — lg only, the hook self-gates below it
  useWheelForwarding(aiMode, () => listRef.current);
  // identity anchors for the per-run cumulative citation meta (see
  // runSourceMetas): the last runs array and the meta arrays it produced
  const runSourceMetaRuns = useRef<AiSearchRun[]>([]);
  const runSourceMetaOut = useRef<AiSourceMeta[][]>([]);
  const hrefRef = useRef(href);
  hrefRef.current = href;
  const [followupQuery, setFollowupQuery] = useState("");
  const [sendKey, setSendKey] = useSendKeyBehavior();
  const sendKeyLabels = useSendKeyLabels();
  const followupFormRef = useRef<HTMLFormElement>(null);
  const composerDockRef = useRef<HTMLDivElement>(null);
  const [followupAttachments, setFollowupAttachments] = useState<AiSearchAttachment[]>([]);
  // the composer's guide lane: while the run streams the SAME input box
  // steers it (Enter = next boundary, Shift+Enter/⚡ = preempt)
  const steering = aiSearch.phase === "streaming";
  const steer = useAiSteer(aiSearch);
  // the hero's depth pick travels as the `mode` URL param (validated --
  // anything unknown falls back to balanced)
  const [researchMode, setResearchMode] = useState<AiSearchMode>(() =>
    parseDepthMode(new URLSearchParams(window.location.search).get("mode")),
  );
  // the decision model's depth move follows the composer: the depth
  // probe's tier fold re-stamps the streaming run's mode and the
  // follow-up submits researchMode -- adopt it on every CHANGE of the
  // last run's depth (a manual pick never rewrites run.mode, so it
  // always outranks; the URL param keeps riding the displayed value
  // through buildParams)
  const lastRunMode = aiSearch.runs[aiSearch.runs.length - 1]?.mode;
  const seenRunMode = useRef<AiSearchMode | undefined>(undefined);
  useEffect(() => {
    if (lastRunMode && lastRunMode !== seenRunMode.current && lastRunMode !== "overview") {
      setResearchMode(lastRunMode);
    }
    seenRunMode.current = lastRunMode;
  }, [lastRunMode]);
  // one submit body for the composer's form, its Enter key and the ⚡ —
  // `preempt` only means something while steering (the in-flight turn is
  // cut and the run continues on the steered course)
  const sendFollowup = (preempt = false) => {
    const value = followupQuery.trim();
    if (!value) {
      return;
    }
    setFollowupQuery("");
    if (steering) {
      steer.send(value, preempt);
      return;
    }
    aiSearch.followup(value, aiLang, researchMode, filterValues.search_language, followupAttachments);
    setFollowupAttachments([]);
  };
  const [appended, setAppended] = useState<ResultItem[]>([]);
  const [appendState, setAppendState] = useState<"idle" | "loading" | "error" | "done">("idle");
  const appendedHref = useRef(href);
  // last page actually loaded by load-more (data.pageno NEVER changes during
  // append -- reading data.pageno + 1 forever re-fetched page 2 in a loop),
  // plus a synchronous ref re-entry lock against same-tick double ticks
  const loadedPageRef = useRef(data.pageno);
  const appendBusyRef = useRef(false);

  useEffect(() => {
    if (appendedHref.current !== href) {
      appendedHref.current = href;
      setAppended([]);
      setAppendState("idle");
      loadedPageRef.current = data.pageno;
      appendBusyRef.current = false;
    }
  }, [href, data.pageno]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: href is the trigger
  useEffect(() => {
    setHotkeysSelected(-1);
  }, [href]);

  const buildParams = (
    overrides?: Partial<{
      q: string;
      categories: string[];
      pageno: number;
      language: string;
      time_range: string;
      safesearch: number;
      ai: boolean;
    }>,
  ) => ({
    q: overrides?.q ?? data.q,
    categories: overrides?.categories ?? selectedCategories,
    pageno: overrides?.pageno ?? data.pageno,
    language: overrides?.language ?? filterValues.language,
    time_range: overrides?.time_range ?? filterValues.time_range,
    safesearch: overrides?.safesearch ?? filterValues.safesearch,
    timeout_limit: data.timeout_limit || undefined,
    ai: overrides?.ai ?? (aiModeRaw || globals.ai_mode || undefined),
    // the hero's depth pick travels along; searchParamEntries only serializes
    // it when the ai flag is set, so classic URLs stay clean
    mode: researchMode,
    engine_data: data.engine_data && Object.keys(data.engine_data).length > 0 ? data.engine_data : undefined,
  });

  const submitQuery = (q: string) => {
    // a bang search pins its resolved category into selectedCategories; a
    // plain follow-up query must fall back to the user's default category
    // (the preferences cookie) instead of silently keeping the bang's
    const previousWasBang = data.q.trim().startsWith("!");
    const nextIsBang = q.trim().startsWith("!");
    const cookieDefault = readCookie("categories")?.split(",").filter(Boolean);
    const categories =
      previousWasBang && !nextIsBang
        ? cookieDefault && cookieDefault.length > 0
          ? cookieDefault
          : [globals.default_category]
        : selectedCategories;
    search(buildParams({ q, pageno: 1, categories }));
  };

  const onSearchCategories = (categories: string[]) => {
    setSelectedCategories(categories);
    search(buildParams({ categories, pageno: 1 }));
  };

  // the results-column pill's AI hop: the suggestion panel's last row (or
  // Option/Alt+Enter) leaves the results frame for the takeover at the
  // balanced depth -- the hero card owns the depth choice
  const askInAi = (q: string) => {
    search({
      q,
      categories: selectedCategories,
      language: filterValues.language,
      time_range: filterValues.time_range,
      safesearch: filterValues.safesearch,
      pageno: 1,
      ai: true,
      mode: "balanced",
    });
  };

  const onFilters = (next: Partial<FilterValues>) => {
    // filters apply on the next search submit (magnifier / Enter / explicit
    // Apply filters pill) — switching one alone must not fire a new search
    setFilterValues((prev) => ({ ...prev, ...next }));
  };
  // the filters the current page's results were ACTUALLY fetched with:
  // page turns and load-more append from THIS set, never the draft
  const appliedFilters = filterValuesFrom();
  const filtersDirty =
    filterValues.language !== appliedFilters.language ||
    filterValues.time_range !== appliedFilters.time_range ||
    filterValues.safesearch !== appliedFilters.safesearch;
  const applyFilters = () => {
    search(buildParams({ pageno: 1 }));
  };

  const onPage = (pageno: number) => {
    search(
      buildParams({
        pageno,
        language: appliedFilters.language,
        time_range: appliedFilters.time_range,
        safesearch: appliedFilters.safesearch,
      }),
    );
  };
  const onPageRef = useRef(onPage);
  onPageRef.current = onPage;

  const loadNextPage = useRef(() => {});
  loadNextPage.current = () => {
    if (appendBusyRef.current || appendState === "loading" || appendState === "done") {
      return;
    }
    appendBusyRef.current = true;
    setAppendState("loading");
    // guard against the mid-flight navigation race: if the user submits a
    // new query while page N+1 is fetching, the reset effect has already
    // cleared `appended` — the stale response must not paste into it
    const hrefAtStart = href;
    const targetPage = loadedPageRef.current + 1;
    const nextParams = buildParams({
      pageno: targetPage,
      language: appliedFilters.language,
      time_range: appliedFilters.time_range,
      safesearch: appliedFilters.safesearch,
    });
    void fetchSearchPage(nextParams, globals.method)
      .then((next) => {
        appendBusyRef.current = false;
        if (appendedHref.current !== hrefAtStart) {
          return;
        }
        loadedPageRef.current = next.pageno || targetPage;
        setAppended((prev) => {
          const seen = new Set([...data.results.map((r) => r.url), ...prev.map((r) => r.url)]);
          const fresh = next.results.filter((item) => {
            if (seen.has(item.url)) {
              return false;
            }
            seen.add(item.url);
            return true;
          });
          return fresh.length > 0 ? [...prev, ...fresh] : prev;
        });
        // data.paging is an optimistic engine capability flag: stop when it
        // turns false OR when a fetched page yields zero fresh results, so an
        // empty optimistic page never spins the sentinel forever
        setAppendState(next.paging && next.results.length > 0 ? "idle" : "done");
      })
      .catch(() => {
        appendBusyRef.current = false;
        if (appendedHref.current !== hrefAtStart) {
          return;
        }
        setAppendState("error");
      });
  };
  const handleInfiniteNext = useCallback(() => {
    loadNextPage.current();
  }, []);

  // ----- keyboard navigation (default / vim layouts) -----
  // navigable cards are marked with data-hotkey-index (the index into
  // allResults); grids without per-result cards (images) are skipped
  const selectedCard = () => {
    if (hotkeysSelected < 0 || !listRef.current) {
      return undefined;
    }
    return listRef.current.querySelector<HTMLElement>(`[data-hotkey-index="${hotkeysSelected}"]`) ?? undefined;
  };
  const hotkeyTarget = {
    move: (delta: number) => {
      const cards = listRef.current
        ? Array.from(listRef.current.querySelectorAll<HTMLElement>("[data-hotkey-index]"))
        : [];
      if (cards.length === 0) {
        return;
      }
      const pos =
        hotkeysSelected < 0 ? -1 : cards.findIndex((card) => card.dataset.hotkeyIndex === String(hotkeysSelected));
      const next = cards[Math.min(cards.length - 1, Math.max(0, pos + delta))];
      if (!next) {
        return;
      }
      scrollIntoViewAnimated(next, "center");
      setHotkeysSelected(Number(next.dataset.hotkeyIndex));
    },
    open: (newTab: boolean) => {
      const href = selectedCard()?.querySelector("a[href]")?.getAttribute("href");
      if (href) {
        // o/Enter follows the "results in new tabs" preference, t/v forces it
        if (newTab || globals.results_on_new_tab) {
          window.open(href, "_blank", "noopener,noreferrer");
        } else {
          window.location.assign(href);
        }
      }
    },
    yank: () => {
      const url = selectedCard()?.querySelector("a[href]")?.getAttribute("href");
      if (url) {
        copyToast(url);
      }
    },
    page: (delta: number) => {
      const next = data.pageno + delta;
      if (next >= 1 && (delta < 0 || data.paging)) {
        onPageRef.current(next);
      }
    },
    focusSearch: focusSearchInput,
  };
  useHotkeys(settings.hotkeys, hotkeyTarget, () => {
    setHelpOpen((open) => !open);
  });

  // the server returns its DISPLAY order (score, then a same-category
  // clustering meant for block reading); the theme shows the ranking
  // itself, so the merged list -- first page AND the infinite-scroll
  // pages -- is re-sorted by score.  One rule for the page and for the
  // AI feed: rank by the engines' score, never by the block layout.
  // Rank the base page by score; append load-more pages AFTER it in arrival
  // order (SearXNG scores are per-page: re-sorting everything together made
  // results the reader was already reading jump around on every append).
  const allResults = useMemo(() => {
    const base = [...data.results].sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
    const seen = new Set(base.map((item) => item.url));
    const extra: ResultItem[] = [];
    for (const item of appended) {
      if (!seen.has(item.url)) {
        seen.add(item.url);
        extra.push(item);
      }
    }
    return [...base, ...extra];
  }, [data.results, appended]);

  // AI Search auto-run: once per search, after the results settled.  The raw
  // results are NOT fed to the agent as a seed — with reference material in
  // the prompt the model skips the search_web calls and answers directly
  // (live-verified against LM Studio + qwen3.6), defeating the whole "AI
  // drives the searches" point.  The agent runs on the question alone.
  const aiSearchRan = useRef(false);
  // the conversation's canonical address: a refresh lands on the thread
  // page and restores from the server store (the takeover view stays
  // mounted -- replaceState only rewrites the entry's url)
  useEffect(() => {
    if (!aiMode || !aiSearch.threadId) {
      return;
    }
    window.history.replaceState(null, "", threadUrl(aiSearch.threadId));
  }, [aiMode, aiSearch.threadId]);
  // no dependency array on purpose: the guard ref makes it run once per
  // search.  allResults is deliberately NOT a gate — the takeover page has
  // no classic results to wait for (the server skipped the raw fan-out) —
  // and neither is the pending flag: the run starts from the BOOT payload's
  // q (identical to the real payload's) so the research begins while the
  // boot round-trip settles, and the takeover's own shape replaces the
  // boot ghost within the first frames
  useEffect(() => {
    if (!aiMode || !data.q || error || aiSearchRan.current) {
      return;
    }
    aiSearchRan.current = true;
    // the index hero hands staged images over through sessionStorage (the
    // first question is URL-borne and cannot carry bytes) -- pick them up
    // at run start and clear the hand-off
    const handoff = window.sessionStorage.getItem("zjs-attach-handoff");
    const handoffAttachments = handoff ? (JSON.parse(handoff) as AiSearchAttachment[]) : [];
    if (handoff) {
      window.sessionStorage.removeItem("zjs-attach-handoff");
    }
    // the template PICK is the run rail's output-structure control -- the start
    // request carries no template (the run-time pick rides run/control)
    aiSearch.start(data.q, aiLang, researchMode, filterValues.search_language, handoffAttachments);
  });
  // AI Overview auto-open (audit/QA deep link): `&ai_overview=1` opens the
  // answer card WITHOUT a click once the results settled -- the Lighthouse
  // gate audits the overview UI on a page load alone (it cannot interact),
  // and a QA session can deep-link straight into the card.
  const aiOverviewRan = useRef(false);
  // no dependency array on purpose: the guard ref makes it run once per search
  useEffect(() => {
    const auto =
      !showSkeletons &&
      !error &&
      !aiOverviewRan.current &&
      Boolean(globals.ai_overview) &&
      new URLSearchParams(window.location.search).get("ai_overview") === "1" &&
      allResults.length > 0;
    if (!auto) {
      return;
    }
    aiOverviewRan.current = true;
    const overviewBuild = buildAiContext(allResults, data.infoboxes, aiRecall, overviewAnswers);
    overview.toggle(data.q, overviewBuild.context, aiImages, overviewBuild.sources);
  });
  // a hand-crafted ?ai=1 (or the feature switched off mid-session) without
  // the capability: the server ran no classic search either — fall back to
  // the classic page so the user is never stuck on an empty takeover
  // no dependency array on purpose: fires once per navigation state
  useEffect(() => {
    if (aiModeRaw && !aiSearchCap && !showSkeletons && !loading) {
      search(buildParams({ ai: false }), { replace: true });
    }
  });
  // citation chips of run N resolve against the thread's sources up to and
  // including that run: a follow-up may cite earlier [n] sources, so its
  // meta stays cumulative while each run's grid shows only its own finds.
  // IDENTITY STABILITY IS THE POINT: the runs array is rebuilt by every
  // NDJSON chunk, but settled run OBJECTS keep identity — when a run object
  // is unchanged its cumulative meta array is REUSED, so a settled
  // section's memo holds and its markdown is not re-parsed per chunk.
  const runSourceMetas = useMemo(() => {
    const prevRuns = runSourceMetaRuns.current;
    const prevMetas = runSourceMetaOut.current;
    const out: AiSourceMeta[][] = [];
    let cumulative: AiSourceMeta[] = [];
    aiSearch.runs.forEach((run, index) => {
      if (prevRuns[index] === run && prevMetas[index]) {
        cumulative = prevMetas[index];
      } else {
        cumulative = [
          ...cumulative,
          ...run.sources.map((source) => ({
            // the AUTHORITATIVE lanes have no site of their own: an
            // instant answer shows its engine, and the chip's lane label
            // covers the rest; every URL-bearing kind keeps the netloc
            domain: source.kind === "answer" ? (source.engines?.[0] ?? "") : source.netloc,
            favicon: source.favicon,
            // the global registry n: the document-local citation map
            // matches rows by it (citedSourceRows)
            n: source.n,
            // an entity infobox carries a source url -- the chip wears the
            // result treatment (domain + favicon); only the URL-less direct
            // answer is a lane chip
            kind: source.kind === "answer" ? ("answer" as const) : undefined,
            t: source.title,
            u: source.url,
          })),
        ];
      }
      out[index] = cumulative;
    });
    runSourceMetaRuns.current = aiSearch.runs;
    runSourceMetaOut.current = out;
    return out;
  }, [aiSearch.runs]);
  // The run sections are memoized with their handler props excluded, so
  // those handlers must be IMMUNE to stale closures: they read the live
  // state through refs.  A depth pick or filter change made after a run
  // settled must reach that run's Related/Regenerate/Fallback buttons.
  const aiSearchRef = useRef(aiSearch);
  aiSearchRef.current = aiSearch;
  const aiViewState = { aiLang, data, filterValues, globals, researchMode, uiLocale };
  const aiViewStateRef = useRef(aiViewState);
  aiViewStateRef.current = aiViewState;
  const buildParamsRef = useRef<(overrides?: Parameters<typeof buildParams>[0]) => ReturnType<typeof buildParams>>(
    (overrides) => buildParams(overrides),
  );
  buildParamsRef.current = (overrides) => buildParams(overrides);
  const onRunCite = useCallback((_runIndex: number, index: number) => {
    // a citation this run never gathered: the registry numbers sources
    // across runs, so the card lives in the owning run's rail -- hand the
    // locate to that section (its cap/filter expansion runs there)
    const owner = aiSearchRef.current.runs.find((r) => r.sources.some((s) => s.n === index));
    if (!owner) {
      return;
    }
    citeSeq.current += 1;
    setCiteRequest({ runNo: owner.runNo, n: index, seq: citeSeq.current });
  }, []);
  const onRunContinue = useCallback(() => {
    const view = aiViewStateRef.current;
    aiSearchRef.current.continue(view.aiLang, view.filterValues.search_language);
  }, []);
  const onRunFallback = useCallback(() => {
    search(buildParamsRef.current({ ai: false }), { replace: true });
  }, [search]);
  const onRunRegenerate = useCallback(() => {
    const view = aiViewStateRef.current;
    // in-place re-run of the last run (retry or regenerate): the thread
    // and its numbered sources survive, only the section starts over
    aiSearchRef.current.retry(view.aiLang, view.researchMode, view.filterValues.search_language);
  }, []);
  const onRunRelated = useCallback((question: string) => {
    const view = aiViewStateRef.current;
    setFollowupQuery("");
    aiSearchRef.current.followup(question, view.aiLang, view.researchMode, view.filterValues.search_language);
  }, []);
  const onRunGapsFollowup = useCallback(
    (gaps: { q: string }[]) => {
      // the open-gaps card's continue-research action: a follow-up run on
      // the run's open gaps (the thread ledger hands them over)
      const view = aiViewStateRef.current;
      setFollowupQuery("");
      aiSearchRef.current.followup(
        composeGapsFollowup(gaps, t("ai_gaps_followup_body")),
        view.aiLang,
        view.researchMode,
        view.filterValues.search_language,
      );
    },
    [t],
  );
  useComposerDock(composerDockRef, aiSearch.phase !== "idle" && aiSearch.phase !== "error");

  const onRunStop = useCallback(() => {
    aiSearchRef.current.stop();
  }, []);
  // the awaiting run's clarify card was answered (or skipped): its
  // research starts on the SAME run, informed by the confirmed direction
  const onRunClarify = useCallback((text: string | null) => {
    const view = aiViewStateRef.current;
    aiSearchRef.current.submitClarify(text, view.aiLang, view.researchMode, view.filterValues.search_language);
  }, []);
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
    scrollRunHeadIntoView(runsCount, listRef.current);
  });
  // "jump to latest" on long threads (morphic's scroll-to-bottom): the
  // scrolled-up reader gets a one-hop way back to the live run + composer
  const [jumpLatest, setJumpLatest] = useState(false);
  // the AI page's floating BOTTOM chrome that shares the back-to-top
  // chip's corner below lg: the follow-up composer (mounted from the
  // run's start through the settled page) and the browser takeover's
  // wait bar (a live wait_user window; its view derivation mirrors
  // AiSearchRunSection's).  Either one stands the chip down on mobile.
  const composerLive = aiSearch.phase !== "idle" && aiSearch.phase !== "error";
  const lastRun = aiSearch.runs[aiSearch.runs.length - 1];
  const waitBarLive =
    (lastRun?.browser ?? Object.values(lastRun?.browserSessions ?? {}).find((item) => item.img))?.waitLeft !==
    undefined;
  useEffect(() => {
    if (!aiMode) {
      return;
    }
    const onScroll = () => {
      const col = listRef.current;
      if (col && window.matchMedia("(min-width: 1024px)").matches) {
        setJumpLatest(col.scrollHeight - col.clientHeight - col.scrollTop > 480);
      } else {
        const fromBottom = document.documentElement.scrollHeight - window.innerHeight - window.scrollY;
        setJumpLatest(fromBottom > 480);
      }
    };
    onScroll();
    const col = listRef.current;
    window.addEventListener("scroll", onScroll, { passive: true });
    col?.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      col?.removeEventListener("scroll", onScroll);
    };
  }, [aiMode]);
  const aiImages = useMemo(() => collectAiImages(allResults), [allResults]);
  // the knowledge base's recall for the AI Overview: computed once per
  // search (a click-time recall would stall the card's first paint on an
  // embedding round trip); a fresh search invalidates it via the query.
  // OFF the critical window: the recall costs an embedding round trip --
  // on LOAD it ate the whole performance budget of every classic search
  // page.  A human cannot reach the overview trigger before the idle
  // callback fires; the ai_overview=1 deep link (Lighthouse's own page)
  // recalls IMMEDIATELY -- its card auto-opens before any idle tick.
  const [aiRecall, setAiRecall] = useState<Array<{ url: string; title: string; text: string }>>([]);
  const knowledgeCap = Boolean((globals as { knowledge?: unknown }).knowledge);
  useEffect(() => {
    setAiRecall([]);
    if (data.pending || !data.q || !knowledgeCap) {
      // knowledge store capability off: never call the disabled recall
      // endpoint (its 404 logged a console error on every overview page)
      return;
    }
    let cancelled = false;
    const run = () => {
      if (cancelled) {
        return;
      }
      // rerank stays OFF on this eager path: the classic page's hover
      // prewarm spends nothing beyond the fusion -- the rerank tier is
      // the run-time recall's (useAiSearch's default-on calls)
      recallPages(data.q, 2, { rerank: false })
        .then((hits) => {
          if (!cancelled) {
            setAiRecall(hits);
          }
        })
        .catch(() => {
          /* the recall is a bonus context line -- silence on failure */
        });
    };
    if (new URLSearchParams(window.location.search).has("ai_overview")) {
      // the deep link auto-opens the card: recall NOW
      run();
      return () => {
        cancelled = true;
      };
    }
    // INTENT prewarm: the recall costs an embedding round trip -- on LOAD
    // it ate every classic page's performance budget.  A human signals
    // intent (pointer/focus/touch) a beat before clicking the trigger:
    // prewarm then, so the card's context is warm at the click while the
    // load window pays nothing.  (Automated audits never hover -- by
    // design: the corpus is a server read, not a payload the page owes the
    // wire.)
    const kick = () => {
      for (const signal of SIGNALS) {
        window.removeEventListener(signal, kick);
      }
      run();
    };
    const SIGNALS = ["pointerenter", "focusin", "touchstart", "keydown"];
    for (const signal of SIGNALS) {
      window.addEventListener(signal, kick, { once: true, passive: true });
    }
    return () => {
      cancelled = true;
      for (const signal of SIGNALS) {
        window.removeEventListener(signal, kick);
      }
    };
  }, [data.q, data.pending, knowledgeCap]);
  // the direct-answers lane fed to the overview: the SAME list the page
  // renders (slot = the answer's index in the payload, the card's locate
  // key) and the SAME list the context numbers -- one source of truth
  const overviewAnswers = useMemo(() => {
    // EVERY answer enters the overview's context, text field or not; the
    // page renders ONE merged weather card (the longest coverage), so the
    // context numbers that same card once -- a second weather engine's
    // slot would have no card to land on
    const weather: Array<{ entry: Extract<AnswerData, { template: "answer/weather.html" }>; index: number }> = [];
    data.answers.forEach((entry, index) => {
      if (entry.template === "answer/weather.html") {
        weather.push({ entry, index });
      }
    });
    let longest = weather[0];
    for (const row of weather) {
      if (longest === undefined || row.entry.forecasts.length > longest.entry.forecasts.length) {
        longest = row;
      }
    }
    const out: Array<{ answer: string; engine?: string; slot: number; data?: Record<string, unknown> }> = [];
    data.answers.forEach((entry, index) => {
      if (entry.template === "answer/weather.html" && index !== longest?.index) {
        return;
      }
      const built = overviewAnswerText(entry);
      if (!built?.text.trim()) {
        return;
      }
      out.push({ answer: built.text, engine: entry.engine, slot: index, data: built.data });
    });
    return out;
  }, [data.answers]);
  const aiMeta = useMemo(
    () => aiSourceMeta(allResults, 20, aiRecall, data.infoboxes, overviewAnswers),
    [allResults, aiRecall, data.infoboxes, overviewAnswers],
  );

  // Quick Answer citation [n] → the numbered source the answer context was
  // built from: a result row, an entity infobox card or a direct-answer
  // card.  The cited numbers live in STATE keyed to the search they were
  // cited in (href): a new search invalidates them in the same render (no
  // flash of stale frames on the new results), and the frames re-apply when
  // React recreates a marked card's DOM (category blocks unmount while
  // folded).
  const [aiMarks, setAiMarks] = useState<{ href: string; numbers: ReadonlySet<number> } | null>(null);
  const aiCited = aiMarks && aiMarks.href === href ? aiMarks.numbers : EMPTY_AI_CITED;
  const findResultCard = useCallback((index: number, result: ResultItem): HTMLElement | null => {
    const list = listRef.current;
    if (!list) {
      return null;
    }
    // text cards anchor through their result link, grid tiles through
    // data-hotkey-index (the global result index) or the image tiles'
    // data-ai-url (present even when a thumbnail failed to load)
    const probe =
      list.querySelector(`a[href="${CSS.escape(result.url)}"]`) ??
      list.querySelector(`[data-hotkey-index="${index}"]`) ??
      list.querySelector(`[data-ai-url="${CSS.escape(result.url)}"]`);
    return probe?.closest<HTMLElement>("article, [data-hotkey-index], button") ?? null;
  }, []);

  const jumpToAiSource = useCallback(
    (index: number): boolean => {
      const meta = aiMeta[index - 1];
      // the AUTHORITATIVE lanes number into the same overview context but
      // have no result row: the citation lands on the page's own card --
      // the infobox panel / the instant-answer card -- and wears the same
      // persistent dashed frame and one-shot locate flash
      if (meta?.kind === "infobox" || meta?.kind === "answer") {
        if (typeof meta.slot !== "number") {
          return false;
        }
        const selector = `[data-ai-source="${meta.kind}:${meta.slot}"]`;
        const elements = [...document.querySelectorAll<HTMLElement>(selector)];
        // the infobox renders twice (the desktop rail + the mobile block):
        // scroll the one actually on screen
        const card = elements.find((candidate) => candidate.getClientRects().length > 0) ?? elements[0];
        if (!card) {
          return false;
        }
        scrollIntoViewAnimated(card, "center");
        setAiMarks({ href, numbers: new Set(aiCited).add(index) });
        flashCard(card);
        return true;
      }
      const result = allResults[index - 1];
      if (!result) {
        // a recalled knowledge-base source (past research, beyond the
        // result list): there is no card to scroll to -- its citation chip
        // opens the page instead
        if (meta?.history && meta.u) {
          window.open(meta.u, "_blank", "noopener");
          return true;
        }
        return false;
      }
      const card = findResultCard(index - 1, result);
      if (!card) {
        // a result beyond the loaded pages (infinite scroll): there is no
        // card to scroll to yet -- the citation chip opens the page
        // instead of dying silently
        window.open(result.url, "_blank", "noopener");
        return true;
      }
      scrollIntoViewAnimated(card, "start");
      // the dashed frame persists — the accumulating set of the sources the
      // AI cited; the tint flash below is the one-shot locate highlight
      setAiMarks({ href, numbers: new Set(aiCited).add(index) });
      flashCard(card);
      return true;
    },
    [allResults, aiMeta, findResultCard, aiCited, href],
  );

  // the marks belong to the answer that produced them: a fresh ask
  // (new question, regenerate) drops the set; the new search invalidation
  // is the derived aiCited above (href identity)
  useEffect(() => {
    if (overview.phase === "streaming") {
      setAiMarks(null);
    }
  }, [overview.phase]);

  // as soon as the answer settles, parse the citations straight out of the
  // answer text and frame every result the overview cites — no click
  // needed (a click still adds its own card on top).  Merged into the
  // existing href-keyed set so chips clicked while streaming survive, and
  // idempotent, so it doubles as the re-marker for cards whose DOM was
  // recreated while folded.
  useEffect(() => {
    if (overview.phase !== "done") {
      return;
    }
    const { answer } = splitAnswerStream(overview.text);
    const limit = aiMeta.length;
    const cited = citedSourceNumbers(answer).filter((n) => n <= limit);
    setAiMarks((prev) => ({
      href: hrefRef.current,
      numbers: new Set([...(prev && prev.href === hrefRef.current ? prev.numbers : []), ...cited]),
    }));
  }, [overview.phase, overview.text, aiMeta]);

  // (re-)apply the dashed frames to every card a citation landed on --
  // result rows, the infobox panel and the instant-answer cards alike.
  // Idempotent, so it doubles as the re-marker for cards whose DOM was
  // recreated while folded.
  useEffect(() => {
    // AI mode's own rail cards carry data-ai-cited too (the run's cited
    // set) -- the classic marks must never strip them
    if (aiMode) {
      return;
    }
    for (const el of [...document.querySelectorAll("[data-ai-cited]")]) {
      if (!aiCited.has(Number(el.getAttribute("data-ai-cited")))) {
        el.removeAttribute("data-ai-cited");
      }
    }
    for (const n of aiCited) {
      const meta = aiMeta[n - 1];
      if (meta?.kind === "infobox" || meta?.kind === "answer") {
        if (typeof meta.slot !== "number") {
          continue;
        }
        for (const el of document.querySelectorAll(`[data-ai-source="${meta.kind}:${meta.slot}"]`)) {
          el.setAttribute("data-ai-cited", String(n));
        }
        continue;
      }
      const result = allResults[n - 1];
      const card = result ? findResultCard(n - 1, result) : null;
      card?.setAttribute("data-ai-cited", String(n));
    }
  }, [aiCited, allResults, findResultCard, aiMeta, aiMode]);
  const layout = useMemo(
    () => detectResultsLayout(data, selectedCategories, allResults),
    [data, selectedCategories, allResults],
  );
  // client-side calculator answer (server plugin "calculator" enabled)
  const calc = useMemo(() => {
    if (!hasPlugin("calculator")) {
      return null;
    }
    return tryEvaluateExpression(data.q);
  }, [data.q, hasPlugin]);
  // `pending` covers streamed full loads: the app booted before the engines
  // finished, the real payload swaps in through the router (no fetch here)
  const showSkeletons = (loading || data.pending === true) && !error;
  // the right rail exists while it can ever get content: the streamed boot
  // keeps the width reservation (matching the static skeleton so the swap
  // never shifts); afterwards it stays only with content — an absent rail
  // frees the column and the container-query grids widen into it
  const showRail = !aiMode && (showSkeletons || data.infoboxes.length > 0 || globals.method === "POST");
  // a freed rail column is only useful to container-query grids; card-list
  // presentations render borderless rows capped at the reading measure, so
  // the full freed width would read as a formless void. They keep instead
  // the exact width the reserved rail gives the column — which also keeps
  // the streamed boot → payload swap gapless for text pages.
  const cardListLayout = layout.kind === "list" || layout.kind === "dictionary" || layout.kind === "science";
  // aiMode excluded: the takeover's empty payload detects as a card-list
  // layout, and the rail-width cap would then override max-w-3xl at xl
  // (the reading column rendered 61rem instead of 48rem on wide screens)
  const columnCap =
    !aiMode && !showRail && cardListLayout ? "lg:max-w-[calc(100%-22rem)] xl:max-w-[calc(100%-26rem)]" : "";

  return (
    <Shell globals={globals} hideFooter={aiMode} hideTopNav>
      {/* One slim strip for both modes: brand + actions, riding the family
          page frame (.zjs-results-header-row) while the results column keeps
          its 80rem measure (.zjs-results-main).  The classic query pill lives
          in the results column now, at the top of the results it drives
          (above the category tabs); the takeover's composer lives in its
          column too, so the header carries no search box in either mode.
          Sticky from sm up; below sm it scrolls away with the page (the
          Google-mobile shape -- a sticky strip eats a phone's results). */}
      <header
        className={`app-bar z-50 border-b border-line/80 bg-glass backdrop-blur-glass backdrop-saturate-125 ${aiMode ? "sticky top-0" : "sm:sticky sm:top-0"}`}
      >
        <h1 className="sr-only">{data.q}</h1>
        <div className="zjs-results-header-row mx-auto flex h-14 w-full min-w-0 items-center gap-3 px-4">
          {/* the wordmark stays visible at EVERY width -- no other brand
              surface exists on either page; the takeover caps it at 40vw,
              the classic page lets the flexible row truncate it so a long
              instance name never pushes the actions off the line */}
          <div className={`min-w-0 ${aiMode ? "max-w-[40vw] overflow-hidden" : ""}`}>
            <Link
              ariaLabel={globals.instance_name}
              className="block select-none truncate"
              href="/"
              title={globals.instance_name}
            >
              <Wordmark className={aiMode ? "truncate text-lg sm:text-xl" : "text-xl sm:text-2xl"}>
                {globals.instance_name}
              </Wordmark>
            </Link>
          </div>
          <div className="ms-auto flex items-center gap-3">
            <HeaderActions globals={globals} />
          </div>
        </div>
      </header>

      <main
        className={`zjs-results-main mx-auto w-full flex-1 px-4 ${
          aiMode
            ? "lg:flex lg:flex-none lg:h-[calc(100dvh-3.5rem-1px-env(safe-area-inset-top))] lg:flex-col lg:overflow-hidden lg:pt-4"
            : ""
        }`}
      >
        <div className={`flex flex-col gap-6 lg:flex-row lg:gap-8 ${aiMode ? "lg:min-h-0 lg:flex-1" : ""}`}>
          {/* @container: grid density keys off the actual column width, so
              widescreen adds a column */}
          {/* AI takeover: a centered reading column that grows into the
              answer+sources TWO-COLUMN composition from lg (prose keeps
              the 48rem measure, the source cards take the right rail);
              below lg it stays the 48rem Perplexity/morphic column. */}
          <div
            className={`@container min-w-0 flex-1 pt-4 ${columnCap} ${
              aiMode
                ? // lg fixed workspace: the column is the internal scroller
                  // (the rail rides sticky inside it, the composer sticks to
                  // its foot only when the content overflows).  The scroller
                  // is the workspace's only visible scrollbar — hidden like
                  // the rail's own track (SCROLLBAR_NONE); the wheel chain
                  // (useWheelForwarding) carries the affordance instead.
                  `mx-auto w-full max-w-3xl lg:max-w-[68rem] lg:min-h-0 lg:flex-1 lg:overflow-y-auto lg:pt-0 xl:max-w-[72rem] ${SCROLLBAR_NONE}`
                : ""
            }`}
            ref={listRef}
          >
            {/* the results-column search: the query pill heads the results it
                drives and spans the column's full width — the same width the
                answers lane (direct answers + the AI overview) and the result
                rows render at, so every box in the column shares the left AND
                right edge.  The ask-card's focus language, X + the accent
                submit circle at the trailing edge (the retired [classic|AI]
                switch's slot), Enter submits; the dropdown's last row (and
                Option/Alt+Enter) hops the query into the AI mode. */}
            {!aiMode ? (
              <>
                <SearchBox
                  initialQuery={data.q}
                  onAskAi={aiSearchCap ? askInAi : undefined}
                  onSubmitQuery={submitQuery}
                />
                {/* Kagi layout: the tabs and filters live in the results column
                    so the infobox sidebar rises to the top of the page.  The AI
                    takeover hides both — the agent picks its own categories. */}
                <div className="mt-2">
                  <CategoryTabs
                    globals={globals}
                    onSearch={onSearchCategories}
                    onSelectionChange={setSelectedCategories}
                    selected={selectedCategories}
                  />
                </div>
                <div className="mt-1">
                  <SearchFilters
                    dirty={filtersDirty}
                    globals={globals}
                    onApply={applyFilters}
                    onChange={onFilters}
                    values={filterValues}
                  />
                </div>
              </>
            ) : null}
            {!showSkeletons && !error ? (
              aiMode ? (
                <div className="space-y-8">
                  {aiSearch.runs.map((run, index) => (
                    <AiSearchRunSection
                      isFirst={index === 0}
                      isLast={index === aiSearch.runs.length - 1}
                      key={run.runNo}
                      live={index === aiSearch.runs.length - 1 && aiSearch.phase === "streaming"}
                      locateRequest={citeRequest && citeRequest.runNo === run.runNo ? citeRequest : null}
                      onCite={(n) => {
                        return onRunCite(index, n);
                      }}
                      onClearTemplate={() => aiSearch.clearTemplate()}
                      onContinue={onRunContinue}
                      onDeleteRun={(runNo) => aiSearch.deleteRun(runNo)}
                      onFallback={onRunFallback}
                      onGapsFollowup={onRunGapsFollowup}
                      onRegenerate={onRunRegenerate}
                      onRelated={onRunRelated}
                      onSetShape={(shape) => aiSearch.setShape(shape)}
                      onSetTemplate={(template) => aiSearch.setTemplate(template)}
                      onStop={onRunStop}
                      onSubmitClarify={onRunClarify}
                      onWrap={() => {
                        aiSearch.wrap();
                      }}
                      pendingControl={index === aiSearch.runs.length - 1 ? aiSearch.control : null}
                      run={run}
                      sourceMeta={runSourceMetas[index] ?? EMPTY_META}
                    />
                  ))}
                  {aiSearch.phase !== "idle" && aiSearch.phase !== "error" ? (
                    // Perplexica's floating follow-up: pinned above the
                    // fold.  No fog scrim -- it washed out whatever sat
                    // under it on short pages (a failed run's box read as
                    // dimmed); the pill's own card shadow separates it.
                    // The rail margin is the thread page's composer
                    // confinement (lg:w-80 xl:w-96 rail + gap): without it
                    // the composer spans the full column and slides UNDER
                    // the live run's sources rail.
                    <div
                      className="zjs-print-hide sticky bottom-[calc(1rem+env(safe-area-inset-bottom))] z-10 lg:me-[22rem] xl:me-[26rem]"
                      ref={composerDockRef}
                    >
                      <FollowUpComposer
                        attachments={followupAttachments}
                        canFollowup={aiSearch.phase === "done"}
                        followupFormRef={followupFormRef}
                        onAttachmentsChange={setFollowupAttachments}
                        onJumpLatest={
                          jumpLatest
                            ? () => {
                                if (listRef.current && window.matchMedia("(min-width: 1024px)").matches) {
                                  animateScroll(listRef.current, { top: listRef.current.scrollHeight });
                                } else {
                                  animateScroll(window, { top: document.documentElement.scrollHeight });
                                }
                              }
                            : undefined
                        }
                        onQueryChange={setFollowupQuery}
                        onResearchModeChange={setResearchMode}
                        onSend={sendFollowup}
                        onSendKeyChange={setSendKey}
                        onSteerReorder={steer.reorder}
                        onSteerRetract={steer.retract}
                        query={followupQuery}
                        researchMode={researchMode}
                        sendKey={sendKey}
                        sendKeyLabels={sendKeyLabels}
                        steerChips={steer.chips}
                        steering={steering}
                      />
                    </div>
                  ) : null}
                </div>
              ) : (
                <>
                  {/* the empty state LEADS a zero-result page (the hero must
                      not sit below the diagnostics strip); the meta line and
                      its engine-messages panel follow as supporting detail */}
                  {allResults.length === 0 && data.answers.length === 0 ? (
                    <div className="mt-6">
                      <NoResults
                        hasInfobox={data.infoboxes.length > 0}
                        onFirstPage={data.pageno > 1 ? () => onPage(1) : undefined}
                        onPrev={data.pageno > 1 ? () => onPage(data.pageno - 1) : undefined}
                        pageno={data.pageno}
                      />
                    </div>
                  ) : null}
                  <div className="mt-2 ps-4">
                    <DebugPanels
                      actions={
                        globals.ai_overview && allResults.length > 0 ? (
                          <OverviewTrigger
                            hasContent={overview.text.trim().length > 0}
                            onToggle={() => {
                              const overviewBuild = buildAiContext(
                                allResults,
                                data.infoboxes,
                                aiRecall,
                                overviewAnswers,
                              );
                              overview.toggle(data.q, overviewBuild.context, aiImages, overviewBuild.sources);
                            }}
                            open={overview.open}
                            phase={overview.phase}
                          />
                        ) : null
                      }
                      data={data}
                      open={openOverlay}
                      results={allResults}
                      searchUrl={shareableSearchUrl(data)}
                    />
                  </div>
                  <div className="mt-3.5 ps-4">
                    <SuggestionsBox data={data} onSearch={submitQuery} />
                  </div>
                </>
              )
            ) : null}

            {error ? (
              <Alert className="mb-4" tone="danger">
                {t("error_loading_next_page")} ({error})
              </Alert>
            ) : null}

            {showSkeletons ? (
              aiMode ? (
                <AiBootGhost q={data.q} t={t} />
              ) : (
                <div aria-busy="true" className="mt-2 space-y-1">
                  {Array.from({ length: 5 }, (_, index) => (
                    <ResultSkeleton key={index} />
                  ))}
                </div>
              )
            ) : aiMode ? // AI takeover: the panel + blocks above ARE the page; the
            // classic lower half (fed by the skipped raw search) stays off
            null : (
              <>
                <Corrections data={data} onSearch={submitQuery} />
                <div className={`zjs-answer-lane mt-3 space-y-3 ${overview.open ? "pt-3" : ""}`}>
                  {overview.open ? (
                    <OverviewCard
                      host={{
                        search,
                        followupThread: (threadId, payload) => {
                          writeOverviewHandoff(threadId, payload);
                          navigate(threadUrl(threadId));
                        },
                      }}
                      onCite={jumpToAiSource}
                      q={data.q}
                      renderFollowup={(submit) => (
                        <OverviewFollowup
                          onSubmit={(q, mode, attachments) => {
                            submit(q, mode, attachments);
                          }}
                        />
                      )}
                      sourceMeta={aiMeta}
                      state={overview}
                    />
                  ) : null}
                  {calc ? <CalculatorAnswer calc={calc} /> : null}
                  <Answers answers={data.answers} query={data.q} />
                </div>

                {/* mobile knowledge panel: after the instant answers so the
                    AI Overview leads the page (the desktop rail shows it
                    beside the results instead) */}
                {!showSkeletons && data.infoboxes.length > 0 ? (
                  <div className="mt-3 flex flex-col gap-5 lg:hidden">
                    {data.infoboxes.map((infobox, index) => (
                      <Infobox
                        globals={globals}
                        infobox={infobox}
                        key={infobox.title}
                        onSearch={submitQuery}
                        sourceKey={`infobox:${index}`}
                      />
                    ))}
                  </div>
                ) : null}

                {allResults.length === 0 && data.answers.length === 0 ? null : (
                  // the zero-result NoResults hero leads the page above the
                  // meta line — nothing further down for it
                  <CacheUrlProvider cacheUrl={globals.cache_url}>
                    <ResultsSettingsProvider settings={{ resultsOnNewTab: settings.results_on_new_tab }}>
                      <ResultsView globals={globals} layout={layout} results={allResults} selected={hotkeysSelected} />
                    </ResultsSettingsProvider>
                  </CacheUrlProvider>
                )}

                {infiniteScroll &&
                allResults.length > 0 &&
                appendState !== "done" &&
                (data.paging || appended.length > 0) ? (
                  <InfiniteScrollSentinel
                    error={appendState === "error"}
                    loading={appendState === "loading"}
                    onNext={handleInfiniteNext}
                  />
                ) : !infiniteScroll && allResults.length > 0 ? (
                  // Numbered pager only in non-infinite-scroll mode (after
                  // appended pages, page={data.pageno} would contradict the
                  // stacked pages above it); GET mode renders real <a href>
                  // page links so Ctrl/middle-click opens pages in new tabs.
                  <Pagination
                    className="mt-8 pb-6"
                    hasNext={data.paging}
                    hrefFor={
                      globals.method === "GET"
                        ? (p) =>
                            buildSearchUrl(
                              buildParams({
                                pageno: p,
                                language: appliedFilters.language,
                                time_range: appliedFilters.time_range,
                                safesearch: appliedFilters.safesearch,
                              }),
                            )
                        : undefined
                    }
                    label={t("pagination")}
                    labels={{ next: t("next_page"), prev: t("previous_page") }}
                    onPageChange={onPage}
                    page={data.pageno}
                    variant="labeled"
                  />
                ) : null}
              </>
            )}
          </div>

          {showRail ? (
            <div className="hidden w-full shrink-0 pt-4 lg:flex lg:flex-col lg:gap-3 lg:w-80 xl:w-96 lg:pb-6">
              {showSkeletons ? null : (
                <Sidebar data={data} onSearch={submitQuery} shareUrl={shareableSearchUrl(data)} />
              )}
            </div>
          ) : null}
        </div>
      </main>

      <BackToTop className={composerLive || waitBarLive ? "zjs-print-hide hidden lg:grid" : "zjs-print-hide"} />
      <HelpModal ai={aiMode} layout={settings.hotkeys} onClose={() => setHelpOpen(false)} open={helpOpen} />
    </Shell>
  );
}
