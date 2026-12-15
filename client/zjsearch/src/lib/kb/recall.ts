// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The library's retrieval reads, now server-side: the hybrid (BM25 +
    vector + RRF + optional rerank) lives in the knowledge service, the
    client only shapes the limit/kind options. */

import { recallOp, searchOp } from "@/lib/kb/api.ts";
import type { KnowledgeItem } from "@/lib/kb/shared.ts";

export interface RecallOptions {
  kinds?: string[];
  fullBody?: boolean;
  rerank?: boolean;
  since?: number;
}

export async function searchKnowledge(query: string, opts: RecallOptions = {}, limit = 24): Promise<KnowledgeItem[]> {
  const response = await searchOp<{ items: KnowledgeItem[] }>(query, limit, opts.kinds);
  const items = response.items ?? [];
  return opts.since ? items.filter((item) => item.updated >= (opts.since ?? 0)) : items;
}

export async function recallCorpus(query: string, limit = 6, opts: RecallOptions = {}): Promise<KnowledgeItem[]> {
  const response = await recallOp<{ items: KnowledgeItem[] }>(query, limit, ["source"], opts.rerank !== false);
  return response.items ?? [];
}

export async function recallPages(
  query: string,
  limit = 4,
  opts: RecallOptions = {},
): Promise<Array<{ url: string; title: string; chars: number; text: string }>> {
  const response = await recallOp<{ items: KnowledgeItem[] }>(query, limit, ["document"], opts.rerank !== false);
  return (response.items ?? []).slice(0, limit).map((item) => ({
    url: item.url ?? "",
    title: item.title,
    chars: item.body.length,
    text: item.body.slice(0, 1500),
  }));
}
