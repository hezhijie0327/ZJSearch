// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The rerank spend readout (the server owns the rerank calls now): the
    admin panel reads the ledger totals off the stats endpoint. */

import { listOp } from "@/lib/kb/api.ts";

export interface RerankUsageTotals {
  input: number;
  calls: number;
}

interface StatsUsage {
  stats?: {
    usage?: {
      rerank?: { tokens?: number; calls?: number };
    };
  };
}

export async function readRerankUsage(): Promise<RerankUsageTotals> {
  try {
    const response = await listOp<StatsUsage>("stats");
    const rerank = response.stats?.usage?.rerank;
    return { input: rerank?.tokens ?? 0, calls: rerank?.calls ?? 0 };
  } catch {
    return { input: 0, calls: 0 };
  }
}
