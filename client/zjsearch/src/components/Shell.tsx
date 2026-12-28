// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import {
  IconButton,
  InstallAppButton,
  LanguageToggle,
  NavBar,
  ProgressBar,
  ThemeToggle,
  toast,
} from "@hezhijie0327/zjdesign";
import { Wordmark } from "@hezhijie0327/zjdesign/brand";
import { Footer as PackageFooter, PageNavDock, PageNavProvider } from "@hezhijie0327/zjdesign/layout";
import { SCROLLBAR_NONE } from "@hezhijie0327/zjdesign/styles";
import { Settings, UserRound } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect } from "react";
import { Link } from "@/components/Link.tsx";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { requestSignIn } from "@/lib/auth.ts";
import { apiPath, fetchJson } from "@/lib/http.ts";
import { type CatalogTag, themeLocaleTag, useLocale, useLocaleSetter, useT } from "@/lib/i18n/instance.ts";
import { useRouter } from "@/lib/router.tsx";
import type { GlobalData } from "@/lib/types.ts";
import { useKnowledgeHealth } from "@/lib/useKnowledgeHealth.ts";

/** The UI-language cycle: the two shipped catalogs, alternating.  The
 *  choice is the account's `ui_locale` (the server resolves the default
 *  from the BROWSER, never from the deployment settings). */
const LOCALE_CYCLE: CatalogTag[] = ["en", "zh-CN"];

function LanguageButton({ onLocale }: { onLocale: (tag: string) => void }) {
  const t = useT();
  const locale = useLocale();
  const current = themeLocaleTag(locale);
  const next = LOCALE_CYCLE[(LOCALE_CYCLE.indexOf(current) + 1) % LOCALE_CYCLE.length] ?? "en";
  return (
    <LanguageToggle
      label={t("interface_language")}
      onClick={() => {
        // instant flip (the catalogs are client-side); the choice rides
        // the preferences document in the background — no reload
        onLocale(next);
        void fetchJson(apiPath("/preferences"), {
          body: JSON.stringify({ ui_locale: next }),
          headers: { "Content-Type": "application/json" },
          method: "PATCH",
        }).catch(() => {
          toast(t("save_failed"), "danger");
        });
      }}
    />
  );
}

/** The knowledge base opens as a slide-in panel like its header neighbours
    (about / stats / preferences): browsing the server research
    memory must not throw the current page away.  Its address resolves to
    the home page with the drawer open — the panel has no standalone page. */
function KnowledgeButton({ globals }: { globals: GlobalData }) {
  const t = useT();
  const { openOverlay } = useOverlay();
  const auth = (globals as { auth?: { mode: "anonymous" | "oidc"; authenticated: boolean } } | undefined)?.auth;
  // the server store's state on THIS button's surface: a danger dot when
  // the knowledge API is unreachable (the drawer carries the details).
  // THE CAPABILITY GATE: no store capability (zjsearch.store off) hides
  // the entry outright — a button that opens a dead panel teaches
  // nothing; configured-but-failing keeps it visible with the dot.
  // (the knowledge payload rides the page-data globals outside the
  // packaged GlobalData type — the same local cast main.tsx uses)
  const knowledgeCap = (globals as { knowledge?: unknown } | undefined)?.knowledge;
  const health = useKnowledgeHealth(Boolean(knowledgeCap));
  if ((!globals.ai_search && !globals.ai_overview) || !knowledgeCap) {
    return null;
  }
  const failed = health === "error";
  const title = failed ? `${t("me_open")} · ${t("me_unavailable")}` : t("me_open");
  return (
    <IconButton
      dot={failed ? "danger" : undefined}
      label={t("me_open")}
      onClick={() => {
        if (auth?.mode === "oidc" && !auth.authenticated) {
          // the unauthenticated caller gets the sign-in dialog, not an
          // empty drawer behind a wall of 401s
          requestSignIn();
          return;
        }
        openOverlay("/knowledge", t("me_open"));
      }}
      title={title}
    >
      <UserRound className="size-4.5" />
    </IconButton>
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
    <div className="zjs-print-hide flex items-center gap-0 sm:gap-0.5">
      {/* project-specific items ride left of the shared family group
          (install -> theme -> language always anchors the right edge) */}
      <KnowledgeButton globals={globals} />
      <IconButton
        label={t("preferences")}
        onClick={() => {
          openOverlay("/preferences", t("preferences"));
        }}
      >
        <Settings className="size-4.5" />
      </IconButton>
      <InstallAppButton
        onOutcome={(outcome) => {
          if (outcome === "accepted") {
            toast(t("install_app_done"), "ok");
          }
        }}
      />
      {/* The toggle uses the package default localStorage ("zj-theme") storage
          and single-click cycle: UI theme intentionally ignores the server's
          simple_style preference and cookie so top-bar switching, the T key
          and pre-paint boot share one frontend source of truth. */}
      <ThemeToggle variant="dynamic" />
      <LanguageButton onLocale={onLocale} />
    </div>
  );
}

/** Standalone top bar used by full pages (home / thread / debug / 404): the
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

export function Shell({
  globals,
  children,
  variant = "page",
  hideTopNav = false,
  hideFooter = false,
}: {
  globals: GlobalData;
  children: ReactNode;
  variant?: "page" | "hero";
  /** results page renders the actions inside its own header */
  hideTopNav?: boolean;
  /** fixed workspace pages (AI thread / AI takeover) own the viewport
      height; the page-end footer would overlap the internal scroller */
  hideFooter?: boolean;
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
  if (hero) {
    return (
      <div className="flex h-dvh flex-col overflow-hidden">
        {loading ? <ProgressBar /> : null}
        <TopNav globals={globals} />
        {/* app-shell scroll area: hidden scrollbar, contained overscroll.
            The hero column is CENTERED in the space above the footer, and
            the footer sticks to the viewport's bottom edge (it only
            scrolls away when the content itself overflows). */}
        <div className={`flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain ${SCROLLBAR_NONE}`}>
          <div className="flex flex-1 flex-col justify-center">{children}</div>
          {hideFooter ? (
            <PackageFooter className="lg:hidden" />
          ) : (
            <div className="sticky bottom-0 z-10">
              <PackageFooter />
            </div>
          )}
        </div>
      </div>
    );
  }
  return (
    <PageNavProvider>
      <div className="flex min-h-dvh flex-col">
        {loading ? <ProgressBar /> : null}
        {hideTopNav ? null : <TopNav globals={globals} />}
        <div className="flex flex-1 flex-col">{children}</div>
        {hideFooter ? <PackageFooter className="lg:hidden" /> : <PackageFooter />}
      </div>
      {/* ONE page-level TOC + top/bottom dock on every scrolling surface,
          lifted above the floating composer via --zjs-composer-h */}
      <PageNavDock style={{ bottom: "calc(var(--zjs-composer-h, 0px) + 1.75rem + env(safe-area-inset-bottom))" }} />
    </PageNavProvider>
  );
}
