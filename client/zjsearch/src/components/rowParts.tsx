// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge page's sections: the thread rows (Vane's library list),
    the grouped search results, the memory surface (LobeHub's timeline +
    cards), the inspector reading pane (morphic), the admin drawer (the
    admin drawer) and the shared confirm dialog.
    Shared presentational row primitives worn by the knowledge sections,
    the template/drawer views and the schedules section (components layer). */

import { Button } from "@hezhijie0327/zjdesign";
import { useCopy } from "@hezhijie0327/zjdesign/hooks";
import { CHIP_BTN, CHIP_OUTLINE_SM, CHIP_OUTLINE_SM_IDLE, cn } from "@hezhijie0327/zjdesign/styles";
import type { LucideIcon } from "lucide-react";
import {
  CalendarClock,
  Check,
  Copy,
  FileText,
  Gauge,
  Globe,
  LayoutTemplate,
  MemoryStick,
  MessageCircleQuestion,
  Network,
  Sparkles,
  Telescope,
  Trash2,
  UserRound,
  Zap,
} from "lucide-react";
import type { ReactNode } from "react";
import { useT } from "@/lib/i18n/instance.ts";

/** The ONE glyph identity per knowledge surface: the segment tab, the kind
    directory's empty note and each view's own empty state wear the same
    icon -- one map, so they cannot drift apart again (the Layers-era
    empties once disagreed with every tab they lived under). */

export const KNOWLEDGE_KIND_ICONS = {
  reading: Globe,
  run: MessageCircleQuestion,
  source: Globe,
  document: FileText,
  memory: MemoryStick,
  graph: Network,
  templates: LayoutTemplate,
  schedules: CalendarClock,
  admin: UserRound,
} as const;

/** The mode tiers' ONE gear marker (icon + label key): the same assignment
    the AI run section renders beside a run's title (Zap speed, Gauge
    balance, Sparkles overview, Telescope research) -- every surface that
    shows a report wears exactly one of these chips. */
export const MODE_GEAR: Record<
  string,
  { icon: LucideIcon; label: "mode_speed" | "mode_balanced" | "mode_overview" | "mode_deep" }
> = {
  speed: { icon: Zap, label: "mode_speed" },
  balanced: { icon: Gauge, label: "mode_balanced" },
  overview: { icon: Sparkles, label: "mode_overview" },
  deep: { icon: Telescope, label: "mode_deep" },
};

/** Report/deck are FORMATS on the deep tier (the run section renders both
    as the deep label), so a stored run mentioning them still maps to the
    deep gear instead of falling back to the bare kind chip. */
export function modeGearKey(mode: string): string {
  return mode === "report" || mode === "deck" ? "deep" : mode;
}

/** The marker's pick order across a thread's DISTINCT run modes (a mixed
    thread names its richest tier first). */
export const MODE_ORDER: readonly string[] = ["overview", "deep", "balanced", "speed"];

/** The kind → i18n label map (the row groups' band labels and the
    inspector's kind chip wear the same names the tabs do). */
export const KIND_LABEL_KEYS: Record<
  string,
  | "knowledge_kind_run"
  | "knowledge_kind_source"
  | "knowledge_kind_document"
  | "knowledge_kind_memory"
  | "knowledge_kind_call"
  | "knowledge_kind_task"
  | "knowledge_kind_clarify"
> = {
  run: "knowledge_kind_run",
  source: "knowledge_kind_source",
  document: "knowledge_kind_document",
  memory: "knowledge_kind_memory",
  call: "knowledge_kind_call",
  task: "knowledge_kind_task",
  clarify: "knowledge_kind_clarify",
};

/** The knowledge META chip: a 12px bordered chip for row meta and hero
    stats (the lib CHIP_OUTLINE is the 13px CLICKABLE control tier -- a
    same-name divergent token here once invited drift; this composes the
    family's 12px CHIP_OUTLINE_SM badge tier instead, keeping the rows'
    tighter px-2). */

export const META_CHIP = cn(CHIP_OUTLINE_SM, CHIP_OUTLINE_SM_IDLE, "px-2");

/** The shared text knowledge row shell (thread / document / search-hit rows):
    flat bordered card, hover accent edge, leading content column, trailing
    hover actions.  Source cards in KindItemRows reuse ZJDesign's DefaultCard
    instead (shared with SERP and AiSearchSources); RowActions rides its
    urlTrailing slot there. */
export const KNOWLEDGE_ROW =
  "group flex items-start gap-3 rounded-xl border border-line bg-surface/30 px-3 py-3 transition-colors hover:border-accent/40 hover:bg-surface-2/40";
export const KNOWLEDGE_ROW_TITLE = "line-clamp-2 font-serif text-base font-semibold leading-snug text-ink";
export const KNOWLEDGE_ROW_META = "mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-3";
export const KNOWLEDGE_ROW_DATE = "shrink-0 font-mono";
export const KNOWLEDGE_ROW_ACTIONS =
  "hidden shrink-0 items-center gap-0.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100 sm:flex";

/** The in-panel views' back row: focus lands here on view swap (the
    imperative focus-on-mount pattern -- no autoFocus attribute). */

export function RowActions({
  onCopy,
  onRemove,
  reveal = true,
  children,
}: {
  /** the row's excerpt text (renders the copy seat when present) */
  onCopy?: () => string;
  onRemove: () => void;
  /** row-specific leading actions (memory adopt/dismiss/edit, template edit) */
  children?: ReactNode;
  reveal?: boolean;
}) {
  const t = useT();
  const { copied, copy } = useCopy(1600);

  return (
    <div className={reveal ? KNOWLEDGE_ROW_ACTIONS : "flex shrink-0 items-center gap-0.5"}>
      {children}
      {onCopy ? (
        <Button
          aria-label={t("knowledge_copy_excerpt")}
          className={cn(CHIP_BTN, copied ? "text-ok" : "text-ink-3")}
          onClick={(event) => {
            event.stopPropagation();
            void copy(onCopy);
          }}
          title={t("knowledge_copy_excerpt")}
          type="button"
          variant="bare"
        >
          {copied ? (
            <Check aria-hidden="true" className="size-3.5" />
          ) : (
            <Copy aria-hidden="true" className="size-3.5" />
          )}
        </Button>
      ) : null}
      <Button
        aria-label={t("knowledge_menu_delete")}
        className={cn(CHIP_BTN, "text-ink-3 hover:text-danger")}
        onClick={(event) => {
          event.stopPropagation();
          onRemove();
        }}
        type="button"
        variant="bare"
      >
        <Trash2 aria-hidden="true" className="size-3.5" />
      </Button>
    </div>
  );
}

// --------------------------------------------------------- search results

/** The cross-kind search hits, grouped by kind (the knowledge table's
    headline capability).  A source hit opens the inspector; a document
    hit reads its archived full text; anything else navigates. */
