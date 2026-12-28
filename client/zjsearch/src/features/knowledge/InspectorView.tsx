// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { EmptyState, formatDate } from "@hezhijie0327/zjdesign";
import {
  AiRunFooter,
  type AiSearchSource,
  AiSearchSources,
  type AiSourceMeta,
  type AiUsage,
  AnswerToc,
  buildAnswerMarkdown,
  buildCitationMap,
  buildDeckMarkdown,
  buildReportMarkdown,
  citedSourceNumbers,
  citedSourceRows,
  DeckView,
  DocumentView,
  extractRunMeta,
  newTabLinkProps,
} from "@hezhijie0327/zjdesign/ai";
import { useCopy } from "@hezhijie0327/zjdesign/hooks";
import { printDocument } from "@hezhijie0327/zjdesign/print";
import { CacheUrlProvider } from "@hezhijie0327/zjdesign/results";
import {
  CHIP_BTN,
  CHIP_OUTLINE,
  CHIP_OUTLINE_IDLE,
  CHIP_SOLID,
  cn,
  EYEBROW,
  SCROLLBAR_NONE,
} from "@hezhijie0327/zjdesign/styles";
import {
  BookOpen,
  Check,
  ChevronLeft,
  Copy,
  ExternalLink,
  FileDown,
  MessageCircleQuestion,
  Network,
  Printer,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { InspectorMarkdown } from "@/features/knowledge/InspectorMarkdown.tsx";
import {
  KIND_LABEL_KEYS,
  KNOWLEDGE_KIND_ICONS,
  META_CHIP,
  MODE_GEAR,
  modeGearKey,
  RowActions,
} from "@/features/knowledge/rowParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { OverviewUsage, ThreadAnswer } from "@/lib/kb/inspector.ts";
import type { KnowledgeItem } from "@/lib/kb/shared.ts";
import { useRouter } from "@/lib/router.tsx";

/** The excerpt's markdown, minus page-chrome images: engine snippets carry
 *  the source page's icons / tracking pixels as `![](…)` — noise at lead
 *  scale (they belong to the archived full text). Everything else rides
 *  the one markdown engine, so the excerpt and the reader share a voice. */
function snippetText(text: string): string {
  return text
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/!\[[^\]]*\]（[^）]*）/g, " ")
    .replace(/[ \t]+/g, " ")
    .trim();
}

/** The knowledge inspector as THE ANSWER READING SURFACE (the research
    page's composition, replayed over stored records): the pane's question
    heading leads, the answer column keeps the reading measure, and the
    document's own furniture rides a sticky rail from lg -- the SAME rail
    grammar AiSearchRunSection composes (AnswerToc / report outline for
    navigation, AiSearchSources for the evidence, tag chips into the
    graph).  Below lg the rail stacks after the column -- the research
    page's stacked order.  The white SettingsCard shell is gone: the
    reader sits directly on the drawer's paper ground (DESIGN.md §10 --
    paper is the content substrate), the renderers are the exact family
    answer pipeline. */

/** An unfinished run's status → the metadata chip key (the same vocabulary
    the research directory's row chip wears). */
function runStatusKey(
  status: string,
): "knowledge_thread_status_running" | "knowledge_thread_status_awaiting" | "knowledge_thread_status_incomplete" {
  if (status === "streaming") {
    return "knowledge_thread_status_running";
  }
  if (status === "awaiting") {
    return "knowledge_thread_status_awaiting";
  }
  return "knowledge_thread_status_incomplete";
}

/** An unfinished run's empty face: the status names what happened instead
    of reading as a source's missing archive. */
function runEmptyCopy(status: string): {
  title: "knowledge_run_running_title" | "knowledge_run_awaiting_title" | "knowledge_run_unfinished_title";
  line: "knowledge_run_running_line" | "knowledge_run_awaiting_line" | "knowledge_run_unfinished_line";
} {
  if (status === "streaming") {
    return { title: "knowledge_run_running_title", line: "knowledge_run_running_line" };
  }
  if (status === "awaiting") {
    return { title: "knowledge_run_awaiting_title", line: "knowledge_run_awaiting_line" };
  }
  return { title: "knowledge_run_unfinished_title", line: "knowledge_run_unfinished_line" };
}

