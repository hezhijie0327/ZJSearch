// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Shared utility-class fragments for the result area's recurring visual
 * patterns.  Keeping the long Tailwind strings here means a tweak to the
 * swipe/scroll language updates every row at once.
 *
 * Family-identical fragments (ICON_BTN / META_TOGGLE / TAPE / READ_PANE)
 * ship from @hezhijie0327/zjdesign and are re-exported here; everything
 * else is zjsearch-specific (the 24px touch chip tier, the 13px control
 * tier, the results-area vocabulary).
 */

export {
  BODY_CELL,
  CHIP_ACCENT,
  CHIP_ACCENT_SOFT,
  CHIP_ACCENT_SOFT_SM,
  CHIP_BTN,
  CHIP_DANGER,
  CHIP_DANGER_SM,
  CHIP_GHOST,
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
  CHIP_OUTLINE_SM,
  CHIP_OUTLINE_SM_ACTIVE,
  CHIP_OUTLINE_SM_IDLE,
  CHIP_SOLID,
  CHIP_SOLID_SM,
  CARD,
  DIVIDE_LIST,
  HOVER_CHIP,
  ICON_BTN,
  LIST_ROW,
  META_TOGGLE,
  MODAL_PANEL,
  MODAL_SCRIM,
  READ_PANE,
  SEGMENT_TOUCH,
  SEGMENT_TOUCH_ACTIVE,
  SEGMENT_TOUCH_IDLE,
  TAPE,
  TILE_BADGE,
} from "@hezhijie0327/zjdesign/styles";

/** Hidden-scrollbar tail for horizontally swipeable rows (mobile-style). */
import { SCROLLBAR_NONE } from "@hezhijie0327/zjdesign/styles";

export { SCROLLBAR_NONE };

/** Responsive variant: the hidden-scrollbar swipe behaviour kicks in from
    `sm:` up (below it the row wraps) — category/filter tab rows. */
export const SCROLLBAR_NONE_SM = "sm:[scrollbar-width:none] sm:[&::-webkit-scrollbar]:hidden";

/** Multi-part meta row that swipes horizontally on overflow (same hidden
    scrollbar, children never shrink).  Callers add their own gap and text
    size (e.g. gap-x-3 text-xs text-ink-3). */
export const META_ROW = `flex items-center overflow-x-auto whitespace-nowrap ${SCROLLBAR_NONE} [&>*]:shrink-0`;

/** Tiny meta chip (engine pills, mono tokens, tag pills): callers add their
    own text colour / font / hover on top of the shape.  min-h-6 keeps every
    chip a 24px touch target (Lighthouse target-size / WCAG 2.5.8) without
    changing the 12px type tier. */
export const CHIP_TOUCH =
  "inline-flex min-h-6 items-center gap-1 rounded-full bg-surface-2 px-2 py-0.5 transition-colors";

/** Mono-token variant of CHIP_TOUCH (IPs, digests, language pairs, algo names):
    same shape, monospace ink-2 text — the 12px meta tier for unbreakable
    payloads, always with break-all/truncate on the content around it. */
export const MONO_CHIP_TOUCH = `${CHIP_TOUCH} font-mono text-xs text-ink-2`;

/** Hover behaviour for interactive chips — every hoverable chip raises its
    text colour the same way (transition-colors lives in CHIP_TOUCH itself). */
export const CHIP_HOVER = "hover:text-ink";

/** Square code chip (inline code tokens: algo names, config keys, license
    tags) — the non-pill sibling of CHIP_TOUCH in the 12px meta tier. */
export const CODE_CHIP = "rounded bg-surface-2 px-1.5 py-0.5 font-mono text-xs text-ink-2";

/** Wrapping grid for the preferences category tabs (default-categories and
    engine tabs): equal-width cells at ANY container width, so a tab set the
    size of the deployment's full category vocabulary reads as a matrix
    instead of flex-wrap's ragged rows.  auto-fill works off the grid's own
    width — no container queries needed. */
export const CATEGORY_GRID = "grid grid-cols-[repeat(auto-fill,minmax(8.25rem,1fr))] gap-x-2 gap-y-1";

/** Segmented-control language (preference tabs, info tabs, stock range
    picker): one shape, two states — selected fills accent-strong. */


