// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Dropdown, type DropdownOption, SettingRow, Switch } from "@hezhijie0327/zjdesign";
import { CODE_CHIP } from "@hezhijie0327/zjdesign/styles";
import { AlertTriangle, ExternalLink, Sparkle } from "lucide-react";
import { type ReactNode, type RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "@/components/Link.tsx";
import { loadEngineDescriptions } from "@/lib/engineDescriptions.ts";
import { type StringKey, type Translate, useT } from "@/lib/i18n/instance.ts";
import type { EngineEntry } from "@/lib/types.ts";

export function Select({
  value,
  options,
  onChange,
  ariaLabel,
}: {
  value: string;
  options: DropdownOption[];
  onChange: (value: string) => void;
  ariaLabel?: string;
}) {
  return (
    <div className="w-full sm:w-60">
      <Dropdown align="end" ariaLabel={ariaLabel} onChange={onChange} options={options} value={value} variant="boxed" />
    </div>
  );
}

/** ZJSearch-side translations for the plugins our deployments ship (the
    upstream server catalogs only cover upstream plugins and searx/ stays
    untouched). Unknown plugin ids fall back to the server strings. */
const PLUGIN_I18N: Record<string, { description: StringKey; name: StringKey }> = {
  advanced_search_syntax: {
    description: "plugin_advanced_search_syntax_desc",
    name: "plugin_advanced_search_syntax",
  },
  ahmia_filter: { description: "plugin_ahmia_filter_desc", name: "plugin_ahmia_filter" },
  bm25_reranker: { description: "plugin_bm25_reranker_desc", name: "plugin_bm25_reranker" },
  calculator: { description: "plugin_calculator_desc", name: "plugin_calculator" },
  currency_convert: { description: "plugin_currency_convert_desc", name: "plugin_currency_convert" },
  hash_plugin: { description: "plugin_hash_plugin_desc", name: "plugin_hash_plugin" },
  hostnames: { description: "plugin_hostnames_desc", name: "plugin_hostnames" },
  infiniteScroll: { description: "plugin_infinite_scroll_desc", name: "plugin_infinite_scroll" },
  oa_doi_rewrite: { description: "plugin_oa_doi_rewrite_desc", name: "plugin_oa_doi_rewrite" },
  self_info: { description: "plugin_self_info_desc", name: "plugin_self_info" },
  stock_quote: { description: "plugin_stock_quote_desc", name: "plugin_stock_quote" },
  time_zone: { description: "plugin_time_zone_desc", name: "plugin_time_zone" },
  tor_check: { description: "plugin_tor_check_desc", name: "plugin_tor_check" },
  tracker_url_remover: {
    description: "plugin_tracker_url_remover_desc",
    name: "plugin_tracker_url_remover",
  },
  unit_converter: { description: "plugin_unit_converter_desc", name: "plugin_unit_converter" },
};

export function pluginLabels(
  plugin: { id: string; name: string; description: string },
  t: Translate,
): { description: string; name: string } {
  const keys = PLUGIN_I18N[plugin.id];
  return keys
    ? { description: t(keys.description), name: t(keys.name) }
    : { description: plugin.description, name: plugin.name };
}

/** Query-trigger usage examples for the plugins our deployments ship —
    mirrors the HelpModal widgets column 1:1 (the server PluginInfo leaves
    keywords/examples empty for most of them, so the chips would never
    render from the payload alone).  PluginRow falls back to these when the
    server carries none. */
const PLUGIN_KEYWORDS: Record<string, string[]> = {
  calculator: ["1+2"],
  currency_convert: ["5 usd to cny"],
  hash_plugin: ["md5 hello"],
  self_info: ["ip", "user-agent"],
  stock_quote: ["$AAPL", "AAPL stock"],
  time_zone: ["time Berlin"],
  tor_check: ["tor-check"],
  unit_converter: ["5m to cm"],
};

export function PluginRow({
  plugin,
  enabled,
  onChange,
  icon,
  keywords,
}: {
  plugin: { id: string; name: string; description: string };
  enabled: boolean;
  onChange: (checked: boolean) => void;
  icon?: ReactNode;
  keywords?: string[];
}) {
  const t = useT();
  const labels = pluginLabels(plugin, t);
  // query plugins carry their trigger keywords — show them as code chips so
  // the plugins tab keeps the documentation the old query table had; the
  // server payload wins when it carries some (upstream PluginInfo), the
  // local usage examples fill the rest
  const chips = keywords && keywords.length > 0 ? keywords : PLUGIN_KEYWORDS[plugin.id];
  const description: ReactNode =
    chips && chips.length > 0 ? (
      <>
        {labels.description}
        <span className="mt-1 flex flex-wrap gap-1">
          {chips.map((keyword) => (
            <code className={CODE_CHIP} key={keyword}>
              {keyword}
            </code>
          ))}
        </span>
      </>
    ) : (
      labels.description
    );
  return (
    <SettingRow description={description} icon={icon ?? <Sparkle className="size-4.5" />} title={labels.name}>
      <Switch checked={enabled} label={labels.name} onChange={onChange} />
    </SettingRow>
  );
}

// ------------------------------------------------------------------ engines

/** The engine info card, portal-rendered at document.body with fixed
    positioning: the engine table's overflow-x-auto wrapper computes
    overflow-y:auto, so an absolutely positioned card extending past the
    last row was clipped against it (the tooltip "stuck at the bottom" on
    single-row tables).  Opens below the anchor, flips above when the
    viewport has no room, and re-places itself on every scroll/resize while
    open.  Hover/focus/pin state is the row's (EngineTable). */
export function EngineTooltip({
  anchorRef,
  engine,
  open,
}: {
  anchorRef: RefObject<HTMLButtonElement | null>;
  engine: EngineEntry;
  open: boolean;
}) {
  const t = useT();
  const [desc, setDesc] = useState<{ text: string; source: string } | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  useEffect(() => {
    void loadEngineDescriptions().then((map) => {
      const entry = map[engine.name];
      if (entry) {
        setDesc({ text: entry[0], source: entry[1] });
      }
    });
  }, [engine.name]);

  const place = useCallback(() => {
    const anchor = anchorRef.current;
    const panel = panelRef.current;
    if (!anchor || !panel) {
      return;
    }
    const a = anchor.getBoundingClientRect();
    const gap = 6;
    const spaceBelow = window.innerHeight - a.bottom;
    const flip = panel.offsetHeight + gap > spaceBelow && a.top > spaceBelow;
    const left = Math.min(Math.max(8, a.left), window.innerWidth - panel.offsetWidth - 8);
    setPos({ left, top: flip ? a.top - panel.offsetHeight - gap : a.bottom + gap });
  }, [anchorRef]);

  // settle before the first paint (no flicker)
  useLayoutEffect(() => {
    if (open) {
      place();
    }
  }, [open, place]);
  // the async description changes the panel height — re-place on it
  useLayoutEffect(() => {
    if (open && desc) {
      place();
    }
  }, [open, desc, place]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const reposition = () => place();
    window.addEventListener("scroll", reposition, true);
    window.addEventListener("resize", reposition);
    return () => {
      window.removeEventListener("scroll", reposition, true);
      window.removeEventListener("resize", reposition);
    };
  }, [open, place]);

  if (!open) {
    return null;
  }
  return createPortal(
    <div
      className={`pointer-events-none fixed z-90 w-80 rounded-xl border border-line bg-surface p-3 text-xs shadow-pop ${pos ? "" : "invisible"}`}
      ref={panelRef}
      style={pos ? { left: pos.left, top: pos.top } : undefined}
    >
      {desc ? (
        <p className="text-ink-2">
          {desc.text}{" "}
          <i className="text-ink-3">
            ({t("source")}: {desc.source})
          </i>
        </p>
      ) : (
        <p className="text-ink-3">…</p>
      )}
      {engine.website ? (
        <p className="mt-1.5 truncate">
          <a
            className="inline-flex items-center gap-1 text-accent hover:underline"
            href={engine.website}
            rel="noreferrer"
            target="_blank"
          >
            {engine.website}
            <ExternalLink className="size-3" />
          </a>
        </p>
      ) : null}
      {engine.wikidata_id ? (
        <p className="mt-1.5 truncate">
          <a
            className="inline-flex items-center gap-1 text-accent hover:underline"
            dir="ltr"
            href={`https://www.wikidata.org/wiki/${engine.wikidata_id}`}
            rel="noreferrer"
            target="_blank"
          >
            wikidata.org/wiki/{engine.wikidata_id}
            <ExternalLink className="size-3" />
          </a>
        </p>
      ) : null}
      {engine.enable_http ? (
        <p className="mt-1.5 inline-flex items-center gap-1 text-warning">
          <AlertTriangle className="size-3.5" /> {t("no_https")}
        </p>
      ) : null}
      <p className="mt-1.5 flex flex-wrap gap-1">
        <span className="text-ink-3">{t("bang")}:</span>
        {[engine.name, engine.shortcut].map((bang) => (
          <code className={CODE_CHIP} key={bang}>
            !{bang.replaceAll(" ", "_")}
          </code>
        ))}
      </p>
      {engine.errors.length > 0 ? (
        <p className="mt-1.5">
          <Link className="text-accent hover:underline" href={`/stats?engine=${encodeURIComponent(engine.name)}`}>
            {t("view_error_logs")}
          </Link>
        </p>
      ) : null}
    </div>,
    document.body,
  );
}
