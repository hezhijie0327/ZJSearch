// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Tiny SPA router: page loads come from the server shell, every in-app
 * navigation fetches the target URL and swaps the page payload (page-data)
 * via pushState.  On network failures we fall back to a full page load.
 */

import { configureBrowserViewport } from "@hezhijie0327/zjdesign/ai";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { configureAuth } from "@/lib/auth.ts";
import { configureDecision } from "@/lib/decision.ts";
import { errorMessage, fetchJson } from "@/lib/http.ts";
import { translateFor } from "@/lib/i18n/instance.ts";
import { configureKnowledge } from "@/lib/kb/shared.ts";
import { extractBootPageData, extractPageData, parseEmbeddedPageData } from "@/lib/pageData.ts";
import { panelApiUrl } from "@/lib/panelApi.ts";
import { configureSchedule } from "@/lib/schedules.ts";
import { buildSearchUrl, type SearchParams, searchParamEntries, urlThemeOverride } from "@/lib/searchParams.ts";
import { configureShares } from "@/lib/shares.ts";
import {
  type AnyPageData,
  isErrorPageData,
  isPanelPageData,
  isPendingSearchData,
  isRedirectPageData,
} from "@/lib/types.ts";

export interface NavigateOptions {
  replace?: boolean;
  method?: "GET" | "POST";
  body?: FormData;
}

interface RouterContextValue {
  data: AnyPageData | null;
  loading: boolean;
  error: string | null;
  /** Navigate within the app; falls back to a full page load on failure. */
  navigate: (url: string, options?: NavigateOptions) => void;
  /** Convenience: navigate to /search with the given params. */
  search: (params: SearchParams, options?: NavigateOptions) => void;
  /** Re-fetch the current URL. */
  reload: () => void;
  href: string;
  /** The app has performed at least one in-app navigation.  Pages read it
   *  at mount to animate their entry: a direct visit (the server skeleton
   *  already painted) must not fade in over itself — that would blink. */
  spaNavigated: boolean;
  /** The drawer page a drawer-page address was opened with (knowledge /
   *  preferences / stats / info): these pages have no standalone design — the
   *  page under the drawer is the home page, and the address bar keeps the
   *  drawer URL (reload and bookmarks reopen it) until the drawer releases it. */
  panel: AnyPageData | null;
  /** The drawer closed on a router-opened panel: the home page already under
   *  it becomes the current page at `/` — no refetch, no remount. */
  releasePanel: () => void;
}

const RouterContext = createContext<RouterContextValue | null>(null);

function pageTitle(data: AnyPageData): string {
  const t = translateFor(data.globals.locale);
  const name = data.globals.instance_name;
  if (data.globals.page === "results" && "q" in data && data.q) {
    // a pasted research brief runs pages long — the tab/bookmark/print
    // title takes the first line, capped
    const firstLine = (data.q.split("\n", 1)[0] || data.q).trim();
    const q = firstLine.length > 80 ? `${firstLine.slice(0, 80).trimEnd()}…` : firstLine;
    return `${q} - ${name}`;
  }
  if (data.globals.page === "index") {
    return name;
  }
  if (data.globals.page === "ai_thread") {
    // the thread page names itself from the resumed research's title (a
    // thread payload carries only its id); never the brand duplicated
    return name;
  }
  const labels: Partial<Record<typeof data.globals.page, string>> = {
    preferences: t("preferences"),
    stats: t("engine_stats"),
    info: t("info"),
    knowledge: t("me_title"),
    404: t("page_not_found"),
  };
  return `${labels[data.globals.page] ?? name} - ${name}`;
}

