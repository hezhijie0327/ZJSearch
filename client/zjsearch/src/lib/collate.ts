// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Locale-keyed collator cache: nameCollator() builds an Intl.Collator per
 *  call, and the table sorts call it per comparison. One instance per locale
 *  is built once and reused. */

import { nameCollator } from "@hezhijie0327/zjdesign/i18n";

const cache = new Map<string, (a: string, b: string) => number>();

export function collateFor(locale: string): (a: string, b: string) => number {
  let collate = cache.get(locale);
  if (!collate) {
    collate = nameCollator(locale);
    cache.set(locale, collate);
  }
  return collate;
}
