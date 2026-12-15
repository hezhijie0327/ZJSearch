// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { CompactPager, Dropdown, Modal, SearchBox, toast } from "@hezhijie0327/zjdesign";
import {
  CHIP_DANGER,
  CHIP_GHOST,
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
} from "@hezhijie0327/zjdesign/styles";
import type { ReactNode } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { TabStrip } from "@/components/TabStrip.tsx";
import { AdminView } from "@/features/knowledge/AdminView.tsx";
import { InspectorView } from "@/features/knowledge/InspectorView.tsx";
import { MemorySection } from "@/features/knowledge/MemorySection.tsx";
import { KNOWLEDGE_KIND_ICONS } from "@/features/knowledge/rowParts.tsx";
import { StoreBootStatus } from "@/features/knowledge/StoreBootStatus.tsx";
import { KindItemRows, SearchResults, ThreadRows } from "@/features/knowledge/sections.tsx";
import { TagGraphView } from "@/features/knowledge/TagGraphView.tsx";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import { loadItemBody, loadThreadAnswer, type ThreadAnswer } from "@/lib/kb/inspector.ts";
import { listReading, listThreadModes, listThreadTags, type ThreadSummary } from "@/lib/kb/listings.ts";
import { type StoreSubscription, subscribeMemories, subscribeThreads } from "@/lib/kb/live.ts";
import {
  confirmProcedure,
  dismissProcedure,
  forgetMemory,
  type MemoryRow,
  saveMemory,
  updateMemory,
} from "@/lib/kb/memory.ts";
import { deleteItem, deleteSource, deleteThread, renameThread, resetAll } from "@/lib/kb/projections.ts";
import { searchKnowledge } from "@/lib/kb/recall.ts";
import { type KnowledgeItem, threadUrl } from "@/lib/kb/shared.ts";
import { exportSnapshot, importSnapshot, SNAPSHOT_VERSION, totalImported } from "@/lib/kb/snapshot.ts";
import { type KnowledgeStats, knowledgeStats } from "@/lib/kb/stats.ts";
import { useRouter } from "@/lib/router.tsx";
import { usePgBoot } from "@/lib/usePgBoot.ts";

import { TemplateManagerPanel } from "@/pages/TemplateManager.tsx";

/** The library listings paginate -- 40 rows in one card read as an
    endless strip; a compact pager keeps the panel scannable. */
const READING_PAGE_SIZE = 10;

