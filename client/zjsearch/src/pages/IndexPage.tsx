// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Collapse } from "@hezhijie0327/zjdesign";
import { useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { Tape } from "@hezhijie0327/zjdesign/paper";
import { Lightbulb, Search, SlidersHorizontal, Sparkles, X } from "lucide-react";
import { type ReactNode, useState } from "react";
import { HelpModal } from "@/components/HelpModal.tsx";
import { SearchBox, SubmitCircle } from "@/components/SearchBox.tsx";
import { CategoryTabs, defaultFilterValues, type FilterValues, SearchFilters } from "@/components/SearchControls.tsx";
import { Shell } from "@/components/Shell.tsx";
import { focusSearchInput, type HotkeyTarget, useHotkeys } from "@/features/hotkeys.ts";
import { AttachmentPicker } from "@/features/results/aiSearch/AttachmentPicker.tsx";
import { DepthControls, parseDepthMode } from "@/features/results/aiSearch/depth.tsx";
import type { AiSearchAttachment } from "@/features/results/aiSearch/runModel.ts";
import type { AiSearchMode } from "@/features/results/aiSearch/useAiSearch.ts";
import { type StringKey, useT } from "@/lib/i18n.ts";
import { useRouter } from "@/lib/router.tsx";
import { useSettings } from "@/lib/settings.ts";
import type { BasicPageData } from "@/lib/types.ts";
import { useHotkeyHint } from "@/lib/useHotkeyHint.ts";
import { preloadResultsPage } from "@/pages/lazyPages.ts";

interface IndexData extends BasicPageData {
  selected_categories?: string[];
}

/**
 * The [classic|AI] search-mode switch (the hero; page-private -- no other
 * page renders it), morphic's icon-only circles: the active mode is a raised surface circle with an
 * accent icon, the inactive one a muted icon.  Rendered only when the
 * page-data carries the `ai_search` capability; the choice rides along
 * with every search as the `ai` URL/body flag.
 */
function AiModeSwitch({ ai, onChange }: { ai: boolean; onChange: (ai: boolean) => void }) {
  const t = useT();
  const option = (label: string, active: boolean, onSelect: () => void, icon: ReactNode) => (
    <button
      aria-checked={active}
      aria-label={label}
      className={`grid size-9 place-items-center rounded-full transition-colors ${
        active ? "bg-surface text-accent shadow-card" : "text-ink-3 hover:text-ink"
      }`}
      onClick={onSelect}
      role="radio"
      title={label}
      type="button"
    >
      {icon}
    </button>
  );
  return (
    <div
      aria-label={t("search_mode")}
      className="inline-flex items-center gap-1 rounded-full bg-surface-2/70 p-1"
      role="radiogroup"
    >
      {option(t("mode_classic"), !ai, () => onChange(false), <Search aria-hidden="true" className="size-4" />)}
      {option(t("mode_ai"), ai, () => onChange(true), <Sparkles aria-hidden="true" className="size-4" />)}
    </div>
  );
}

export function IndexPage({ data }: { data: IndexData }) {
  const { search, loading } = useRouter();
  const globals = data.globals;
  const [query, setQuery] = useState("");
  // the AI mode choice on the hero is session-local state (initialized from
  // the URL so back/forward into ?ai=1 lands in AI mode); it rides along
  // with every search as the `ai` flag.  The switch only exists when the
  // server ships the ai_search capability (zjsearch.ai.search.enabled) --
  // without it the hero stays classic and ?ai=1 is ignored.
  const aiSearchCap = Boolean(globals.ai_search);
  const [aiMode, setAiMode] = useState(
    () => Boolean(globals.ai_search) && new URLSearchParams(window.location.search).get("ai") === "1",
  );
  // the hero's research-depth pick rides to the results page as the `mode`
  // param, where the agent run starts at that depth; back/forward into a
  // ?mode= URL re-opens the hero at that depth (validated — anything
  // unknown falls back to balanced)
  const [aiDepth, setAiDepth] = useState<AiSearchMode>(() =>
    parseDepthMode(new URLSearchParams(window.location.search).get("mode")),
  );
  const [selected, setSelected] = useState<string[]>(
    data.selected_categories && data.selected_categories.length > 0
      ? data.selected_categories
      : [globals.default_category],
  );
  const [filters, setFilters] = useState<FilterValues>(() => defaultFilterValues(globals));
  // the hero's staged images (AI mode): handed to the AI takeover through
  // sessionStorage -- the first question itself is URL-borne and cannot
  // carry bytes; the takeover picks the hand-off up when it starts the run
  const [heroAttachments, setHeroAttachments] = useState<AiSearchAttachment[]>([]);
  const [optionsOpen, setOptionsOpen] = useState(false);

  const submitSearch = (q: string, categories = selected) => {
    const trimmed = q.trim();
    if (!trimmed) {
      return;
    }
    if (aiMode && heroAttachments.length) {
      window.sessionStorage.setItem(
        "zjs-attach-handoff",
        JSON.stringify(heroAttachments.map(({ kind, mime, name, bytes, data }) => ({ kind, mime, name, bytes, data }))),
      );
    }
    search({
      q: trimmed,
      categories,
      language: filters.language,
      time_range: filters.time_range,
      safesearch: filters.safesearch,
      pageno: 1,
      ai: aiMode || undefined,
      mode: aiMode ? aiDepth : undefined,
    });
  };

  const [helpOpen, setHelpOpen] = useState(false);
  const { render: renderHelp, closing: helpClosing } = useExitPresence(helpOpen);
  const [hintHidden, setHintHidden] = useHotkeyHint();
  const settings = useSettings();
  const t = useT();

  // the hero's greeting: ONE line, by time of day (computed at mount --
  // the hero is a transient landing, nobody needs it to roll over live).
  // Five buckets on the Chinese convention: night/morning/noon/afternoon/
  // evening -- noon (11-13) and afternoon (13-18) are DIFFERENT greetings
  // in zh.
  const hour = new Date().getHours();
  const period = hour < 5 ? "night" : hour < 11 ? "morning" : hour < 13 ? "noon" : hour < 18 ? "afternoon" : "evening";
  const greeting = t(`hero_greeting_${aiMode ? "ask" : "search"}_${period}` as StringKey);
  // the family marker highlight (DESIGN.md §7) sweeps the greeting's leading
  // hello (the good-morning head: the zh greeting's first words / en "Good
  // morning") — always the short head before the first separator (the zh
  // fullwidth comma / the en em-dash pair, other locales inherit en); no
  // separator, no marker.  Deterministic — derived from the string, never
  // random.
  const greetingSep = /\s*[—，]/.exec(greeting);
  const greetIdx = greetingSep && greetingSep.index > 0 ? greetingSep.index : null;
  const greetHead = greetIdx === null ? null : greeting.slice(0, greetIdx);
  const greetRest = greetIdx === null ? greeting : greeting.slice(greetIdx);

  // "?" opens the shortcuts help on the home page too; the result-navigation
  // keys have nothing to act on here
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
    <Shell globals={globals} variant="hero">
      <main className="mx-auto flex w-full max-w-2xl flex-col items-center px-4 pb-24">
        {/* the brand lives in the top bar now (unified with every page);
            the hero leads with a time-of-day GREETING instead of the giant
            wordmark.  The block keeps a fixed height so the mode flip
            cannot jump the layout. */}
        <h1 className="sr-only">{globals.instance_name}</h1>
        <div className="flex h-16 items-center justify-center sm:h-20">
          <p
            className="break-words text-center font-serif text-2xl font-semibold tracking-tight text-ink sm:text-3xl"
            dir="auto"
          >
            {greetHead ? (
              <>
                <span className="relative inline-block whitespace-nowrap px-1 align-baseline">
                  <span
                    aria-hidden="true"
                    className="marker-strip pointer-events-none absolute -inset-x-1.5 bottom-[0.1em] top-[0.45em] bg-accent-soft"
                  />
                  <span className="relative">{greetHead}</span>
                </span>
                {greetRest}
              </>
            ) : (
              greeting
            )}
          </p>
        </div>
        {/* ONE ask-card for both modes (morphic's ask-anything): the input
            on top, the bottom row carries the [classic|AI] switch, the
            mode's own control (research depth for AI, the options toggle
            for classic) and the circular submit.  Raised stacking level:
            fade-up leaves a residual transform (a stacking context) on
            animated siblings, which would let the dropdown paint under
            them.  The level is z-20 — one above the z-10 option rows
            unfolded below the card, which would otherwise paint over the
            suggestion panel hanging off this card (DOM-later siblings
            win at the same level). */}
        {/* The ask-card keeps the family pinned-note DRESS (top-edge tape,
            the blog hero's hand-drawn arrow) but sits perfectly straight:
            the micro-tilt + focus-within straighten read as a glitch on
            click (the card visibly rocked on every focus), so the card
            itself never moves — focus only warms the border. */}
        <div
          className="relative z-20 mt-12 w-full animate-fade-up [animation-delay:60ms]"
          onFocusCapture={preloadResultsPage}
        >
          {/* the blog hero's hand-drawn arrow (DESIGN.md §7 decoration):
              pointing into the ask-card from its top-right shoulder;
              absolute on the untilted wrapper, so the composition anchor
              never tilts with the card */}
          <svg
            aria-hidden="true"
            className="pointer-events-none absolute -top-11 end-8 hidden w-24 -rotate-6 text-accent-strong [animation-delay:340ms] sm:block animate-fade-up"
            fill="none"
            viewBox="0 0 120 40"
          >
            <path d="M4 8C40 34 78 34 112 16" stroke="currentColor" strokeLinecap="round" strokeWidth="2.5" />
            <path
              d="M100 9l14 6-10 12"
              stroke="currentColor"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2.5"
            />
          </svg>
          {/* the tape pressing the card's top edge (§9 mobile compaction:
              exits with the arrow below sm) */}
          <Tape className="hidden w-24 bg-accent-soft/70 sm:block" corner="start" seed="hero-ask" />
          <div className="relative rounded-2xl border border-line bg-surface p-5 shadow-card transition-colors focus-within:border-accent">
            <SearchBox
              disableAutocomplete={aiMode}
              initialQuery=""
              onQueryChange={setQuery}
              onSubmitQuery={(q) => {
                submitSearch(q);
              }}
              placeholder={aiMode ? t("ai_hero_ask") : t("ai_hero_search")}
              query={query}
              variant="bare"
            />
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                {aiSearchCap ? <AiModeSwitch ai={aiMode} onChange={setAiMode} /> : null}
                {aiMode ? (
                  <DepthControls
                    mode={aiDepth}
                    onChange={(value) => {
                      setAiDepth(value);
                    }}
                  />
                ) : null}
                {aiMode ? null : (
                  <button
                    aria-expanded={optionsOpen}
                    className={`inline-flex h-7 items-center gap-1.5 rounded-lg px-3 text-[13px] transition-colors ${
                      optionsOpen ? "bg-surface-2 text-ink" : "text-ink-3 hover:bg-surface-2/70 hover:text-ink"
                    }`}
                    onClick={() => {
                      setOptionsOpen((open) => !open);
                    }}
                    type="button"
                  >
                    <SlidersHorizontal className="size-3.5" />
                    {t("search_options")}
                  </button>
                )}
              </div>
              <div className="flex items-center gap-2">
                {aiSearchCap && aiMode ? (
                  <AttachmentPicker items={heroAttachments} onChange={setHeroAttachments} />
                ) : null}
                <SubmitCircle
                  disabled={!query.trim()}
                  label={t("search")}
                  large
                  loading={loading}
                  onClick={() => {
                    submitSearch(query);
                  }}
                  send
                />
              </div>
            </div>
          </div>
        </div>
        {/* classic-only tabs + filters: forced closed in AI mode (an agent run
            has no categories/filters), animated by the shared Collapse */}
        <Collapse className={`w-full ${optionsOpen && !aiMode ? "mt-3" : ""}`} open={optionsOpen && !aiMode}>
          <div className="relative z-10 w-full">
            <CategoryTabs
              globals={globals}
              onSearch={(categories) => {
                setSelected(categories);
                submitSearch(query, categories);
              }}
              onSelectionChange={setSelected}
              selected={selected}
              wrap
            />
          </div>
          <div className="relative z-10 mt-2 flex w-full flex-wrap items-center gap-1.5 ps-6">
            <SearchFilters
              globals={globals}
              onChange={(next) => {
                setFilters((prev) => ({ ...prev, ...next }));
              }}
              values={filters}
            />
          </div>
        </Collapse>
      </main>
      {/* the hotkeys hint: BOTH hero modes (the AI help column teaches the
          keys that work there), the dismiss memory is shared; the re-show
          path lives in the help modal's footer */}
      <Collapse className="mx-auto mb-10 w-full max-w-xl px-4" open={!hintHidden}>
        <div className="flex items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-2.5 text-sm">
          <Lightbulb className="size-4 shrink-0 text-accent" />
          <button
            className="min-w-0 flex-1 truncate text-left text-[13px] text-ink-2 transition-colors hover:text-ink"
            onClick={() => {
              setHelpOpen(true);
            }}
            type="button"
          >
            {t("hotkeys_hint")}
          </button>
          <button
            aria-label={t("close")}
            className="grid size-7 shrink-0 place-items-center rounded-full text-ink-3 transition-colors hover:bg-surface-2 hover:text-ink"
            onClick={() => {
              setHintHidden(true);
            }}
            type="button"
          >
            <X aria-hidden="true" className="size-3.5" />
          </button>
        </div>
      </Collapse>
      {renderHelp ? (
        <HelpModal ai={aiMode} closing={helpClosing} layout={settings.hotkeys} onClose={() => setHelpOpen(false)} />
      ) : null}
    </Shell>
  );
}
