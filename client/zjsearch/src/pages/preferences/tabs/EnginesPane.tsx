import { Card, SectionLabel, SettingRow, TabButton } from "@hezhijie0327/zjdesign";
import { Globe } from "lucide-react";
import { CATEGORY_ICONS } from "@/components/CategoryIcon.tsx";
// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Check, Key, LayoutGrid, RotateCcw, X } from "lucide-react";
import { categoryLabel } from "@/lib/categories.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { CATEGORY_GRID, OUTLINE_PILL } from "@/lib/styles.ts";
import type { PreferencesPageData } from "@/lib/types.ts";
import { EngineTable } from "@/pages/preferences/tabs/EngineTable.tsx";
import type { PreferencesForm } from "@/pages/preferences/usePreferencesForm.ts";

/** Engines tab pane: the private-engine tokens up top, then the per-category
    engine tables with the enable/disable-all shortcuts — in the shared
    Card + SectionLabel language of the other tabs. */
export function EnginesPane({
  data,
  form,
  engineTab,
  onEngineTab,
}: {
  data: PreferencesPageData;
  form: PreferencesForm;
  engineTab: number;
  onEngineTab: (index: number) => void;
}) {
  const t = useT();
  const currentEngineTab = data.engine_tabs[engineTab];
  const tabEngineKeys = currentEngineTab
    ? currentEngineTab.groups.flatMap((group) =>
        group.engines.map((engine) => `${engine.name}__${currentEngineTab.category}`),
      )
    : [];
  return (
    <Card>
      <SectionLabel label={t("engines_group_list")} />
      {/* access tokens unlock private engines — kept first so they are found
          without scrolling past the tables */}
      <SettingRow description={t("access_tokens")} icon={<Key className="size-4.5" />} title={t("engine_tokens")}>
        <input
          aria-label={t("engine_tokens")}
          autoComplete="off"
          className="h-9 w-full rounded-xl border border-line bg-surface px-3 text-[13px] transition-colors hover:border-ink-3 sm:w-60"
          onChange={(event) => {
            form.setTokens(event.target.value);
          }}
          spellCheck={false}
          type="text"
          value={form.tokens}
        />
      </SettingRow>
      <SettingRow
        description={t("engines_list_desc")}
        icon={<LayoutGrid className="size-4.5" />}
        title={t("engines_list")}
      >
        {currentEngineTab ? (
          <div className="flex items-center gap-1.5">
            <button
              className={`${OUTLINE_PILL} hover:border-ok hover:text-ok`}
              onClick={() => {
                form.setAllEngines(tabEngineKeys, true);
              }}
              type="button"
            >
              <Check className="size-3.5" />
              {t("enable_all")}
            </button>
            <button
              className={`${OUTLINE_PILL} hover:border-danger hover:text-danger`}
              onClick={() => {
                form.setAllEngines(tabEngineKeys, false);
              }}
              type="button"
            >
              <X className="size-3.5" />
              {t("disable_all")}
            </button>
            <button
              className={`${OUTLINE_PILL} hover:border-accent hover:text-accent`}
              onClick={() => {
                form.resetEngines(tabEngineKeys);
              }}
              type="button"
            >
              <RotateCcw className="size-3.5" />
              {t("restore_engines_default")}
            </button>
          </div>
        ) : null}
      </SettingRow>
      <div className="px-5 py-3 sm:px-6">
        <div className={CATEGORY_GRID}>
          {data.engine_tabs.map((tabInfo, index) => (
            <TabButton
              icon={CATEGORY_ICONS[tabInfo.category] ?? Globe}
              key={tabInfo.category}
              label={categoryLabel(tabInfo.category, t)}
              onClick={() => {
                onEngineTab(index);
              }}
              selected={index === engineTab}
            />
          ))}
        </div>
      </div>
      {currentEngineTab ? (
        <EngineTable
          enabled={form.engines}
          showMetrics={data.globals.enable_metrics}
          tab={currentEngineTab}
          toggleEngine={form.toggleEngine}
        />
      ) : null}
    </Card>
  );
}
