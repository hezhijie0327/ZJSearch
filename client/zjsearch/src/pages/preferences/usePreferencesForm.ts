// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * All preference form state plus the auto-save machinery.  Every change is
 * debounced and POSTed with the exact form semantics of upstream
 * /preferences (Preferences.parse_form): absent booleans are false, and the
 * `engine_*` / `plugin_*` keys are REVERSED — a posted key marks that engine
 * or plugin as disabled, so we send exactly the disabled set (omitted keys
 * are re-enabled by the server).
 */

import { toast } from "@hezhijie0327/zjdesign";
import { useEffect, useMemo, useRef, useState } from "react";
import { apiPath, errorMessage, fetchJson } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import type { PreferencesPageData } from "@/lib/types.ts";

function defaultEnginesMap(data: PreferencesPageData): Record<string, boolean> {
  const map: Record<string, boolean> = {};
  for (const tabInfo of data.engine_tabs) {
    for (const group of tabInfo.groups) {
      for (const engine of group.engines) {
        map[`${engine.name}__${tabInfo.category}`] = !engine.disabled;
      }
    }
  }
  return map;
}

export function usePreferencesForm(data: PreferencesPageData) {
  const kv = data.kv;
  const t = useT();

  const [savedAt, setSavedAt] = useState(0);

  // form state
  const [categories, setCategories] = useState<string[]>(kv.categories);
  const [language, setLanguage] = useState(kv.language);
  const [autocomplete, setAutocomplete] = useState(kv.autocomplete);
  const [faviconResolver, setFaviconResolver] = useState(kv.favicon_resolver);
  const [safesearch, setSafesearch] = useState(String(kv.safesearch));
  const [tokens, setTokens] = useState(kv.tokens);
  // kv.doi_resolver is the resolver NAME (upstream's choice set —
  // globals.doi_resolver is the URL twin, for DOI link rewriting only);
  // a stale value that is not a configured name falls back to ""
  const [doiResolver, setDoiResolver] = useState(kv.doi_resolver in data.doi_resolvers ? kv.doi_resolver : "");
  const [locale, setLocale] = useState(kv.locale);
  const [theme, setTheme] = useState(kv.theme);
  const [themeStyle, setThemeStyle] = useState<string>(kv.simple_style);
  const [resultsOnNewTab, setResultsOnNewTab] = useState(kv.results_on_new_tab);
  const [searchOnCategorySelect, setSearchOnCategorySelect] = useState(kv.search_on_category_select);
  const [hotkeys, setHotkeys] = useState(kv.hotkeys);
  const [urlFormatting, setUrlFormatting] = useState(kv.url_formatting);
  const [method, setMethod] = useState<"GET" | "POST">(kv.method);
  const [imageProxy, setImageProxy] = useState(kv.image_proxy);
  const [queryInTitle, setQueryInTitle] = useState(kv.query_in_title);
  // pristine per-engine defaults — the restore action seeds from it; the
  // setters always replace the map, so the memo object is never mutated
  const defaultEngines = useMemo(() => defaultEnginesMap(data), [data]);
  const [engines, setEngines] = useState<Record<string, boolean>>(defaultEngines);
  const [plugins, setPlugins] = useState<Record<string, boolean>>(() => {
    const map: Record<string, boolean> = {};
    for (const plugin of data.plugins) {
      map[plugin.id] = plugin.enabled;
    }
    return map;
  });
  // a fresh payload (the drawer refetches on every open) must refresh the
  // table-wide map: the reversed engine_* form semantics would otherwise
  // post LAST session's state over today's server truth
  useEffect(() => {
    setEngines(defaultEngines);
  }, [defaultEngines]);

  const toggleEngine = (key: string, value: boolean) => {
    setEngines((prev) => ({ ...prev, [key]: value }));
  };
  const [pastedHash, setPastedHash] = useState("");
  const setPluginEnabled = (id: string, enabled: boolean) => {
    setPlugins((prev) => ({ ...prev, [id]: enabled }));
  };
  const setAllEngines = (keys: string[], value: boolean) => {
    setEngines((prev) => {
      const next = { ...prev };
      for (const key of keys) {
        next[key] = value;
      }
      return next;
    });
  };

  // snapshot of every saved field, used to detect changes
  const formSignature = JSON.stringify([
    categories,
    language,
    autocomplete,
    faviconResolver,
    safesearch,
    tokens,
    doiResolver,
    locale,
    theme,
    themeStyle,
    hotkeys,
    urlFormatting,
    method,
    imageProxy,
    queryInTitle,
    resultsOnNewTab,
    searchOnCategorySelect,
    engines,
    plugins,
    pastedHash,
  ]);

  const initialized = useRef(false);

  // biome-ignore lint/correctness/useExhaustiveDependencies: formSignature covers all saved fields
  useEffect(() => {
    // skip the initial mount: nothing changed yet, posting would corrupt
    // the reversed engine/plugin sets
    if (!initialized.current) {
      initialized.current = true;
      return;
    }
    const timer = window.setTimeout(() => {
      // the engine/plugin keys are TABLE-WIDE (an absent key re-enables the
      // engine into the cookie): a save while the table never loaded would
      // permanently re-enable EVERY engine — refuse to post instead
      if (Object.keys(engines).length === 0 || Object.keys(plugins).length === 0) {
        return;
      }
      // the ONE preferences document (the server stores it per account):
      // the table-wide grammar rides as JSON, the missing keys stay
      // absent (the server re-enables what the payload omits)
      const body: Record<string, string> = {
        language,
        autocomplete,
        favicon_resolver: faviconResolver,
        safesearch,
        theme,
        hotkeys,
        url_formatting: urlFormatting,
        method,
        doi_resolver: doiResolver,
        tokens,
      };
      if (resultsOnNewTab) {
        body.results_on_new_tab = "on";
      }
      if (searchOnCategorySelect) {
        body.search_on_category_select = "on";
      }
      if (imageProxy) {
        body.image_proxy = "on";
      }
      if (queryInTitle) {
        body.query_in_title = "on";
      }
      if (pastedHash.trim()) {
        // the export/import round trip: the compressed blob upstream's
        // decoder understands (the old form's `preferences=` field)
        body.preferences = pastedHash.trim();
      }
      for (const category of categories) {
        body[`category_${category}`] = "on";
      }
      for (const [key, allowed] of Object.entries(engines)) {
        if (!allowed) {
          body[`engine_${key.replaceAll(" ", "_")}`] = "on";
        }
      }
      for (const [id, enabled] of Object.entries(plugins)) {
        if (!enabled) {
          body[`plugin_${id}`] = "on";
        }
      }
      // fetchJson throws on non-2xx, so "saved" only ever reports real
      // successes; a failed save leaves the state untouched and the next
      // change re-fires the debounced save
      void fetchJson(apiPath("/preferences"), {
        body: JSON.stringify(body),
        headers: { "Content-Type": "application/json" },
        method: "PATCH",
      })
        .then(() => {
          setSavedAt(Date.now());
        })
        .catch((err: unknown) => {
          toast(errorMessage(err, t("save_failed")), "danger");
        });
    }, 600);
    return () => {
      window.clearTimeout(timer);
    };
  }, [formSignature]);

  return {
    savedAt,
    categories,
    setCategories,
    language,
    setLanguage,
    autocomplete,
    setAutocomplete,
    faviconResolver,
    setFaviconResolver,
    safesearch,
    setSafesearch,
    tokens,
    setTokens,
    doiResolver,
    setDoiResolver,
    locale,
    setLocale,
    theme,
    setTheme,
    themeStyle,
    setThemeStyle,
    resultsOnNewTab,
    setResultsOnNewTab,
    searchOnCategorySelect,
    setSearchOnCategorySelect,
    hotkeys,
    setHotkeys,
    urlFormatting,
    setUrlFormatting,
    method,
    setMethod,
    imageProxy,
    setImageProxy,
    queryInTitle,
    setQueryInTitle,
    engines,
    toggleEngine,
    setAllEngines,
    plugins,
    setPluginEnabled,
    pastedHash,
    setPastedHash,
  };
}

export type PreferencesForm = ReturnType<typeof usePreferencesForm>;
