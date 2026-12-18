// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useEffect, useRef } from "react";

/** Wheel forwarding for the fixed-height AI workspace: the answer column is
 *  the one main scroller, but the wheel lands wherever the cursor is — over
 *  the rail's own scroller, the gutter between the columns, or the blank
 *  page margin around the frame, where the locked window lets every scroll
 *  die.  When NO scrollable ancestor of the wheel target can consume the
 *  delta, the column scrolls instead; a scroller that can consume (the rail
 *  mid-scroll, an inner card list) already handles the event natively and is
 *  left alone — the walk stops at the first consumer, exactly like the
 *  browser's own scroll chaining, so nothing ever double-scrolls.  Below
 *  the lg breakpoint the column is no overflow container, the forwarded
 *  scrollTop assignment is a no-op and the page scroll stays native. */
export function forwardWheel(scroller: HTMLElement | null, event: WheelEvent): void {
  if (!scroller || event.ctrlKey) {
    return;
  }
  const dy =
    event.deltaMode === 1
      ? event.deltaY * 16
      : event.deltaMode === 2
        ? event.deltaY * scroller.clientHeight
        : event.deltaY;
  if (!dy) {
    return;
  }
  let node = event.target instanceof HTMLElement ? event.target : null;
  while (node) {
    if (node === scroller) {
      return; // the column (or something inside it) consumes natively
    }
    if (node.scrollHeight > node.clientHeight) {
      const overflowY = getComputedStyle(node).overflowY;
      if (overflowY === "auto" || overflowY === "scroll") {
        const max = node.scrollHeight - node.clientHeight;
        if (dy > 0 ? node.scrollTop < max - 0.5 : node.scrollTop > 0.5) {
          return;
        }
      }
    }
    node = node.parentElement;
  }
  scroller.scrollTop += dy;
}

/** The window-level listener the workspace pages mount: wheel events over
 *  the blank margins never enter the workspace tree, so the handler has to
 *  sit above everything.  Passive — the listener only ADDS scrolling, it
 *  never cancels the native default. */
export function useWheelForwarding(enabled: boolean, getScroller: () => HTMLElement | null): void {
  const getter = useRef(getScroller);
  getter.current = getScroller;
  useEffect(() => {
    if (!enabled) {
      return;
    }
    const onWheel = (event: WheelEvent) => {
      forwardWheel(getter.current(), event);
    };
    window.addEventListener("wheel", onWheel, { passive: true });
    return () => window.removeEventListener("wheel", onWheel);
  }, [enabled]);
}