function BackRow({ onClick }: { onClick: () => void }) {
  const t = useT();
  const ref = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    ref.current?.focus();
  }, []);
  return (
    <button
      className="inline-flex items-center gap-1 text-[13px] text-ink-3 transition-colors hover:text-ink"
      onClick={onClick}
      ref={ref}
      type="button"
    >
      <ChevronLeft aria-hidden="true" className="size-3.5" />
      {t("knowledge_back")}
    </button>
  );
}

export function InspectorView({
  body,
  extras,
  item,
  onBack,
  onOpenGraph,
  onOpenThread,
  onRemove,
}: {
  body: string | null;
  /** run items: the loaded answer's cited sources + token usage (+ the
      report document's outline + per-section texts when the run was a
      report -- the inspector re-renders the SAME DocumentView) */
  extras: {
    sources: ThreadAnswer["sources"];
    usage: OverviewUsage | null;
    /** the thread's latest run status -- the unfinished face names it */
    status?: string;
    report?: {
      title: string;
      subtitle?: string;
      deck?: boolean;
      sections: Array<{ id: string; title: string }>;
    } | null;
    sections?: Record<string, string> | null;
    /** the per-section reasoning buffers (the section's retained
        thinking disclosure) -- absent on rows settled before the relay */
    sectionThink?: Record<string, string> | null;
  } | null;
  item: KnowledgeItem;
  onBack: () => void;
  /** a tag chip was picked: the drawer switches to the graph tab with the
      tag selected (the network behind this result) */
  onOpenGraph?: (tag: string) => void;
  onOpenThread: (id: string) => void;
  onRemove: (item: KnowledgeItem) => void;
}) {
  const t = useT();
  const runStatus = extras?.status ?? String(item.meta?.status ?? "");
  const runEmpty = runEmptyCopy(runStatus);
  const isDocument = item.kind === "document";
  // a crawled source reads in the MACHINE pane (the run's reading-pane
  // language -- collected material, not the answer's editorial voice)
  // and the ORIGINAL search snippet leads it; the head line skips
  // itself when it is just the body's own opening (rows born without
  // a snippet wear the page opening there)
  const isCrawledSource = item.kind === "source" && Boolean(item.meta?.crawled);
  const snippetLine = isCrawledSource && item.body && !(body ?? "").startsWith(item.body) ? item.body : null;
  const sources: Array<{ n: number; url: string; title: string; host: string }> =
    item.kind === "run"
      ? (extras?.sources ?? [])
      : ((item.meta?.sources as Array<{ n: number; url: string; title: string }> | undefined) ?? []).map((source) => ({
          n: source.n,
          url: source.url,
          title: source.title,
          host: "",
        }));
  const usage: OverviewUsage | null =
    item.kind === "run" ? (extras?.usage ?? null) : ((item.meta?.usage as OverviewUsage | undefined) ?? null);
  // THE REPORT DOCUMENT (the research page's own renderer): outline +
  // per-section texts stored at settle -- present for every post-v5.2
  // report run; the fallback for older rows stays the glued answer
  const reportDoc = (() => {
    if (item.kind !== "run" || !extras?.report || !extras.sections) {
      return null;
    }
    const sectionTexts = extras.sections;
    const docSections = extras.report.sections
      .map((section) => ({
        id: section.id,
        title: section.title,
        status: "done" as const,
        text: sectionTexts[section.id] ?? "",
      }))
      .filter((section) => section.text.trim().length > 0);
    return docSections.length >= 1
      ? {
          title: extras.report.title || item.title,
          subtitle: extras.report.subtitle,
          // the SLIDE shape: the bodies are slide-markdown chapters
          deck: extras.report.deck ?? false,
          sections: docSections,
        }
      : null;
  })();
  // THE DOCUMENT-LOCAL citation map (the run page's contract): bodies read
  // [1..N] in first-citation order -- InspectorMarkdown's chips, the rail's
  // source cards and the print tail share this one map; the report/deck
  // renderers build their own from the same texts.
  // OLD overview rows recorded the wire's trailing meta sentinel inside
  // the stored answer (splitAnswerStream never stripped it) -- the
  // render-side strip heals pre-fix records; new records are clean at
  // the recording boundary.  null (still loading) passes through.
  const bodyText = body === null ? null : extractRunMeta(body).text;
  const answerBody = bodyText ?? item.body;
  const docTexts = reportDoc ? reportDoc.sections.map((section) => section.text) : [answerBody];
  const citationMap = buildCitationMap(docTexts, new Set(sources.map((source) => source.n)));
  const citedRows = citedSourceRows(citationMap, sources);
  // citation chips open the source (the knowledge base's honest action --
  // the research page's rail scroll has no counterpart in the panel)
  const citationMeta: AiSourceMeta[] = sources.map((source) => ({
    domain: source.host || source.url,
    favicon: String((extras?.sources ?? []).find((s) => s.n === source.n)?.favicon ?? ""),
    // the global registry n: the citation map matches rows by it
    n: source.n,
    t: source.title || source.url,
    u: source.url,
  }));
  const onCite = (n: number) => {
    const hit = sources.find((source) => source.n === n);
    if (hit?.url) {
      window.open(hit.url, "_blank", "noopener");
    }
  };
  // the MD/PDF exports' source list (overview: the stored cited sources;
  // research: the run's source_ref join) -- RAW rows: the markdown
  // builders build their own document map (the text stays global until
  // they renumber it)
  const exportSources = sources.map((source) => ({
    n: source.n,
    netloc: source.host || source.url,
    title: source.title || source.url,
    url: source.url,
  }));
  const answerText = bodyText ?? "";
  const exportLabels = { sources: t("knowledge_inspector_sources") };
  // one document shape for BOTH markdown paths (the download + copy-as-
  // Markdown clipboard -- the ZJBlog copy-as-markdown contract); a DECK
  // exports its slide SOURCE (Marpit markdown, drop-in deck:true post)
  const exportMarkdown = (): string =>
    reportDoc?.deck
      ? buildDeckMarkdown({
          title: reportDoc.title,
          subtitle: reportDoc.subtitle,
          sections: reportDoc.sections.map((section) => ({ text: section.text })),
        })
      : reportDoc
        ? buildReportMarkdown(
            {
              title: reportDoc.title,
              subtitle: reportDoc.subtitle,
              sections: reportDoc.sections.map((section) => ({ title: section.title, text: section.text })),
              sources: exportSources,
            },
            exportLabels,
          )
        : buildAnswerMarkdown(item.title || item.url || t("me_title"), answerText, exportSources, exportLabels);
  // copy-as-markdown: the family useCopy hook (1.6s feedback window, the
  // icon is the feedback, a failed write stays silent)
  const { copied, copy: copyTextToClipboard } = useCopy(1600);
  const copyMd = () => {
    void copyTextToClipboard(exportMarkdown());
  };
  const printCard = () => {
    const card = bodyColumnRef.current;
    if (!card) {
      return;
    }
    const heading = item.title || item.url || t("me_title");
    printDocument({
      brand: "ZJSearch",
      // a deck doc prints on its own 16:9 sheets -- the cover slide is
      // the title page (the injected heading would buy a near-blank page 1)
      wordmark: !reportDoc?.deck,
      paper: reportDoc?.deck ? "deck" : "a4",
      hint: t("print_hint_webview"),
      heading: reportDoc?.deck ? null : heading,
      source: card,
      // the CITED set in the document's own local numbers -- the paper
      // agrees with the body above it
      sources: citedRows.map((source) => ({
        n: source.local,
        netloc: source.host || source.url,
        title: source.title || source.url,
      })),
      sourcesLabel: t("knowledge_inspector_sources"),
      closeLabel: t("print_close"),
      title: heading,
      // the pane's own title heading would print twice (the injected
      // heading IS the same line)
      dropSelectors: ["[data-zjs-pane-title]"],
    });
  };
  const answerScopeRef = useRef<HTMLDivElement | null>(null);
  const bodyColumnRef = useRef<HTMLDivElement>(null);

  // ── the rail: the run page's furniture over the stored record ────────
  // the outline text the navigation cards read: the report's own sections,
  // otherwise the answer/full text itself (the family slug rule stamps
  // ids inside every renderer, so AnswerToc jumps all of them)
  const outlineText = reportDoc ? "" : (bodyText ?? item.body);
  // the [n]s the answer document ACTUALLY cites (the rail's cited filter
  // reads them -- the report joins its sections first)
  const citedText = reportDoc ? docTexts.join("\n\n") : outlineText;
  const citedSet = useMemo(() => new Set(citedSourceNumbers(citedText)), [citedText]);
  const [sourcesExpanded, setSourcesExpanded] = useState(false);
  // the run page's SourceCard shape over the stored citation rows (the
  // card degrades to the text anatomy when snippet/thumb fields are absent)
  const railSources: AiSearchSource[] = useMemo(
    () =>
      sources.map((source) => {
        const extra = (extras?.sources ?? []).find((s) => s.n === source.n);
        return {
          callId: 0,
          content: String(extra?.content ?? ""),
          favicon: String(extra?.favicon ?? ""),
          n: source.n,
          netloc: source.host || extra?.host || source.url,
          round: 1,
          runNo: 1,
          title: source.title || source.url,
          url: source.url,
          ...(extra?.score !== undefined ? { score: extra.score } : {}),
          ...(extra?.engines ? { engines: extra.engines } : {}),
          ...(extra?.img ? { img: extra.img } : {}),
          ...(extra?.category ? { category: extra.category } : {}),
          ...(extra?.template ? { template: extra.template } : {}),
          ...(extra?.published_date ? { published_date: extra.published_date } : {}),
          ...(extra?.metadata ? { metadata: extra.metadata } : {}),
          ...(extra?.author ? { author: extra.author } : {}),
          ...(extra?.views ? { views: extra.views } : {}),
          ...(extra?.length_display ? { length_display: extra.length_display } : {}),
          ...(extra?.length_seconds !== undefined ? { length_seconds: extra.length_seconds } : {}),
          ...(extra?.crawled ? { crawled: true } : {}),
        };
      }),
    [sources, extras],
  );
  const { data: routeData, panel: routePanel } = useRouter();
  const sourceCacheUrl = (routeData ?? routePanel)?.globals.cache_url || undefined;
  const runNo = Number(item.id.split(":").pop()) || 1;
  const hasToc = reportDoc ? !reportDoc.deck : outlineText.trim() !== "";
  const hasTags = item.tags.length > 0 && onOpenGraph !== undefined;
  // the tags lead the pane itself (above the title), so they no longer
  // count toward the furniture rail
  const hasRail = hasToc || railSources.length > 0;
  // the report documents carry their own cover/H1 -- the pane heading
  // would print the title twice.  Archived documents ride markitdown and
  // almost always open with their own H1 too: when the stored body starts
  // with a heading, the body's own title leads instead.
  const documentBodyHasHeading = isDocument && /^\s*#{1,3}\s/.test((body ?? item.body ?? "").trimStart());
  const showPaneTitle = !reportDoc && !documentBodyHasHeading;

  return (
    <div className="animate-fade-in">
      {/* the pane's tool row rides the drawer's scroll: sticky top-0 with a
        bg apron (-mt-6/pt-6 covers the scroller's pt-4 + the page wrapper's
        pt-2, -mx/px spans the gutters) — the back lane stays reachable while
        the document scrolls, so the scroll reflex never lands on the
        drawer's own X and closes the whole panel */}
      <div className="sticky top-0 z-10 -mx-4 -mt-6 bg-bg px-4 pt-6 pb-3 sm:-mx-6 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <BackRow onClick={onBack} />
          <div className="flex items-center gap-1">
            {item.kind === "run" ? (
              <>
                <button
                  aria-label={t("copy_md")}
                  className={`${CHIP_BTN} disabled:pointer-events-none disabled:opacity-40`}
                  disabled={copied}
                  onClick={copyMd}
                  title={t("copy_md")}
                  type="button"
                >
                  {copied ? (
                    <Check aria-hidden="true" className="size-3.5" />
                  ) : (
                    <Copy aria-hidden="true" className="size-3.5" />
                  )}
                </button>
                <button
                  aria-label={t("print")}
                  className={CHIP_BTN}
                  onClick={printCard}
                  title={t("print")}
                  type="button"
                >
                  <Printer aria-hidden="true" className="size-3.5" />
                </button>
              </>
            ) : null}
            <RowActions onRemove={() => onRemove(item)} reveal={false} />
            {item.url ? (
              <a
                aria-label={t("open_in_new_tab")}
                className={CHIP_BTN}
                href={item.url}
                rel="noreferrer"
                target="_blank"
                title={t("open_in_new_tab")}
              >
                <ExternalLink aria-hidden="true" className="size-3.5" />
              </a>
            ) : null}
            {item.threadId ? (
              item.kind === "run" ? (
                <button
                  className={`${CHIP_OUTLINE} ${CHIP_OUTLINE_IDLE}`}
                  onClick={() => onOpenThread(item.threadId ?? "")}
                  type="button"
                >
                  {t("knowledge_open_research")}
                </button>
              ) : (
                <button
                  aria-label={t("knowledge_open_research")}
                  className={CHIP_BTN}
                  onClick={() => onOpenThread(item.threadId ?? "")}
                  title={t("knowledge_open_research")}
                  type="button"
                >
                  <MessageCircleQuestion aria-hidden="true" className="size-3.5" />
                </button>
              )
            ) : null}
          </div>
        </div>
      </div>
      {/* the item's tags lead the pane: the filing belongs with the title,
        not buried in the furniture rail below a full screen of document */}
      {hasTags ? (
        <section className="mt-4">
          <p className={cn(EYEBROW, "mb-2 flex items-center gap-1.5")}>
            <Network aria-hidden="true" className="size-3.5" />
            {t("knowledge_tags")}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {item.tags.map((tag) => (
              <button
                className={`${CHIP_OUTLINE} ${CHIP_OUTLINE_IDLE}`}
                key={tag}
                onClick={() => onOpenGraph?.(tag)}
                type="button"
              >
                {tag}
              </button>
            ))}
          </div>
        </section>
      ) : null}
      {/* answer + rail: THE RESEARCH PAGE'S TWO-COLUMN COMPOSITION -- the
          prose keeps its reading measure on the left, the document's
          furniture rides a sticky rail on the right (stacked below lg,
          the run section's order) */}
      <div className="relative mt-5">
        <div className="min-w-0 space-y-5" ref={bodyColumnRef}>
          {showPaneTitle ? (
            // the item's question/title is this reading pane's PAGE HEADING
            // -- the run section's title tier (the takeover page's run
            // title); the detail view never clamps it away
            <h2 className="break-words font-medium leading-tight text-ink text-3xl" data-zjs-pane-title dir="auto">
              {item.title || item.url}
            </h2>
          ) : null}
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-3">
            {(() => {
              // the ONE gear marker: a run wears its tier chip (icon + label,
              // the run section's assignment and chip tier); every other kind
              // keeps the plain kind chip
              if (item.kind === "run") {
                const mode = String(item.meta?.mode ?? "");
                const gear = mode ? MODE_GEAR[modeGearKey(mode)] : undefined;
                if (gear) {
                  const Glyph = gear.icon;
                  return (
                    <span className={META_CHIP}>
                      <Glyph aria-hidden="true" className="size-3" />
                      {t(gear.label)}
                    </span>
                  );
                }
              }
              return <span className={META_CHIP}>{t(KIND_LABEL_KEYS[item.kind] ?? "knowledge_kind_source")}</span>;
            })()}
            <span className="shrink-0 font-mono">{formatDate(new Date(item.updated).toISOString())}</span>
            {item.host ? <span className={META_CHIP}>{item.host}</span> : null}
            {item.kind === "run" && body === "" ? (
              <span className={META_CHIP}>{t(runStatusKey(runStatus))}</span>
            ) : null}
            {/* read state, always explicit on sources: the archive chip when
                the page was collected, the unread chip when only the engine
                excerpt exists (the body anatomy below follows the chip) */}
            {item.kind === "source" ? (
              item.meta?.crawled ? (
                <span className={META_CHIP}>
                  <FileDown aria-hidden="true" className="size-3" />
                  {t("knowledge_source_crawled")}
                </span>
              ) : (
                <span className={META_CHIP}>
                  <BookOpen aria-hidden="true" className="size-3" />
                  {t("knowledge_source_unread")}
                </span>
              )
            ) : null}
            {item.cited > 0 ? (
              <span className={META_CHIP}>{t("knowledge_source_cited", { n: String(item.cited) })}</span>
            ) : null}
          </div>
          {/* zjs-answer-body: the CONTENT tier -- the family editorial
              voice (DESIGN.md §5.1), the exact root the run section
              renders its answers in */}
          <div className="zjs-answer-body zjs-prose text-ink" ref={answerScopeRef}>
            {item.kind === "run" && reportDoc && reportDoc.deck ? (
              // THE SAME slide view the research page used -- the stored
              // slide-markdown chapters re-render through the family compile
              // (citation chips open the source in a new tab here)
              <DeckView
                meta={citationMeta}
                onCite={onCite}
                outline={{
                  title: reportDoc.title,
                  subtitle: reportDoc.subtitle,
                  sections: reportDoc.sections.map(({ id, title, status }) => ({ id, title, status })),
                }}
                sections={Object.fromEntries(reportDoc.sections.map((section) => [section.id, section.text]))}
                settled
              />
            ) : item.kind === "run" && reportDoc ? (
              // THE SAME renderer the research page used -- identical
              // syntax and layout (cover header, clickable TOC, per-section
              // headings, citation chips, tables, mermaid, the filing
              // postmark); DocumentView carries its own long-form root
              <DocumentView
                meta={citationMeta}
                onCite={onCite}
                run={{
                  galleries: [],
                  outline: {
                    title: reportDoc.title,
                    subtitle: reportDoc.subtitle,
                    sections: reportDoc.sections.map(({ id, title, status }) => ({ id, title, status })),
                  },
                  // DocumentView reads runNo ONLY for its scroll-spy
                  // anchor prefix -- the inspector shows one document at a
                  // time; the run row's own tail number keeps prefixes unique
                  runNo,
                  sections: Object.fromEntries(reportDoc.sections.map((section) => [section.id, section.text])),
                  // the retained per-section reasoning (the archived
                  // event log's think-marked section deltas re-fold here)
                  sectionThink: extras?.sectionThink ?? undefined,
                }}
                settled
                stamp={item.updated}
              />
            ) : item.kind === "run" ? (
              body === null ? (
                // the run's answer is still loading off the event log -- the
                // document branch's prose ghosts, not a lone ellipsis
                <div aria-busy="true" className="space-y-3">
                  <span className="zjs-skeleton block h-4 w-full" />
                  <span className="zjs-skeleton block h-4 w-[93%]" />
                  <span className="zjs-skeleton block h-4 w-[70%]" />
                </div>
              ) : body === "" ? (
                // first-person confirmation: no settled answer yet -- named by
                // status, never the source-archive warning
                <EmptyState
                  action={
                    item.threadId ? (
                      <button className={CHIP_SOLID} onClick={() => onOpenThread(item.threadId ?? "")} type="button">
                        {t("knowledge_open_research")}
                      </button>
                    ) : undefined
                  }
                  icon={<KNOWLEDGE_KIND_ICONS.run />}
                  line={t(runEmpty.line)}
                  title={t(runEmpty.title)}
                />
              ) : (
                <InspectorMarkdown map={citationMap} meta={citationMeta} onCite={onCite} text={bodyText ?? ""} />
              )
            ) : isCrawledSource ? (
              <>
                {snippetLine ? (
                  // the engine's excerpt is markdown like everything else —
                  // it renders through the SAME engine as the archive below
                  // (no gray box: one voice, the archive's lead paragraph)
                  <InspectorMarkdown text={snippetText(snippetLine)} />
                ) : null}
                {body === null ? (
                  <div aria-busy="true" className="space-y-3">
                    <span className="zjs-skeleton block h-4 w-full" />
                    <span className="zjs-skeleton block h-4 w-[93%]" />
                    <span className="zjs-skeleton block h-4 w-[70%]" />
                  </div>
                ) : body === "" ? (
                  <p className="text-sm text-ink-3">{t("knowledge_inspector_not_read")}</p>
                ) : (
                  <>
                    <p className={cn(EYEBROW, "mb-1.5")}>{t("knowledge_full_text")}</p>
                    {/* the collected page flows on the drawer's paper through
                        the ONE markdown engine (MarkdownAnswer) -- no inner
                        box, no capped scroll: the drawer is the scroll */}
                    <InspectorMarkdown text={bodyText ?? ""} />
                  </>
                )}
              </>
            ) : !isDocument ? (
              item.body ? (
                <>
                  {/* unread source: the excerpt IS the content available —
                      it renders through the same markdown engine, and the
                      state line tells the reader what is MISSING (the
                      archive), with the way out as a real link */}
                  <InspectorMarkdown text={snippetText(item.body)} />
                  <p className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-ink-3">
                    {t("knowledge_inspector_not_read")}
                    {item.url ? (
                      <a
                        className="text-accent transition-colors hover:underline"
                        href={item.url}
                        {...newTabLinkProps(true)}
                      >
                        {t("knowledge_open_original")}
                      </a>
                    ) : null}
                  </p>
                </>
              ) : (
                <p className="text-sm text-ink-3">{t("knowledge_inspector_not_read")}</p>
              )
            ) : body === null ? (
              // the document's full text is still loading -- prose ghosts,
              // not a lone ellipsis
              <div aria-busy="true" className="space-y-3">
                <span className="zjs-skeleton block h-4 w-full" />
                <span className="zjs-skeleton block h-4 w-[93%]" />
                <span className="zjs-skeleton block h-4 w-[70%]" />
              </div>
            ) : body === "" ? (
              <p className="text-sm text-ink-3">{t("knowledge_inspector_not_read")}</p>
            ) : (
              <InspectorMarkdown map={citationMap} meta={citationMeta} onCite={onCite} text={bodyText ?? ""} />
            )}
          </div>
          {/* the SAME meta line the thread page's answer card ends with --
              pinned to the column's foot */}
          <AiRunFooter
            finish={usage?.finish ?? null}
            model={usage?.model ?? null}
            usage={
              usage
                ? ({
                    cache_write: usage.cache_write ?? 0,
                    cached: usage.cached ?? 0,
                    input: usage.input ?? 0,
                    output: usage.output ?? 0,
                    thoughts: usage.thoughts ?? null,
                    rerank: usage.rerank,
                    decision: usage.decision,
                    embedding: usage.embedding,
                  } satisfies AiUsage)
                : null
            }
          />
        </div>
        {hasRail ? (
          // the document's furniture rail: sticky inside the drawer's own
          // scroll from lg, stacked after the column below it
          <aside className={cn("mt-8 w-full border-t border-line/70 pt-6", SCROLLBAR_NONE)}>
            <div className="space-y-6">
              {/* the outline rides the floating trigger at EVERY width: the
                  drawer stacks its furniture below the answer now, so a card
                  in that stack would sit after a full screen of report. The
                  scope-driven collection covers report documents too. */}
              <AnswerToc markdown={outlineText} scopeRef={answerScopeRef} variant="floating" />
              {railSources.length > 0 ? (
                <CacheUrlProvider cacheUrl={sourceCacheUrl}>
                  <AiSearchSources
                    cited={citedSet}
                    expanded={sourcesExpanded}
                    onToggleExpanded={setSourcesExpanded}
                    sources={railSources}
                  />
                </CacheUrlProvider>
              ) : null}
            </div>
          </aside>
        ) : null}
      </div>
    </div>
  );
}

// ------------------------------------------------------------- kind items

/** One kind's directory listing (the filter chips' non-search view):
    answers / sources / documents as rows.  Sources and documents open
    the inspector; answers navigate to their thread. */
