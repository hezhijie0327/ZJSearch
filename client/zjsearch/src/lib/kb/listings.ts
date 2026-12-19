// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The library's directory reads, now HTTP: threads / reading / kind /
    tag / episodes.  The server recomputes the counters, so the client
    never carries a stale thread head. */

import { listOp } from "@/lib/kb/api.ts";
import type { KnowledgeItem } from "@/lib/kb/shared.ts";

/** One follow-up run's question: the thread row's expandable
    sub-research list (run 1 is the main research the row names). */
export interface ThreadSubTopic {
  n: number;
  q: string;
  status: string;
  at: number;
}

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
  /** the thread was produced by a scheduled task */
  scheduled?: boolean;
  /** the follow-up runs' questions (runs 2+), newest last */
  topics?: ThreadSubTopic[];
  updated: number;
  pinned: boolean;
  preview: string;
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

export async function itemsByTag(tag: string, limit = 20): Promise<KnowledgeItem[]> {
  const response = await listOp<{ items: KnowledgeItem[] }>("tag", { tag, limit });
  return response.items ?? [];
}
