// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The inspector's reads: one thread's answer rollup and one item's full
    body. */

import { listOp } from "@/lib/kb/api.ts";

export interface OverviewUsage {
  model?: string | null;
  finish?: string | null;
  input?: number | null;
  output?: number | null;
  thoughts?: number | null;
  cached?: number | null;
  cache_write?: number | null;
  rerank?: { calls: number; tokens: number };
  decision?: { calls: number; tokens: number };
  embedding?: { calls: number; tokens: number };
}

export interface ThreadAnswer {
  answer: string;
  sources: Array<{
    n: number;
    url: string;
    title: string;
    host: string;
    favicon: string;
    content: string;
    score?: number;
    engines?: string[];
    img?: string;
    category?: string;
    template?: string;
    published_date?: string;
    metadata?: string;
    author?: string;
    views?: string;
    length_display?: string;
    length_seconds?: number;
    crawled?: boolean;
  }>;
  usage: OverviewUsage | null;
  /** the thread's latest run status ("streaming" | "awaiting" | "done" | "error") */
  status?: string;
  /** whether the thread has any settled answer */
  answered?: boolean;
  report?: { title: string; subtitle?: string; deck?: boolean; sections: Array<{ id: string; title: string }> } | null;
  sections?: Record<string, string> | null;
  sectionThink?: Record<string, string> | null;
}

export async function loadThreadAnswer(threadId: string): Promise<ThreadAnswer> {
  const response = await listOp<{ answer: ThreadAnswer }>("inspector", { threadId });
  return response.answer;
}

export async function loadItemBody(id: string): Promise<string> {
  const response = await listOp<{ body: string }>("item_body", { id });
  return response.body ?? "";
}
