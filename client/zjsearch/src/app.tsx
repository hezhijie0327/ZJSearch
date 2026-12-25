// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { LocaleProvider, NotFound, ShortcutLayer, setDateFormatLocale, Toaster } from "@hezhijie0327/zjdesign";
import { Search } from "lucide-react";
import type { ReactNode } from "react";
import { Suspense, useEffect, useState } from "react";
import { BootActions, BootDocTitle, BootHero, BootProse, BootRunBody } from "@/components/BootGhosts.tsx";
import { Link } from "@/components/Link.tsx";
import { Shell } from "@/components/Shell.tsx";
import { AuthGate } from "@/features/auth/AuthGate.tsx";
import { OverlayProvider } from "@/features/overlay/OverlayProvider.tsx";
import { I18nContext, LocaleSetterContext, themeLocaleTag, useT } from "@/lib/i18n/instance.ts";
import { RouterProvider, useRouter } from "@/lib/router.tsx";
import type { ClientSettings } from "@/lib/settings.ts";
import { SettingsContext } from "@/lib/settings.ts";
import { cycleThemeStyle } from "@/lib/theme.ts";
import type { AnyPageData } from "@/lib/types.ts";
import {
  isAiDebugPageData,
  isAiThreadPageData,
  isMePageData,
  isPreferencesPageData,
  isSearchPageData,
  isSharePageData,
  isStatsPageData,
} from "@/lib/types.ts";
import { IndexPage } from "@/pages/IndexPage.tsx";
import {
  AiDebugPage,
  AiThreadPage,
  MePage,
  PreferencesPage,
  ResultsPage,
  SharePage,
  StatsPage,
} from "@/pages/lazyPages.ts";

function Pages() {
  const { data, error, panel } = useRouter();
  const t = useT();

  if (!data) {
    // an error here is terminal (the payload is gone); a payload-less boot
    // with no error still owes the user a shape, not a lone ellipsis.  A
    // drawer page's address resolves to home + the drawer: the home page is
    // still loading under it, so the ghost is the hero's
    return error ? (
      <div className="grid min-h-dvh place-items-center">
        {/* the server sanitizes the payload message (no internals to an
            anonymous client) -- an empty one falls back to the generic line */}
        <p className="text-sm text-ink-2">{error || t("stream_error")}</p>
      </div>
    ) : (
      <PageFallback brand={panel?.globals.instance_name} shape={panel ? "hero" : "doc"} />
    );
  }

  const globals = data.globals;

  if (isSearchPageData(data)) {
    // the chunk is pre-warmed on results boots (streamed shell inline import)
    // and by hero-search intent; the fallback only shows on a cold SPA nav
    return (
      <Suspense fallback={<PageFallback q={data.q} shape={data.globals.ai_mode === true ? "ai" : "classic"} />}>
        <ResultsPage data={data} />
      </Suspense>
    );
  }

  if (isAiThreadPageData(data)) {
    return (
      <Suspense fallback={<PageFallback brand={globals.instance_name} shape="thread" />}>
        {/* KEYED BY THREAD: a thread→thread navigation swaps the payload on
            the same component — without the key the takeover instance
            survives (its once-per-page resume ref never re-fires) and the
            reader stays on the OLD thread under the NEW url. The remount
            replays the resume the boot path runs. */}
        <AiThreadPage data={data} key={data.thread} />
      </Suspense>
    );
  }
  if (isSharePageData(data)) {
    return (
      <Suspense fallback={<PageFallback brand={globals.instance_name} shape="thread" />}>
        <SharePage data={data} key={data.share.token} />
      </Suspense>
    );
  }
  if (isAiDebugPageData(data)) {
    return (
      <Suspense fallback={<PageFallback brand={globals.instance_name} shape="doc" />}>
        <AiDebugPage data={data} />
      </Suspense>
    );
  }
  switch (globals.page) {
    case "index":
      return <IndexPage data={data} />;
    default:
      // no top nav on the 404 shell: its links (engine stats, info, instance
      // URLs) are instance details a prober shouldn't get served for free
      return (
        <Shell globals={globals} hideTopNav>
          <main className="flex flex-1 flex-col">
            <NotFound actionLabel={t("back_to_search")} description={t("page_not_found")} linkComponent={Link} />
          </main>
        </Shell>
      );
  }
}

/** The lazy pages' load ghost: the lazy chunks (results / preferences /
    stats / info / thread / knowledge) render NOTHING around them -- Shell
    included -- so a cold chunk fetch used to read as a blank viewport with
    a spinner.  Each page family now boots into ITS OWN shape, mirroring
    skeleton.html's boot shapes one-to-one (the geometry lives in boot.css's
    `.zjs-boot*` family — server shell and this ghost share it, so the
    static skeleton → ghost → real page chain never changes shape).
    Generic markup only: no page chunk is pulled into the eager graph. */
