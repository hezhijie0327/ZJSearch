// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * ZJSearch maintains its own UI string catalog instead of relying on the
 * upstream searx/translations catalogs: English is the source, and every
 * other locale falls back to English key by key. Strings are looked up by
 * key with useT() / t("key").
 *
 * Adding a language takes exactly two edits:
 *   1. create ./i18n/<tag>.ts exporting `Record<StringKey, string>` (a
 *      Partial is fine — missing keys render English),
 *   2. register it in CATALOGS below and teach themeLocaleTag() to resolve
 *      the browser locale tags onto it.
 *
 * The catalogs themselves live in ./i18n/; StringKey keeps call sites and
 * translations honest at compile time.
 */

import type { ZjLocale } from "@hezhijie0327/zjdesign/i18n";
import { createContext, useContext, useMemo } from "react";
import { EN, type StringKey } from "@/lib/i18n/en.ts";
import { ZH_CN } from "@/lib/i18n/zh-CN.ts";
import type { LocaleInfo } from "@/lib/types.ts";

export type { StringKey };
/** Interpolation values for `{name}` placeholders in catalog strings
    (DESIGN.md §10). */
export type TranslateParams = Record<string, string | number>;
export type Translate = (key: StringKey, params?: TranslateParams) => string;

/** Language picker options shared by the results filter row and the
    preferences general tab: default [all], autodetect (optionally annotated
    with the detected language), then the instance locales sorted by name,
    each carrying its tag + flag. `whitelist` (globals.search_languages as a
    Set) drops the rows the server would silently refuse on a preference
    save -- search-time language params stay unrestricted either way. */
export function languageOptions(
  locales: LocaleInfo[],
  t: Translate,
  locale?: string,
  autodetectSuffix?: string,
  whitelist?: ReadonlySet<string> | null,
): Array<{ value: string; label: string }> {
  const rows = [
    { value: "all", label: `${t("default_language")} [all]` },
    { value: "auto", label: autodetectSuffix ? `${t("autodetect")} (${autodetectSuffix})` : t("autodetect") },
    ...sortByName(locales, (item) => item.name, locale ?? "en").map((item) => ({
      value: item.tag,
      label: `${item.name}${item.country ? `-${item.country}` : ""} [${item.tag}] ${item.flag}`,
    })),
  ];
  return whitelist ? rows.filter((row) => whitelist.has(row.value)) : rows;
}

/** Catalogs keyed by their locale tag; the catalog file name IS the tag. */
const CATALOGS: Record<ZjLocale, Partial<Record<StringKey, string>>> = {
  en: EN,
  "zh-CN": ZH_CN,
};

export type CatalogTag = ZjLocale;

/** Resolve any BCP-47 tag the server may send onto a catalog we ship.
    Simplified Chinese only (zh-CN, zh-Hans-CN, zh); Traditional stays
    English until someone contributes it. */
/** Resolve a raw locale to the SHIPPED catalog tag ("zh-CN" | "en") --
    the AI reply-language param travels as this tag so the server maps it
    to a language name without re-implementing the fallback rule. */
export function themeLocaleTag(locale: string): CatalogTag {
  const tag = locale.toLowerCase();
  if (tag.startsWith("zh") && !tag.includes("hant")) {
    return "zh-CN";
  }
  return "en";
}

export const I18nContext = createContext<string>("en");
/** The locale setter channel (the header toggle flips the client state). */
export const LocaleSetterContext = createContext<(tag: string) => void>(() => {});

/** The active UI locale tag (server preference mirrored by the client). */
export function useLocale(): string {
  return useContext(I18nContext);
}

export function useLocaleSetter(): (tag: string) => void {
  return useContext(LocaleSetterContext);
}

export function useT(): Translate {
  const locale = useContext(I18nContext);
  // memoized so `t` keeps a stable identity across renders — callers put it
  // in effect deps, and an unstable identity would re-run them needlessly
  return useMemo(() => translateFor(locale), [locale]);
}

/** The family NAME-sort collator bound to the active UI locale (zh sorts
    CJK by pinyin/hanzi, en alphabetically — DESIGN.md, the Shared i18n
    row). Every list sorted by a display name rides this. */
export function useNameCollator(): (a: string, b: string) => number {
  const locale = useContext(I18nContext);
  return useMemo(() => nameCollator(locale), [locale]);
}

/** Context-free translate for non-React callers (document.title in the
    router); resolves the catalog from an explicit locale tag. */
export function translateFor(locale: string): Translate {
  const catalog = CATALOGS[themeLocaleTag(locale)] ?? EN;
  return (key, params) => {
    const template = catalog[key] ?? EN[key] ?? key;
    if (!params) {
      return template;
    }
    return template.replace(/\{(\w+)\}/g, (match, name: string) => (name in params ? String(params[name]) : match));
  };
}

import { nameCollator, sortByName } from "@hezhijie0327/zjdesign/i18n";
