// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { LanguageToggle, ThemeToggle } from "@hezhijie0327/zjdesign";
import { cookieThemeStorage } from "@hezhijie0327/zjdesign/hooks";
import { ChartColumn, Info, LibraryBig, MonitorDown, SlidersHorizontal } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { BrandDot } from "@/components/Brand.tsx";
import { Link } from "@/components/Link.tsx";
import { siteConfig } from "@/config/site.ts";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { fetchText } from "@/lib/http.ts";
import { type CatalogTag, themeLocaleTag, useT } from "@/lib/i18n.ts";
import { canPromptInstall, onPwaInstallChange, promptInstall } from "@/lib/pwa.ts";
import { useRouter } from "@/lib/router.tsx";
import { ICON_BTN, SCROLLBAR_NONE } from "@/lib/styles.ts";
import { flashToast } from "@/lib/toast.ts";
import type { GlobalData } from "@/lib/types.ts";

/** The toggle writes the simple_style cookie (the server renders the first
 *  paint from it); one adapter instance keeps useTheme's effect deps stable. */
const COOKIE_STORAGE = /* @__PURE__ */ cookieThemeStorage();

/** The UI-language cycle: the two shipped catalogs, alternating. Saving rides
 *  the preferences endpoint (a partial POST only re-writes `locale`), then
 *  the page reloads so the server renders the new language. */
const LOCALE_CYCLE: CatalogTag[] = ["en", "zh-CN"];

function LanguageButton({ locale }: { locale: string }) {
  const t = useT();
  const current = themeLocaleTag(locale);
  const next = LOCALE_CYCLE[(LOCALE_CYCLE.indexOf(current) + 1) % LOCALE_CYCLE.length] ?? "en";
  return (
    <LanguageToggle
      label={t("interface_language")}
      onClick={() => {
        const fd = new FormData();
        fd.set("locale", next);
        void fetchText("/preferences", { body: fd, method: "POST", redirect: "follow" })
          .then(() => {
            window.location.reload();
          })
          .catch(() => {
            flashToast(t("save_failed"), { tone: "danger" });
          });
      }}
    />
  );
}

function ProgressBar({ active }: { active: boolean }) {
  if (!active) {
    return null;
  }
  // purely decorative: the search box spinner already announces loading
  return (
    <div aria-hidden="true" className="fixed inset-x-0 top-0 z-50 h-0.5 overflow-hidden">
      <div className="h-full w-full origin-left bg-accent-strong animate-progress" />
    </div>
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
    knowledge / about / stats / preferences opening as slide-in panels (URL
    unchanged). */
export function HeaderActions({ globals }: { globals: GlobalData }) {
  const t = useT();
  const { openOverlay } = useOverlay();
  const [installable, setInstallable] = useState(false);
  useEffect(() => {
    setInstallable(canPromptInstall());
    return onPwaInstallChange(() => {
      setInstallable(canPromptInstall());
    });
  }, []);
  const installApp = async () => {
    const outcome = await promptInstall();
    setInstallable(canPromptInstall());
    if (outcome === "accepted") {
      flashToast(t("install_app_done"), { tone: "ok" });
    }
  };
  return (
    <div className="zjs-print-hide flex items-center gap-0.5 sm:gap-1">
      <ThemeToggle
        labels={{
          auto: t("theme_style"),
          light: t("light"),
          dark: t("dark"),
          black: t("black"),
        }}
        order={["auto", "light", "dark", "black"]}
        storage={COOKIE_STORAGE}
        variant="dynamic"
      />
      <LanguageButton locale={globals.locale} />
      {installable ? (
        <button
          aria-label={t("install_app")}
          className={ICON_BTN}
          onClick={() => {
            void installApp();
          }}
          title={t("install_app")}
          type="button"
        >
          <MonitorDown className="size-4.5" />
        </button>
      ) : null}
      <KnowledgeButton globals={globals} />
      {globals.about_url ? (
        <button
          aria-label={t("about")}
          className={ICON_BTN}
          onClick={() => {
            openOverlay(globals.about_url, t("about"));
          }}
          title={t("about")}
          type="button"
        >
          <Info className="size-4.5" />
        </button>
      ) : null}
      {globals.enable_metrics ? (
        <button
          aria-label={t("engine_stats")}
          className={ICON_BTN}
          onClick={() => {
            openOverlay("/stats", t("engine_stats"));
          }}
          title={t("engine_stats")}
          type="button"
        >
          <ChartColumn className="size-4.5" />
        </button>
      ) : null}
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
    </div>
  );
}

/** Standalone top bar used by full pages (preferences/stats/info/404). */
function TopNav({ globals }: { globals: GlobalData }) {
  return (
    <nav className="zjs-appbar sticky top-0 z-50 flex h-14 items-center justify-between gap-3 border-b border-line/80 bg-bg/80 px-4 backdrop-blur-md sm:px-6">
      <Link ariaLabel={globals.instance_name} className="shrink-0 select-none" href="/" title={globals.instance_name}>
        <span className="font-serif text-xl font-semibold tracking-tight text-ink sm:text-2xl">
          {globals.instance_name}
          <BrandDot />
        </span>
      </Link>
      <HeaderActions globals={globals} />
    </nav>
  );
}

function Footer() {
  const year = new Date().getFullYear();
  return (
    <footer className="mx-auto w-full max-w-5xl px-4 pb-8 text-center text-xs text-ink-3 sm:px-6">
      <p className="leading-5">
        © {year} {siteConfig.copyright}
      </p>
    </footer>
  );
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
        <ProgressBar active={loading} />
        {children}
      </div>
    );
  }
  if (hero) {
    return (
      <div className="flex h-dvh flex-col overflow-hidden">
        <ProgressBar active={loading} />
        <TopNav globals={globals} />
        {/* app-shell scroll area: hidden scrollbar, contained overscroll; the
            footer rides inside so it scrolls away with overflowing content */}
        <div className={`flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain ${SCROLLBAR_NONE}`}>
          <div className="flex flex-1 flex-col justify-start pt-[20vh] sm:pt-[30vh]">{children}</div>
          <Footer />
        </div>
      </div>
    );
  }
  return (
    <div className="flex min-h-dvh flex-col">
      <ProgressBar active={loading} />
      {hideTopNav ? null : <TopNav globals={globals} />}
      <div className="flex flex-1 flex-col">{children}</div>
      <Footer />
    </div>
  );
}
