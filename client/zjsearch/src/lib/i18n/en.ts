// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** English source strings — composed from ./en/<domain>.ts domain modules.
    Add new keys to the matching domain module (and its zh/ counterpart);
    this barrel defines the StringKey union that drives t() type safety. */

import { enAi } from "@/lib/i18n/en/ai.ts";
import { enAiBrowser } from "@/lib/i18n/en/aiBrowser.ts";
import { enAiCalendar } from "@/lib/i18n/en/aiCalendar.ts";
import { enAiDebug } from "@/lib/i18n/en/aiDebug.ts";
import { enAiDecision } from "@/lib/i18n/en/aiDecision.ts";
import { enAiRun } from "@/lib/i18n/en/aiRun.ts";
import { enCore } from "@/lib/i18n/en/core.ts";
import { enHelp } from "@/lib/i18n/en/help.ts";
import { enKnowledge } from "@/lib/i18n/en/knowledge.ts";
import { enMe } from "@/lib/i18n/en/me.ts";
import { enPreferences } from "@/lib/i18n/en/preferences.ts";
import { enSchedules } from "@/lib/i18n/en/schedules.ts";
import { enSearch } from "@/lib/i18n/en/search.ts";
import { enShare } from "@/lib/i18n/en/share.ts";
import { enStats } from "@/lib/i18n/en/stats.ts";
import { enTemplates } from "@/lib/i18n/en/templates.ts";
import { enWidgets } from "@/lib/i18n/en/widgets.ts";

export const EN = {
  ...enCore,
  ...enSearch,
  ...enPreferences,
  ...enStats,
  ...enHelp,
  ...enWidgets,
  ...enKnowledge,
  ...enMe,
  ...enSchedules,
  ...enTemplates,
  ...enShare,
  ...enAiBrowser,
  ...enAiCalendar,
  ...enAiDecision,
  ...enAiDebug,
  ...enAiRun,
  ...enAi,
};

export type StringKey = keyof typeof EN;
