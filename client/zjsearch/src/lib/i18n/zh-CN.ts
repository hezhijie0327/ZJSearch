// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Simplified Chinese catalog — composed from ./zh/<domain>.ts domain modules
    mirroring ./en/<domain>.ts. The Record<StringKey, string> annotation makes
    a missing or misspelled key a compile error, so it can never drift from EN. */

import type { StringKey } from "@/lib/i18n/en.ts";
import { zhAi } from "@/lib/i18n/zh/ai.ts";
import { zhAiBrowser } from "@/lib/i18n/zh/aiBrowser.ts";
import { zhAiCalendar } from "@/lib/i18n/zh/aiCalendar.ts";
import { zhAiDebug } from "@/lib/i18n/zh/aiDebug.ts";
import { zhAiDecision } from "@/lib/i18n/zh/aiDecision.ts";
import { zhAiRun } from "@/lib/i18n/zh/aiRun.ts";
import { zhCore } from "@/lib/i18n/zh/core.ts";
import { zhHelp } from "@/lib/i18n/zh/help.ts";
import { zhKnowledge } from "@/lib/i18n/zh/knowledge.ts";
import { zhMe } from "@/lib/i18n/zh/me.ts";
import { zhPreferences } from "@/lib/i18n/zh/preferences.ts";
import { zhSchedules } from "@/lib/i18n/zh/schedules.ts";
import { zhSearch } from "@/lib/i18n/zh/search.ts";
import { zhShare } from "@/lib/i18n/zh/share.ts";
import { zhStats } from "@/lib/i18n/zh/stats.ts";
import { zhTemplates } from "@/lib/i18n/zh/templates.ts";
import { zhWidgets } from "@/lib/i18n/zh/widgets.ts";

export const ZH_CN: Record<StringKey, string> = {
  ...zhCore,
  ...zhSearch,
  ...zhPreferences,
  ...zhStats,
  ...zhHelp,
  ...zhWidgets,
  ...zhKnowledge,
  ...zhMe,
  ...zhSchedules,
  ...zhTemplates,
  ...zhShare,
  ...zhAiBrowser,
  ...zhAiCalendar,
  ...zhAiDecision,
  ...zhAiDebug,
  ...zhAiRun,
  ...zhAi,
};
