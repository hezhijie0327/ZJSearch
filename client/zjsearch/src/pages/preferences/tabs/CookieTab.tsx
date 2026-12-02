// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { ClickToCopy, EmptyState, Table } from "@hezhijie0327/zjdesign";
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
        <EmptyState className="py-4" icon={<Cookie />} line={t("no_cookies")} title={t("no_cookies")} />
      )}

      <SectionLabel label={t("cookie_group_share")} />
      <SettingRow
        description={t("prefs_url_privacy_note")}
        icon={<LinkIcon className="size-4.5" />}
        stacked
        title={t("search_url_of_prefs")}
      >
        <ClickToCopy
          className="mt-2"
          feedback="toast"
          toastText={t("copied")}
          value={`${shareOrigin}/?preferences=${data.preferences_url_params}&q=%s`}
        >
          <pre
            className="max-h-28 min-w-0 overflow-y-auto rounded-xl bg-surface-2 p-3 font-mono text-xs break-all whitespace-pre-wrap text-ink-2"
            dir="ltr"
          >
            {shareOrigin}/?preferences={data.preferences_url_params}&amp;q=%s
          </pre>
        </ClickToCopy>
      </SettingRow>
      <SettingRow
        description={t("url_restore_desc")}
        icon={<ExternalLink className="size-4.5" />}
        stacked
        title={t("url_to_restore")}
      >
        <ClickToCopy
          className="mt-2"
          feedback="toast"
          toastText={t("copied")}
          value={`${shareOrigin}/preferences?preferences=${data.preferences_url_params}`}
        >
          <pre
            className="max-h-28 min-w-0 overflow-y-auto rounded-xl bg-surface-2 p-3 font-mono text-xs break-all whitespace-pre-wrap text-ink-2"
            dir="ltr"
          >
            {shareOrigin}/preferences?preferences={data.preferences_url_params}
          </pre>
        </ClickToCopy>
      </SettingRow>
      <SettingRow icon={<Key className="size-4.5" />} stacked title={t("copy_prefs_hash")}>
        <ClickToCopy feedback="toast" toastText={t("copied")} value={data.preferences_url_params}>
          <pre
            className="max-h-28 min-w-0 overflow-y-auto rounded-xl bg-surface-2 p-3 font-mono text-xs break-all whitespace-pre-wrap text-ink-2"
            dir="ltr"
          >
            {data.preferences_url_params}
          </pre>
        </ClickToCopy>
      </SettingRow>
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
