// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { StringKey } from "@/lib/i18n/en.ts";

// Domain wordbook module: stats. Composed in zh-CN.ts; mirrors en/stats.ts.
export const zhStats = {
  median: "中位数",
  processing: "处理",
  scores: "得分",
  errors_and_exceptions: "错误与异常",
  warnings: "警告",
  exception: "异常",
  message: "消息",
  percentage: "百分比",
  stats_engines_n: "{n} 个引擎",
  stats_time_slowest: "最慢引擎（中位耗时，秒）",
  stats_rel_label: "引擎可靠性分布",
  stats_rel_ok: "健康",
  stats_rel_warn: "波动",
  stats_rel_fail: "故障",
  score: "评分",
  stats_reset: "重置引擎统计",
  stats_reset_done: "统计已重置",
} satisfies Partial<Record<StringKey, string>>;
