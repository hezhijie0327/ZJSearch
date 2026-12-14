// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { AlertTriangle, Check, Cookie, Info, LayoutGrid, Palette, Puzzle, SlidersHorizontal } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { cn } from "@hezhijie0327/zjdesign/styles";
import { Link } from "@/components/Link.tsx";
import { TabStrip } from "@/components/TabStrip.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { PreferencesPageData } from "@/lib/types.ts";
import { AboutTab } from "@/pages/preferences/tabs/AboutTab.tsx";
import { CookieTab } from "@/pages/preferences/tabs/CookieTab.tsx";
import { EnginesPane } from "@/pages/preferences/tabs/EnginesPane.tsx";
import { GeneralTab } from "@/pages/preferences/tabs/GeneralTab.tsx";
import { PluginsTab } from "@/pages/preferences/tabs/PluginsTab.tsx";
import { UiTab } from "@/pages/preferences/tabs/UiTab.tsx";
import { usePreferencesForm } from "@/pages/preferences/usePreferencesForm.ts";

type PrefsTab = "about" | "cookies" | "engines" | "general" | "plugins" | "ui";

export function PreferencesPage({ data }: { data: PreferencesPageData }) {
  const t = useT();
  const form = usePreferencesForm(data);
  const locked = useMemo(() => new Set(data.locked_preferences), [data.locked_preferences]);

  const [tab, setTab] = useState<PrefsTab>("general");
  const [engineTab, setEngineTab] = useState(0);

  // transient save confirmation, anchored INSIDE the drawer (top-right of
  // the tab strip) — a global floating toast straddled the drawer's edge
  // over the scrim; the inline chip never leaves the drawer's own canvas
  const savedAt = form.savedAt;
  const [savedFlash, setSavedFlash] = useState(false);
  useEffect(() => {
    if (savedAt > 0) {
      setSavedFlash(true);
      const timer = window.setTimeout(() => setSavedFlash(false), 1800);
      return () => window.clearTimeout(timer);
    }
  }, [savedAt]);

  const isPreview = new URLSearchParams(window.location.search).get("preferences_preview_only") === "true";

  const tabs = [
    { id: "general", label: t("general"), icon: <SlidersHorizontal className="size-3.5" /> },
    { id: "ui", label: t("user_interface"), icon: <Palette className="size-3.5" /> },
    { id: "plugins", label: t("plugins"), icon: <Puzzle className="size-3.5" /> },
    { id: "engines", label: t("engines"), icon: <LayoutGrid className="size-3.5" /> },
    { id: "cookies", label: t("cookies"), icon: <Cookie className="size-3.5" /> },
    { id: "about", label: t("about"), icon: <Info className="size-3.5" /> },
  ] as const;

  return (
    <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-20 sm:px-6">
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

      <div className="relative mb-6">
        <TabStrip
          active={tab}
          idPrefix="prefs-tab"
          items={tabs.map((item) => ({
            controls: `prefs-tab-${item.id}`,
            icon: item.icon,
            id: item.id,
            label: item.label,
          }))}
          onSelect={setTab}
        />
        <span
          aria-live="polite"
          className={cn(
            "absolute end-0 top-1/2 -translate-y-1/2 inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs transition-opacity",
            savedFlash ? "animate-fade-in border-ok/40 bg-ok/10 text-ok opacity-100" : "pointer-events-none opacity-0",
          )}
        >
          <Check aria-hidden="true" className="size-3.5" />
          {t("saved")}
        </span>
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
        {tab === "about" ? <AboutTab data={data} /> : null}
      </div>
    </main>
  );
}
