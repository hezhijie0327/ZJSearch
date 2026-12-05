// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * ZJSearch-specific utility-class fragments. The family-identical
 * fragments (ICON_BTN / READ_PANE / the CHIP_* tiers / TILE_BADGE / …)
 * ship from @hezhijie0327/zjdesign/styles — import them from the package,
 * never from here. Everything in this file is vocabulary the package
 * does not carry.
 */

/** Wrapping grid for the preferences category tabs (default-categories and
    engine tabs): equal-width cells at ANY container width, so a tab set the
    size of the deployment's full category vocabulary reads as a matrix
    instead of flex-wrap's ragged rows.  auto-fill works off the grid's own
    width — no container queries needed. */
export const CATEGORY_GRID = "grid grid-cols-[repeat(auto-fill,minmax(8.25rem,1fr))] gap-x-2 gap-y-1";

/** The tablist shell (role=tablist nav strips: knowledge kinds, info pages,
    preferences tabs): the wide card shell holding wrapping options — a
    deliberately roomier tier than the package's MENU (rounded-xl p-1). */
export const TABLIST = "flex flex-wrap gap-1.5 rounded-2xl border border-line bg-surface p-2";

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
