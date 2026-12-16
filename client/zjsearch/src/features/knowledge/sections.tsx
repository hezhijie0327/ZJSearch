// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge page's sections: the thread rows (Vane's library list),
    the grouped search results, the memory surface (LobeHub's timeline +
    cards), the inspector reading pane (morphic), the admin drawer (the
    admin drawer) and the shared confirm dialog.
    Page-private to MePage -- nothing here exports beyond it
    EXCEPT the glyph identity map, which the drawer's views wear too. */

import { EmptyState, FaviconMark, formatDate, Snippet } from "@hezhijie0327/zjdesign";
import { newTabLinkProps, useHostFavicon } from "@hezhijie0327/zjdesign/ai";
import { useImgFallback } from "@hezhijie0327/zjdesign/hooks";
import { inlineMdHtml } from "@hezhijie0327/zjdesign/markdown";
import {
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
  CHIP_SOLID,
  cn,
  EYEBROW,
} from "@hezhijie0327/zjdesign/styles";
import type { LucideIcon } from "lucide-react";
import { Check, FileDown, FileText, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { Link } from "@/components/Link.tsx";
import {
  KIND_LABEL_KEYS,
  KNOWLEDGE_KIND_ICONS,
  META_CHIP,
  MODE_GEAR,
  MODE_ORDER,
  RowActions,
} from "@/features/knowledge/rowParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { ThreadSummary } from "@/lib/kb/listings.ts";
import type { KnowledgeItem } from "@/lib/kb/shared.ts";

/** The ONE glyph identity per knowledge surface: the segment tab, the kind
    directory's empty note and each view's own empty state wear the same
    icon -- one map, so they cannot drift apart again (the Layers-era
    empties once disagreed with every tab they lived under). */

function RenameForm({
  initial,
  onCancel,
  onSave,
}: {
  initial: string;
  onCancel: () => void;
  onSave: (draft: string) => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState(initial);
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    ref.current?.focus();
  }, []);
  return (
    <form
      className="flex min-w-0 flex-1 items-center gap-1.5"
      onSubmit={(event) => {
        event.preventDefault();
        const trimmed = draft.trim();
        if (trimmed) {
          onSave(trimmed);
        }
        onCancel();
      }}
    >
      <input
        className="h-8 min-w-0 flex-1 rounded-lg border border-accent-strong bg-surface px-2 text-[13px] text-ink outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
        onChange={(event) => {
          setDraft(event.target.value);
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            onCancel();
          }
        }}
        ref={ref}
        value={draft}
      />
      <button
        aria-label={t("knowledge_rename")}
        className="grid size-7 shrink-0 place-items-center rounded-full text-accent transition-colors hover:bg-surface-2"
        title={t("knowledge_rename")}
        type="submit"
      >
        <Check aria-hidden="true" className="size-3.5" />
      </button>
    </form>
  );
}

/** The thread directory as Vane-style rows: title + meta chips + a hover
    menu (pin / delete).  Clicking a row navigates to the AI thread page
    -- the detail view lives THERE, not here. */
/** The directory's run-mode tags: the thread's distinct run modes as
    compact chips (the overview tier's thread reads the overview label, a
    balanced one the balanced label...). */