export function RouterProvider({
  initialData,
  children,
}: {
  initialData: AnyPageData | null;
  children: React.ReactNode;
}) {
  // a drawer page's address (knowledge / preferences / stats / info)
  // resolves to HOME + the drawer: the payload rides `panel`, never the page
  // route — the home page is fetched under it, and the address bar keeps the
  // drawer URL (reload and bookmarks reopen it) until the drawer releases it
  const bootPanel = isPanelPageData(initialData) ? initialData : null;
  const [data, setData] = useState<AnyPageData | null>(bootPanel ? null : initialData);
  const [panel, setPanel] = useState<AnyPageData | null>(bootPanel);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // set at the first in-app navigation, never unset: the entry-fade gate
  // (a direct visit must not fade the server-painted skeleton over itself)
  const [spaNavigated, setSpaNavigated] = useState(false);
  const [href, setHref] = useState(() => window.location.href);
  const abortRef = useRef<AbortController | null>(null);
  const seqRef = useRef(0);
  // effective search method from the latest page payload (preference may
  // change at any time through the auto-saving preferences panel)
  const methodRef = useRef<"GET" | "POST">("GET");
  methodRef.current = data?.globals.method ?? methodRef.current;
  const dataRef = useRef(data);
  dataRef.current = data;
  const panelRef = useRef(panel);
  panelRef.current = panel;

  /** Fetch the home page for under an open drawer.  Shares `load`'s sequence
   *  and abort handles — a navigation away supersedes it.  The tab title is
   *  left alone while the drawer still owns the address. */
  const loadUnderlay = useCallback(async () => {
    const seq = seqRef.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError(null);
    try {
      const resp = await fetch("/", { signal: controller.signal, headers: { Accept: "text/html" } });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const home = extractPageData(await resp.text());
      if (seq !== seqRef.current) {
        return; // superseded by a newer navigation
      }
      setData(home);
      setLoading(false);
      if (!panelRef.current) {
        document.title = pageTitle(home); // the drawer closed while this was in flight
      }
    } catch (err) {
      if (controller.signal.aborted || seq !== seqRef.current) {
        return;
      }
      setError(errorMessage(err));
      setLoading(false);
    }
  }, []);

  /** A drawer page landed (boot or navigation): publish the payload to the
   *  drawer and load the home page under it.  Only the tab title follows — the
   *  history entry keeps the drawer URL until the drawer releases it. */
  const openDrawerPage = useCallback(
    (payload: AnyPageData) => {
      setPanel(payload);
      document.title = pageTitle(payload);
      window.scrollTo(0, 0);
      void loadUnderlay();
    },
    [loadUnderlay],
  );

  const load = useCallback(
    async (url: string, options: NavigateOptions = {}, historyMode: "push" | "replace" | "none" = "push") => {
      const seq = ++seqRef.current;
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);
      setError(null);

      // an API-backed drawer address (preferences / stats): the payload is
      // the /api/v1 document, not a rendered shell
      const panelApi = options.body ? null : panelApiUrl(url);
      if (panelApi) {
        try {
          const payload = await fetchJson<AnyPageData>(panelApi, { signal: controller.signal });
          if (seq !== seqRef.current) {
            return;
          }
          if (historyMode !== "none") {
            window.history.pushState(null, "", new URL(url, window.location.href).href);
          }
          setHref(new URL(url, window.location.href).href);
          openDrawerPage(payload);
        } catch (err) {
          if (!controller.signal.aborted && seq === seqRef.current) {
            setError(errorMessage(err));
            setLoading(false);
          }
        }
        return;
      }

      try {
        const resp = await fetch(url, {
          method: options.method ?? "GET",
          body: options.body,
          signal: controller.signal,
          headers: { Accept: "text/html" },
          redirect: "follow",
        });
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const finalUrl = new URL(resp.url, window.location.href).href;
        const pushHistory = () => {
          if (historyMode === "none" || historyPushed) {
            return;
          }
          historyPushed = true;
          // keep the payload out of the history state — the page data already
          // lives in React state and popstate re-fetches by URL, so storing
          // it here would only duplicate memory for every visited page
          window.history[historyMode === "replace" ? "replaceState" : "pushState"](null, "", finalUrl);
        };
        let historyPushed = false;
        let html = "";
        let pendingShown = false;

        // Streamed search responses arrive in TWO chunks: the early shell
        // carries a pending payload (boot-data) while the engines run, the
        // late chunk carries the real page-data.  Consume the body
        // incrementally and apply the pending payload the moment it is
        // complete -- a classic search then boots into the skeleton exactly
        // like the AI takeover instead of staring at the old page.
        const reader = resp.body?.getReader();
        if (reader) {
          const decoder = new TextDecoder();
          for (;;) {
            const { done, value } = await reader.read();
            if (done) {
              break;
            }
            html += decoder.decode(value, { stream: true });
            if (!pendingShown) {
              const boot = extractBootPageData(html);
              if (boot && boot.globals.page === "results") {
                pendingShown = true;
                pushHistory();
                setHref(finalUrl);
                setData(boot);
                setLoading(false);
                setSpaNavigated(true);
                document.title = pageTitle(boot);
                window.scrollTo(0, 0);
              }
            }
          }
          html += decoder.decode();
        } else {
          html = await resp.text();
        }

        const pageData = extractPageData(html);
        if (seq !== seqRef.current) {
          return; // superseded by a newer navigation
        }
        pushHistory();
        setHref(finalUrl);
        // a fetched stream can settle into a redirect / error payload the
        // same way a full page boot can (external bangs, mid-stream
        // serialization failures) — route them like the boot path does
        if (isRedirectPageData(pageData)) {
          window.location.replace(pageData.url);
          return;
        }
        if (isErrorPageData(pageData)) {
          // the server sanitizes the message (a serialization failure must
          // not publish its internals) -- an empty message falls back at
          // the render site (Pages), which owns the locale
          setError(pageData.message);
          setLoading(false);
          return;
        }
        // a drawer page never becomes the page route: the drawer takes its
        // payload and the home page loads under it (the history entry and the
        // tab title stay the drawer page's)
        if (isPanelPageData(pageData)) {
          openDrawerPage(pageData);
          return;
        }
        setPanel(null);
        setData(pageData);
        setLoading(false);
        setSpaNavigated(true);
        document.title = pageTitle(pageData);
        window.scrollTo(0, 0);
      } catch (err) {
        if (controller.signal.aborted || seq !== seqRef.current) {
          return;
        }
        // network/CORS failure (e.g. external-bang redirect): full page load
        if (err instanceof TypeError) {
          window.location.assign(url);
          return;
        }
        setError(errorMessage(err));
        setLoading(false);
      }
    },
    [openDrawerPage],
  );

  const navigate = useCallback(
    (url: string, options?: NavigateOptions) => {
      // POST mode: native pages only — the SPA must never pushState here,
      // a later popstate could not restore a search page from a query-less
      // URL; the browser's own history (and bfcache) takes over instead
      if (methodRef.current === "POST") {
        if (url !== window.location.href) {
          window.location.assign(url);
        }
        return;
      }
      if (url === window.location.href && !options?.body) {
        return;
      }
      void load(url, options, options?.replace ? "replace" : "push");
    },
    [load],
  );

  const search = useCallback(
    (params: SearchParams, options?: NavigateOptions) => {
      // an explicit `?theme=` link override rides along with every search
      const override = urlThemeOverride();
      const effective = override ? { ...params, theme: override } : params;
      // POST mode mirrors the upstream form flow: the query travels in the
      // request body so it never lands in the URL, the history or access
      // logs — a real form submission, exactly like the simple theme
      if (methodRef.current === "POST") {
        const form = document.createElement("form");
        form.method = "POST";
        form.action = "/search";
        form.hidden = true;
        for (const [key, value] of searchParamEntries(effective)) {
          const input = document.createElement("input");
          input.type = "hidden";
          input.name = key;
          input.value = value;
          form.append(input);
        }
        document.body.appendChild(form);
        form.submit();
        return;
      }
      navigate(buildSearchUrl(effective), options);
    },
    [navigate],
  );

  const reload = useCallback(() => {
    void load(window.location.href, {}, "none");
  }, [load]);

  /** The drawer closed on a router-opened panel: the home page already under
   *  it becomes the current page at `/` — only the address bar and the tab
   *  title follow, nothing refetches and nothing remounts. */
  const releasePanel = useCallback(() => {
    setPanel(null);
    const home = new URL("/", window.location.href).href;
    window.history.replaceState(null, "", home);
    setHref(home);
    if (dataRef.current) {
      document.title = pageTitle(dataRef.current);
    }
  }, []);

  // a direct visit to an API-backed drawer address: the shell payload is
  // the home page, the drawer comes from the pathname
  // a direct visit to an API-backed drawer address: the shell payload is
  // the home page, the drawer comes from the pathname.  Runs ONCE -- the
  // ref keeps a later shell refresh from re-opening a closed drawer.
  const bootDrawerChecked = useRef(false);
  useEffect(() => {
    if (bootDrawerChecked.current) {
      return;
    }
    bootDrawerChecked.current = true;
    if (initialData === null || isPanelPageData(initialData)) {
      return;
    }
    if (panelApiUrl(window.location.pathname)) {
      void load(window.location.href, {}, "none");
    }
  }, [initialData, load]);

  // the boot payload was a drawer page: the home page loads under the drawer
  useEffect(() => {
    if (bootPanel) {
      void loadUnderlay();
    }
  }, [bootPanel, loadUnderlay]);

  const hrefRef = useRef(href);
  hrefRef.current = href;

  useEffect(() => {
    const onPopState = () => {
      // ignore hash-only changes (image viewer open/close etc.)
      const stripHash = (value: string) => {
        const url = new URL(value);
        url.hash = "";
        return url.href;
      };
      if (stripHash(window.location.href) === stripHash(hrefRef.current)) {
        return;
      }
      void load(window.location.href, {}, "none");
    };
    window.addEventListener("popstate", onPopState);
    return () => {
      window.removeEventListener("popstate", onPopState);
      abortRef.current?.abort();
    };
  }, [load]);

  // Streamed search pages boot into a pending payload while the engines run;
  // the late chunk of the same HTTP response drops the real page-data into
  // the document and notifies the app. We consume the pushed payload — the
  // client must never re-fetch the query it is already waiting for.
  useEffect(() => {
    if (!isPendingSearchData(data)) {
      return;
    }
    const consume = () => {
      const parsed = parseEmbeddedPageData();
      if (!parsed) {
        return;
      }
      // payloads are single-use: drop what was read so a later pending
      // window can never re-apply a stale element as its own late chunk
      for (const el of document.querySelectorAll("#page-data")) {
        el.remove();
      }
      if (isRedirectPageData(parsed)) {
        window.location.replace(parsed.url);
        return;
      }
      if (isErrorPageData(parsed)) {
        setError(parsed.message);
        return;
      }
      // every landing payload re-configures the capability tokens; the
      // server store carries its own HMAC token now
      configureDecision(parsed.globals?.decision ? { token: parsed.globals.decision.tk } : null);
      const aiCapLanding = parsed.globals?.ai_search ?? parsed.globals?.ai_overview;
      const knowledgeCapLanding = (parsed.globals as { knowledge?: { tk?: string } } | undefined)?.knowledge;
      configureKnowledge({ aiToken: aiCapLanding?.tk, knowledgeToken: knowledgeCapLanding?.tk });
      configureSchedule((parsed.globals as { schedule?: { tk?: string; modes?: string[] } } | undefined)?.schedule);
      configureShares((parsed.globals as { share?: { tk?: string } } | undefined)?.share);
      configureAuth(
        (parsed.globals as { auth?: { mode: "anonymous" | "oidc"; authenticated: boolean } } | undefined)?.auth,
      );
      configureBrowserViewport(Number(aiCapLanding?.vw), Number(aiCapLanding?.vh));
      setData(parsed);
      setLoading(false);
      document.title = pageTitle(parsed);
    };
    (window as { __zjsPageData?: () => void }).__zjsPageData = consume;
    document.addEventListener("zjs:page-data", consume);
    // the late chunk may already sit in the DOM when the app finishes booting
    if (document.getElementById("page-data") !== null) {
      consume();
    }
    return () => {
      delete (window as { __zjsPageData?: unknown }).__zjsPageData;
      document.removeEventListener("zjs:page-data", consume);
    };
  }, [data]);

  return (
    <RouterContext.Provider
      value={{ data, loading, error, navigate, search, reload, href, spaNavigated, panel, releasePanel }}
    >
      {children}
    </RouterContext.Provider>
  );
}

export function useRouter(): RouterContextValue {
  const ctx = useContext(RouterContext);
  if (!ctx) {
    throw new Error("useRouter outside of RouterProvider");
  }
  return ctx;
}
