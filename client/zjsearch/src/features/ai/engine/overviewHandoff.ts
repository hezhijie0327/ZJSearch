// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The results-page overview → thread page hand-off (app-owned: the
    session payload shape and its storage key stay in the host). */

import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";

export interface OverviewThreadHandoff {
  q: string;
  thread: string;
  mode?: string;
  attachments?: AiSearchAttachment[];
}

const KEY = "zjs-overview-thread";

export function writeOverviewHandoff(
  threadId: string,
  payload: { q: string; mode?: string; attachments?: unknown[] },
): void {
  const handoff: OverviewThreadHandoff = {
    q: payload.q,
    thread: threadId,
    ...(payload.mode ? { mode: payload.mode } : {}),
    ...(payload.attachments?.length ? { attachments: payload.attachments as AiSearchAttachment[] } : {}),
  };
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(handoff));
  } catch {
    // quota failure: keep the question + thread at least; the composer's
    // picks degrade away, never the follow-up itself
    try {
      window.sessionStorage.setItem(KEY, JSON.stringify({ q: handoff.q, thread: threadId, mode: handoff.mode }));
    } catch {
      /* private mode / disabled storage: the thread hop still navigates */
    }
  }
}

export function takeOverviewHandoff(thread: string): OverviewThreadHandoff | null {
  const raw = window.sessionStorage.getItem(KEY);
  if (!raw) {
    return null;
  }
  window.sessionStorage.removeItem(KEY);
  let handoff: OverviewThreadHandoff | null = null;
  try {
    handoff = JSON.parse(raw) as OverviewThreadHandoff;
  } catch {
    handoff = null;
  }
  if (!handoff || handoff.thread !== thread) {
    return null;
  }
  return handoff;
}
