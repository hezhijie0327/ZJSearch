// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { type RefObject, useEffect } from "react";

/** Keep `--zjs-composer-h` on the root equal to the floating follow-up
    composer's rendered height, so phone-only floating affordances (the
    answer TOC trigger) can dock just above it instead of covering the
    composer's send controls. */
export function useComposerDock(ref: RefObject<HTMLElement | null>, active: boolean): void {
  useEffect(() => {
    const el = ref.current;
    const root = document.documentElement;
    if (!active || !el) {
      root.style.removeProperty("--zjs-composer-h");
      return;
    }
    const update = () => {
      root.style.setProperty("--zjs-composer-h", `${Math.round(el.getBoundingClientRect().height)}px`);
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => {
      observer.disconnect();
      root.style.removeProperty("--zjs-composer-h");
    };
  }, [ref, active]);
}
