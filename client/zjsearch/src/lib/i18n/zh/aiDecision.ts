// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { StringKey } from "@/lib/i18n/en.ts";

// Domain wordbook module: aiDecision. Composed in zh-CN.ts; mirrors en/aiDecision.ts.
export const zhAiDecision = {
  ai_decision_row: "决策模型",
  ai_decision_running: "判定中…",
  ai_decisions_card: "决策结果",
  ai_dec_judge: "模型判定",
  ai_dec_outline: "报告大纲",
  ai_dec_yes: "是",
  ai_dec_no: "否",
  ai_dec_confidence: "置信度",
  ai_dec_score: "评分",
} satisfies Partial<Record<StringKey, string>>;
