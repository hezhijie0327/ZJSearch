// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The app-owned AI transport: ZJDesign's AI surfaces render and
    orchestrate; every endpoint, token and fetch stays here (the package
    knows no route).  Registered once at boot; the token getter is read at
    call time so SPA landings pick up the fresh page-data capability. */

import { type BrowserInputFrame, configureAiTransport } from "@hezhijie0327/zjdesign/ai";
import { fetchJson } from "@/lib/http.ts";
import { aiTokenValue } from "@/lib/kb/shared.ts";

export function installAiTransport(): void {
  configureAiTransport({
    fetchFavicon: async (host) => {
      try {
        const out = await fetchJson<{ favicon?: string }>("/api/v1/favicon", {
          body: JSON.stringify({ host, tk: aiTokenValue() }),
          headers: { "Content-type": "application/json" },
          method: "POST",
        });
        return String(out.favicon ?? "");
      } catch {
        return "";
      }
    },
    sendBrowserInput: async (payload) => {
      try {
        const out = await fetchJson<{ ok?: boolean; frame?: BrowserInputFrame }>("/api/v1/browser", {
          body: JSON.stringify({ tk: aiTokenValue() ?? "", ...payload }),
          headers: { "Content-Type": "application/json" },
          method: "POST",
        });
        return out.frame ?? null;
      } catch {
        return null;
      }
    },
  });
}
