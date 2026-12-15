// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The store's boot state as a React-subscribable slice: lib/pglite.ts
    stays React-free, the status card and the knowledge page read the
    same snapshot here (the store boot used to be invisible -- a degraded
    or hung boot read exactly like an empty library). */

import { useSyncExternalStore } from "react";
import { getPgBoot, type PgBootState, subscribePgBoot } from "@/lib/pglite.ts";

export function usePgBoot(): PgBootState {
  return useSyncExternalStore(subscribePgBoot, getPgBoot);
}
