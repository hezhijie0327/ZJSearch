// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { animateScroll } from "@hezhijie0327/zjdesign/hooks";

/** Bring a run's heading row to the top of its scroll surface, and keep it
    pinned through the layout settle that follows a new run (fonts, rail
    cards, citations): the timed passes re-aim while the async timeline
    settles.  The anchor is the heading row (`data-ai-run-head`), never the
    section -- the section's border-t + pt-8 (and the previous run's tail
    above it) must stay out of the viewport.  The surface is the workspace's
    own scroller at lg (the host whose ref the page passes); below lg that
    column stops scrolling, so the window takes over and the sticky app-bar's
    bottom is the visible top edge. */
export function scrollRunHeadIntoView(runNo: number, host: HTMLElement | null): void {
  const section = document.getElementById(`ai-run-${runNo}`);
  const head = section?.querySelector<HTMLElement>("[data-ai-run-head]") ?? section;
  if (!head) {
    return;
  }
  const measure = () => {
    const box = host && host.scrollHeight > host.clientHeight + 1 ? host : null;
    if (box) {
      return { box, delta: head.getBoundingClientRect().top - box.getBoundingClientRect().top };
    }
    const bar = document.querySelector<HTMLElement>("header.app-bar");
    const top = bar ? Math.max(0, bar.getBoundingClientRect().bottom) : 0;
    return { box: null, delta: head.getBoundingClientRect().top - top };
  };
  const align = () => {
    const { box, delta } = measure();
    if (Math.abs(delta) <= 2) {
      return;
    }
    if (box) {
      animateScroll(box, { top: box.scrollTop + delta });
    } else {
      animateScroll(window, { top: window.scrollY + delta });
    }
  };
  align();
  requestAnimationFrame(() => requestAnimationFrame(align));
  window.setTimeout(align, 350);
  window.setTimeout(align, 800);
}
