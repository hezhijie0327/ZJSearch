// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The memory CRUD + selection, now HTTP: the server owns the rows and the
    embedding backfill.  The client keeps the same call surface. */

import { ingestOp, listOp } from "@/lib/kb/api.ts";
import type { TagGraph } from "@/lib/kb/tags.ts";

export type MemoryKind = "fact" | "procedure" | "lesson";
export type MemoryOrigin = "user" | "model" | "teach";
export type MemoryState = "active" | "provisional";

export interface MemoryRow {
  id: string;
  kind: MemoryKind;
  content: string;
  origin: MemoryOrigin;
  state: MemoryState;
  host: string | null;
  /** The concept tags the row is filed under (the same vocabulary the
      source/document rows carry) */
  tags: string[];
  strength: number;
  lastSeen: number;
  pinned: boolean;
  created: number;
  updated: number;
}

export const MEMORY_BODY_CAP = 300;

export function rowToMemory(row: Record<string, unknown>): MemoryRow {
  return {
    id: String(row.id),
    kind: String(row.kind ?? "fact") as MemoryKind,
    content: String(row.content ?? row.body ?? ""),
    origin: String(row.origin ?? "model") as MemoryOrigin,
    state: String(row.state ?? "active") as MemoryState,
    host: row.host ? String(row.host) : null,
    tags: Array.isArray(row.tags) ? row.tags.map((tag) => String(tag)) : [],
    strength: Number(row.strength) || 1,
    lastSeen: Number(row.lastSeen ?? row.last_seen) || 0,
    pinned: Boolean(row.pinned),
    created: Number(row.created) || 0,
    updated: Number(row.updated) || 0,
  };
}

export function saveMemory(
  content: string,
  init: {
    kind?: MemoryKind;
    origin?: MemoryOrigin;
    host?: string | null;
    state?: MemoryState;
    tags?: string[];
  } = {},
): Promise<void> {
  const body = content.trim().slice(0, MEMORY_BODY_CAP);
  if (!body) {
    return Promise.resolve();
  }
  return ingestOp("memory_save", {
    content: body,
    kind: init.kind ?? "fact",
    origin: init.origin ?? "model",
    host: init.host ?? null,
    state: init.state ?? "active",
    tags: (init.tags ?? [])
      .map((tag) => tag.trim())
      .filter(Boolean)
      .slice(0, 8),
  });
}

export function updateMemory(
  id: string,
  content: string,
  patch: { kind?: MemoryKind; tags?: string[] } = {},
): Promise<void> {
  return ingestOp("memory_update", {
    id,
    content,
    ...(patch.tags
      ? {
          tags: patch.tags
            .map((tag) => tag.trim())
            .filter(Boolean)
            .slice(0, 8),
        }
      : {}),
    ...(patch.kind ? { kind: patch.kind } : {}),
  });
}

export function forgetMemory(id: string): Promise<void> {
  return ingestOp("memory_forget", { id });
}

export function confirmProcedure(id: string): Promise<void> {
  return ingestOp("memory_confirm", { id });
}

export function dismissProcedure(id: string): Promise<void> {
  return ingestOp("memory_dismiss", { id });
}

export async function loadMemories(query = "", limit = 50): Promise<MemoryRow[]> {
  try {
    const response = await listOp<{ memories: MemoryRow[] }>("memories", { limit: 200 });
    const rows = (response.memories ?? []).map((row) => rowToMemory(row as unknown as Record<string, unknown>));
    if (!query.trim()) {
      return rows.slice(0, limit);
    }
    const needle = query.toLowerCase();
    return rows.filter((row) => row.content.toLowerCase().includes(needle)).slice(0, limit);
  } catch {
    return [];
  }
}

/** The PERSONA GRAPH over the memory rows: nodes are concept tags sized
    by use count, edges are co-occurrence within one memory row -- the
    same shape the library's tag graph speaks, built client-side from
    the loaded rows. */
export function memoryTagGraph(rows: MemoryRow[]): TagGraph {
  const uses = new Map<string, number>();
  for (const row of rows) {
    for (const tag of row.tags) {
      uses.set(tag, (uses.get(tag) ?? 0) + 1);
    }
  }
  const nodes = [...uses.entries()]
    .map(([tag, count]) => ({ tag, uses: count }))
    .sort((a, b) => b.uses - a.uses)
    .slice(0, 40);
  const kept = new Set(nodes.map((node) => node.tag));
  const edges = new Map<string, { a: string; b: string; w: number }>();
  for (const row of rows) {
    const tags = row.tags.filter((tag) => kept.has(tag));
    for (let i = 0; i < tags.length; i++) {
      const a = tags[i];
      if (!a) {
        continue;
      }
      for (let j = i + 1; j < tags.length; j++) {
        const b = tags[j];
        if (!b) {
          continue;
        }
        const key = a < b ? `${a}\u0000${b}` : `${b}\u0000${a}`;
        const edge = edges.get(key);
        if (edge) {
          edge.w += 1;
        } else {
          edges.set(key, a < b ? { a, b, w: 1 } : { a: b, b: a, w: 1 });
        }
      }
    }
  }
  return { nodes, edges: [...edges.values()] };
}
