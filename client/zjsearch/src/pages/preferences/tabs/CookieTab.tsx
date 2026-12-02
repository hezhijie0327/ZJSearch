// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { ClickToCopy, Table } from "@hezhijie0327/zjdesign";
import { Cookie, ExternalLink, Key, Link as LinkIcon, RefreshCw, Trash2 } from "lucide-react";
import { Link } from "@/components/Link.tsx";
import { useT } from "@/lib/i18n.ts";
import { OUTLINE_PILL } from "@/lib/styles.ts";
import type { PreferencesPageData } from "@/lib/types.ts";
import { Card, SectionLabel, SettingRow } from "@/pages/preferences/parts.tsx";
import type { PreferencesForm } from "@/pages/preferences/usePreferencesForm.ts";

/** Cookie transparency: what this instance stores in the visitor's browser,
    plus the preference-share URLs and hash for restoring settings elsewhere —
    in the shared Card + SectionLabel language of the other tabs. */
export function CookieTab({ data, form }: { data: PreferencesPageData; form: PreferencesForm }) {
  const t = useT();
  const shareOrigin = window.location.origin;
  const searchUrl = `${shareOrigin}/?preferences=${data.preferences_url_params}&q=%s`;
  const restoreUrl = `${shareOrigin}/preferences?preferences=${data.preferences_url_params}`;
  return (
    <Card>
      <SectionLabel label={t("cookie_group_stored")} />
      <SettingRow description={t("cookies_list_desc")} icon={<Cookie className="size-4.5" />} title={t("cookies")} />
      {data.cookies.length > 0 ? (
        <Table
          caption={t("cookies")}
          columns={[
            {
              className: "font-mono",
              key: "name",
              label: t("cookie_name"),
              render: (cookie) => cookie.name,
            },
            {
              key: "value",
              label: t("value"),
              render: (cookie) => (
                <span title={cookie.value.length > 64 ? cookie.value : undefined}>
                  {cookie.value.length > 64 ? `${cookie.value.slice(0, 64)}…` : cookie.value}
                </span>
              ),
            },
          ]}
          rowKey={(cookie) => cookie.name}
          rows={data.cookies}
        />
      ) : (
        <p className="px-1 py-2 text-sm text-ink-3">{t("no_cookies")}</p>
      )}

      <SectionLabel label={t("cookie_group_share")} />
      {/* the share URLs and the hash read best as a table: one row per
          artefact, the value truncated to one mono line (full text on
          hover, click the cell to copy) */}
      <Table
        caption={t("cookie_group_share")}
        columns={[
          {
            key: "label",
            label: t("prefs_item"),
            render: (share) => (
              <div>
                <span className="flex items-center gap-2">
                  {share.icon}
                  {share.label}
                </span>
                {share.desc ? <p className="mt-0.5 text-xs font-normal text-ink-3">{share.desc}</p> : null}
              </div>
            ),
          },
          {
            key: "value",
            label: t("value"),
            render: (share) => (
              <ClickToCopy className="block max-w-[22rem]" feedback="toast" toastText={t("copied")} value={share.value}>
                <span className="block truncate font-mono text-xs" dir="ltr">
                  {share.value}
                </span>
              </ClickToCopy>
            ),
          },
        ]}
        rowKey={(share) => share.key}
        rows={[
          {
            desc: t("prefs_url_privacy_note"),
            icon: <LinkIcon className="size-3.5 shrink-0 text-ink-3" />,
            key: "search",
            label: t("search_url_of_prefs"),
            value: searchUrl,
          },
          {
            desc: t("url_restore_desc"),
            icon: <ExternalLink className="size-3.5 shrink-0 text-ink-3" />,
            key: "restore",
            label: t("url_to_restore"),
            value: restoreUrl,
          },
          {
            icon: <Key className="size-3.5 shrink-0 text-ink-3" />,
            key: "hash",
            label: t("copy_prefs_hash"),
            value: data.preferences_url_params,
          },
        ]}
      />
      <SettingRow icon={<RefreshCw className="size-4.5" />} stacked title={t("insert_prefs_hash")}>
        <input
          aria-label={t("insert_prefs_hash")}
          className="h-9 w-full rounded-xl border border-line bg-surface px-3 text-[13px] transition-colors hover:border-ink-3"
          onChange={(event) => {
            form.setPastedHash(event.target.value);
          }}
          placeholder={t("prefs_hash")}
          type="text"
          value={form.pastedHash}
        />
      </SettingRow>
      <SettingRow
        description={
          <>
            {t("settings_in_cookies")}
            <br />
            {t("cookies_convenience")}
          </>
        }
        icon={<Trash2 className="size-4.5" />}
        stacked
        title={t("reset_defaults")}
      >
        <Link className={`${OUTLINE_PILL} hover:border-danger hover:text-danger`} href="/clear_cookies">
          <RefreshCw className="size-3.5" />
          {t("reset_defaults")}
        </Link>
      </SettingRow>
    </Card>
  );
}
