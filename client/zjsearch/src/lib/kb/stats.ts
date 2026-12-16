// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The admin panel's aggregates: the server answers one stats object
    (counts + the usage ledger). */

import { listOp } from "@/lib/kb/api.ts";

export interface KnowledgeUsageBucket {
  calls?: number;
  input?: number;
  output?: number;
  tokens?: number;
  model?: string;
}

export interface KnowledgeUsage {
  input: number;
  output: number;
  thoughts?: number;
  cached?: number;
  cache_write?: number;
  rerank?: KnowledgeUsageBucket;
  decision?: KnowledgeUsageBucket;
  embedding?: KnowledgeUsageBucket;
  gates?: KnowledgeUsageBucket;
}

export interface KnowledgeStats {
  threads: number;
  runs: number;
  sources: number;
  documents: number;
  memories: number;
  answers: number;
  events: number;
  approxBytes: number;
  embedModel: string | null;
  usage: KnowledgeUsage | null;
}

export async function knowledgeStats(): Promise<KnowledgeStats> {
  const response = await listOp<{ stats: KnowledgeStats }>("stats");
  return response.stats;
}
