// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { HOST_CSS as FAMILY_HOST_CSS } from "@hezhijie0327/zjdesign/deck";

/** Host styles for the STREAMING deck: the family HOST_CSS (the package
 *  DeckViewer's own sheet — stage scaling, modes, fullscreen, print /
 *  preview paper) plus the multi-part canvas delta, the only rule the
 *  single-canvas family viewer has no counterpart for: stacked adjacent
 *  PARTS join through a divider (intra-part joins ride the family rule). */
export const HOST_CSS = `${FAMILY_HOST_CSS}
.deck-root[data-mode="stacked"] .deck-canvas .deck-part + .deck-part > section:first-child {
  border-top: 1px solid var(--line);
}
`;
