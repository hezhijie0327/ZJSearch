// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The server knowledge store's health as a React-subscribable value (the
    header's Library dot).  A degraded/error store is the only state worth
    surfacing -- ready is the silent default. */

import { useEffect, useState } from "react";
import { apiPath, fetchJson } from "@/lib/http.ts";
import { knowledgeTokenValue } from "@/lib/kb/shared.ts";

export type KnowledgeHealth = "unknown" | "ready" | "error";

export function useKnowledgeHealth(enabled = true): KnowledgeHealth {
  const [state, setState] = useState<KnowledgeHealth>("unknown");
  useEffect(() => {
    if (!enabled) {
      return;
    }
    let alive = true;
    const poll = async () => {
      try {
        const health = await fetchJson<{ ready: boolean }>(apiPath("/kb/health"), {
          headers: { "X-ZJ-Token": knowledgeTokenValue() ?? "" },
        });
        if (alive) {
          setState(health.ready ? "ready" : "error");
        }
      } catch {
        if (alive) {
          setState("error");
        }
      }
    };
    void poll();
    const timer = window.setInterval(poll, 30_000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [enabled]);
  return state;
}
