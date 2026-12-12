export type {
  AiCapability,
  AnswerData,
  GlobalData,
  InfoboxData,
  LocaleInfo,
  ResultItem,
  SearchPageData,
  StockAnswerPayload,
  StockSeries,
  UnitEntry,
  WeatherItem,
} from "@hezhijie0327/zjdesign/results";

import type { GlobalData, SearchPageData, UnitEntry } from "@hezhijie0327/zjdesign/results";

// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Data contract between the SearXNG server (searx/templates/zjsearch) and this
 * React application.  Every type mirrors a JSON structure emitted by the
 * Jinja serialization macros in searx/templates/zjsearch/data/macros.html.
 */

// ------------------------------------------------------------------ globals

/** Per-result AI summary capability (zjsearch_ai): HMAC request token + the
    configured model label.  Absent from globals when the feature is off or
    unconfigured — the results UI hides its chips entirely then. */
// ------------------------------------------------------------------ results

/** One convertible unit of the unit-converter's dimension (same SI unit).
    Special (callable) converters — °C / °F / Bft — carry no factor and are
    implemented client-side. */
/** Structured payload of the special-query answers (see
    searx/plugins/{hash_plugin,self_info,time_zone,unit_converter,tor_check}.py
    and searx/answerers/{random,statistics}.py). */
export type LegacyAnswerData =
  | { kind: "hash"; algo: string; digest: string }
  | { kind: "stats"; func: string; args: string; result: string }
  | { kind: "time"; zone?: string; time: string; abbr?: string }
  | { kind: "self"; label: string; value: string }
  | { kind: "value"; value: string; swatch?: string }
  | {
      kind: "unit_conversion";
      from_value: string;
      from_unit: string;
      to_value: string;
      to_unit: string;
      units: UnitEntry[];
    }
  | { kind: "tor_check"; status: "error" | "not_tor" | "using_tor"; ip?: string; nodes?: string };

// -------------------------------------------------------------- preferences

export interface EngineEntry {
  name: string;
  shortcut: string;
  categories: string[];
  language: string;
  enable_http: boolean;
  weight: number;
  timeout: number;
  website: string;
  wikidata_id: string;
  disabled: boolean;
  stats_time: number | null;
  stats_rate80: number | null;
  stats_rate95: number | null;
  stats_result_count: number;
  warn_timeout: boolean;
  reliability: number | null;
  errors: string[];
  supports_safesearch: boolean;
  supports_time_range: boolean;
}

interface EngineGroup {
  group: string;
  group_bang: string;
  engines: EngineEntry[];
}

interface EngineTab {
  category: string;
  is_default: boolean;
  groups: EngineGroup[];
}

interface PluginInfo {
  id: string;
  name: string;
  description: string;
  section: string;
  enabled: boolean;
  keywords: string[];
  examples: string[];
  plugin: boolean;
}

export interface PreferencesPageData {
  globals: GlobalData;
  current_locale: string;
  locales: Record<string, string>;
  kv: {
    categories: string[];
    language: string;
    locale: string;
    autocomplete: string;
    favicon_resolver: string;
    safesearch: 0 | 1 | 2;
    theme: string;
    simple_style: string;
    results_on_new_tab: boolean;
    search_on_category_select: boolean;
    hotkeys: string;
    url_formatting: string;
    method: "GET" | "POST";
    image_proxy: boolean;
    query_in_title: boolean;
    doi_resolver: string;
    tokens: string;
  };
  autocomplete_backends: string[];
  favicon_resolver_names: string[];
  themes: string[];
  doi_resolvers: Record<string, string>;
  locked_preferences: string[];
  preferences_url_params: string;
  cookies: Array<{ name: string; value: string }>;
  answerers: Array<{ keywords: string[]; name: string; description: string; examples: string[]; plugin: boolean }>;
  plugins: PluginInfo[];
  engine_tabs: EngineTab[];
}

// -------------------------------------------------------------------- stats

export interface EngineStat {
  name: string;
  score: number | null;
  score_per_result: number | null;
  result_count: number | null;
  total: number | null;
  http: number | null;
  processing: number | null;
  total_p80: number | null;
  http_p80: number | null;
  processing_p80: number | null;
  total_p95: number | null;
  http_p95: number | null;
  processing_p95: number | null;
  reliability: number | null;
}

