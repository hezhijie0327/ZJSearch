// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { SettingsCard, SectionLabel, SettingRow } from "@hezhijie0327/zjdesign";
import { CODE_CHIP } from "@hezhijie0327/zjdesign/styles";
import { SiTorbrowser } from "@icons-pack/react-simple-icons";
import {
  ArrowDownToLine,
  Banknote,
  Blocks,
  BookOpen,
  Calculator,
  ChartCandlestick,
  Clock,
  Code,
  Dices,
  Eraser,
  Filter,
  Globe,
  Hash,
  ListOrdered,
  Network,
  Ruler,
  Sigma,
} from "lucide-react";
import { Fragment, type ReactNode } from "react";
import { collateFor } from "@/lib/collate.ts";
import { type StringKey, useLocale, useT } from "@/lib/i18n/instance.ts";
import type { PreferencesPageData } from "@/lib/types.ts";
import { PluginRow, pluginLabels } from "@/pages/preferences/parts.tsx";
import type { PreferencesForm } from "@/pages/preferences/usePreferencesForm.ts";

/** One dedicated icon per plugin — the old rows all shared Sparkle and read
    as a wall of identical switches. Third-party plugins we don't ship an
    icon for get the generic Blocks mark. */
const FALLBACK_PLUGIN_ICON = <Blocks className="size-4.5" />;

const PLUGIN_ICONS: Record<string, ReactNode> = {
  advanced_search_syntax: <Code className="size-4.5" />,
  ahmia_filter: <Filter className="size-4.5" />,
  bm25_reranker: <ListOrdered className="size-4.5" />,
  calculator: <Calculator className="size-4.5" />,
  currency_convert: <Banknote className="size-4.5" />,
  hash_plugin: <Hash className="size-4.5" />,
  hostnames: <Globe className="size-4.5" />,
  infiniteScroll: <ArrowDownToLine className="size-4.5" />,
  oa_doi_rewrite: <BookOpen className="size-4.5" />,
  self_info: <Network className="size-4.5" />,
  stock_quote: <ChartCandlestick className="size-4.5" />,
  time_zone: <Clock className="size-4.5" />,
  tor_check: <SiTorbrowser className="size-4.5" />,
  tracker_url_remover: <Eraser className="size-4.5" />,
  unit_converter: <Ruler className="size-4.5" />,
};

/** TWO big groups, A→Z inside (the display names sort by the runtime
    locale's collation): instant answers — everything that ANSWERS the
    query directly, plugins and the answerer engines in one section; and
    result processing — everything that shapes the RESULT stream
    (advanced_search_syntax rewrites the query before the engines run,
    infiniteScroll changes how results load). Anything unknown
    (third-party plugins) lands in the trailing third-party group. */
const PLUGIN_GROUPS: Array<{ id: StringKey; plugins: string[] }> = [
  {
    id: "instant_answers",
    plugins: [
      "calculator",
      "currency_convert",
      "hash_plugin",
      "self_info",
      "stock_quote",
      "time_zone",
      "tor_check",
      "unit_converter",
    ],
  },
  {
    id: "plugin_group_results",
    plugins: [
      "advanced_search_syntax",
      "ahmia_filter",
      "bm25_reranker",
      "hostnames",
      "infiniteScroll",
      "oa_doi_rewrite",
      "tracker_url_remover",
    ],
  },
];

/** The advanced-search-syntax operators (the help page's grammar) — the
    server sends no keywords for this plugin, the chips come from here. */
const SYNTAX_OPERATORS = [
  "site:",
  "-site:",
  "filetype:",
  "before:",
  "after:",
  "intitle:",
  "inurl:",
  "intext:",
  "+word",
  "-word",
  '"phrase"',
];

/** ZJSearch-side labels for the built-in answerers (server strings stay
    untranslated — same rationale as PLUGIN_I18N in parts.tsx). */
const ANSWERER_I18N: Record<string, { description: StringKey; name: StringKey }> = {
  "Random value generator": { description: "answerer_random_desc", name: "answerer_random" },
  "Statistics functions": { description: "answerer_stats_desc", name: "answerer_stats" },
};

