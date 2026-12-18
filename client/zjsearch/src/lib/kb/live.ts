// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The library's two live views, now a light poll: the thread directory
    and the memory list re-read every two seconds while their surface is
    open.  A single-user server store makes polling cheaper than a change
    feed. */

import { listOp } from "@/lib/kb/api.ts";
import type { ThreadSummary } from "@/lib/kb/listings.ts";
import { type MemoryRow, rowToMemory } from "@/lib/kb/memory.ts";

export interface StoreSubscription {
  unsubscribe(): void;
}

const POLL_MS = 2000;

function poll<T>(read: () => Promise<T>, onUpdate: (value: T) => void): StoreSubscription {
  let alive = true;
  let timer: number | null = null;
  const tick = async () => {
    if (!alive) {
      return;
    }
    try {
      const value = await read();
      if (alive) {
        onUpdate(value);
      }
    } catch {
      /* the next tick retries */
    }
    if (alive) {
      timer = window.setTimeout(tick, POLL_MS);
    }
  };
  void tick();
  return {
    unsubscribe() {
      alive = false;
      if (timer !== null) {
        window.clearTimeout(timer);
      }
    },
  };
}

export function subscribeThreads(onUpdate: (threads: ThreadSummary[]) => void): Promise<StoreSubscription> {
  return Promise.resolve(
    poll(async () => {
      const response = await listOp<{ threads: ThreadSummary[] }>("threads");
      return response.threads ?? [];
    }, onUpdate),
  );
}

export function subscribeMemories(onUpdate: (memories: MemoryRow[]) => void): Promise<StoreSubscription> {
  return Promise.resolve(
    poll(async () => {
      const response = await listOp<{ memories: MemoryRow[] }>("memories", { limit: 200 });
      return (response.memories ?? []).map((row) => rowToMemory(row as unknown as Record<string, unknown>));
    }, onUpdate),
  );
}
