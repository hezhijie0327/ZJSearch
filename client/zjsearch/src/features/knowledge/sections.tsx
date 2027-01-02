// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge page's sections: the thread rows (Vane's library list),
    the grouped search results, the memory surface (LobeHub's timeline +
    cards), the inspector reading pane (morphic), the admin drawer (the
    admin drawer) and the shared confirm dialog.
    Page-private to MePage -- nothing here exports beyond it
    EXCEPT the glyph identity map, which the drawer's views wear too. */

import { Button, EmptyState, formatDate, Pagination, Snippet } from "@hezhijie0327/zjdesign";
import { escapeHtml, inlineMdHtml } from "@hezhijie0327/zjdesign/markdown";
import { CacheUrlProvider, DefaultCard, type GlobalData, type ResultItem } from "@hezhijie0327/zjdesign/results";
import {
  CHIP_BTN,
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
  CHIP_SOLID,
  cn,
  EYEBROW,
} from "@hezhijie0327/zjdesign/styles";
import type { LucideIcon } from "lucide-react";
import { ChevronDown, Eye, FileDown, FileText, GitBranch, Search } from "lucide-react";
import { useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { Link } from "@/components/Link.tsx";
import {
  KIND_LABEL_KEYS,
  KNOWLEDGE_KIND_ICONS,
  KNOWLEDGE_ROW,
  KNOWLEDGE_ROW_DATE,
  KNOWLEDGE_ROW_META,
  KNOWLEDGE_ROW_TITLE,
  META_CHIP,
  MODE_GEAR,
  MODE_ORDER,
  modeGearKey,
  RowActions,
} from "@/features/knowledge/rowParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { ThreadSummary } from "@/lib/kb/listings.ts";
import type { KnowledgeItem } from "@/lib/kb/shared.ts";
import { usePaged } from "@/lib/paging.ts";
import { useRouter } from "@/lib/router.tsx";

/** The ONE glyph identity per knowledge surface: the segment tab, the kind
    directory's empty note and each view's own empty state wear the same
    icon -- one map, so they cannot drift apart again (the Layers-era
    empties once disagreed with every tab they lived under). */

/** The directory's run-mode tags: the thread's distinct run modes as
    compact chips (the overview tier's thread reads the overview label, a
    balanced one the balanced label...). */

export function ThreadRows({
  onHome,
  onOpen,
  onOpenTopic,
  onRemove,
  threads,
  /** the store subscription is still resolving — hold the directory's
      shape with the boot-ghost rows instead of the final empty state (a
      cold store's boot can take seconds; "knowledge base empty" during it
      lies) */
  loading = false,
}: {
  threads: ThreadSummary[];
  onOpen: (thread: ThreadSummary) => void;
  /** a sub-topic click: opens the thread page AT that run (runNo ≥ 2) */
  onOpenTopic: (thread: ThreadSummary, runNo: number) => void;
  onRemove: (thread: ThreadSummary) => void;
  /** panel context: the empty state's home pill must leave the drawer, an
      anchor would be captured into a fallback panel */
  onHome?: () => void;
  loading?: boolean;
}) {
  const t = useT();
  // the directory's report filter: only threads carrying report-mode runs
  const [reportsOnly, setReportsOnly] = useState(false);
  const shown = reportsOnly ? threads.filter((thread) => thread.reports > 0) : threads;
  const paged = usePaged(shown, `${reportsOnly}:${shown.map((thread) => thread.id).join(",")}`);
  if (loading) {
    return (
      <section aria-label={t("knowledge_kind_run")}>
        <div aria-hidden="true" className="zjs-boot-k-eyebrow">
          <span className="zjs-skeleton zjs-boot-k-eyebrow-bar" />
        </div>
        <BootRowsCard rows={4} />
      </section>
    );
  }
  if (threads.length === 0) {
    return (
      <EmptyState icon={<KNOWLEDGE_KIND_ICONS.run />} line={t("knowledge_empty_hint")} title={t("knowledge_empty")}>
        {onHome ? (
          <Button className={CHIP_SOLID} onClick={onHome} type="button" variant="bare">
            {t("back_to_search")}
          </Button>
        ) : (
          <Link className={CHIP_SOLID} href="/">
            {t("back_to_search")}
          </Link>
        )}
      </EmptyState>
    );
  }
  return (
    <section aria-label={t("knowledge_kind_run")}>
      <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-2 pt-1">
        <p className={cn(EYEBROW, "min-w-0")}>
          {t("knowledge_kind_run")} · {shown.length}
        </p>
        {threads.some((thread) => thread.reports > 0) ? (
          <Button
            className={`${CHIP_OUTLINE} ${reportsOnly ? CHIP_OUTLINE_ACTIVE : CHIP_OUTLINE_IDLE}`}
            onClick={() => {
              setReportsOnly((on) => !on);
            }}
            type="button"
            variant="bare"
          >
            {t("knowledge_filter_reports")}
          </Button>
        ) : null}
      </div>
      {shown.length === 0 ? (
        // the report filter emptied the list (threads exist, none carries a
        // report) -- the same paper empty, the filter chip above stays so
        // the user can toggle it off
        <EmptyState
          className="py-4"
          icon={<FileText />}
          line={t("knowledge_reports_filter_empty")}
          title={t("no_results_found")}
        />
      ) : (
        <div className="space-y-2">
          {paged.items.map((thread) => {
            const statusKey = threadStatusKey(thread);
            return (
              <div className={KNOWLEDGE_ROW} key={thread.id}>
                <div className="min-w-0 flex-1">
                  <Button
                    className="block w-full min-w-0 text-start"
                    onClick={() => onOpen(thread)}
                    title={thread.title}
                    type="button"
                    variant="bare"
                  >
                    <span className={KNOWLEDGE_ROW_TITLE}>{thread.title || t("ai_search")}</span>
                  </Button>
                  {thread.preview ? (
                    // the answer's head carries the model's inline markdown -- the
                    // one-line chrome pass (bold, code) renders it; block syntax in
                    // a two-line clamp stays literal
                    <Snippet
                      className="mt-0.5"
                      contentHtml={inlineMdHtml(thread.preview)}
                      reserveSpace={false}
                      textClass="text-xs leading-relaxed text-ink-3"
                    />
                  ) : null}
                  <span className={KNOWLEDGE_ROW_META}>
                    <span className={KNOWLEDGE_ROW_DATE}>{formatDate(new Date(thread.updated).toISOString())}</span>
                    {thread.scheduled ? (
                      <span className={META_CHIP}>
                        <KNOWLEDGE_KIND_ICONS.schedules aria-hidden="true" className="size-3" />
                        {t("knowledge_badge_scheduled")}
                      </span>
                    ) : null}
                    {(() => {
                      // the ONE gear marker: the thread's tier chip (icon + label,
                      // the run section's assignment and chip tier) -- the
                      // report-count badges are gone, the marker names HOW the
                      // thread ran
                      const modes = (thread.modes ?? []).map(modeGearKey);
                      const mode = MODE_ORDER.find((m) => modes.includes(m));
                      const gear = mode ? MODE_GEAR[mode] : undefined;
                      if (!gear) {
                        return null;
                      }
                      const Glyph = gear.icon;
                      return (
                        <span className={META_CHIP}>
                          <Glyph aria-hidden="true" className="size-3" />
                          {t(gear.label)}
                        </span>
                      );
                    })()}
                    {statusKey ? <span className={META_CHIP}>{t(statusKey)}</span> : null}
                  </span>
                  <ThreadTopics onOpenTopic={onOpenTopic} thread={thread} />
                </div>
                <RowActions onRemove={() => onRemove(thread)} />
              </div>
            );
          })}
        </div>
      )}
      {paged.pages > 1 ? (
        <div className="mt-4">
          <Pagination
            label={t("pagination")}
            labels={{ next: t("next_page"), prev: t("previous_page") }}
            onPageChange={(next) => paged.setPage(next - 1)}
            page={paged.page + 1}
            pageCount={paged.pages}
          />
        </div>
      ) : null}
    </section>
  );
}

/** The thread row's SUB-RESEARCH: every follow-up run's own question,
    folded by default -- the row names the MAIN research (run 1, the
    first-title-wins thread title), the children unfold under it; a
    click opens the thread page AT that run (the URL rides #run-N, the
    page scrolls the section's heading into view). */
function ThreadTopics({
  onOpenTopic,
  thread,
}: {
  onOpenTopic: (thread: ThreadSummary, runNo: number) => void;
  thread: ThreadSummary;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const topics = thread.topics ?? [];
  if (topics.length === 0) {
    return null;
  }
  return (
    <div className="mt-1.5">
      <Button
        aria-expanded={open}
        className="flex items-center gap-1 text-xs text-ink-3 transition-colors hover:text-ink"
        onClick={() => setOpen((v) => !v)}
        type="button"
        variant="bare"
      >
        <GitBranch aria-hidden="true" className="size-3 shrink-0" />
        {t("knowledge_subtopics")} · {topics.length}
        <ChevronDown aria-hidden="true" className={cn("size-3 transition-transform", open && "rotate-180")} />
      </Button>
      {open ? (
        <ul className="ms-1 mt-1.5 space-y-1.5 border-s border-line ps-3">
          {topics.map((topic) => (
            <li key={topic.n}>
              <Button
                className="line-clamp-2 w-full text-start text-xs leading-relaxed text-ink-2 transition-colors hover:text-ink"
                onClick={() => onOpenTopic(thread, topic.n)}
                title={topic.q}
                type="button"
                variant="bare"
              >
                {topic.q}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** A thread's unfinished state (the store's latest run has not settled a
    done answer): the list row and the inspector empty face name the status
    instead of pretending the research is a source archive. */
function threadStatusKey(
  thread: ThreadSummary,
):
  | "knowledge_thread_status_running"
  | "knowledge_thread_status_awaiting"
  | "knowledge_thread_status_incomplete"
  | null {
  if (thread.status === "streaming") {
    return "knowledge_thread_status_running";
  }
  if (thread.status === "awaiting") {
    return "knowledge_thread_status_awaiting";
  }
  if (thread.answered === false || (thread.status && thread.status !== "done")) {
    return "knowledge_thread_status_incomplete";
  }
  return null;
}

/** The listing's excerpt line: the crawl text is markdown, the listing
    line is plain -- image/link syntax stripped to their text, markup
    noise and urls dropped, whitespace collapsed. */

function listingExcerpt(text: string): string {
  return text
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[#>*`|]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** The listing body line's html: the link/url strip of listingExcerpt
    MINUS the bold/code markers, which the inline pass renders.
    Structural marks do not survive a two-line preview (heading hashes,
    quote/list bullets, lone emphasis asterisks) -- they would read as
    raw syntax; the inspector renders the full markdown. */
function listingBodyHtml(text: string): string {
  const stripped = text
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/#{1,6}\s+/g, " ")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/^\s*>\s?/gm, "")
    .replace(/(?<!\*)\*(?!\*)/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return inlineMdHtml(stripped);
}

/** The row's host: the stored column first -- older settle rows left
    it empty, the url derives it. */
function rowHost(item: KnowledgeItem): string {
  if (item.host) {
    return item.host;
  }
  try {
    return item.url ? new URL(item.url).hostname : "";
  } catch {
    return "";
  }
}

/** The row's flat actions -- star (pin), rename, trash (confirm-backed
    delete; the parent owns the confirm dialog).  Hover-revealed in list
    rows, always visible in the inspector (reveal={false}).  Clicks stop
    propagation: the whole row around them is a click target. */

export function SearchResults({
  groups,
  loading = false,
  onOpen,
  onOpenThread,
  onRemove,
}: {
  groups: Map<string, KnowledgeItem[]>;
  /** the hybrid search is still in flight — row ghosts, not "no matches" */
  loading?: boolean;
  onOpen: (item: KnowledgeItem) => void;
  onOpenThread: (item: KnowledgeItem) => void;
  onRemove: (item: KnowledgeItem) => void;
}) {
  const t = useT();
  if (loading) {
    return <BootRowsCard rows={4} />;
  }
  if (groups.size === 0) {
    return <EmptyState icon={<Search />} line={t("knowledge_no_match_line")} title={t("knowledge_thread_no_match")} />;
  }
  return (
    <div className="space-y-8">
      {[...groups.entries()].map(([kind, items]) => {
        const labelKey = KIND_LABEL_KEYS[kind] ?? "knowledge_kind_source";
        return (
          <section aria-label={t(labelKey)} key={kind}>
            <p className={cn(EYEBROW, "px-2 pb-2")}>
              {t(labelKey)} · {items.length}
            </p>
            <div className="space-y-2">
              {items.map((item) => (
                <div className={KNOWLEDGE_ROW} key={item.id}>
                  <Button
                    className="min-w-0 flex-1 text-start"
                    onClick={() => {
                      if (item.kind === "source" || item.kind === "document") {
                        onOpen(item);
                        return;
                      }
                      if (item.threadId) {
                        onOpenThread(item);
                      }
                    }}
                    type="button"
                    variant="bare"
                  >
                    <span className={KNOWLEDGE_ROW_TITLE}>
                      {item.title || (item.body ? listingExcerpt(item.body).slice(0, 80) : "") || item.url}
                    </span>
                    <span className={KNOWLEDGE_ROW_META}>
                      <span className={KNOWLEDGE_ROW_DATE}>{formatDate(new Date(item.updated).toISOString())}</span>
                      {item.host ? <span className={META_CHIP}>{item.host}</span> : null}
                      {item.cited > 0 ? (
                        <span className={META_CHIP}>{t("knowledge_source_cited", { n: String(item.cited) })}</span>
                      ) : null}
                      {item.body && item.kind !== "source" ? (
                        // the body is markdown: the listing line reads the
                        // stripped plain text (same contract as the main
                        // listing's excerpt line)
                        <span className="min-w-0 flex-1 truncate">{listingExcerpt(item.body).slice(0, 90)}</span>
                      ) : null}
                    </span>
                  </Button>
                  <RowActions onRemove={() => onRemove(item)} />
                </div>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- memory

/** The memory surface, LobeHub-style: a timeline/cards view switch and
    one card per durable fact (content + forget). */

const KNOWLEDGE_CARD_GLOBALS = {
  results_on_new_tab: true,
  doi_resolver: "https://doi.org",
} as GlobalData;

function knowledgePrettyUrl(url: string): string[] {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.replace(/^www\./, "");
    const segments = parsed.pathname.split("/").filter(Boolean).slice(0, 2);
    return [segments.length > 0 ? `${host} › ${segments.join(" › ")}` : host];
  } catch {
    return url ? [url.slice(0, 60)] : [];
  }
}

/** Project a knowledge source row onto the canonical ResultItem the shared
 *  DefaultCard consumes — score/engines/favicon/date persisted in meta ride
 *  the same EnginesLine / MetaLine anatomy as SERP results. */
function knowledgeSourceResult(item: KnowledgeItem): ResultItem {
  const url = item.url ?? "";
  const engines = Array.isArray(item.meta?.engines) ? item.meta.engines.map(String).filter(Boolean) : [];
  return {
    template: "default",
    url,
    title_html: escapeHtml(item.title || url),
    title_text: item.title || url,
    content_html: listingBodyHtml(item.body),
    content_text: listingExcerpt(item.body),
    engines,
    category: "general",
    priority: "",
    score: typeof item.meta?.score === "number" ? item.meta.score : undefined,
    netloc: rowHost(item),
    favicon: typeof item.meta?.favicon === "string" ? item.meta.favicon : "",
    pretty_url: knowledgePrettyUrl(url),
    published_date: new Date(item.updated).toISOString(),
    author: typeof item.meta?.author === "string" ? item.meta.author : undefined,
    metadata: typeof item.meta?.metadata === "string" ? item.meta.metadata : undefined,
    thumbnail: typeof item.meta?.img === "string" ? item.meta.img : undefined,
  };
}

export function KindItemRows({
  items,
  label,
  emptyIcon: EmptyIcon,
  emptyLine,
  onOpenInspector,
  onOpenThread,
  onRemove,
}: {
  /** the kind's own glyph -- the same one its segment tab wears */
  emptyIcon: LucideIcon;
  items: KnowledgeItem[];
  onOpenInspector: (item: KnowledgeItem) => void;
  onOpenThread: (item: KnowledgeItem) => void;
  onRemove: (item: KnowledgeItem) => void;
  /** optional section band above the rows */
  label?: string;
  /** the empty state's guidance line (the caller knows the kind) */
  emptyLine?: string;
}) {
  const t = useT();
  const { data: routeData, panel: routePanel } = useRouter();
  const cacheUrl = (routeData ?? routePanel)?.globals.cache_url || undefined;
  if (items.length === 0) {
    return (
      <EmptyState
        icon={<EmptyIcon />}
        line={emptyLine ?? t("knowledge_kind_empty_line")}
        title={t("knowledge_kind_empty")}
      />
    );
  }
  return (
    <CacheUrlProvider cacheUrl={cacheUrl}>
      <section aria-label={label}>
        {label ? <p className={cn(EYEBROW, "px-2 pb-2")}>{label}</p> : null}
        <div className="space-y-2">
          {items.map((item) => {
            const isSource = item.kind === "source" && Boolean(item.url);
            if (isSource) {
              // Sources render the SAME shared DefaultCard as SERP text results
              // and AiSearchSources — score / engines / cache chips included.
              return (
                <div className="rounded-card" key={item.id}>
                  <DefaultCard
                    enginesTrailing={
                      item.cited > 0 || item.meta?.crawled ? (
                        <span className="inline-flex shrink-0 items-center gap-2 text-xs text-ink-3">
                          {item.cited > 0 ? (
                            <span>{t("knowledge_source_cited", { n: String(item.cited) })}</span>
                          ) : null}
                          {item.meta?.crawled ? (
                            <span className="inline-flex items-center gap-1">
                              <FileDown aria-hidden="true" className="size-3" />
                              {t("knowledge_source_crawled")}
                            </span>
                          ) : null}
                        </span>
                      ) : undefined
                    }
                    globals={KNOWLEDGE_CARD_GLOBALS}
                    result={knowledgeSourceResult(item)}
                    urlTrailing={
                      <RowActions
                        onCopy={item.body ? () => item.body ?? "" : undefined}
                        onRemove={() => onRemove(item)}
                      >
                        <Button
                          aria-label={t("knowledge_open_inspector")}
                          className={cn(CHIP_BTN, "text-ink-3 hover:text-accent")}
                          onClick={() => onOpenInspector(item)}
                          title={t("knowledge_open_inspector")}
                          type="button"
                          variant="bare"
                        >
                          <Eye aria-hidden="true" className="size-3.5" />
                        </Button>
                      </RowActions>
                    }
                  />
                </div>
              );
            }
            return (
              <div className={KNOWLEDGE_ROW} key={item.id}>
                <div className="min-w-0 flex-1">
                  <span className="flex min-w-0 items-center gap-1.5 text-xs text-ink-3">
                    <FileText aria-hidden="true" className="size-4 shrink-0" />
                    <span className="truncate">{t("knowledge_kind_document")}</span>
                  </span>
                  <Button
                    className="mt-1 block w-full min-w-0 text-start"
                    onClick={() => {
                      if (item.kind === "document") {
                        onOpenInspector(item);
                        return;
                      }
                      if (item.threadId) {
                        onOpenThread(item);
                      }
                    }}
                    type="button"
                    variant="bare"
                  >
                    <span className={KNOWLEDGE_ROW_TITLE}>{item.title || item.url}</span>
                  </Button>
                  {item.body ? (
                    <Snippet
                      className="mt-0.5"
                      contentHtml={listingBodyHtml(item.body)}
                      reserveSpace={false}
                      textClass="text-xs leading-relaxed text-ink-3"
                    />
                  ) : null}
                  <span className={KNOWLEDGE_ROW_META}>
                    <span className={KNOWLEDGE_ROW_DATE}>{formatDate(new Date(item.updated).toISOString())}</span>
                    {item.cited > 0 ? <span>{t("knowledge_source_cited", { n: String(item.cited) })}</span> : null}
                  </span>
                </div>
                <RowActions onCopy={item.body ? () => item.body ?? "" : undefined} onRemove={() => onRemove(item)} />
              </div>
            );
          })}
        </div>
      </section>
    </CacheUrlProvider>
  );
}

// ------------------------------------------------------------------ admin

/** The admin surface as an IN-PANEL view (the panel navigates, no second
    drawer): per-kind row counts, the storage estimate, the embedding
    model, the snapshot export/import (the cross-device path -- the
    export downloads immediately, the import files through the parent's
    confirm dialog), and the destructive action behind its confirm
    dialog the parent owns. */