/**
 * The knowledge base (`/zjsearch/knowledge`): the browser-local research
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

export function KnowledgePage() {
  const t = useT();
  const { navigate } = useRouter();
  const { closeOverlay } = useOverlay();
  // the store's boot attempt: a retry from the status card re-runs the
  // boot, so the live subscriptions below must re-attach to the new handle
  const boot = usePgBoot();

  // ── the thread directory (live) ──────────────────────────────────────
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: boot.attempt is the re-attach TRIGGER -- a retry replaces the store handle, the subscription itself reads nothing from it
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
  }, [boot.attempt]);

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
  const [kind, setKind] = useState<KindFilter | "graph" | "templates" | "admin">("run");
  // the one-shot listings (feed / kind directories) are not live: a bump
  // re-fetches them after a pin or a delete lands
  const [listingBump, setListingBump] = useState(0);
  const [time, setTime] = useState<TimeFilter>("any");
  const since = time === "week" ? Date.now() - WEEK : time === "month" ? Date.now() - MONTH : 0;

  // ── memories (live, fetched for the memory view) ─────────────────────
  const [memories, setMemories] = useState<MemoryRow[] | null>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: kind gates the view, boot.attempt re-attaches after a store retry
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
  }, [kind, boot.attempt]);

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
  const [readingPage, setReadingPage] = useState(0);
  // the reading tab's evidence filter (the run rail's sources-card
  // vocabulary: cited / read / all -- zero-yield filters fall back to all
  // at the chips' own count, the list never reads as empty-by-default)
  const [readFilter, setReadFilter] = useState<"cited" | "crawled" | "all">("all");
  const filteredKindItems = useMemo(() => {
    const rows = kindItems ?? [];
    if (readFilter === "all") {
      return rows;
    }
    return rows.filter((item) => (readFilter === "cited" ? item.cited > 0 : Boolean(item.meta?.crawled)));
  }, [kindItems, readFilter]);
  const readFilterCounts = useMemo(() => {
    const rows = kindItems ?? [];
    return {
      all: rows.length,
      cited: rows.filter((item) => item.cited > 0).length,
      crawled: rows.filter((item) => Boolean(item.meta?.crawled)).length,
    };
  }, [kindItems]);
  // biome-ignore lint/correctness/useExhaustiveDependencies: the filters RESET the page -- the listed values are the triggers, not the effect's reads
  useEffect(() => {
    setReadingPage(0);
  }, [debounced]);
  const readingPages = Math.max(1, Math.ceil(filteredKindItems.length / READING_PAGE_SIZE));
  const readingPageSafe = Math.min(readingPage, readingPages - 1);
  const kindListing = !searching && kind === "reading";
  // biome-ignore lint/correctness/useExhaustiveDependencies: listingBump only re-fetches the one-shot listing
  useEffect(() => {
    if (!kindListing || threadsLen < -1) {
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
  }, [kind, kindListing, threadsLen, listingBump]);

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
  // the pending import's promise release: the confirm dialog is SHARED
  // with every deletion, so a CANCELLED import merge must also resolve
  // its awaiting promise -- or the admin buttons' busy state would stay
  // stuck disabled forever (the resolver rides a ref, the dialog's one
  // cancel callback releases whatever is pending)
  const importReleaseRef = useRef<(() => void) | null>(null);
  const releasePendingImport = (): void => {
    const release = importReleaseRef.current;
    importReleaseRef.current = null;
    release?.();
  };
  const removeItem = (item: KnowledgeItem, after?: () => void) => {
    setConfirming({
      label: item.title || item.url || t("knowledge_title"),
      run: () => {
        if (item.kind === "source" && item.url) {
          // url identity: the ref rows and the archived full text cascade
          deleteSource(item.url);
        } else {
          // everything else dies by ROW ID -- attachment/primer documents
          // have no url, and a url-hash delete would silently no-op
          deleteItem(item.id);
        }
        toast(t("knowledge_deleted"), "accent");
        after?.();
      },
    });
  };

  // ── the knowledge snapshot (the cross-device path) ────────────────────
  const runExport = async (): Promise<void> => {
    try {
      const { json, meta } = await exportSnapshot();
      const blob = new Blob([json], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `zjsearch-knowledge-${new Date().toISOString().slice(0, 10)}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
      toast(t("knowledge_admin_export_done", { n: totalImported(meta) }), "ok");
    } catch (err) {
      console.warn("zjsearch knowledge: the export failed", err);
      toast(t("knowledge_admin_snapshot_failed"), "danger");
    }
  };
  const runImport = (file: File): Promise<void> =>
    new Promise<void>((resolve) => {
      importReleaseRef.current = resolve;
      void file.text().then((text) => {
        // validate BEFORE the confirm dialog: a non-snapshot answers at
        // once, the dialog only opens for a real merge
        try {
          const parsed = JSON.parse(text) as { version?: number };
          if (parsed?.version !== SNAPSHOT_VERSION) {
            throw new Error("version");
          }
        } catch {
          toast(t("knowledge_admin_snapshot_invalid"), "danger");
          importReleaseRef.current = null;
          resolve();
          return;
        }
        setConfirming({
          message: t("knowledge_admin_import_confirm"),
          title: t("knowledge_admin_import"),
          run: () => {
            importReleaseRef.current = null;
            void importSnapshot(text)
              .then((imported) => {
                toast(t("knowledge_admin_import_done", { n: imported }), "ok");
                setListingBump((b) => b + 1);
              })
              .catch((err: unknown) => {
                console.warn("zjsearch knowledge: the import failed", err);
                toast(t("knowledge_admin_snapshot_failed"), "danger");
              });
            resolve();
          },
        });
      });
    });

  const navigateThread = (id: string) => {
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
    if (location.pathname === threadUrl(id)) {
      return;
    }
    navigate(threadUrl(id));
  };

  const goHome = () => {
    closeOverlay();
    navigate("/");
  };

  /** A thread's inspector item: the answer loads from the evt log and the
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

  const visibleThreads = useMemo(() => {
    let rows = threads ?? [];
    if (since) rows = rows.filter((thread) => thread.updated >= since);
    if (debounced) {
      const needle = debounced.toLowerCase();
      rows = rows.filter((thread) => thread.title.toLowerCase().includes(needle));
    }
    return rows;
  }, [threads, since, debounced]);

  const searchByKind = useMemo(() => {
    // the reading tab searches BOTH row kinds its listing merges (the
    // filter chips' own tabs are one kind each; the library tab is the
    // merge)
    const wanted: readonly string[] = kind === "reading" ? ["source", "document"] : [kind];
    const groups = new Map<string, KnowledgeItem[]>();
    for (const item of results ?? []) {
      if (!wanted.includes(item.kind)) continue;
      if (since && item.updated < since) continue;
      const list = groups.get(item.kind) ?? [];
      list.push(item);
      groups.set(item.kind, list);
    }
    return groups;
  }, [results, kind, since]);

  const memoryList = useMemo(() => {
    const rows = memories ?? [];
    if (!debounced) return rows;
    const needle = debounced.toLowerCase();
    return rows.filter((memory) => memory.content.toLowerCase().includes(needle));
  }, [memories, debounced]);

  // the search box serves the five content kinds; the time/pinned filter
  // row only the four list kinds (memories are a timeline -- they neither
  // pin nor take a time filter, the timeline groups by day itself)
  const contentTab = kind !== "graph" && kind !== "admin";
  const listTab = kind === "run" || kind === "reading";
  const viewTabs: Array<{ id: KindFilter | "graph" | "templates" | "admin"; label: string; icon: ReactNode }> = [
    // the research directory leads: the overview lives INSIDE its threads
    { id: "run", label: t("knowledge_kind_run"), icon: <KNOWLEDGE_KIND_ICONS.run className="size-3.5" /> },
    { id: "reading", label: t("knowledge_tab_reading"), icon: <KNOWLEDGE_KIND_ICONS.reading className="size-3.5" /> },
    // the graph learns the SOURCES' tags -- it sits beside the reading
    // tab it is derived from, before memory
    { id: "graph", label: t("knowledge_graph"), icon: <KNOWLEDGE_KIND_ICONS.graph className="size-3.5" /> },
    { id: "memory", label: t("knowledge_kind_memory"), icon: <KNOWLEDGE_KIND_ICONS.memory className="size-3.5" /> },
    {
      id: "templates",
      label: t("knowledge_tab_templates"),
      icon: <KNOWLEDGE_KIND_ICONS.templates className="size-3.5" />,
    },
    { id: "admin", label: t("knowledge_admin"), icon: <KNOWLEDGE_KIND_ICONS.admin className="size-3.5" /> },
  ];
  const graphOpen = kind === "graph";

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
              // the handover leaves the reading pane first, then the graph
              // tab mounts with the tag focused
              setGraphFocus(tag);
              setView("library");
              setKind("graph");
            }}
            onOpenThread={navigateThread}
            onRemove={(item) => removeItem(item, () => setView("library"))}
          />
        ) : (
          <>
            {/* ── kind tabs (the preference-page segmented language) ── */}
            <TabStrip
              active={kind}
              idPrefix="knowledge-tab"
              items={viewTabs.map((tab) => ({
                controls: "knowledge-panel",
                icon: tab.icon,
                id: tab.id,
                label: tab.label,
              }))}
              onSelect={setKind}
            />

            {/* the store's boot is visible here -- the library is the store's
                own surface: first-use download/init progress, and the
                degraded/failed verdict with its retry */}
            <StoreBootStatus />

            {/* ── search ── */}
            {contentTab ? (
              <SearchBox
                className="mt-3"
                clearLabel={t("clear")}
                label={t("knowledge_search_placeholder")}
                onChange={(value) => setQuery(value)}
                onClear={() => setQuery("")}
                placeholder={kind === "templates" ? t("knowledge_search_templates") : t("knowledge_search_placeholder")}
                value={query}
                variant="panel"
              />
            ) : null}

            {/* ── toolbar: the time/pinned filters, list kinds only ── */}
            {listTab ? (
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
                  </>
                ) : null}
              </div>
            ) : null}

            {/* ── body ── */}
            <div aria-labelledby={`knowledge-tab-${kind}`} className="mt-5" id="knowledge-panel" role="tabpanel">
              {kind === "admin" ? (
                <AdminView
                  onExport={runExport}
                  onImport={runImport}
                  onReset={() => setConfirming("reset")}
                  stats={stats}
                />
              ) : kind === "templates" ? (
                <TemplateManagerPanel search={debounced} />
              ) : kind === "memory" ? (
                <MemorySection
                  loading={memories === null}
                  memories={memoryList}
                  onAdd={(content) => {
                    saveMemory(content, { kind: "fact", origin: "user" });
                    toast(t("saved"), "ok");
                  }}
                  onConfirm={(id) => {
                    confirmProcedure(id);
                    toast(t("saved"), "ok");
                  }}
                  onDismiss={(id) => {
                    dismissProcedure(id);
                    toast(t("knowledge_memory_forgot"), "accent");
                  }}
                  onForget={(id) => {
                    forgetMemory(id);
                    toast(t("knowledge_memory_forgot"), "accent");
                  }}
                  onSave={(id, content) => {
                    updateMemory(id, content);
                    toast(t("saved"), "ok");
                  }}
                />
              ) : graphOpen ? (
                // the graph carries its own search card: pull it up to the
                // list tabs' 12px search position (the body wraps at mt-5)
                <div className="-mt-2">
                  <TagGraphView
                    focusTag={graphFocus}
                    onFocusConsumed={() => setGraphFocus(null)}
                    onOpenInspector={setView}
                    onOpenThread={(id) => openThreadInspector(id, t("knowledge_kind_run"))}
                    onSelectTag={(tag) => {
                      setQuery(tag);
                      setKind("run");
                    }}
                  />
                </div>
              ) : searching ? (
                <SearchResults
                  groups={searchByKind}
                  loading={results === null}
                  onOpen={setView}
                  onOpenThread={(item) => openThreadInspector(item.threadId ?? "", item.title)}
                  onRemove={removeItem}
                />
              ) : kindListing ? (
                kindItems === null ? (
                  <BootRowsCard rows={5} />
                ) : (
                  <>
                    <div className="animate-fade-in" key={readingPageSafe}>
                      <KindItemRows
                        emptyIcon={KNOWLEDGE_KIND_ICONS.reading}
                        emptyLine={t("knowledge_reading_empty_line")}
                        items={filteredKindItems.slice(
                          readingPageSafe * READING_PAGE_SIZE,
                          readingPageSafe * READING_PAGE_SIZE + READING_PAGE_SIZE,
                        )}
                        onOpenInspector={setView}
                        onOpenThread={(item) => openThreadInspector(item.threadId ?? "", item.title)}
                        onRemove={removeItem}
                      />
                    </div>
                    <div className="mt-4">
                      <CompactPager onPage={(p) => setReadingPage(p)} page={readingPageSafe} pages={readingPages} />
                    </div>
                  </>
                )
              ) : (
                <ThreadRows
                  loading={threads === null}
                  onHome={goHome}
                  onOpen={(thread) => openThreadInspector(thread.id, thread.title)}
                  onRemove={(thread) =>
                    setConfirming({
                      label: thread.title || t("ai_search"),
                      run: () => {
                        deleteThread(thread.id);
                        toast(t("knowledge_deleted"), "accent");
                      },
                    })
                  }
                  onRename={(thread, title) => {
                    void renameThread(thread.id, title);
                  }}
                  threads={visibleThreads.map((thread) => ({ ...thread, modes: modesById[thread.id] ?? [] }))}
                />
              )}
            </div>
          </>
        )}
      </div>

      {/* ── confirm dialog (every deletion funnels through one dialog) ── */}
      {/* ALWAYS mounted (the dialog owns its exit animation) -- the open
          flag drives it */}
      <ConfirmDialog
        cancel={() => {
          // a cancelled import merge must release its awaiting promise
          // too (the admin buttons' busy state hangs on it)
          releasePendingImport();
          setConfirming(null);
        }}
        message={
          confirming
            ? typeof confirming === "string"
              ? t("knowledge_admin_reset_confirm")
              : (confirming.message ?? t("ai_delete_body", { label: confirming.label ?? "" }))
            : ""
        }
        onConfirm={() => {
          if (confirming === "reset") {
            resetAll();
            toast(t("knowledge_admin_reset_done"), "accent");
            setKind("graph");
            refreshStats();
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

function ConfirmDialog({
  cancel,
  message,
  onConfirm,
  open,
  title,
}: {
  cancel: () => void;
  message: string;
  onConfirm: () => void;
  open: boolean;
  title: string;
}) {
  const t = useT();
  // the family Modal owns the scrim, Escape and the exit window
  return (
    <Modal className="max-w-md" label={title} onClose={cancel} open={open}>
      <div className="p-5">
        <h3 className="text-base font-semibold text-ink">{title}</h3>
        <p className="mt-2 break-words text-sm leading-relaxed text-ink-2">{message}</p>
        <div className="mt-4 flex items-center justify-end gap-2">
          <button className={CHIP_GHOST} onClick={cancel} type="button">
            {t("ai_delete_cancel")}
          </button>
          <button className={CHIP_DANGER} onClick={onConfirm} type="button">
            {t("ai_delete_ok")}
          </button>
        </div>
      </div>
    </Modal>
  );
}