function PageFallback({
  brand,
  q,
  shape,
}: {
  /** the instance name renders as the real brand text when known */
  brand?: string;
  shape: "classic" | "ai" | "thread" | "doc" | "hero";
  /** the search shapes show the real query in the header pill */
  q?: string;
}) {
  const brandMark = brand ? (
    <span className="zjs-boot-brand">
      {brand}
      <span>.</span>
    </span>
  ) : (
    <span className="zjs-skeleton zjs-boot-brand-bar" />
  );
  let body: ReactNode;
  if (shape === "ai" || shape === "thread") {
    body = <BootRunBody title={shape === "ai" ? q : undefined} />;
  } else if (shape === "hero") {
    body = <BootHero />;
  } else if (shape === "doc") {
    body = (
      <>
        <BootDocTitle />
        <BootProse />
      </>
    );
  } else {
    // classic: the query pill heads the results column (the header keeps
    // brand + actions), then tabs / filters / the text-card stack / the
    // width-only rail
    body = (
      <div className="zjs-boot-body">
        <div className="zjs-boot-main">
          <div aria-hidden="true" className="zjs-boot-q">
            <span className="zjs-boot-q-text">{q}</span>
            <span aria-hidden="true" className="zjs-boot-submit">
              <Search aria-hidden="true" className="size-4.5" />
            </span>
          </div>
          <div aria-hidden="true" className="zjs-boot-tabs">
            <span className="zjs-skeleton zjs-boot-tab is-selected" />
            {Array.from({ length: 6 }, (_, i) => (
              <span className="zjs-skeleton zjs-boot-tab" key={i} />
            ))}
          </div>
          <div aria-hidden="true" className="zjs-boot-filters">
            <span className="zjs-skeleton zjs-boot-filter" />
            <span className="zjs-skeleton zjs-boot-filter" />
            <span className="zjs-skeleton zjs-boot-filter" />
          </div>
          {/* the real page inserts the meta row (found N / elapsed / AI
              overview) and the related-suggestions strip between the
              filters and the first card — the ghosts keep it shift-free */}
          <div aria-hidden="true" className="zjs-boot-meta">
            <span className="zjs-skeleton zjs-boot-meta-item" />
            <span className="zjs-skeleton zjs-boot-meta-item is-w2" />
            <span className="zjs-skeleton zjs-boot-meta-item is-w2" />
          </div>
          <div aria-hidden="true" className="zjs-boot-sugg">
            <span className="zjs-skeleton zjs-boot-sugg-chip" />
            <span className="zjs-skeleton zjs-boot-sugg-chip is-w2" />
            <span className="zjs-skeleton zjs-boot-sugg-chip is-w3" />
            <span className="zjs-skeleton zjs-boot-sugg-chip is-w4" />
          </div>
          <div aria-hidden="true" className="zjs-boot-cards">
            {[0, 1, 2, 3, 4].map((i) => (
              <div className="zjs-boot-card" key={i}>
                <span className="zjs-skeleton zjs-boot-w40" />
                <span className="zjs-skeleton zjs-boot-title" />
                <span className="zjs-skeleton zjs-boot-line" />
                <span className="zjs-skeleton zjs-boot-line2" />
                <span className="zjs-skeleton zjs-boot-pill" />
              </div>
            ))}
          </div>
        </div>
        <div aria-hidden="true" className="zjs-boot-side" />
      </div>
    );
  }
  return (
    <div aria-busy="true" className={`zjs-boot is-${shape}`}>
      {shape === "classic" || shape === "ai" ? (
        <>
          <div className="zjs-boot-top">
            {brandMark}
            <BootActions />
          </div>
          <div className="zjs-boot-shell">{body}</div>
        </>
      ) : (
        <>
          <div aria-hidden="true" className="zjs-boot-nav">
            {brandMark}
            <BootActions />
          </div>
          <div className="zjs-boot-shell">{body}</div>
        </>
      )}
    </div>
  );
}

/** Which payloads open as a drawer panel — the ONLY shell these pages have
    (a drawer page's address resolves to home + the drawer, see the router).
    Panel chrome and plumbing live in features/overlay; the page selection
    stays here where the routing lives. Returns null for non-panel-able
    pages. */
function renderOverlayPanel(data: AnyPageData) {
  if (isPreferencesPageData(data)) {
    return <PreferencesPage data={data} />;
  }
  if (isStatsPageData(data)) {
    return <StatsPage data={data} />;
  }
  if (isMePageData(data)) {
    return <MePage />;
  }
  return null;
}

/** Site-wide keyboard layer (family ShortcutLayer): T cycles the theme (the
 *  frontend localStorage "zj-theme" contract, ignoring server simple_style),
 *  / focuses the query box (any page's
 *  SearchBox surface), ? opens the built-in shortcut help sheet. */
function SiteShortcuts() {
  const t = useT();
  return (
    <ShortcutLayer
      entries={[
        { key: "t", label: t("shortcuts_theme"), onFire: cycleThemeStyle },
        {
          key: "/",
          label: t("shortcuts_search"),
          onFire: () => {
            const root = document.querySelector<HTMLElement>("[data-zjs-search-input]");
            (root?.querySelector<HTMLElement>('[contenteditable="true"]') ?? root)?.focus();
          },
        },
      ]}
      helpKey={null}
    />
  );
}

export function App({ initialData, settings }: { initialData: AnyPageData | null; settings: ClientSettings }) {
  // the UI locale lives in CLIENT state: the toggle flips it instantly (the
  // catalogs are client-side) and persists through the preferences endpoint
  // in the background — no reload. Server-rendered strings inside page_data
  // (category labels, engine descriptions) keep their rendered language
  // until the page re-fetches them.
  const [locale, setLocale] = useState(initialData?.globals.locale ?? "en");
  // the dates speak the UI's language (formatDate's formatters rebuild
  // once per change)
  useEffect(() => {
    setDateFormatLocale(themeLocaleTag(locale));
  }, [locale]);
  return (
    <LocaleProvider locale={themeLocaleTag(locale)} syncDocumentLang={false}>
      <LocaleSetterContext.Provider value={setLocale}>
        <SettingsContext.Provider value={settings}>
          <I18nContext.Provider value={locale}>
            <RouterProvider initialData={initialData}>
              <AuthGate brand={initialData?.globals.instance_name ?? "ZJSearch"} />
              <OverlayProvider panels={{ renderPage: renderOverlayPanel }}>
                <Pages />
              </OverlayProvider>
              <Toaster />
              <SiteShortcuts />
            </RouterProvider>
          </I18nContext.Provider>
        </SettingsContext.Provider>
      </LocaleSetterContext.Provider>
    </LocaleProvider>
  );
}
