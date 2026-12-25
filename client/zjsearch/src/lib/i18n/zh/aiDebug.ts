// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { StringKey } from "@/lib/i18n/en.ts";

// Domain wordbook module: aiDebug. Composed in zh-CN.ts; mirrors en/aiDebug.ts.
export const zhAiDebug = {
  ai_debug: "调试",
  ai_debug_overview: "AI 概览调试台",
  ai_debug_stage: "AI 调试台",
  ai_debug_steer_lab: "引导队列实验台",
  ai_debug_steer_add: "排队一条引导（回车）——与宿主同语义：FIFO、上限 3 条",
  ai_debug_steer_boundary: "下一轮边界投递",
  ai_debug_steer_settle: "结束运行",
  ai_debug_steer_reset: "重置实验台",
  ai_debug_steer_host: "服务端队列（投递顺序）",
  ai_debug_steer_delivered: "已投递",
  ai_debug_steer_full: "队列已满——端点答 422（芯片转红）",
  ai_debug_steer_stale: "队列视图已过期——端点答 409（顺序回滚）",
  ai_debug_play: "从此处回放",
  ai_debug_pause: "暂停",
  ai_debug_step_back: "后退一事件",
  ai_debug_step_fwd: "前进一事件",
  ai_debug_restart: "重置场景",
  ai_debug_timeline: "事件时间线",
  ai_debug_error: "错误",
  ai_debug_raw: "原始响应（未渲染）",
  ai_debug_args: "原始参数",
  ai_debug_feed: "模型回执",
} satisfies Partial<Record<StringKey, string>>;