const ANSWERER_ICONS: Record<string, ReactNode> = {
  "Random value generator": <Dices className="size-4.5" />,
  "Statistics functions": <Sigma className="size-4.5" />,
};

/** One sortable row: the sort key is the LOCALIZED display name (the
    runtime locale's collation), the node the rendered row. */
type Row = { key: string; label: string; node: ReactNode };

export function PluginsTab({ data, form }: { data: PreferencesPageData; form: PreferencesForm }) {
  const t = useT();
  const locale = useLocale();
  const byId = new Map(data.plugins.map((plugin) => [plugin.id, plugin]));
  const grouped = new Set(PLUGIN_GROUPS.flatMap((group) => group.plugins));
  const others = data.plugins.filter((plugin) => !grouped.has(plugin.id));
  const keywordsOf = (plugin: PreferencesPageData["plugins"][number]): string[] =>
    plugin.id === "advanced_search_syntax" ? SYNTAX_OPERATORS : plugin.keywords;
  const answererLabels = (name: string, description: string) => {
    const keys = ANSWERER_I18N[name];
    return keys ? { description: t(keys.description), name: t(keys.name) } : { description, name };
  };

  return (
    <SettingsCard>
      {PLUGIN_GROUPS.map((group) => {
        const rows: Array<Row> = group.plugins.flatMap((id) => {
          const plugin = byId.get(id);
          if (!plugin) {
            return [];
          }
          return [
            {
              key: plugin.id,
              label: pluginLabels(plugin, t).name,
              node: (
                <PluginRow
                  enabled={form.plugins[plugin.id] ?? false}
                  icon={PLUGIN_ICONS[plugin.id] ?? FALLBACK_PLUGIN_ICON}
                  keywords={keywordsOf(plugin)}
                  onChange={(checked) => {
                    form.setPluginEnabled(plugin.id, checked);
                  }}
                  plugin={plugin}
                />
              ),
            },
          ];
        });
        if (group.id === "instant_answers") {
          // the answerers ARE instant answers — read-only rows in the same
          // section, sorted A→Z with the plugins
          for (const answerer of data.answerers) {
            const labels = answererLabels(answerer.name, answerer.description);
            rows.push({
              key: answerer.name,
              label: labels.name,
              node: (
                <SettingRow
                  description={
                    <>
                      {labels.description}
                      <span className="mt-1 flex flex-wrap gap-1">
                        {answerer.keywords.map((keyword) => (
                          <code className={CODE_CHIP} key={keyword}>
                            {keyword}
                          </code>
                        ))}
                      </span>
                    </>
                  }
                  icon={ANSWERER_ICONS[answerer.name] ?? FALLBACK_PLUGIN_ICON}
                  title={labels.name}
                />
              ),
            });
          }
        }
        const collate = collateFor(locale);
        rows.sort((a, b) => collate(a.label, b.label));
        if (rows.length === 0) {
          return null;
        }
        return (
          <Fragment key={group.id}>
            <SectionLabel label={t(group.id)} />
            {rows.map((row) => (
              <Fragment key={row.key}>{row.node}</Fragment>
            ))}
          </Fragment>
        );
      })}
      {others.length > 0 ? (
        <Fragment>
          <SectionLabel label={t("cat_other")} />
          {[...others]
            .sort((a, b) => collateFor(locale)(pluginLabels(a, t).name, pluginLabels(b, t).name))
            .map((plugin) => (
              <PluginRow
                enabled={form.plugins[plugin.id] ?? false}
                icon={PLUGIN_ICONS[plugin.id] ?? FALLBACK_PLUGIN_ICON}
                key={plugin.id}
                keywords={plugin.keywords}
                onChange={(checked) => {
                  form.setPluginEnabled(plugin.id, checked);
                }}
                plugin={plugin}
              />
            ))}
        </Fragment>
      ) : null}
    </SettingsCard>
  );
}