export function ThreadRows({
  onHome,
  onOpen,
  onRemove,
  onRename,
  threads,
  /** the store subscription is still resolving — hold the directory's
      shape with the boot-ghost rows instead of the final empty state (a
      cold store's boot can take seconds; "knowledge base empty" during it
      lies) */
  loading = false,
}: {
  threads: ThreadSummary[];
  onOpen: (thread: ThreadSummary) => void;
  onRemove: (thread: ThreadSummary) => void;
  onRename?: (thread: ThreadSummary, title: string) => void;
  /** panel context: the empty state's home pill must leave the drawer, an
      anchor would be captured into a fallback panel */
  onHome?: () => void;
  loading?: boolean;
}) {
  const t = useT();
  // the directory's report filter: only threads carrying report-mode runs
  const [reportsOnly, setReportsOnly] = useState(false);
  // the inline rename: one thread at a time, Enter saves, Escape cancels
  const [renaming, setRenaming] = useState<{ id: string } | null>(null);
  if (loading) {
    return <BootRowsCard rows={4} />;
  }
  const shown = reportsOnly ? threads.filter((thread) => thread.reports > 0) : threads;
  if (threads.length === 0) {
    return (
      <EmptyState icon={<KNOWLEDGE_KIND_ICONS.run />} line={t("knowledge_empty_hint")} title={t("knowledge_empty")}>
        {onHome ? (
          <button className={CHIP_SOLID} onClick={onHome} type="button">
            {t("back_to_search")}
          </button>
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
          <button
            className={`${CHIP_OUTLINE} ${reportsOnly ? CHIP_OUTLINE_ACTIVE : CHIP_OUTLINE_IDLE}`}
            onClick={() => {
              setReportsOnly((on) => !on);
            }}
            type="button"
          >
            {t("knowledge_filter_reports")}
          </button>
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
        <div className="space-y-0.5">
          {shown.map((thread) => (
            <div
              className="group relative flex flex-col gap-1.5 rounded-xl px-2 py-5 transition-colors hover:bg-surface-2/40"
              key={thread.id}
            >
              <div className="relative flex items-start justify-between gap-3">
                {renaming?.id === thread.id ? (
                  <RenameForm
                    initial={thread.title || ""}
                    onCancel={() => {
                      setRenaming(null);
                    }}
                    onSave={(draft) => {
                      onRename?.(thread, draft);
                    }}
                  />
                ) : (
                  <>
                    <button
                      className="min-w-0 flex-1 text-start font-serif text-xl font-semibold leading-snug text-ink transition-colors hover:text-accent sm:text-2xl"
                      onClick={() => onOpen(thread)}
                      title={thread.title}
                      type="button"
                    >
                      <span className="line-clamp-2">{thread.title || t("ai_search")}</span>
                    </button>
                    <RowActions
                      onRemove={() => onRemove(thread)}
                      onRename={onRename ? () => setRenaming({ id: thread.id }) : undefined}
                    />
                  </>
                )}
              </div>
              {thread.preview ? (
                // the answer's head carries the model's inline markdown -- the
                // one-line chrome pass (bold, code) renders it; block syntax in
                // a two-line clamp stays literal
                <p
                  className="relative line-clamp-2 text-[13px] leading-relaxed text-ink-3"
                  dangerouslySetInnerHTML={{ __html: inlineMdHtml(thread.preview) }}
                  dir="auto"
                />
              ) : null}
              <div className="relative flex flex-wrap items-center gap-2 text-xs text-ink-3">
                <span className="shrink-0 font-mono">{formatDate(new Date(thread.updated).toISOString())}</span>
                {(() => {
                  // the ONE gear marker: the thread's tier chip (icon + label,
                  // the run section's assignment and chip tier) -- the
                  // report-count badges are gone, the marker names HOW the
                  // thread ran
                  const modes = thread.modes ?? [];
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
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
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

/** The reading pane's text: the scrape stores markdown, the pane reads
    plain -- images drop, links keep their text, heading/emphasis marks
    drop, line structure survives. */

function displayUrl(url: string | null): string {
  if (!url) {
    return "";
  }
  try {
    const parsed = new URL(url);
    return parsed.host + parsed.pathname.replace(/\/$/, "") + parsed.search;
  } catch {
    return url;
  }
}

/** The source row's favicon cell: the row's stored url first, then the
    classic channel (the resolver-backed server route) -- a hidden-service
    row falls back to the Tor glyph, everything else to the Globe. */
function RowFavicon({ item }: { item: KnowledgeItem }) {
  const stored = item.meta?.favicon as string | undefined;
  const host = rowHost(item);
  const fetched = useHostFavicon(host || null);
  const src = stored || fetched || "";
  const [failed, markFailed, ref] = useImgFallback(src, { graceMs: 8000 });
  if (failed) {
    return <FaviconMark address={host} className="size-4 shrink-0 text-ink-3" />;
  }
  return <img alt="" className="size-4 shrink-0 rounded-sm object-contain" onError={markFailed} ref={ref} src={src} />;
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
                <div
                  className="group flex items-start gap-3 rounded-xl border border-line bg-surface/30 px-3 py-3 transition-colors hover:border-accent/40 hover:bg-surface-2/40"
                  key={item.id}
                >
                  <button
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
                  >
                    <span className="line-clamp-2 font-serif text-base font-semibold leading-snug text-ink">
                      {item.title || (item.body ? listingExcerpt(item.body).slice(0, 80) : "") || item.url}
                    </span>
                    <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-3">
                      <span className="shrink-0 font-mono">{formatDate(new Date(item.updated).toISOString())}</span>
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
                  </button>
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
    <section aria-label={label}>
      {label ? <p className={cn(EYEBROW, "px-2 pb-2")}>{label}</p> : null}
      <div className="space-y-2">
        {items.map((item) => {
          const isSource = item.kind === "source";
          return (
            <div
              className="group flex items-start gap-3 rounded-xl border border-line bg-surface/30 px-3 py-3 transition-colors hover:border-accent/40 hover:bg-surface-2/40"
              key={item.id}
            >
              <div className="min-w-0 flex-1">
                {isSource ? (
                  <a
                    className="flex min-w-0 items-center gap-1.5 text-xs text-ink-3 transition-colors hover:text-ink-2"
                    href={item.url ?? "#"}
                    {...newTabLinkProps(true)}
                  >
                    <RowFavicon item={item} />
                    <span className="truncate" dir="ltr">
                      {displayUrl(item.url)}
                    </span>
                  </a>
                ) : (
                  <span className="flex min-w-0 items-center gap-1.5 text-xs text-ink-3">
                    <FileText aria-hidden="true" className="size-4 shrink-0" />
                    <span className="truncate">{t("knowledge_kind_document")}</span>
                  </span>
                )}
                <button
                  className="mt-1 block w-full min-w-0 text-start"
                  onClick={() => {
                    if (isSource || item.kind === "document") {
                      onOpenInspector(item);
                      return;
                    }
                    if (item.threadId) {
                      onOpenThread(item);
                    }
                  }}
                  type="button"
                >
                  <span className="line-clamp-2 font-serif text-base font-semibold leading-snug text-ink">
                    {item.title || item.url}
                  </span>
                </button>
                {item.body ? (
                  // the engine excerpt, on its own line so its clamp can
                  // EXPAND (the toggle is a control; it must not nest in the
                  // open-inspector button above)
                  <Snippet
                    className="mt-0.5"
                    contentHtml={listingBodyHtml(item.body)}
                    reserveSpace={false}
                    textClass="text-xs leading-relaxed text-ink-3"
                  />
                ) : null}
                <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-3">
                  <span className="shrink-0 font-mono">{formatDate(new Date(item.updated).toISOString())}</span>
                  {item.cited > 0 ? <span>{t("knowledge_source_cited", { n: String(item.cited) })}</span> : null}
                  {isSource && item.meta?.crawled ? (
                    <span className="inline-flex items-center gap-1">
                      <FileDown aria-hidden="true" className="size-3" />
                      {t("knowledge_source_crawled")}
                    </span>
                  ) : null}
                </span>
              </div>
              <RowActions onCopy={item.body ? () => item.body ?? "" : undefined} onRemove={() => onRemove(item)} />
            </div>
          );
        })}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ admin

/** The admin surface as an IN-PANEL view (the panel navigates, no second
    drawer): per-kind row counts, the storage estimate, the embedding
    model, the snapshot export/import (the cross-device path -- the
    export downloads immediately, the import files through the parent's
    confirm dialog), and the destructive action behind its confirm
    dialog the parent owns. */
