// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Slide-in overlay panel: Knowledge / Preferences / Stats / About open as a
 * right-side drawer on top of the current page — these pages have NO
 * standalone design, the drawer is their one shell.  Opened from the header
 * the URL stays unchanged (search state kept); opened by its own address the
 * router hands the payload over (`router.panel`) and the drawer owns the
 * address bar until it closes.  The panel fetches the target URL; which page
 * component renders which payload is decided by the `renderPage` callback the
 * app injects — this module only knows the panel chrome and the data
 * plumbing, never the pages themselves.
 */

import { Drawer } from "@hezhijie0327/zjdesign";
import { isModifiedClick } from "@hezhijie0327/zjdesign/ai";
import { useDialogFocus, useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { PageNavDock } from "@hezhijie0327/zjdesign/layout";
import {
  createContext,
  type ReactNode,
  Suspense,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  BootDocTitle,
  BootPrefsRows,
  BootProse,
  BootRowsCard,
  BootSearchCard,
  BootStatsTable,
  BootTabCard,
  BootTagGraph,
} from "@/components/BootGhosts.tsx";
import { errorMessage, fetchJson, fetchText } from "@/lib/http.ts";
import { type Translate, useT } from "@/lib/i18n/instance.ts";
import { extractPageData } from "@/lib/pageData.ts";
import { panelApiUrl } from "@/lib/panelApi.ts";
import { useRouter } from "@/lib/router.tsx";
import { scheduleAvailable } from "@/lib/schedules.ts";

import type { AnyPageData } from "@/lib/types.ts";
import { isMePageData, isPreferencesPageData, isStatsPageData } from "@/lib/types.ts";

/** Panels the app can render inside the drawer. Returning null means "this
    payload is not panel-able" and shows the fallback with an escape link. */
interface OverlayPanels {
  renderPage: (data: AnyPageData) => ReactNode;
}

interface OverlayState {
  url: string;
  title: string;
  /** "document" panels fetch plain text (LICENSE.txt); "page" panels fetch page-data */
  mode: "page" | "document";
  data: AnyPageData | null;
  text: string | null;
  loading: boolean;
  error: string | null;
}

interface OverlayContextValue {
  openOverlay: (url: string, title: string) => void;
  /** open a plain-text document (LICENSE.txt ...) rendered inside the panel */
  openDocument: (title: string, url: string) => void;
  closeOverlay: () => void;
}

const OverlayContext = createContext<OverlayContextValue | null>(null);

export function useOverlay(): OverlayContextValue {
  const ctx = useContext(OverlayContext);
  if (!ctx) {
    throw new Error("useOverlay outside of OverlayProvider");
  }
  return ctx;
}

export function OverlayProvider({ panels, children }: { panels: OverlayPanels; children: ReactNode }) {
  const { panel, releasePanel } = useRouter();
  const t = useT();
  const [state, setState] = useState<OverlayState | null>(null);
  // the drawer opened by its own address owns the address bar: closing it
  // hands the page under it the `/` address (router.releasePanel)
  const ownsAddress = useRef(false);
  // the drawer plays its slide-out/fade-out window after closeOverlay; the
  // last state is kept so the panel still has content to fade
  const { render: renderDrawer, closing: drawerClosing } = useExitPresence(state !== null, 260);
  const lastState = useRef<OverlayState | null>(null);
  if (state) {
    lastState.current = state;
  }
  const view = state ?? lastState.current;
  // the drawer element is rendered by this always-mounted provider: pass the
  // open flag so the focus effect runs when the dialog actually appears —
  // and returns to the trigger the moment closing starts, not at unmount
  const dialogRef = useDialogFocus<HTMLDivElement>(state !== null);

  const closeOverlay = useCallback(() => {
    if (ownsAddress.current) {
      ownsAddress.current = false;
      releasePanel();
    }
    setState(null);
  }, [releasePanel]);

  // the router hands over a drawer page's payload (the address bar names
  // it): it boots straight into the drawer, no refetch.  When the router
  // withdraws it — the drawer released the address, or the page navigated
  // away from under it (back / forward) — the drawer goes with it.
  useEffect(() => {
    if (panel) {
      ownsAddress.current = true;
      setState({
        url: window.location.href,
        title: panelTitle(t, panel),
        mode: "page",
        data: panel,
        text: null,
        loading: false,
        error: null,
      });
      return;
    }
    if (ownsAddress.current) {
      ownsAddress.current = false;
      setState(null);
    }
  }, [panel, t]);

  const openOverlay = useCallback((url: string, title: string) => {
    setState({ url, title, mode: "page", data: null, text: null, loading: true, error: null });
  }, []);

  const openDocument = useCallback((title: string, url: string) => {
    setState({ url, title, mode: "document", data: null, text: null, loading: true, error: null });
  }, []);

  // navigate the panel to another URL, keeping it open
  const openPanel = useCallback((url: string, title: string) => {
    setState((prev) => ({
      url,
      title: title || prev?.title || "",
      mode: "page",
      data: null,
      text: null,
      loading: true,
      error: null,
    }));
  }, []);

  // fetch the payload when a panel is requested
  useEffect(() => {
    if (!state?.loading) {
      return;
    }
    const controller = new AbortController();
    const isDocument = state.mode === "document";
    const api = isDocument ? null : panelApiUrl(state.url);
    if (api) {
      // an API-backed drawer: the payload IS the JSON document
      void fetchJson<AnyPageData>(api, { signal: controller.signal })
        .then((data) => {
          setState((prev) => (prev && prev.url === state.url ? { ...prev, data, loading: false } : prev));
        })
        .catch((err) => {
          if (!controller.signal.aborted) {
            setState((prev) =>
              prev && prev.url === state.url ? { ...prev, loading: false, error: errorMessage(err) } : prev,
            );
          }
        });
      return () => {
        controller.abort();
      };
    }
    void fetchText(state.url, {
      headers: { Accept: isDocument ? "text/plain" : "text/html" },
      signal: controller.signal,
    })
      .then(async (body) => {
        if (isDocument) {
          setState((prev) => (prev && prev.url === state.url ? { ...prev, text: body, loading: false } : prev));
          return;
        }
        const data = extractPageData(body);
        setState((prev) => (prev && prev.url === state.url ? { ...prev, data, loading: false } : prev));
      })
      .catch((err) => {
        if (controller.signal.aborted) {
          return;
        }
        // not an app page (e.g. a static file) — fall back to a full load
        if (!isDocument && String(err).includes("page-data missing")) {
          window.location.assign(state.url);
          return;
        }
        setState((prev) =>
          prev && prev.url === state.url ? { ...prev, loading: false, error: errorMessage(err) } : prev,
        );
      });
    return () => {
      controller.abort();
    };
  }, [state]);

  const onKeyDown = useCallback(
    (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape") {
        return;
      }
      // a nested dialog (the knowledge panel's inspector / admin / confirm)
      // owns this Escape: useDialogFocus parked the focus inside it, its own
      // handler closes it and the drawer stays
      const active = document.activeElement;
      if (active instanceof Element) {
        const owner = active.closest('[role="dialog"]');
        if (owner && owner !== dialogRef.current) {
          return;
        }
      }
      // a nested dialog in its EXIT window (inert, focus already handed
      // back) still owns the next Escape -- closing the drawer here would
      // tear it down around the exiting confirm
      if (document.querySelector('[role="dialog"][inert]')) {
        return;
      }
      // the ONE close path: Escape must release an address-owned drawer
      // exactly like the X / backdrop do (closeOverlay -> releasePanel)
      closeOverlay();
    },
    [dialogRef, closeOverlay],
  );

  useEffect(() => {
    if (!state) {
      return;
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [state, onKeyDown]);

  // stable context value: the callbacks are useCallback'd, and without the
  // useMemo every open/close would re-render every useOverlay() consumer
  // (Shell header actions, footer, DebugPanels) even while idle
  const contextValue = useMemo(
    () => ({ openOverlay, openDocument, closeOverlay }),
    [openOverlay, openDocument, closeOverlay],
  );

  return (
    <OverlayContext.Provider value={contextValue}>
      {children}
      {renderDrawer && view ? (
        <Drawer
          closeLabel={t("close")}
          closing={drawerClosing}
          label={view.title}
          onClose={closeOverlay}
          ref={dialogRef}
          title={view.title}
        >
          <div
            onClickCapture={(event) => {
              const anchor = (event.target as HTMLElement).closest("a");
              const href = anchor?.getAttribute("href");
              if (
                !anchor ||
                !href?.startsWith("/") ||
                anchor.target === "_blank" ||
                anchor.hasAttribute("download") ||
                // /static/ holds files (LICENSE.txt...), not SPA pages
                href.startsWith("/static/") ||
                isModifiedClick(event)
              ) {
                return;
              }
              event.preventDefault();
              event.stopPropagation();
              openPanel(href, view.title);
            }}
          >
            {view.loading ? (
              <PanelSkeleton shape={panelShapeOfUrl(view.url)} />
            ) : view.error ? (
              <p className="p-6 text-sm text-danger">{view.error}</p>
            ) : view.mode === "document" ? (
              <article className="px-5 pb-8">
                <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-ink-2">
                  {view.text}
                </pre>
              </article>
            ) : view.data ? (
              <Suspense fallback={<PanelSkeleton shape={panelShapeOfData(view.data)} />}>
                {panels.renderPage(view.data) ?? <PanelFallback />}
              </Suspense>
            ) : null}
          </div>
          {/* one unified TOC + top/bottom capsule per open drawer: docks inside
              the panel and follows the drawer's own scroll container */}
          <PageNavDock />
        </Drawer>
      ) : null}
    </OverlayContext.Provider>
  );
}

/** A router-handed drawer page has no opener to name it: the tab title's own
    label does (the router's pageTitle vocabulary). */
function panelTitle(t: Translate, data: AnyPageData): string {
  switch (data.globals.page) {
    case "info":
      return t("info");
    case "preferences":
      return t("preferences");
    case "stats":
      return t("engine_stats");
    default:
      return t("me_title");
  }
}

/** The overlay panels' load ghost — one shape per panel family, drawn from
    the boot-ghost blocks (boot.css's `.zjs-boot*` family): preferences =
    segment tabs + setting rows, stats = the engine table, knowledge = tabs +
    search + directory rows, info = the reading column.  The drawer chrome
    carries the title, so these bodies start at the panels' own content.
    The fetch's shape comes from the URL (the payload is not there yet); the
    chunk-load fallback reads it off the payload. */
type PanelShape = "prefs" | "stats" | "doc" | "knowledge";

function panelShapeOfUrl(url: string): PanelShape {
  if (url.includes("/preferences")) {
    return "prefs";
  }
  if (url.includes("/stats")) {
    return "stats";
  }
  if (url.includes("/knowledge")) {
    return "knowledge";
  }
  return "doc";
}

function panelShapeOfData(data: AnyPageData): PanelShape {
  if (isPreferencesPageData(data)) {
    return "prefs";
  }
  if (isStatsPageData(data)) {
    return "stats";
  }
  if (isMePageData(data)) {
    return "knowledge";
  }
  return "doc";
}

const PanelSkeleton = ({ shape }: { shape: PanelShape }) => (
  // Drawer body already supplies px-5 pt-4; mirror each loaded page's own
  // inner padding (Preferences/MePage/StatsPage px-4 sm:px-6, MePage pt-2)
  // instead of a blanket p-6 so the ghost sits on the real coordinates
  <div
    aria-busy="true"
    className={`px-4 sm:px-6 ${
      shape === "prefs" ? "pb-20" : shape === "knowledge" ? "pb-8 pt-2" : shape === "stats" ? "pb-16" : "pb-8"
    }`}
  >
    {shape === "prefs" ? (
      <>
        <div className="mb-6">
          <BootTabCard tabs={5} />
        </div>
        <BootPrefsRows />
      </>
    ) : shape === "stats" ? (
      <BootStatsTable />
    ) : shape === "knowledge" ? (
      <>
        <BootTabCard
          className={scheduleAvailable() ? "is-knowledge" : "is-knowledge-5"}
          tabs={scheduleAvailable() ? 6 : 5}
        />
        <BootSearchCard />
        <div aria-hidden="true" className="zjs-boot-k-filters">
          <span className="zjs-skeleton zjs-boot-k-filter" />
        </div>
        {/* MePage's run tabpanel (mt-5) -> space-y-5 stack of TagGraphCard
            then ThreadRows (eyebrow band + KNOWLEDGE_ROW cards) */}
        <div className="mt-5 space-y-5">
          <BootTagGraph />
          <div>
            <div aria-hidden="true" className="zjs-boot-k-eyebrow">
              <span className="zjs-skeleton zjs-boot-k-eyebrow-bar" />
            </div>
            <BootRowsCard />
          </div>
        </div>
      </>
    ) : (
      <>
        <BootDocTitle />
        <BootProse />
      </>
    )}
  </div>
);

function PanelFallback() {
  const t = useT();
  return (
    <p className="p-6 text-sm text-ink-2">
      {t("panel_unavailable")}{" "}
      {/* a BUTTON doing a full load: the scroll container's click-capture
          would loop a "/" anchor into openPanel -> renderPage null ->
          this fallback again */}
      <button
        className="text-accent underline decoration-1 underline-offset-4"
        onClick={() => {
          window.location.assign("/");
        }}
        type="button"
      >
        {t("open_here")}
      </button>
      .
    </p>
  );
}
