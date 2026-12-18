// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The citation-locate flash: ONE home for the `data-ai-flash` frame a
    cited card wears when a [n] chip lands on it.  The three surfaces
    (results page, run section, thread page) duplicated the same
    clear → reflow → set → timed-clear ritual; the timer map lives here so
    a second flash inside the window restarts the animation instead of
    letting the first timer cut it short, and an unmounted card leaks
    nothing. */

const FLASH_MS = 1900;
const TIMERS = new WeakMap<HTMLElement, number>();

export function flashCard(card: HTMLElement): void {
  const active = TIMERS.get(card);
  if (active !== undefined) {
    window.clearTimeout(active);
  }
  card.removeAttribute("data-ai-flash");
  void card.offsetWidth; // restart the CSS animation from zero
  card.setAttribute("data-ai-flash", "");
  TIMERS.set(
    card,
    window.setTimeout(() => {
      card.removeAttribute("data-ai-flash");
      TIMERS.delete(card);
    }, FLASH_MS),
  );
}

/** The `scrollTop` that centers `card` inside `scroller`, or ``null`` when
    the scroller does not overflow (the caller falls back to the page
    scroll).  The lg slot rail is an absolute full-height column that
    contributes no page height -- the WINDOW cannot scroll its content into
    view, so the rail's own scrollTop IS the jump there. */
export function centerScrollTop(scroller: HTMLElement | null | undefined, card: HTMLElement): number | null {
  if (!scroller || scroller.scrollHeight <= scroller.clientHeight) {
    return null;
  }
  const box = scroller.getBoundingClientRect();
  const rect = card.getBoundingClientRect();
  return scroller.scrollTop + rect.top - box.top - box.height / 2 + rect.height / 2;
}
