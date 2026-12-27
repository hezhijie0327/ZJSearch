// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import {
  BarList,
  DonutChart,
  EmptyState,
  Meter,
  reliabilityColor,
  round1,
  SectionLabel,
  SettingsCard,
  SortHeader,
  toast,
  useSortState,
} from "@hezhijie0327/zjdesign";
import { ChartColumn, ChevronLeft } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "@/components/Link.tsx";
import { collateFor } from "@/lib/collate.ts";
import { apiPath, errorMessage, fetchJson } from "@/lib/http.ts";
import { useLocale, useT } from "@/lib/i18n/instance.ts";
import type { EngineStat, StatsPageData } from "@/lib/types.ts";

type SortKey = "name" | "score" | "result_count" | "time" | "reliability";

function TimeCell({ engine, maxTime }: { engine: EngineStat; maxTime: number }) {
  const t = useT();
  if (engine.total === null) {
    return <span className="text-ink-3">–</span>;
  }
  const tooltip = [
    `${t("median")}: ${engine.total} (${t("http")} ${engine.http ?? "-"} / ${t("processing")} ${engine.processing ?? "-"})`,
    `P80: ${engine.total_p80 ?? "-"}`,
    `P95: ${engine.total_p95 ?? "-"}`,
  ].join("\n");
  return (
    <div className="flex items-center gap-2" title={tooltip}>
      <span className="w-10 text-ink-2">{round1(engine.total)}</span>
      <span className="relative h-1.5 w-24 overflow-hidden rounded-full bg-surface-2">
        {engine.http !== null ? (
          <span
            className="absolute inset-y-0 left-0 rounded-full bg-accent"
            style={{ width: `${Math.min(100, (engine.http / maxTime) * 100)}%` }}
          />
        ) : null}
        {engine.processing !== null ? (
          <span
            className="absolute inset-y-0 rounded-full bg-accent/50"
            style={{
              left: `${Math.min(100, ((engine.http ?? 0) / maxTime) * 100)}%`,
              width: `${Math.min(100, (engine.processing / maxTime) * 100)}%`,
            }}
          />
        ) : null}
      </span>
    </div>
  );
}

function ErrorTable({ errors, title }: { errors: StatsPageData["errors"]; title: string }) {
  const t = useT();
  return (
    <section className="mt-8">
      <h2 className="mb-2 text-lg font-semibold text-ink">{title}</h2>
      <div className="space-y-3">
        {errors.map((error, index) => (
          <div className="overflow-x-auto rounded-card border border-line" key={index}>
            <table className="w-full text-left text-xs">
              <tbody>
                <tr className="border-b border-line">
                  <th className="w-28 bg-surface-2 px-3 py-1.5 font-medium text-ink-3" scope="row">
                    {error.exception_classname ? t("exception") : t("message")}
                  </th>
                  <td className="break-all px-3 py-1.5 font-medium text-ink">
                    {error.exception_classname || error.log_message}
                  </td>
                  <th className="w-28 bg-surface-2 px-3 py-1.5 font-medium text-ink-3" scope="row">
                    {t("percentage")}
                  </th>
                  <td className="px-3 py-1.5 text-ink">{error.percentage}%</td>
                </tr>
                {error.log_parameters.length > 0 ? (
                  <tr className="border-b border-line">
                    <th className="bg-surface-2 px-3 py-1.5 font-medium text-ink-3" scope="row">
                      {t("parameter")}
                    </th>
                    <td className="px-3 py-1.5 font-mono break-all text-ink-2" colSpan={3}>
                      {error.log_parameters.join(" ")}
                    </td>
                  </tr>
                ) : null}
                <tr>
                  <th className="bg-surface-2 px-3 py-1.5 font-medium text-ink-3" scope="row">
                    {t("filename")}
                  </th>
                  <td className="px-3 py-1.5 font-mono text-ink-2" dir="ltr">
                    {error.filename}:{error.line_no}
                  </td>
                  <th className="bg-surface-2 px-3 py-1.5 font-medium text-ink-3" scope="row">
                    {t("function")}
                  </th>
                  <td className="px-3 py-1.5 font-mono text-ink-2">{error.function}</td>
                </tr>
              </tbody>
            </table>
          </div>
        ))}
      </div>
    </section>
  );
}

