// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The library's portable dump.  Export downloads the server's snapshot;
    import is intentionally unsupported (the browser store's data is not
    migrated -- the server store starts fresh). */

import { listOp } from "@/lib/kb/api.ts";

export const SNAPSHOT_VERSION = 2;

export interface SnapshotMeta {
  version: number;
  exportedAt: number;
  counts: { knowledge: number; events: number; threads: number; runs: number; memories: number };
}

interface SnapshotData {
  version: number;
  exportedAt: number;
  threads: unknown[];
  runs: unknown[];
  items: unknown[];
  citations: unknown[];
  memories: unknown[];
}

export async function exportSnapshot(): Promise<{ json: string; meta: SnapshotMeta }> {
  const data = await listOp<SnapshotData>("export");
  const json = JSON.stringify(data);
  return {
    json,
    meta: {
      version: data.version ?? SNAPSHOT_VERSION,
      exportedAt: data.exportedAt ?? Date.now(),
      counts: {
        knowledge: data.items?.length ?? 0,
        events: 0,
        threads: data.threads?.length ?? 0,
        runs: data.runs?.length ?? 0,
        memories: data.memories?.length ?? 0,
      },
    },
  };
}

export function totalImported(meta: SnapshotMeta): number {
  return meta.counts.knowledge + meta.counts.threads + meta.counts.runs + meta.counts.memories;
}

export async function importSnapshot(_text: string): Promise<number> {
  throw new Error("snapshot import is not supported by the server store");
}
