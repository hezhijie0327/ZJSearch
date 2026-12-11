// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { InstallAppButton, LanguageToggle, NavBar, ProgressBar, ThemeToggle, toast } from "@hezhijie0327/zjdesign";
import { Wordmark } from "@hezhijie0327/zjdesign/brand";
import { cookieThemeStorage } from "@hezhijie0327/zjdesign/hooks";
import { Footer as PackageFooter } from "@hezhijie0327/zjdesign/layout";
import { ICON_BTN, SCROLLBAR_NONE } from "@hezhijie0327/zjdesign/styles";
import { LibraryBig, SlidersHorizontal } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect } from "react";
import { Link } from "@/components/Link.tsx";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { fetchText } from "@/lib/http.ts";
import { type CatalogTag, themeLocaleTag, useLocale, useLocaleSetter, useT } from "@/lib/i18n/instance.ts";
import { useRouter } from "@/lib/router.tsx";

import type { GlobalData } from "@/lib/types.ts";

/** The toggle writes the simple_style cookie (the server renders the first
 *  paint from it); one adapter instance keeps useTheme's effect deps stable. */
const COOKIE_STORAGE = /* @__PURE__ */ cookieThemeStorage();

/** The UI-language cycle: the two shipped catalogs, alternating. Saving rides
 *  the preferences endpoint using SearXNG's LOCALE_NAMES keys ("en" /
 *  "zh-Hans-CN" — posting "zh-CN" gets rejected by preferences.py's choices). */
const LOCALE_CYCLE: CatalogTag[] = ["en", "zh-CN"];
const SERVER_LOCALE: Record<CatalogTag, string> = {
  en: "en",
  "zh-CN": "zh-Hans-CN",
};

function LanguageButton({ onLocale }: { onLocale: (tag: string) => void }) {
  const t = useT();
  const locale = useLocale();
  const current = themeLocaleTag(locale);
  const next = LOCALE_CYCLE[(LOCALE_CYCLE.indexOf(current) + 1) % LOCALE_CYCLE.length] ?? "en";
  return (
    <LanguageToggle
      label={t("interface_language")}
      onClick={() => {
        // instant flip (the catalogs are client-side); the preference rides
        // the preferences endpoint in the background — no reload
        onLocale(next);
        const fd = new FormData();
        fd.set("locale", SERVER_LOCALE[next]);
        void fetchText("/preferences", { body: fd, method: "POST", redirect: "follow" }).catch(() => {
          toast(t("save_failed"), "danger");
        });
      }}
    />
  );
}

/** The knowledge base opens as a slide-in panel like its header neighbours
    (about / stats / preferences): browsing the browser-local research
    memory must not throw the current page away.  The standalone page keeps
    existing for deep links. */
function KnowledgeButton({ globals }: { globals: GlobalData }) {
  const t = useT();
  const { openOverlay } = useOverlay();
  if (!globals.ai_search && !globals.ai_overview) {
    return null;
  }
  return (
    <button
      aria-label={t("knowledge_open")}
      className={ICON_BTN}
      onClick={() => {
        openOverlay("/zjsearch/knowledge", t("knowledge_open"));
      }}
      title={t("knowledge_open")}
      type="button"
    >
      <LibraryBig className="size-4.5" />
    </button>
  );
}

/** Right-side icon group: theme / language toggles (the family design) +
    conditional PWA install + knowledge / preferences (about & engine stats
    live inside the preferences panel to keep the top bar uncluttered). */
export function HeaderActions({ globals }: { globals: GlobalData }) {
  const t = useT();
  const onLocale = useLocaleSetter();
  const { openOverlay } = useOverlay();
  return (
    <div className="zjs-print-hide flex items-center gap-0.5 sm:gap-1">
      {/* project-specific items ride left of the shared family group
          (install -> theme -> language always anchors the right edge) */}
      <KnowledgeButton globals={globals} />
      <button
        aria-label={t("preferences")}
        className={ICON_BTN}
        onClick={() => {
          openOverlay("/preferences", t("preferences"));
        }}
        title={t("preferences")}
        type="button"
      >
        <SlidersHorizontal className="size-4.5" />
      </button>
      <InstallAppButton
        onOutcome={(outcome) => {
          if (outcome === "accepted") {
            toast(t("install_app_done"), "ok");
          }
        }}
      />
      <ThemeToggle order={["auto", "light", "dark", "black"]} storage={COOKIE_STORAGE} variant="dynamic" />
      <LanguageButton onLocale={onLocale} />
    </div>
  );
}

/** Standalone top bar used by full pages (preferences/stats/info/404): the
 *  family NavBar (ZJBlog's bar) — its centered max-w-7xl container keeps the
 *  brand/actions off the viewport edges; the app-bar class carries the
 *  safe-area lift. */
function TopNav({ globals }: { globals: GlobalData }) {
  return (
    <NavBar actions={<HeaderActions globals={globals} />}>
      <Link ariaLabel={globals.instance_name} className="shrink-0 select-none" href="/" title={globals.instance_name}>
        <Wordmark>{globals.instance_name}</Wordmark>
      </Link>
    </NavBar>
  );
}

function Footer() {
  return <PackageFooter />;
}

export function Shell({
  globals,
  children,
  variant = "page",
  hideTopNav = false,
  embedded = false,
}: {
  globals: GlobalData;
  children: ReactNode;
  variant?: "page" | "hero";
  /** results page renders the actions inside its own header */
  hideTopNav?: boolean;
  /** panel mode: page content only, no top bar / footer */
  embedded?: boolean;
}) {
  const { loading } = useRouter();
  const hero = variant === "hero";
  // hero shell owns scrolling: the document itself never scrolls (no iOS
  // rubber-band pushing the layout around); overflow lives in the shell's
  // inner container
  useEffect(() => {
    if (!hero) {
      return;
    }
    document.documentElement.classList.add("zjs-hero-lock");
    return () => {
      document.documentElement.classList.remove("zjs-hero-lock");
    };
  }, [hero]);
  if (embedded) {
    return (
      <div className="relative">
        {loading ? <ProgressBar /> : null}
        {children}
      </div>
    );
  }
  if (hero) {
    return (
      <div className="flex h-dvh flex-col overflow-hidden">
        {loading ? <ProgressBar /> : null}
        <TopNav globals={globals} />
        {/* app-shell scroll area: hidden scrollbar, contained overscroll; the
            footer rides inside so it scrolls away with overflowing content */}
        <div className={`flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain ${SCROLLBAR_NONE}`}>
          <div className="flex flex-1 flex-col justify-start pt-[clamp(1rem,20vh,calc(100dvh_-_28rem))] sm:pt-[clamp(1rem,30vh,calc(100dvh_-_28rem))]">
            {children}
          </div>
          <Footer />
        </div>
      </div>
    );
  }
  return (
    <div className="flex min-h-dvh flex-col">
      {loading ? <ProgressBar /> : null}
      {hideTopNav ? null : <TopNav globals={globals} />}
      <div className="flex flex-1 flex-col">{children}</div>
      <Footer />
    </div>
  );
}