/** Compact segmented control (in-row choice groups: preferences POST/GET,
    theme-style picker, stock range pills): SEGMENT_TOUCH at the 13px control tier
    with a tighter pad — pair with SEGMENT_TOUCH_ACTIVE / SEGMENT_TOUCH_IDLE. */
export const SEGMENT_TOUCH_SM =
  "flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[13px] transition-colors";

/** Pill chip on the 13px control tier (strip chips, suggestion chips):
    rounded surface fill; callers append their own gap-* and hover colour
    (the selected language lives in the design contract, not here). */
export const PILL =
  "inline-flex items-center rounded-full bg-surface-2 px-3 py-1.5 text-[13px] text-ink-2 transition-colors";

/** Outlined action pill (empty-state actions, pagination, strip buttons):
    bordered round chip that raises to the accent on hover. */
export const OUTLINE_PILL =
  "inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-4 py-2 text-[13px] font-medium text-ink-2 transition-colors hover:border-accent hover:text-accent";

/** Shared disabled treatment for secondary controls (pager arrows, sliders):
    dimmed and click-transparent, never invisible. */
export const DISABLED = "disabled:pointer-events-none disabled:opacity-40";

/** Torn-paper strip button (DESIGN.md §7 family paper language; the torn
    ground is the global `.paper-strip` CSS — paper colour injected via
    `[--strip:…]`).  Micro-tilts are caller-supplied and must be DETERMINISTIC
    (fixed per position, never random — SSR/hydration must agree); hover
    lifts the strip level again. */
export const ACTION_STRIP =
  "paper-strip inline-flex items-center gap-1.5 text-sm font-medium text-ink transition-all hover:-translate-y-0.5 hover:rotate-0 active:translate-y-0";

/** Hover-revealed corner chips over a pane/card (copy, external-open): a
    28px chip that appears on the group's hover AND focus (keyboard users
    tab to it -- without focus-within the control stays invisible). */


/** Auxiliary circular ghost button, 28px with 14px icons -- the compact
    action tier for in-card rows (answer actions, row stars/trash, memory
    edit); the 36px ICON_BTN stays the chrome-level tier. */


/** Outlined chip on the 13px control tier (choice chips, filter pills):
    one shape, two states -- pair the shape with CHIP_OUTLINE_IDLE or
    CHIP_OUTLINE_ACTIVE (the selected language per the design contract:
    border-accent-strong + bg-accent-soft + font-medium + text-accent). */


/** Borderless ghost pill on the same tier: the quiet half of a pill pair
    (cancel/dismiss beside a primary pill). */


/** Accent action chip on the 13px control tier (in-flow continue /
    regenerate-style actions): the soft accent fill with a hairline ring. */


/** The destructive confirm pill (the delete confirm's one send button):
    the solid-danger sibling of CHIP_SOLID. */


/** Soft accent action pill without the ring (empty-state actions, card
    download chips); hover deepens to the accent-strong fill. */


/** Corner badge over media (duration / filesize): the 12px meta floor on a
    fixed-dark scrim, readable over any thumbnail in every palette.  Numerals
    are tabular so durations/sizes align across a grid. */


/** Reliability column colour: green >=90, ink >=80, amber >=50, red below,
    muted when unknown — shared by the stats page and the engine tables. */
export function reliabilityColor(reliability: number | null): string {
  if (reliability === null) {
    return "text-ink-3";
  }
  if (reliability <= 50) {
    return "text-danger";
  }
  if (reliability < 80) {
    return "text-warning";
  }
  if (reliability < 90) {
    return "text-ink-2";
  }
  return "text-ok";
}

/** The [n] cite chip: the squared accent-soft marker that locates a source
 *  in the rail (the HTML-string renderer and the JSX renderer share it —
 *  they used to be two drifting copies). */
export const CITE_CHIP =
  "inline-flex h-4 min-w-4 items-center justify-center rounded bg-accent-soft px-1 align-baseline text-xs font-medium leading-4 text-accent";
export const CITE_CHIP_HOVER = "mx-0.5 cursor-pointer transition-colors hover:text-accent-hover";
/** The phantom variant: a [n] whose source never landed (not clickable,
 *  deliberately muted so it does not invite a click). */
export const CITE_CHIP_PHANTOM =
  "inline-flex h-4 min-w-4 items-center justify-center rounded bg-surface-2 px-1 text-xs leading-4 text-ink-2";
