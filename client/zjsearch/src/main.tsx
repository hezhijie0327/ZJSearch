// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { createRoot } from "react-dom/client";
import { App } from "@/app.tsx";
import "@/lib/kb/debug.ts";
import { configureBrowserViewport } from "@hezhijie0327/zjdesign/ai";
import { installAiTransport } from "@/lib/aiTransport.ts";
import { configureAuth } from "@/lib/auth.ts";
import { configureDecision } from "@/lib/decision.ts";
import { configureKnowledge } from "@/lib/kb/shared.ts";
import { extractPageData, parseBootData, parseClientSettings, parseEmbeddedPageData } from "@/lib/pageData.ts";
import { configureSchedule } from "@/lib/schedules.ts";
import { configureShares } from "@/lib/shares.ts";
import { watchSystemTheme } from "@/lib/theme.ts";
import { type AnyPageData, isErrorPageData, isPendingSearchData, isRedirectPageData } from "@/lib/types.ts";
import "./styles/global.css";

// The preferences hash is a ONE-SHOT apply: the server consumed it on THIS
// request (the share / restore semantics), but `GET /preferences?preferences=`
// writes the decoded engine set straight into the cookies -- a URL left in
// the address bar, a restored tab or a bookmarked share link would replay a
// stale engine table back into the cookies on every reload.  Strip the
// parameter from the address bar the moment the app owns the document; the
// request semantics are untouched, only the replay dies.
if (new URLSearchParams(window.location.search).has("preferences")) {
  const url = new URL(window.location.href);
  url.searchParams.delete("preferences");
  url.searchParams.delete("preferences_preview_only");
  window.history.replaceState(null, "", url.pathname + url.search + url.hash);
}

/**
 * Prod: parse the payload embedded by the server shell — #page-data for
 * finished documents, #boot-data for streamed search pages (engines still
 * running, the real payload is pushed later through #page-data).
 * Dev (vite dev server): fetch it through the dev proxy.
 */
async function bootData(): Promise<AnyPageData | null> {
  const embedded = parseEmbeddedPageData() ?? parseBootData();
  if (embedded) {
    return embedded;
  }
  if (import.meta.env.DEV) {
    try {
      const resp = await fetch(window.location.href, { headers: { Accept: "text/html" } });
      return extractPageData(await resp.text());
    } catch {
      return null;
    }
  }
  return null;
}

/** Minimal error screen for the streamed search page: the HTTP status was
    already out when the engines failed, so the failure arrives as a boot
    payload (never rendered inside the router). */
function renderBootError(container: HTMLElement, message: string, instanceName: string): void {
  const box = document.createElement("div");
  box.className = "zjs-boot-error";
  const p = document.createElement("p");
  p.textContent = message;
  const a = document.createElement("a");
  a.href = "/";
  a.textContent = instanceName;
  box.append(p, a);
  container.append(box);
}

async function bootstrap(): Promise<void> {
  const container = document.getElementById("app");
  if (!container) {
    return;
  }
  watchSystemTheme();
  const initialData = await bootData();

  // the knowledge store is server-side now: its page-data capability is a
  // plain HMAC token; the embedding model/dimensions live in the server's
  // settings (the client no longer embeds anything)
  const knowledgeCap = (initialData?.globals as { knowledge?: { tk?: string } } | undefined)?.knowledge;
  // the SystemOne judgment capability (absent = the browser's decisions lens is off)
  const decisionCap = initialData?.globals.decision;
  configureDecision(decisionCap ? { token: decisionCap.tk } : null);
  const aiCap = initialData?.globals.ai_search ?? initialData?.globals.ai_overview;
  configureKnowledge({ aiToken: aiCap?.tk, knowledgeToken: knowledgeCap?.tk });
  configureSchedule((initialData?.globals as { schedule?: { tk?: string; modes?: string[] } } | undefined)?.schedule);
  configureShares((initialData?.globals as { share?: { tk?: string } } | undefined)?.share);
  configureAuth(
    (initialData?.globals as { auth?: { mode: "anonymous" | "oidc"; authenticated: boolean } } | undefined)?.auth,
  );
  configureBrowserViewport(Number(aiCap?.vw), Number(aiCap?.vh));
  // boot payloads of the streamed search page: handled before the app takes
  // over (the static boot skeleton is still on screen until this point)
  if (initialData && isRedirectPageData(initialData)) {
    window.location.replace(initialData.url);
    return;
  }
  if (initialData && isErrorPageData(initialData)) {
    renderBootError(
      // the server sanitizes the message (no internals to an anonymous
      // client): an empty one falls back to the generic line
      container,
      initialData.message || "This page failed to load.",
      initialData.globals.instance_name,
    );
    return;
  }
  // results boot: pull the (stream-pre-warmed) results chunk before React
  // takes over — the static boot skeleton stays on screen and the first
  // commit already renders the real pending state, keeping the three-way
  // swap static → pending → results gapless
  if (initialData?.globals.page === "results") {
    await import("@/pages/ResultsPage.tsx");
  }
  // A non-pending boot already consumed the document's #page-data payload
  // (a fast stream may have settled before the module even ran) — drop the
  // script so no later pending window (an SPA search's boot payload
  // applying) can mistake this STALE element for its own late chunk and
  // re-apply the boot page over the fresh navigation. A pending boot keeps
  // the element: the streaming late chunk completes it.
  if (initialData && !isPendingSearchData(initialData)) {
    document.getElementById("page-data")?.remove();
  }
  const settings = parseClientSettings();
  createRoot(container).render(<App initialData={initialData} settings={settings} />);
}

installAiTransport();

void bootstrap();

/* PWA: the pass-through service worker (offline fallback for navigations,
   cache-free by design) makes the manifest installable.  Registered after
   load -- it never gates the boot. */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    void navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