interface EngineError {
  secondary: boolean;
  exception_classname: string;
  log_message: string;
  percentage: number;
  log_parameters: string[];
  filename: string;
  line_no: number;
  function: string;
  code: string;
}

export interface StatsPageData {
  globals: GlobalData;
  sort_order: string;
  selected_engine_name: string;
  max_result_count: number;
  max_time: number;
  engines: EngineStat[];
  errors: EngineError[];
}

// --------------------------------------------------------------------- info

export interface InfoPageData {
  globals: GlobalData;
  active_pagename: string;
  active_title: string;
  active_html: string;
  pages: Array<{ pagename: string; locale: string; title: string }>;
}

// -------------------------------------------------------------- page union

export interface BasicPageData {
  globals: GlobalData;
}

/** Boot payload of the streamed search page when the search turned out to be
    a redirect (external bang `!!w`, instant-redirect preference): main.tsx
    navigates to `url` instead of rendering the app. */
export interface RedirectPageData {
  globals: GlobalData;
  url: string;
}

/** Boot payload of the streamed search page when the engines run failed
    (the HTTP status is already out by then): main.tsx renders a minimal
    error screen with `message` (server-localized). */
export interface ErrorPageData {
  globals: GlobalData;
  message: string;
}

/** The standalone AI thread page (`/zjsearch/ask/thread/<uuid>`): the
    payload carries
    the thread identity plus fresh capability tokens -- the conversation
    itself lives in the browser's storage (see lib/kb). */
export interface AiThreadPageData {
  globals: GlobalData;
  thread: string;
}

/** The knowledge-base page (`/zjsearch/knowledge`): the payload carries
    the globals (page identity + capability tokens) -- the library itself
    lives in the browser's PGlite store (see lib/kb). */
export interface KnowledgePageData {
  globals: GlobalData;
}

/** The AI Overview debug stage (`/zjsearch/debug/overview`): a QA-only
    synthetic host -- the real card lives on the results page and has no
    route of its own; the payload is just the page identity (the fixture
    streams live client-side, see OverviewDebugPage / AiDebugStage). */
export interface AiDebugPageData {
  globals: GlobalData;
}

export type AnyPageData =
  | SearchPageData
  | PreferencesPageData
  | StatsPageData
  | InfoPageData
  | AiThreadPageData
  | AiDebugPageData
  | KnowledgePageData
  | RedirectPageData
  | ErrorPageData
  | BasicPageData;

export function isSearchPageData(data: AnyPageData): data is SearchPageData {
  return data.globals.page === "results";
}

export function isPendingSearchData(data: AnyPageData | null): data is SearchPageData {
  return data !== null && data.globals.page === "results" && (data as SearchPageData).pending === true;
}

export function isRedirectPageData(data: AnyPageData): data is RedirectPageData {
  return data.globals.page === "redirect";
}

export function isErrorPageData(data: AnyPageData): data is ErrorPageData {
  return data.globals.page === "error";
}

export function isPreferencesPageData(data: AnyPageData): data is PreferencesPageData {
  return data.globals.page === "preferences";
}

export function isStatsPageData(data: AnyPageData): data is StatsPageData {
  return data.globals.page === "stats";
}

export function isInfoPageData(data: AnyPageData): data is InfoPageData {
  return data.globals.page === "info";
}

export function isAiThreadPageData(data: AnyPageData): data is AiThreadPageData {
  return data.globals.page === "ai_thread";
}

export function isAiDebugPageData(data: AnyPageData): data is AiDebugPageData {
  return data.globals.page === "ai_overview_debug";
}

export function isKnowledgePageData(data: AnyPageData): data is KnowledgePageData {
  return data.globals.page === "knowledge";
}

/** A drawer page's payload: knowledge / preferences / stats / info open as
 *  the slide-in panel and have no standalone page design — their addresses
 *  resolve to the home page with the drawer open (RouterProvider). */
export function isPanelPageData(
  data: AnyPageData | null,
): data is KnowledgePageData | PreferencesPageData | StatsPageData | InfoPageData {
  return (
    data !== null &&
    (isKnowledgePageData(data) || isPreferencesPageData(data) || isStatsPageData(data) || isInfoPageData(data))
  );
}
