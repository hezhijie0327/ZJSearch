// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import {
  ConfirmDialog,
  coTagGraph,
  Dropdown,
  Pagination,
  SearchBox,
  Tabs,
  TagGraphCard,
  toast,
} from "@hezhijie0327/zjdesign";
import { CHIP_OUTLINE, CHIP_OUTLINE_ACTIVE, CHIP_OUTLINE_IDLE, cn, EYEBROW } from "@hezhijie0327/zjdesign/styles";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { AccountView } from "@/features/knowledge/AccountView.tsx";
import { InspectorView } from "@/features/knowledge/InspectorView.tsx";
import { MemorySection } from "@/features/knowledge/MemorySection.tsx";
import { KNOWLEDGE_KIND_ICONS } from "@/features/knowledge/rowParts.tsx";
import { KindItemRows, SearchResults, ThreadRows } from "@/features/knowledge/sections.tsx";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { SchedulesSection } from "@/features/schedules/SchedulesSection.tsx";
import { errorMessage } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { loadItemBody, loadThreadAnswer, type ThreadAnswer } from "@/lib/kb/inspector.ts";
import { itemsByTag, listReading, listThreadModes, listThreadTags, type ThreadSummary } from "@/lib/kb/listings.ts";
import { type StoreSubscription, subscribeMemories, subscribeThreads } from "@/lib/kb/live.ts";
import {
  confirmProcedure,
  dismissProcedure,
  forgetMemory,
  type MemoryRow,
  saveMemory,
  updateMemory,
} from "@/lib/kb/memory.ts";
import { deleteItem, deleteSource, deleteThread, resetAll } from "@/lib/kb/projections.ts";
import { searchKnowledge } from "@/lib/kb/recall.ts";
import { type KnowledgeItem, threadUrl } from "@/lib/kb/shared.ts";
import { type KnowledgeStats, knowledgeStats } from "@/lib/kb/stats.ts";
import { graphSnapshot, type TagGraph } from "@/lib/kb/tags.ts";
import { KNOWLEDGE_PAGE_SIZE } from "@/lib/paging.ts";
import { useRouter } from "@/lib/router.tsx";
import { scheduleAvailable } from "@/lib/schedules.ts";

import { TemplateManagerPanel } from "@/pages/TemplateManager.tsx";

/**
 * The knowledge base (`/knowledge`): the server research
 * library.  It lives in ONE shell -- the slide-in drawer (the
 * about/stats/preferences pattern): its address resolves to the home page
 * with the drawer open, there is no standalone page.  Vane's Library page
 * supplies the
 * shape (hero header, row list -- the detail lives on the AI thread page),
 * morphic's history supplies the interactions (per-row menu, delete
 * confirm, inspector panel), LobeHub's memory surface supplies the memory
 * views (timeline + cards, tag chips).  On top of those: the cross-kind
 * hybrid search and the tag graph -- the two capabilities the
 * event-sourced knowledge table uniquely enables.
 */

type KindFilter = "run" | "reading" | "memory";

/** The reading tab's evidence filter chips -- the run rail's sources-card
    labels verbatim (cited / read / all), the same judgment vocabulary. */
const READ_FILTER_CHIPS: Array<{
  id: "cited" | "crawled" | "all";
  label: "ai_sources_filter_all" | "ai_sources_filter_cited" | "ai_sources_filter_crawled";
}> = [
  { id: "cited", label: "ai_sources_filter_cited" },
  { id: "crawled", label: "ai_sources_filter_crawled" },
  { id: "all", label: "ai_sources_filter_all" },
];
type TimeFilter = "any" | "week" | "month";

const WEEK = 7 * 24 * 3600 * 1000;
const MONTH = 30 * 24 * 3600 * 1000;