/** The stats body (engine table + the selected engine's error/warning
    tables) without the page chrome -- shared by the standalone page and
    the preferences about tab. */
export function StatsContent({ data }: { data: StatsPageData }) {
  const t = useT();
  const locale = useLocale();
  const { sort, cycleSort } = useSortState<SortKey>();

  const engines = useMemo(() => {
    if (!sort.key) {
      return data.engines;
    }
    const dir = sort.asc ? 1 : -1;
    const key = sort.key === "time" ? "total" : sort.key;
    const collate = collateFor(locale);
    return [...data.engines].sort((a, b) => {
      const av = a[key];
      const bv = b[key];
      if (typeof av === "string" || typeof bv === "string") {
        return collate(String(av), String(bv)) * dir;
      }
      const an = av ?? (key === "name" ? "" : -1);
      const bn = bv ?? (key === "name" ? "" : -1);
      return (Number(an) - Number(bn)) * dir;
    });
  }, [data.engines, sort, locale]);

  const selectedErrors = data.errors.filter((error) => !error.secondary);
  const warnings = data.errors.filter((error) => error.secondary);

  // the overview charts ride the same numbers as the table: the slowest
  // engines as a bar list (median seconds) and the reliability mix as a
  // donut (the reliabilityColor thresholds as buckets)
  const slowest = useMemo(
    () =>
      engines
        .filter((engine): engine is EngineStat & { total: number } => typeof engine.total === "number")
        .sort((a, b) => b.total - a.total)
        .slice(0, 6)
        .map((engine) => ({ label: engine.name, weight: engine.total })),
    [engines],
  );
  const reliabilityMix = useMemo(() => {
    const buckets = { fail: 0, ok: 0, warn: 0 };
    for (const engine of engines) {
      if (engine.reliability === null) continue;
      if (engine.reliability <= 50) buckets.fail += 1;
      else if (engine.reliability < 80) buckets.warn += 1;
      else buckets.ok += 1;
    }
    return [
      { label: t("stats_rel_ok"), value: buckets.ok },
      { label: t("stats_rel_warn"), value: buckets.warn },
      { label: t("stats_rel_fail"), value: buckets.fail },
    ];
  }, [engines, t]);

  return (
    <>
      {engines.length === 0 ? (
        <EmptyState icon={<ChartColumn />} line={t("no_data_available")} title={t("no_results_found")} />
      ) : (
        <>
          <div className="@container mb-4">
            <div className="grid gap-4 @sm:grid-cols-2">
              <SettingsCard>
                <div className="px-5 py-4">
                  <p className="mb-3 font-mono text-xs font-medium text-ink-3">{t("stats_time_slowest")}</p>
                  {/* capped: deployments with many engines must not stretch the card */}
                  <div className="max-h-56 overflow-y-auto">
                    <BarList items={slowest} />
                  </div>
                </div>
              </SettingsCard>
              <SettingsCard>
                <div className="px-5 py-4">
                  <p className="mb-3 font-mono text-xs font-medium text-ink-3">{t("stats_rel_label")}</p>
                  <DonutChart
                    centerLabel={t("engines")}
                    centerValue={String(engines.length)}
                    data={reliabilityMix}
                    label={t("stats_rel_label")}
                  />
                </div>
              </SettingsCard>
            </div>
          </div>
          <SettingsCard>
            <SectionLabel label={t("stats_engines_n", { n: String(engines.length) })} />
            <div className="max-h-[26rem] overflow-y-auto">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead className="bg-surface-2 text-xs text-ink-3">
                  <tr>
                    <th
                      aria-sort={sort.key === "name" ? (sort.asc ? "ascending" : "descending") : undefined}
                      className="px-4 py-3 font-medium"
                    >
                      <SortHeader columnKey="name" label={t("engine_name")} onCycle={cycleSort} sort={sort} />
                    </th>
                    <th
                      aria-sort={sort.key === "score" ? (sort.asc ? "ascending" : "descending") : undefined}
                      className="px-4 py-3 font-medium"
                    >
                      <SortHeader columnKey="score" label={t("scores")} onCycle={cycleSort} sort={sort} />
                    </th>
                    <th
                      aria-sort={sort.key === "result_count" ? (sort.asc ? "ascending" : "descending") : undefined}
                      className="px-4 py-3 font-medium"
                    >
                      <SortHeader columnKey="result_count" label={t("result_count")} onCycle={cycleSort} sort={sort} />
                    </th>
                    <th
                      aria-sort={sort.key === "time" ? (sort.asc ? "ascending" : "descending") : undefined}
                      className="px-4 py-3 font-medium"
                    >
                      <SortHeader columnKey="time" label={t("response_time")} onCycle={cycleSort} sort={sort} />
                    </th>
                    <th
                      aria-sort={sort.key === "reliability" ? (sort.asc ? "ascending" : "descending") : undefined}
                      className="px-4 py-3 font-medium"
                    >
                      <SortHeader columnKey="reliability" label={t("reliability")} onCycle={cycleSort} sort={sort} />
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {engines.map((engine) => (
                    <tr className="border-t border-line hover:bg-surface-2/40" key={engine.name}>
                      <td className="px-4 py-3">
                        <Link
                          className="font-medium text-ink hover:text-accent"
                          href={`/stats?engine=${encodeURIComponent(engine.name)}`}
                        >
                          {engine.name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-ink-2">
                        {engine.score_per_result !== null ? round1(engine.score_per_result) : "–"}
                      </td>
                      <td className="px-4 py-3">
                        {engine.result_count ? (
                          <div className="flex items-center gap-2">
                            <span className="w-10 text-ink-2">{engine.result_count}</span>
                            <Meter max={data.max_result_count} value={engine.result_count} />
                          </div>
                        ) : (
                          <span className="text-ink-3">–</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <TimeCell engine={engine} maxTime={data.max_time} />
                      </td>
                      <td className={`px-4 py-3 font-medium ${reliabilityColor(engine.reliability)}`}>
                        {engine.reliability ?? "–"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SettingsCard>
        </>
      )}

      {data.selected_engine_name ? (
        <>
          {selectedErrors.length > 0 ? <ErrorTable errors={selectedErrors} title={t("errors_and_exceptions")} /> : null}
          {warnings.length > 0 ? <ErrorTable errors={warnings} title={t("warnings")} /> : null}
        </>
      ) : null}
    </>
  );
}

export function StatsPage({ data }: { data: StatsPageData }) {
  const t = useT();

  return (
    <main className="mx-auto w-full max-w-5xl flex-1 px-4 pb-16 sm:px-6">
      {data.selected_engine_name ? (
        <div className="pt-5">
          <Link
            className="inline-flex items-center gap-1 text-xs text-ink-3 transition-colors hover:text-accent"
            href="/stats"
          >
            <ChevronLeft className="size-3.5" />
            {t("engine_stats")}
          </Link>
          <h2 className="mt-2 text-lg font-semibold tracking-tight text-ink" dir="auto">
            {data.selected_engine_name}
          </h2>
        </div>
      ) : null}
      <StatsContent data={data} />
      {/* the auth payload carries the role (the package's GlobalData
          declares mode/authenticated only) */}
      {(data.globals as { auth?: { admin?: boolean } }).auth?.admin ? <AdminReset /> : null}
    </main>
  );
}

/** ADMIN: zero the instance's engine metrics (the counters and the error
    recorder -- every account reads the same numbers afterwards). */
function AdminReset() {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  return (
    <div className="mt-6 flex items-center justify-end gap-3">
      {done ? <span className="text-xs text-ok">{t("stats_reset_done")}</span> : null}
      <button
        className="rounded-full border border-line px-3 py-1.5 text-xs font-medium text-ink-2 transition-colors hover:border-danger hover:text-danger disabled:opacity-50"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          void fetchJson(apiPath("/stats"), { method: "DELETE" })
            .then(() => {
              setDone(true);
              window.setTimeout(() => window.location.reload(), 600);
            })
            .catch((err: unknown) => {
              toast(errorMessage(err, t("save_failed")), "danger");
            })
            .finally(() => {
              setBusy(false);
            });
        }}
        type="button"
      >
        {t("stats_reset")}
      </button>
    </div>
  );
}
