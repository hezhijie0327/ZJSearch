// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { SettingsCard } from "@hezhijie0327/zjdesign";
import { ChartColumn, Scale, Server } from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "@/components/Link.tsx";
import { fetchText } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { extractPageData } from "@/lib/pageData.ts";
import type { PreferencesPageData, StatsPageData } from "@/lib/types.ts";
import { isStatsPageData } from "@/lib/types.ts";
import { InstancePage, LicenseContent } from "@/pages/preferences/tabs/instanceParts.tsx";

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

/** The About tab: the live instance block (GET /api/v1/config), the
    engine statistics and the license texts.  The upstream about /
    search-syntax markdown pages are retired with the /info routes. */
export function AboutTab({ data }: { data: PreferencesPageData }) {
  const t = useT();
  const globals = data.globals;
  const [statsData, setStatsData] = useState<StatsPageData | null>(null);
  const [failed, setFailed] = useState(false);

  const wantsStats = globals.enable_metrics;

  useEffect(() => {
    const controller = new AbortController();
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
          if (!controller.signal.aborted) {
            setFailed(true);
          }
        });
    }
    return () => {
      controller.abort();
    };
  }, [wantsStats]);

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
          ) : failed ? (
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
  );
}
