// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { StringKey } from "@/lib/i18n/en.ts";

// Domain wordbook module: share. Composed in zh-CN.ts; mirrors en/share.ts.
export const zhShare = {
  thread_resuming: "正在接回研究——恢复时间线…",
  share_title: "分享",
  share_desc: "创建公开的只读链接，任何拿到链接的人都能看到这条线程的当前内容。",
  share_create: "创建链接",
  share_minted: "链接已创建，请复制",
  share_expires: "有效期",
  share_expires_never: "永久有效",
  share_expires_set: "设置有效期",
  share_expires_date: "到期日期",
  share_expires_time: "到期时间",
  share_expires_at: "{time} 到期",
  share_expires_invalid: "到期时间必须晚于现在",
  share_revoke: "撤销链接",
  share_status_expired: "已过期",
  share_status_revoked: "已撤销",
  share_empty: "还没有分享链接",
  share_not_found_title: "链接无法访问",
  share_not_found_hint: "链接不存在、已过期或已被撤销。",
} satisfies Partial<Record<StringKey, string>>;
