// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The library's directory reads, now HTTP: threads / reading / kind /
    tag / episodes.  The server recomputes the counters, so the client
    never carries a stale thread head. */

import { listOp } from "@/lib/kb/api.ts";
import type { KnowledgeItem } from "@/lib/kb/shared.ts";

export interface ThreadSummary {
  id: string;
  title: string;
  runs: number;
  sources: number;
  reports: number;
  modes?: string[];
  /** the latest run's status ("streaming" | "awaiting" | "done" | "error") */
  status?: string;
  /** whether the latest run carries an answer */
  answered?: boolean;
  updated: number;
  pinned: boolean;
  preview: string;
}

export interface EpisodeSummary {
  id: string;
  title: string;
  updated: number;
  preview: string;
}

/** The server sweeps stale runs itself; the call stays for the call sites. */
export function modesOf(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String).filter(Boolean) : [];
}

export async function listThreadModes(): Promise<Record<string, string[]>> {
  const response = await listOp<{ modes: Record<string, string[]> }>("thread_modes");
  return response.modes ?? {};
}

/** Concept tags per thread: the run's own tags plus its thread-bound
    items' tags (the directory's tag chips). */
export async function listThreadTags(): Promise<Record<string, string[]>> {
  const response = await listOp<{ tags: Record<string, string[]> }>("thread_tags");
  return response.tags ?? {};
}

export async function listReading(limit = 40): Promise<KnowledgeItem[]> {
  const response = await listOp<{ items: KnowledgeItem[] }>("reading", { limit });
  return response.items ?? [];
}

export async function listThreads(limit = 30, offset = 0): Promise<ThreadSummary[]> {
  const response = await listOp<{ threads: ThreadSummary[] }>("threads", { limit, offset });
  return response.threads ?? [];
}

export async function itemsByTag(tag: string, limit = 20): Promise<KnowledgeItem[]> {
  const response = await listOp<{ items: KnowledgeItem[] }>("tag", { tag, limit });
  return response.items ?? [];
}

export async function listKind(kind: string, limit = 40): Promise<KnowledgeItem[]> {
  const response = await listOp<{ items: KnowledgeItem[] }>("kind", { kind, limit });
  return response.items ?? [];
}

export async function listEpisodes(query: string, limit = 6): Promise<EpisodeSummary[]> {
  const response = await listOp<{ episodes: ThreadSummary[] }>("episodes", { q: query, limit });
  return (response.episodes ?? []).slice(0, limit).map((thread) => ({
    id: thread.id,
    title: thread.title,
    updated: thread.updated,
    preview: thread.preview,
  }));
}
