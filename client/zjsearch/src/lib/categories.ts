// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Category vocabulary is package logic now (`@hezhijie0327/zjdesign/ai`):
 * the server ships open-ended ids, the family catalog owns the labels.
 * This wrapper keeps the app's strict Translate signature and supplies the
 * sanctioned widening adapter.
 */

import {
  categoryLabel as packageCategoryLabel,
  engineGroupLabel as packageEngineGroupLabel,
} from "@hezhijie0327/zjdesign/ai";
import { asAiTranslate } from "@hezhijie0327/zjdesign/i18n";
import type { Translate } from "@/lib/i18n/instance.ts";

export function categoryLabel(category: string, t: Translate): string {
  return packageCategoryLabel(category, asAiTranslate(t));
}

export function engineGroupLabel(group: string, t: Translate): string {
  return packageEngineGroupLabel(group, asAiTranslate(t));
}
