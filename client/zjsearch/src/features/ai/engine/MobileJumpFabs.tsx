// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { BackToTop } from "@hezhijie0327/zjdesign/layout";
import { createPortal } from "react-dom";

/** Mobile jump pair docked above the TOC FAB and the follow-up composer:
 *  ONE flex-col stack (up on top, down below) so hiding either glass disc
 *  slides the other into place with no fixed-grid gaps.  BackToTop owns
 *  its own scroll threshold, entrance/exit presence and smooth scroll;
 *  `position="absolute"` + `static` makes each disc a plain flex item.
 *  Portaled to <body> so ancestor transforms never re-anchor `fixed`. */
export function MobileJumpFabs() {
  return createPortal(
    <div className="fixed end-6 z-40 flex flex-col gap-2 bottom-[calc(var(--zjs-composer-h,0px)+4.75rem+env(safe-area-inset-bottom))] zjs-print-hide lg:hidden">
      <BackToTop className="static size-9" direction="top" position="absolute" threshold={320} />
      <BackToTop className="static size-9" direction="bottom" position="absolute" threshold={480} />
    </div>,
    document.body,
  );
}
