// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { AlertTriangle, ChartColumn, Cookie, Info, LayoutGrid, Palette, Puzzle, SlidersHorizontal } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "@/components/Link.tsx";
import { Shell } from "@/components/Shell.tsx";
import { useOverlay } from "@/features/overlay/OverlayProvider.tsx";
import { useT } from "@/lib/i18n.ts";
import { SEGMENT_TOUCH, SEGMENT_TOUCH_ACTIVE, SEGMENT_TOUCH_IDLE } from "@/lib/styles.ts";
import { flashToast } from "@/lib/toast.ts";
import type { PreferencesPageData } from "@/lib/types.ts";
import { CookieTab } from "@/pages/preferences/tabs/CookieTab.tsx";
import { EnginesPane } from "@/pages/preferences/tabs/EnginesPane.tsx";
import { GeneralTab } from "@/pages/preferences/tabs/GeneralTab.tsx";
import { PluginsTab } from "@/pages/preferences/tabs/PluginsTab.tsx";
import { UiTab } from "@/pages/preferences/tabs/UiTab.tsx";
import { usePreferencesForm } from "@/pages/preferences/usePreferencesForm.ts";

type PrefsTab = "general" | "ui" | "engines" | "plugins" | "cookies";

export function PreferencesPage({ data, embedded = false }: { data: PreferencesPageData; embedded?: boolean }) {
  const t = useT();
  const { openOverlay } = useOverlay();
  const globals = data.globals;
  const form = usePreferencesForm(data);
  const locked = useMemo(() => new Set(data.locked_preferences), [data.locked_preferences]);

  const [tab, setTab] = useState<PrefsTab>("general");
  const [engineTab, setEngineTab] = useState(0);

  // transient save confirmation in the shared floating-toast language —
  // nothing in flow, so its appearance never shifts the form
  const savedAt = form.savedAt;
  useEffect(() => {
    if (savedAt > 0) {
      flashToast(t("saved"), { tone: "ok", timeoutMs: 2000 });
    }
  }, [savedAt, t]);

  const isPreview = new URLSearchParams(window.location.search).get("preferences_preview_only") === "true";

  const tabs = [
    { id: "general", label: t("general"), icon: <SlidersHorizontal className="size-3.5" /> },
    { id: "ui", label: t("user_interface"), icon: <Palette className="size-3.5" /> },
    { id: "plugins", label: t("plugins"), icon: <Puzzle className="size-3.5" /> },
    { id: "engines", label: t("engines"), icon: <LayoutGrid className="size-3.5" /> },
    { id: "cookies", label: t("cookies"), icon: <Cookie className="size-3.5" /> },
  ] as const;

  return (
    <Shell embedded={embedded} globals={globals}>
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-20 sm:px-6">
        {!embedded ? (
          <div className="flex items-center py-6">
            <h1 className="text-2xl font-semibold tracking-tight text-ink">{t("preferences")}</h1>
          </div>
        ) : null}

        {isPreview ? (
          <div className="mb-4 flex items-start gap-3 rounded-2xl border border-warning/40 bg-warning/10 p-4 text-sm text-ink-2 animate-fade-up">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
            <div>
              <p>{t("preview_banner")}</p>
              <ul className="mt-1.5 list-disc ps-5">
                <li>{t("press_save_to_copy")}</li>
                <li>
                  {t("view_browser_prefs")}{" "}
                  <Link className="text-accent hover:underline" href="/preferences">
                    /preferences
                  </Link>
                </li>
              </ul>
            </div>
          </div>
        ) : null}

        <div className="mb-6 flex flex-wrap gap-1.5 rounded-2xl border border-line bg-surface p-2" role="tablist">
          {tabs.map((item) => (
            <button
              aria-controls={`prefs-panel-${item.id}`}
              aria-selected={tab === item.id}
              className={`${SEGMENT_TOUCH} flex-1 ${tab === item.id ? SEGMENT_TOUCH_ACTIVE : SEGMENT_TOUCH_IDLE}`}
              id={`prefs-tab-${item.id}`}
              key={item.id}
              onClick={() => {
                setTab(item.id);
              }}
              onKeyDown={(event) => {
                // the ARIA tabs keyboard pattern: arrows walk + select
                // (roving focus), matching the info page's tablist
                const dir =
                  event.key === "ArrowRight" || event.key === "ArrowDown"
                    ? 1
                    : event.key === "ArrowLeft" || event.key === "ArrowUp"
                      ? -1
                      : 0;
                if (!dir) {
                  return;
                }
                event.preventDefault();
                const target = tabs[(tabs.indexOf(item) + dir + tabs.length) % tabs.length];
                if (!target) {
                  return;
                }
                setTab(target.id);
                document.getElementById(`prefs-tab-${target.id}`)?.focus();
              }}
              role="tab"
              tabIndex={tab === item.id ? 0 : -1}
              type="button"
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </div>

        <div
          aria-labelledby={`prefs-tab-${tab}`}
          className="animate-fade-in"
          id={`prefs-panel-${tab}`}
          key={tab}
          role="tabpanel"
        >
          {tab === "general" ? <GeneralTab data={data} form={form} locked={locked} /> : null}
          {tab === "ui" ? <UiTab data={data} form={form} locked={locked} /> : null}
          {tab === "engines" ? (
            <EnginesPane data={data} engineTab={engineTab} form={form} onEngineTab={setEngineTab} />
          ) : null}
          {tab === "plugins" ? <PluginsTab data={data} form={form} /> : null}
          {tab === "cookies" ? <CookieTab data={data} form={form} /> : null}
        </div>

        {/* Low-frequency instance pages folded out of the top bar: still one
            click away inside preferences (and reachable via direct URLs). */}
        {globals.enable_metrics || globals.about_url ? (
          <div className="mt-8 flex flex-wrap items-center justify-end gap-2 border-t border-line/70 pt-4">
            {globals.enable_metrics ? (
              <button
                className="inline-flex h-8 items-center gap-1.5 rounded-full border border-line bg-surface px-3 text-xs text-ink-2 transition-colors hover:border-accent hover:text-accent"
                onClick={() => {
                  openOverlay("/stats", t("engine_stats"));
                }}
                type="button"
              >
                <ChartColumn aria-hidden="true" className="size-3.5" />
                {t("engine_stats")}
              </button>
            ) : null}
            {globals.about_url ? (
              <button
                className="inline-flex h-8 items-center gap-1.5 rounded-full border border-line bg-surface px-3 text-xs text-ink-2 transition-colors hover:border-accent hover:text-accent"
                onClick={() => {
                  openOverlay(globals.about_url, t("about"));
                }}
                type="button"
              >
                <Info aria-hidden="true" className="size-3.5" />
                {t("about")}
              </button>
            ) : null}
          </div>
        ) : null}
      </main>
    </Shell>
  );
}
