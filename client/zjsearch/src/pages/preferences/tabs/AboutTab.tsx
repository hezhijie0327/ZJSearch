// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { SettingsCard } from "@hezhijie0327/zjdesign";
import { ChartColumn, Info, Scale, Search, Server } from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "@/components/Link.tsx";
import { fetchText } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { extractPageData } from "@/lib/pageData.ts";
import type { InfoPageData, PreferencesPageData, StatsPageData } from "@/lib/types.ts";
import { isInfoPageData, isStatsPageData } from "@/lib/types.ts";
import { InstancePage, LicenseContent } from "@/pages/InfoPage.tsx";

// the stats body rides the stats page's chunk (the tab only mounts it on
// first visit, so the preferences entry bundle never carries it)
const StatsContent = lazy(() => import("@/pages/StatsPage.tsx").then((m) => ({ default: m.StatsContent })));

/** loading ghost for the fetched sections — pulse blocks, no spinners */
function PaneSkeleton() {
  return (
    <div aria-busy="true" className="space-y-3 py-1">
      {[0, 1, 2].map((row) => (
        <div className="h-20 animate-pulse rounded-2xl bg-surface-2/60" key={row} />
      ))}
    </div>
  );
}

/** The engine-stats + about pages folded into one preferences tab (they used
    to be overlay pills at the page foot). Both payloads are fetched with the
    same extractPageData contract the overlay panels use, then rendered by
    the pages' own bodies — one source of truth for each view. */
export function AboutTab({ data }: { data: PreferencesPageData }) {
  const t = useT();
  const globals = data.globals;
  const [statsData, setStatsData] = useState<StatsPageData | null>(null);
  const [aboutData, setAboutData] = useState<InfoPageData | null>(null);
  const [syntaxData, setSyntaxData] = useState<InfoPageData | null>(null);
  const [failed, setFailed] = useState<{ about: boolean; stats: boolean; syntax: boolean }>({
    about: false,
    stats: false,
    syntax: false,
  });

  const wantsStats = globals.enable_metrics;
  const wantsAbout = Boolean(globals.about_url);
  // the search-syntax infopage lives beside the about page in the same
  // locale (`/info/{locale}/about` → `/info/{locale}/search-syntax`); a
  // non-standard about_url falls back to the en page
  const syntaxUrl = globals.about_url?.replace(/\/about$/, "/search-syntax") ?? "/info/en/search-syntax";

  useEffect(() => {
    const controller = new AbortController();
    const settled = (which: "about" | "stats" | "syntax") => {
      if (!controller.signal.aborted) {
        setFailed((prev) => ({ ...prev, [which]: true }));
      }
    };
    if (wantsStats) {
      void fetchText("/stats", { headers: { Accept: "text/html" }, signal: controller.signal })
        .then((html) => {
          const pageData = extractPageData(html);
          if (!isStatsPageData(pageData)) {
            throw new Error("unexpected page data");
          }
          setStatsData(pageData);
        })
        .catch(() => {
          settled("stats");
        });
    }
    if (wantsAbout) {
      void fetchText(globals.about_url, { headers: { Accept: "text/html" }, signal: controller.signal })
        .then((html) => {
          const pageData = extractPageData(html);
          if (!isInfoPageData(pageData)) {
            throw new Error("unexpected page data");
          }
          setAboutData(pageData);
        })
        .catch(() => {
          settled("about");
        });
      void fetchText(syntaxUrl, { headers: { Accept: "text/html" }, signal: controller.signal })
        .then((html) => {
          const pageData = extractPageData(html);
          if (!isInfoPageData(pageData)) {
            throw new Error("unexpected page data");
          }
          setSyntaxData(pageData);
        })
        .catch(() => {
          settled("syntax");
        });
    }
    return () => {
      controller.abort();
    };
  }, [globals.about_url, syntaxUrl, wantsAbout, wantsStats]);

  return (
    <>
      <section className="mb-8">
        <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold tracking-tight text-ink">
          <Server aria-hidden="true" className="size-4.5 shrink-0 text-accent" />
          {t("about_instance")}
        </h2>
        <SettingsCard>
          <div className="p-5">
            <InstancePage globals={globals} />
          </div>
        </SettingsCard>
      </section>
      {wantsStats ? (
        <section className="mb-8">
          <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold tracking-tight text-ink">
            <ChartColumn aria-hidden="true" className="size-4.5 shrink-0 text-accent" />
            {t("engine_stats")}
          </h2>
          {statsData ? (
            <Suspense fallback={<PaneSkeleton />}>
              <StatsContent data={statsData} />
            </Suspense>
          ) : failed.stats ? (
            <p className="text-sm text-ink-3">
              {t("panel_unavailable")}{" "}
              <Link className="text-accent hover:underline" href="/stats">
                {t("open_here")}
              </Link>
            </p>
          ) : (
            <PaneSkeleton />
          )}
        </section>
      ) : null}
      {wantsAbout ? (
        <>
          <section>
            <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold tracking-tight text-ink">
              <Info aria-hidden="true" className="size-4.5 shrink-0 text-accent" />
              {t("about")}
            </h2>
            <SettingsCard>
              {aboutData ? (
                <article
                  className="prose-basic animate-fade-in p-5"
                  dangerouslySetInnerHTML={{ __html: aboutData.active_html }}
                  dir="auto"
                />
              ) : failed.about ? (
                <p className="text-sm text-ink-3">
                  {t("panel_unavailable")}{" "}
                  <Link className="text-accent hover:underline" href={globals.about_url}>
                    {t("open_here")}
                  </Link>
                </p>
              ) : (
                <PaneSkeleton />
              )}
            </SettingsCard>
          </section>
          <section className="mt-8">
            <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold tracking-tight text-ink">
              <Search aria-hidden="true" className="size-4.5 shrink-0 text-accent" />
              {t("page_search_syntax")}
            </h2>
            <SettingsCard>
              {syntaxData ? (
                <article
                  className="prose-basic animate-fade-in p-5"
                  dangerouslySetInnerHTML={{ __html: syntaxData.active_html }}
                  dir="auto"
                />
              ) : failed.syntax ? (
                <p className="text-sm text-ink-3">
                  {t("panel_unavailable")}{" "}
                  <Link className="text-accent hover:underline" href={syntaxUrl}>
                    {t("open_here")}
                  </Link>
                </p>
              ) : (
                <PaneSkeleton />
              )}
            </SettingsCard>
          </section>
          <section className="mt-8">
            <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold tracking-tight text-ink">
              <Scale aria-hidden="true" className="size-4.5 shrink-0 text-accent" />
              {t("license")}
            </h2>
            <SettingsCard>
              <div className="p-5">
                <LicenseContent />
              </div>
            </SettingsCard>
          </section>
        </>
      ) : null}
    </>
  );
}
