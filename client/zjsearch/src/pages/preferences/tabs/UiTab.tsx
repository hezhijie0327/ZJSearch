// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { SectionLabel, SettingRow, SettingsCard, Switch } from "@hezhijie0327/zjdesign";
import { Globe, Link as LinkIcon, Tag } from "lucide-react";
import { Fragment } from "react";
import { useT } from "@/lib/i18n/instance.ts";
import type { PreferencesPageData } from "@/lib/types.ts";
import { Select } from "@/pages/preferences/parts.tsx";
import type { PreferencesForm } from "@/pages/preferences/usePreferencesForm.ts";

export function UiTab({
  data,
  form,
  locked,
}: {
  data: PreferencesPageData;
  form: PreferencesForm;
  locked: Set<string>;
}) {
  const t = useT();
  // the DISPLAY group only: the appearance/language card (the theme
  // template switch) is retired -- the UI language resolves from the
  // browser and the palette from the header toggle
  const showDisplay = !locked.has("favicon_resolver") || !locked.has("urlformatting") || !locked.has("query_in_title");
  return (
    <SettingsCard>
      {showDisplay ? (
        <Fragment>
          <SectionLabel label={t("ui_group_display")} />
          {!locked.has("favicon_resolver") ? (
            <SettingRow
              description={t("display_favicons")}
              icon={<Globe className="size-4.5" />}
              title={t("favicon_resolver")}
            >
              <Select
                ariaLabel={t("favicon_resolver")}
                onChange={form.setFaviconResolver}
                options={[
                  { value: "", label: "-" },
                  ...data.favicon_resolver_names.map((name) => ({ value: name, label: name })),
                ]}
                value={form.faviconResolver}
              />
            </SettingRow>
          ) : null}
          {!locked.has("urlformatting") ? (
            <SettingRow
              description={t("change_url_formatting")}
              icon={<LinkIcon className="size-4.5" />}
              title={t("url_formatting")}
            >
              <Select
                ariaLabel={t("url_formatting")}
                onChange={form.setUrlFormatting}
                options={[
                  { value: "pretty", label: t("pretty") },
                  { value: "full", label: t("full") },
                  { value: "host", label: t("host") },
                ]}
                value={form.urlFormatting}
              />
            </SettingRow>
          ) : null}
          {!locked.has("query_in_title") ? (
            <SettingRow
              description={t("query_in_title_desc")}
              icon={<Tag className="size-4.5" />}
              title={t("query_in_title")}
            >
              <Switch checked={form.queryInTitle} label={t("query_in_title")} onChange={form.setQueryInTitle} />
            </SettingRow>
          ) : null}
        </Fragment>
      ) : null}
    </SettingsCard>
  );
}
