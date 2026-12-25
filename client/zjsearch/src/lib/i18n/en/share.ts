// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

// Domain wordbook module: share. Composed in en.ts — add keys here and in the matching zh module.
export const enShare = {
  thread_resuming: "Reattaching to the research — restoring the timeline…",
  share_title: "Share",
  share_desc: "Create a public read-only link to this thread. Anyone with the link sees the thread's current state.",
  share_create: "Create link",
  share_minted: "Link created -- copy it now",
  share_expires: "Expiry",
  share_expires_never: "Never expires",
  share_expires_set: "Set an expiry",
  share_expires_date: "Expiry date",
  share_expires_time: "Expiry time",
  share_expires_at: "Expires {time}",
  share_expires_invalid: "The expiry must be in the future",
  share_revoke: "Revoke link",
  share_status_expired: "Expired",
  share_status_revoked: "Revoked",
  share_empty: "No share links yet",
  share_not_found_title: "Link unavailable",
  share_not_found_hint: "This share link is invalid, expired or was revoked.",
} as const;
