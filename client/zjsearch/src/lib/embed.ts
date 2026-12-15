// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The embedding spend readout: the server records every embedding call in
    its usage ledger, so the admin panel only asks the stats endpoint for
    the totals.  The embedding CRANKS themselves moved server-side with the
    knowledge base (the client no longer embeds anything). */

import { listOp } from "@/lib/kb/api.ts";

export interface EmbedUsageTotals {
  model: string;
  input: number;
  chars: number;
  calls: number;
}

interface StatsUsage {
  stats?: {
    usage?: {
      embed?: { model?: string; input?: number; calls?: number };
    };
  };
}

export async function readEmbedUsage(): Promise<EmbedUsageTotals> {
  try {
    const response = await listOp<StatsUsage>("stats");
    const embed = response.stats?.usage?.embed;
    return { model: embed?.model ?? "", input: embed?.input ?? 0, chars: 0, calls: embed?.calls ?? 0 };
  } catch {
    return { model: "", input: 0, chars: 0, calls: 0 };
  }
}