export function MePage() {
  const t = useT();
  const { navigate } = useRouter();
  const { closeOverlay } = useOverlay();
  // ── the thread directory (live) ──────────────────────────────────────
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null);
  useEffect(() => {
    setThreads(null);
    let alive = true;
    const subs: StoreSubscription[] = [];
    subscribeThreads((rows) => {
      if (alive) setThreads(rows);
    })
      .then((sub) => {
        if (alive) subs.push(sub);
        else sub.unsubscribe();
      })
      .catch(() => {
        if (alive) setThreads([]);
      });
    return () => {
      alive = false;
      for (const sub of subs) sub.unsubscribe();
    };
  }, []);

  // ── search (debounced cross-kind hybrid) ─────────────────────────────
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const searching = debounced !== "";
  const [results, setResults] = useState<KnowledgeItem[] | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    if (!debounced) {
      setResults(null);
      return;
    }
    let cancelled = false;
    searchKnowledge(debounced, {}, 30)
      .then((rows) => {
        if (!cancelled) setResults(rows);
      })
      .catch(() => {
        if (!cancelled) setResults([]);
      });
    return () => {
      cancelled = true;
    };
  }, [debounced]);

  // ── view tab: the overview archive (the classic page's AI overview) leads,
  // then the research threads, sources, documents, memories; the graph is
  // a VIEW (global, memory rows carry no tags) and admin closes the bar ──
  const [kind, setKind] = useState<KindFilter | "templates" | "schedules" | "admin">("run");
  // the one-shot listings (feed / kind directories) are not live: a bump
  // re-fetches them after a pin or a delete lands
  const [listingBump, setListingBump] = useState(0);
  const [time, setTime] = useState<TimeFilter>("any");
  const since = time === "week" ? Date.now() - WEEK : time === "month" ? Date.now() - MONTH : 0;

  // ── memories (live, fetched for the memory view) ─────────────────────
  const [memories, setMemories] = useState<MemoryRow[] | null>(null);
  useEffect(() => {
    if (kind !== "memory") {
      return;
    }
    setMemories(null);
    let alive = true;
    const subs: StoreSubscription[] = [];
    subscribeMemories((rows) => {
      if (alive) setMemories(rows);
    })
      .then((sub) => {
        if (alive) subs.push(sub);
        else sub.unsubscribe();
      })
      .catch(() => {
        if (alive) setMemories([]);
      });
    return () => {
      alive = false;
      for (const sub of subs) sub.unsubscribe();
    };
  }, [kind]);

  // ── stats (mount + focus + after directory/memories changes) ─────────
  const [stats, setStats] = useState<KnowledgeStats | null>(null);
  const threadsLen = threads?.length ?? -1;
  const memoriesLen = memories?.length ?? -1;
  useEffect(() => {
    // the stats re-read on mount, when the directory/memories change
    // shape (a new run, a new fact) and on window focus (a sync may have
    // landed); the lens reads keep the deps honest
    if (threadsLen < -1 || memoriesLen < -1) {
      return;
    }
    const refresh = () => {
      void knowledgeStats()
        .then((value) => setStats(value))
        .catch(() => setStats(null));
    };
    refresh();
    const onFocus = () => refresh();
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [threadsLen, memoriesLen]);

  // ── the kind directory (a filter chip's own listing, non-search) ────
  const [kindItems, setKindItems] = useState<KnowledgeItem[] | null>(null);
  const [tagFilter, setTagFilter] = useState<string | null>(null);
  const [tagItems, setTagItems] = useState<KnowledgeItem[] | null>(null);
  const [tagSearchItems, setTagSearchItems] = useState<KnowledgeItem[] | null>(null);
  const [readingPage, setReadingPage] = useState(0);
  // the reading tab's evidence filter (the run rail's sources-card
  // vocabulary: cited / read / all -- zero-yield filters fall back to all
  // at the chips' own count, the list never reads as empty-by-default)
  const [readFilter, setReadFilter] = useState<"cited" | "crawled" | "all">("all");
  const readingBase = tagFilter ? tagItems : kindItems;
  const scopedKindItems = useMemo(() => {
    const rows = readingBase ?? [];
    if (!since) {
      return rows;
    }
    return rows.filter((item) => item.updated >= since);
  }, [readingBase, since]);
  const filteredKindItems = useMemo(() => {
    if (readFilter === "all") {
      return scopedKindItems;
    }
    return scopedKindItems.filter((item) => (readFilter === "cited" ? item.cited > 0 : Boolean(item.meta?.crawled)));
  }, [scopedKindItems, readFilter]);
  const readFilterCounts = useMemo(
    () => ({
      all: scopedKindItems.length,
      cited: scopedKindItems.filter((item) => item.cited > 0).length,
      crawled: scopedKindItems.filter((item) => Boolean(item.meta?.crawled)).length,
    }),
    [scopedKindItems],
  );
  // biome-ignore lint/correctness/useExhaustiveDependencies: the filters RESET the page -- the listed values are the triggers, not the effect's reads
  useEffect(() => {
    setReadingPage(0);
  }, [debounced, time, readFilter, tagFilter]);
  const readingPages = Math.max(1, Math.ceil(filteredKindItems.length / KNOWLEDGE_PAGE_SIZE));
  const readingPageSafe = Math.min(readingPage, readingPages - 1);
  // biome-ignore lint/correctness/useExhaustiveDependencies: listingBump only re-fetches the one-shot listing
  useEffect(() => {
    if (kind !== "reading" || searching || threadsLen < -1) {
      setKindItems(null);
      return;
    }
    let cancelled = false;
    listReading(40)
      .then((rows) => {
        if (!cancelled) setKindItems(rows);
      })
      .catch(() => {
        if (!cancelled) setKindItems([]);
      });
    return () => {
      cancelled = true;
    };
  }, [kind, searching, threadsLen, listingBump]);
  // a graph tag filter fetches its own content (the top-40 listing cannot
  // guarantee the tag's members) and narrows to the reading kinds
  // biome-ignore lint/correctness/useExhaustiveDependencies: listingBump re-fetches after a delete/reset
  useEffect(() => {
    if (kind !== "reading" || searching || !tagFilter) {
      setTagItems(null);
      return;
    }
    let cancelled = false;
    setTagItems(null);
    itemsByTag(tagFilter, 60)
      .then((rows) => {
        if (!cancelled) {
          setTagItems(rows.filter((row) => row.kind === "source" || row.kind === "document"));
        }
      })
      .catch(() => {
        if (!cancelled) setTagItems([]);
      });
    return () => {
      cancelled = true;
    };
  }, [kind, searching, tagFilter, listingBump]);

  // the library's tag snapshot (the graph lens above the reading list and
  // the unified search's tag hits)
  const [graph, setGraph] = useState<TagGraph | null>(null);
  const [graphError, setGraphError] = useState(false);
  // biome-ignore lint/correctness/useExhaustiveDependencies: listingBump/threadsLen are explicit refresh triggers
  useEffect(() => {
    if (kind !== "reading") {
      return;
    }
    let cancelled = false;
    setGraphError(false);
    graphSnapshot(40)
      .then((value) => {
        if (!cancelled) setGraph(value);
      })
      .catch(() => {
        if (!cancelled) setGraphError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [kind, listingBump, threadsLen]);

  // ── panel views: the inspector is an in-panel view over whatever tab is
  // open (the panel NAVIGATES, it never stacks a second drawer) ──────────
  const [view, setView] = useState<"library" | KnowledgeItem>("library");
  // the graph handover: the inspector's tag chips jump to the graph tab
  // with that tag selected (the network behind the result)
  const [graphFocus, setGraphFocus] = useState<string | null>(null);
  const inspected = view === "library" ? null : view;
  const [inspectedBody, setInspectedBody] = useState<string | null>(null);
  const [inspectedExtras, setInspectedExtras] = useState<{
    sources: ThreadAnswer["sources"];
    usage: ThreadAnswer["usage"];
    status?: ThreadAnswer["status"];
    report?: ThreadAnswer["report"];
    sections?: ThreadAnswer["sections"];
    sectionThink?: ThreadAnswer["sectionThink"];
  } | null>(null);
  useEffect(() => {
    // every open starts from the loading face -- a second item must not
    // render the previous row's full text under the new title
    setInspectedBody(null);
    // documents (uploads + primers) and crawled sources read their full
    // text by ROW ID -- attachment rows have no url, and the url-hash
    // lookup died with the doc:-twin era
    if (inspected?.kind === "document" || (inspected?.kind === "source" && inspected.meta?.crawled)) {
      let cancelled = false;
      loadItemBody(inspected.id)
        .then((text) => {
          if (!cancelled) setInspectedBody(text);
        })
        .catch(() => {
          if (!cancelled) setInspectedBody("");
        });
      setInspectedExtras(null);
      return () => {
        cancelled = true;
      };
    }
    if (inspected?.kind === "run") {
      // the thread's full answer + cited sources + token usage, off the
      // run_summary rollup row
      let cancelled = false;
      loadThreadAnswer(inspected.threadId ?? "")
        .then((result) => {
          if (cancelled) return;
          setInspectedBody(result.answer);
          setInspectedExtras({
            sources: result.sources,
            usage: result.usage,
            status: result.status,
            report: result.report ?? null,
            sections: result.sections ?? null,
            sectionThink: result.sectionThink ?? null,
          });
        })
        .catch(() => {
          if (!cancelled) {
            setInspectedBody("");
            setInspectedExtras(null);
          }
        });
      return () => {
        cancelled = true;
      };
    }

    setInspectedExtras(null);
    return undefined;
  }, [inspected]);

  // the directory's run-mode tags: refreshed out-of-band (the live thread
  // subscription must stay a plain select) and merged into the rows
  const [modesById, setModesById] = useState<Record<string, string[]>>({});
  // biome-ignore lint/correctness/useExhaustiveDependencies: the tags refresh on the same bumps as the directory listing
  useEffect(() => {
    let cancelled = false;
    listThreadModes()
      .then((value) => {
        if (!cancelled) setModesById(value);
      })
      .catch(() => {
        if (!cancelled) setModesById({});
      });
    return () => {
      cancelled = true;
    };
  }, [threadsLen, listingBump]);
  // the directory's concept tags (the inspector's tag chips -- the network
  // behind the result): same out-of-band refresh as the modes
  const [tagsById, setTagsById] = useState<Record<string, string[]>>({});
  // biome-ignore lint/correctness/useExhaustiveDependencies: the tags refresh on the same bumps as the directory listing
  useEffect(() => {
    let cancelled = false;
    listThreadTags()
      .then((value) => {
        if (!cancelled) setTagsById(value);
      })
      .catch(() => {
        if (!cancelled) setTagsById({});
      });
    return () => {
      cancelled = true;
    };
  }, [threadsLen, listingBump]);
  // ── dialogs ──────────────────────────────────────────────────────────
  const [confirming, setConfirming] = useState<
    "reset" | { label?: string; message?: string; title?: string; run: () => void } | null
  >(null);
  const removeItem = (item: KnowledgeItem, after?: () => void) => {
    setConfirming({
      label: item.title || item.url || t("me_title"),
      run: () => {
        const request =
          item.kind === "source" && item.url
            ? // url identity: the ref rows and the archived full text cascade
              deleteSource(item.url)
            : // everything else dies by ROW ID -- attachment/primer documents
              // have no url, and a url-hash delete would silently no-op
              deleteItem(item.id);
        void request
          .then(() => {
            toast(t("knowledge_deleted"), "accent");
            after?.();
          })
          .catch((err: unknown) => {
            toast(errorMessage(err), "danger");
          });
      },
    });
  };

  const navigateThread = (id: string, runNo?: number) => {
    // panel context: the drawer fades while the main view swaps to the
    // thread (a thread is a work surface, not a panel page); standalone
    // the close is a no-op.  The ROUTER's navigate owns the history dance
    // (a raw pushState+popstate raced the AI takeover's own thread-URL
    // pushState -- the takeover enters the thread without the router
    // learning the url, so the popstate guard could mismatch and skip
    // the load; the takeover page's drawer was exactly where the jump
    // silently died).
    closeOverlay();
    // the same thread's own pill (the common case on an AI thread page):
    // the takeover page IS the research view -- closing the drawer reveals
    // it; a re-navigate to the identical URL would be skipped by the
    // router and leave the drawer hanging open
    if (location.pathname === threadUrl(id) && !runNo) {
      return;
    }
    // #run-N rides the URL: the thread page scrolls the sub-topic's own
    // run section into view once its timeline has rendered (a hash-only
    // popstate is ignored by the router, so back/forward stay clean)
    navigate(threadUrl(id) + (runNo ? `#run-${runNo}` : ""));
  };

  const goHome = () => {
    closeOverlay();
    navigate("/");
  };

  /** A thread's inspector item: the answer loads from the server store and the
      view-research pill jumps to the full thread page.  The thread's
      concept tags and its mode tier ride along (the gear marker + the
      inspector's tag chips -- the network behind the result). */
  const openThreadInspector = (threadId: string, title: string) => {
    setView({
      body: "",
      cited: 0,
      host: null,
      id: `thread:${threadId}`,
      kind: "run",
      meta: { mode: modesById[threadId]?.[0] ?? "" },
      n: null,
      refs: 0,
      runId: null,
      status: "done",
      tags: tagsById[threadId] ?? [],
      threadId,
      title,
      updated: Date.now(),
      url: null,
      urlHash: null,
    });
  };

  const refreshStats = () => {
    void knowledgeStats()
      .then((value) => setStats(value))
      .catch(() => setStats(null));
  };

  const [threadTag, setThreadTag] = useState<string | null>(null);
  const threadGraph = useMemo(() => coTagGraph(Object.values(tagsById).map((tags) => ({ tags }))), [tagsById]);
  const visibleThreads = useMemo(() => {
    let rows = threads ?? [];
    if (since) rows = rows.filter((thread) => thread.updated >= since);
    if (debounced) {
      const needle = debounced.toLowerCase();
      rows = rows.filter((thread) => thread.title.toLowerCase().includes(needle));
    }
    if (threadTag) {
      rows = rows.filter((thread) => (tagsById[thread.id] ?? []).includes(threadTag));
    }
    return rows;
  }, [threads, since, debounced, threadTag, tagsById]);

  const searchByKind = useMemo(() => {
    // the reading tab searches BOTH row kinds its listing merges (the
    // filter chips' own tabs are one kind each; the library tab is the
    // merge)
    const wanted: readonly string[] = kind === "reading" ? ["source", "document"] : [kind];
    const groups = new Map<string, KnowledgeItem[]>();
    for (const item of results ?? []) {
      if (!wanted.includes(item.kind)) continue;
      if (since && item.updated < since) continue;
      if (
        kind === "reading" &&
        readFilter !== "all" &&
        !(readFilter === "cited" ? item.cited > 0 : Boolean(item.meta?.crawled))
      ) {
        continue;
      }
      const list = groups.get(item.kind) ?? [];
      list.push(item);
      groups.set(item.kind, list);
    }
    return groups;
  }, [results, kind, since, readFilter]);

  const tagHits = useMemo(() => {
    const q = debounced.trim().toLowerCase();
    if (!q) {
      return [];
    }
    const nodes = graph?.nodes ?? [];
    const exact = nodes.filter((node) => node.tag.toLowerCase() === q);
    const partial = nodes.filter((node) => node.tag.toLowerCase() !== q && node.tag.toLowerCase().includes(q));
    return [...exact, ...partial].slice(0, 8);
  }, [graph, debounced]);
  const primaryTagHit = kind === "reading" && searching ? (tagHits[0]?.tag ?? null) : null;
  // a unified search that hits a tag also surfaces THAT tag's materials
  // right away (the same query doubles as a tag lookup)
  // biome-ignore lint/correctness/useExhaustiveDependencies: listingBump re-fetches after a delete/reset
  useEffect(() => {
    if (kind !== "reading" || !searching || !primaryTagHit) {
      setTagSearchItems(null);
      return;
    }
    let cancelled = false;
    setTagSearchItems(null);
    const cutoff = time === "week" ? Date.now() - WEEK : time === "month" ? Date.now() - MONTH : 0;
    itemsByTag(primaryTagHit, 60)
      .then((rows) => {
        if (!cancelled) {
          setTagSearchItems(
            rows
              .filter((row) => row.kind === "source" || row.kind === "document")
              .filter((item) => !cutoff || item.updated >= cutoff),
          );
        }
      })
      .catch(() => {
        if (!cancelled) {
          setTagSearchItems([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [kind, searching, primaryTagHit, time, listingBump]);
  const visibleTagSearchItems = useMemo(
    () =>
      (tagSearchItems ?? []).filter((item) =>
        readFilter === "all" ? true : readFilter === "cited" ? item.cited > 0 : Boolean(item.meta?.crawled),
      ),
    [tagSearchItems, readFilter],
  );
  const tagSectionIds = useMemo(
    () => new Set(visibleTagSearchItems.slice(0, KNOWLEDGE_PAGE_SIZE).map((item) => item.id)),
    [visibleTagSearchItems],
  );
  const contentGroups = useMemo(() => {
    if (!tagSectionIds.size) {
      return searchByKind;
    }
    const out = new Map<string, KnowledgeItem[]>();
    for (const [kindKey, items] of searchByKind) {
      const rest = items.filter((item) => !tagSectionIds.has(item.id));
      if (rest.length) {
        out.set(kindKey, rest);
      }
    }
    return out;
  }, [searchByKind, tagSectionIds]);

  const memoryList = useMemo(() => {
    const rows = memories ?? [];
    if (!debounced) return rows;
    const needle = debounced.toLowerCase();
    return rows.filter((memory) => memory.content.toLowerCase().includes(needle));
  }, [memories, debounced]);

  // the search box serves the content kinds; the time filter row only the
  // list kinds (memories are a timeline -- they neither pin nor take a time
  // filter, the timeline groups by day itself)
  const contentTab = kind !== "admin" && kind !== "schedules";
  const searchLabel =
    kind === "templates"
      ? t("knowledge_search_templates")
      : kind === "reading"
        ? t("knowledge_search_reading")
        : t("knowledge_search_placeholder");
  const viewTabs: Array<{ id: KindFilter | "templates" | "schedules" | "admin"; label: string; icon: ReactNode }> = [
    // the research directory leads: the overview lives INSIDE its threads
    { id: "run", label: t("knowledge_kind_run"), icon: <KNOWLEDGE_KIND_ICONS.run className="size-3.5" /> },
    { id: "reading", label: t("knowledge_tab_reading"), icon: <KNOWLEDGE_KIND_ICONS.reading className="size-3.5" /> },
    { id: "memory", label: t("knowledge_kind_memory"), icon: <KNOWLEDGE_KIND_ICONS.memory className="size-3.5" /> },
    {
      id: "templates",
      label: t("knowledge_tab_templates"),
      icon: <KNOWLEDGE_KIND_ICONS.templates className="size-3.5" />,
    },
    ...(scheduleAvailable()
      ? [
          {
            id: "schedules" as const,
            label: t("knowledge_tab_schedules"),
            icon: <KNOWLEDGE_KIND_ICONS.schedules className="size-3.5" />,
          },
        ]
      : []),
    { id: "admin", label: t("me_account_tab"), icon: <KNOWLEDGE_KIND_ICONS.admin className="size-3.5" /> },
  ];

  return (
    <>
      <div className="mx-auto w-full max-w-3xl px-4 pb-8 pt-2 sm:px-6">
        {inspected ? (
          <InspectorView
            body={inspectedBody}
            extras={inspectedExtras}
            item={inspected}
            onBack={() => setView("library")}
            onOpenGraph={(tag) => {
              // the inspector REPLACES the tab body while an item is open --
              // the handover returns to the library, clears any active search
              // and focuses the tag in the graph at its top
              setGraphFocus(tag);
              setTagFilter(tag);
              setReadFilter("all");
              setQuery("");
              setDebounced("");
              setView("library");
              setKind("reading");
            }}
            onOpenThread={navigateThread}
            onRemove={(item) => removeItem(item, () => setView("library"))}
          />
        ) : (
          <>
            {/* ── kind tabs (the preference-page segmented language) ── */}
            <Tabs
              idPrefix="knowledge-tab"
              onSelect={(id) => setKind(id as typeof kind)}
              selected={kind}
              tabs={viewTabs.map((tab) => ({
                controls: "knowledge-panel",
                icon: tab.icon,
                id: tab.id,
                label: tab.label,
              }))}
              variant="touch"
            />

            {/* ── search ── */}
            {contentTab ? (
              <SearchBox
                className="mt-3"
                clearLabel={t("clear")}
                label={searchLabel}
                onChange={(value) => setQuery(value)}
                onClear={() => setQuery("")}
                placeholder={searchLabel}
                value={query}
                variant="panel"
              />
            ) : null}

            {/* ── filter bar: directly under the search box ── */}
            {kind === "run" || kind === "reading" ? (
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                <Dropdown
                  ariaLabel={t("knowledge_time_filter")}
                  onChange={(value) => setTime(value as TimeFilter)}
                  options={[
                    { label: t("knowledge_time_any"), value: "any" },
                    { label: t("knowledge_time_week"), value: "week" },
                    { label: t("knowledge_time_month"), value: "month" },
                  ]}
                  value={time}
                  variant="chip"
                />
                {kind === "reading" ? (
                  <>
                    <span aria-hidden="true" className="mx-1 h-5 w-px bg-line" />
                    {READ_FILTER_CHIPS.map((chip) => {
                      const active = readFilter === chip.id;
                      const count = readFilterCounts[chip.id];
                      return (
                        <button
                          aria-pressed={active}
                          className={`${CHIP_OUTLINE} ${active ? CHIP_OUTLINE_ACTIVE : CHIP_OUTLINE_IDLE}`}
                          key={chip.id}
                          onClick={() => setReadFilter(chip.id)}
                          type="button"
                        >
                          {t(chip.label)} <span className="tabular-nums">{count}</span>
                        </button>
                      );
                    })}
                    {tagFilter ? (
                      <button
                        className={`${CHIP_OUTLINE} ${CHIP_OUTLINE_ACTIVE}`}
                        onClick={() => {
                          setTagFilter(null);
                        }}
                        title={t("clear")}
                        type="button"
                      >
                        {tagFilter}
                        <X aria-hidden="true" className="size-3" />
                      </button>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}

            {/* ── body ── */}
            <div aria-labelledby={`knowledge-tab-${kind}`} className="mt-5" id="knowledge-panel" role="tabpanel">
              {kind === "admin" ? (
                <AccountView onReset={() => setConfirming("reset")} stats={stats} />
              ) : kind === "schedules" ? (
                <SchedulesSection onOpenThread={navigateThread} />
              ) : kind === "templates" ? (
                <TemplateManagerPanel search={debounced} />
              ) : kind === "memory" ? (
                <MemorySection
                  loading={memories === null}
                  memories={memoryList}
                  onAdd={(draft) => {
                    void saveMemory(draft.content, { kind: draft.kind, origin: "user", tags: draft.tags })
                      .then(() => {
                        toast(t("saved"), "ok");
                      })
                      .catch((err: unknown) => {
                        toast(errorMessage(err), "danger");
                      });
                  }}
                  onConfirm={(id) => {
                    void confirmProcedure(id)
                      .then(() => {
                        toast(t("saved"), "ok");
                      })
                      .catch((err: unknown) => {
                        toast(errorMessage(err), "danger");
                      });
                  }}
                  onDismiss={(id) => {
                    void dismissProcedure(id)
                      .then(() => {
                        toast(t("knowledge_memory_forgot"), "accent");
                      })
                      .catch((err: unknown) => {
                        toast(errorMessage(err), "danger");
                      });
                  }}
                  onForget={(id) => {
                    const content = (memories?.find((row) => row.id === id)?.content ?? "").trim();
                    setConfirming({
                      label: content.length > 60 ? `${content.slice(0, 60)}…` : content,
                      run: () => {
                        void forgetMemory(id)
                          .then(() => {
                            toast(t("knowledge_memory_forgot"), "accent");
                          })
                          .catch((err: unknown) => {
                            toast(errorMessage(err), "danger");
                          });
                      },
                    });
                  }}
                  onSave={(id, draft) => {
                    void updateMemory(id, draft.content, { kind: draft.kind, tags: draft.tags })
                      .then(() => {
                        toast(t("saved"), "ok");
                      })
                      .catch((err: unknown) => {
                        toast(errorMessage(err), "danger");
                      });
                  }}
                />
              ) : kind === "reading" ? (
                <div className="space-y-5">
                  <TagGraphCard
                    activeTag={tagFilter}
                    error={graphError}
                    focusTag={graphFocus}
                    graph={graph}
                    onFocusConsumed={() => setGraphFocus(null)}
                    onSelectTag={(tag) => {
                      setTagFilter(tag);
                      if (tag) {
                        setReadFilter("all");
                        setQuery("");
                        setDebounced("");
                      }
                    }}
                    query={debounced}
                  />
                  {searching ? (
                    <div className="space-y-4">
                      {tagHits.length > 0 ? (
                        <section aria-label={t("knowledge_graph")}>
                          <p className={cn(EYEBROW, "px-2 pb-2")}>
                            {t("knowledge_graph")} · {tagHits.length}
                          </p>
                          <div className="flex flex-wrap gap-1.5 px-2">
                            {tagHits.map((node) => (
                              <button
                                className={`${CHIP_OUTLINE} ${tagFilter === node.tag ? CHIP_OUTLINE_ACTIVE : CHIP_OUTLINE_IDLE}`}
                                key={node.tag}
                                onClick={() => {
                                  setTagFilter(node.tag);
                                  setReadFilter("all");
                                  setQuery("");
                                  setDebounced("");
                                }}
                                type="button"
                              >
                                {node.tag} <span className="text-ink-3 tabular-nums">{node.uses}</span>
                              </button>
                            ))}
                          </div>
                          {primaryTagHit ? (
                            <div className="mt-3">
                              {tagSearchItems === null ? (
                                <BootRowsCard rows={3} variant="cards" />
                              ) : (
                                <KindItemRows
                                  emptyIcon={KNOWLEDGE_KIND_ICONS.reading}
                                  emptyLine={t("knowledge_reading_empty_line")}
                                  items={visibleTagSearchItems.slice(0, KNOWLEDGE_PAGE_SIZE)}
                                  label={`${primaryTagHit} · ${visibleTagSearchItems.length}`}
                                  onOpenInspector={setView}
                                  onOpenThread={(item) => openThreadInspector(item.threadId ?? "", item.title)}
                                  onRemove={removeItem}
                                />
                              )}
                            </div>
                          ) : null}
                        </section>
                      ) : null}
                      {results === null || contentGroups.size > 0 || tagHits.length === 0 ? (
                        <SearchResults
                          groups={contentGroups}
                          loading={results === null}
                          onOpen={setView}
                          onOpenThread={(item) => openThreadInspector(item.threadId ?? "", item.title)}
                          onRemove={removeItem}
                        />
                      ) : null}
                    </div>
                  ) : (
                    <div>
                      {readingBase === null ? (
                        <div className="mt-4">
                          <BootRowsCard rows={5} variant="cards" />
                        </div>
                      ) : (
                        <>
                          <div
                            className="mt-4 animate-fade-in"
                            key={`${readingPageSafe}:${tagFilter ?? ""}:${readFilter}:${time}:${debounced}`}
                          >
                            <KindItemRows
                              emptyIcon={KNOWLEDGE_KIND_ICONS.reading}
                              emptyLine={t("knowledge_reading_empty_line")}
                              items={filteredKindItems.slice(
                                readingPageSafe * KNOWLEDGE_PAGE_SIZE,
                                readingPageSafe * KNOWLEDGE_PAGE_SIZE + KNOWLEDGE_PAGE_SIZE,
                              )}
                              label={`${t("knowledge_tab_reading")} · ${filteredKindItems.length}`}
                              onOpenInspector={setView}
                              onOpenThread={(item) => openThreadInspector(item.threadId ?? "", item.title)}
                              onRemove={removeItem}
                            />
                          </div>
                          <div className="mt-4">
                            <Pagination
                              label={t("pagination")}
                              labels={{ next: t("next_page"), prev: t("previous_page") }}
                              onPageChange={(next) => setReadingPage(next - 1)}
                              page={readingPageSafe + 1}
                              pageCount={readingPages}
                            />
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </div>
              ) : kind === "run" ? (
                <div className="space-y-5">
                  <TagGraphCard activeTag={threadTag} graph={threadGraph} onSelectTag={setThreadTag} />
                  {searching ? (
                    <SearchResults
                      groups={searchByKind}
                      loading={results === null}
                      onOpen={setView}
                      onOpenThread={(item) => openThreadInspector(item.threadId ?? "", item.title)}
                      onRemove={removeItem}
                    />
                  ) : (
                    <ThreadRows
                      loading={threads === null}
                      onHome={goHome}
                      onOpen={(thread) => openThreadInspector(thread.id, thread.title)}
                      onOpenTopic={(thread, runNo) => navigateThread(thread.id, runNo)}
                      onRemove={(thread) =>
                        setConfirming({
                          label: thread.title || t("ai_search"),
                          run: () => {
                            void deleteThread(thread.id)
                              .then(() => {
                                toast(t("knowledge_deleted"), "accent");
                              })
                              .catch((err: unknown) => {
                                toast(errorMessage(err), "danger");
                              });
                          },
                        })
                      }
                      threads={visibleThreads.map((thread) => ({ ...thread, modes: modesById[thread.id] ?? [] }))}
                    />
                  )}
                </div>
              ) : null}
            </div>
          </>
        )}
      </div>

      {/* ── confirm dialog (every deletion funnels through one dialog) ── */}
      {/* ALWAYS mounted (the dialog owns its exit animation) -- the open
          flag drives it */}
      <ConfirmDialog
        cancelLabel={t("ai_delete_cancel")}
        confirmLabel={t("ai_delete_ok")}
        message={
          confirming
            ? typeof confirming === "string"
              ? t("me_reset_confirm")
              : (confirming.message ?? t("ai_delete_body", { label: confirming.label ?? "" }))
            : ""
        }
        onCancel={() => {
          setConfirming(null);
        }}
        onConfirm={() => {
          if (confirming === "reset") {
            void resetAll()
              .then(() => {
                toast(t("me_reset_done"), "accent");
                setTagFilter(null);
                setQuery("");
                setDebounced("");
                setKind("reading");
                refreshStats();
                setListingBump((b) => b + 1);
              })
              .catch((err: unknown) => {
                toast(errorMessage(err), "danger");
              });
          } else if (confirming) {
            // the run owns its own toast (a deletion says deleted, an
            // import says imported)
            confirming.run();
            refreshStats();
            setListingBump((b) => b + 1);
          }
          setConfirming(null);
        }}
        open={confirming !== null}
        title={
          confirming !== null && typeof confirming === "object" && confirming.title
            ? confirming.title
            : t("ai_delete_title")
        }
      />
    </>
  );
}
