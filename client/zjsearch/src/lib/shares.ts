// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The public share-link client: the page-data capability (`globals.share`)
    and the `/api/v1/shares` calls.  A share is a read-only public link to
    an AI research thread (`/s/<token>`): the content is resolved LIVE at
    serve time, so a link always shows the thread's current state and dies
    with it.  The token rides the url, so the PUBLIC content fetch needs no
    capability at all -- only the owner's management calls do. */

import type { AiSearchAttachment } from "@/lib/aicontracts.ts";
import { apiPath, fetchJson } from "@/lib/http.ts";
import { safeParse } from "@/lib/kb/shared.ts";

export type ShareStatus = "active" | "expired" | "revoked";

export interface ShareRow {
  id: string;
  threadId: string;
  token: string;
  created: number;
  expires: number | null;
  revoked: number | null;
  status: ShareStatus;
}

export interface ShareContent {
  threadId: string;
  events: Array<{ runId: string; n: number; event: unknown; at: number }>;
  attachments: Map<string, AiSearchAttachment[]>;
}

// ------------------------------------------------------------- capability

let shareToken: string | null = null;

/** The page-data capability (`globals.share`): absent hides the entry. */
export function configureShares(cap: { tk?: string } | null | undefined): void {
  shareToken = cap?.tk ?? null;
}

export function shareAvailable(): boolean {
  return shareToken !== null;
}

function headers(json: boolean): Record<string, string> {
  return {
    ...(json ? { "Content-Type": "application/json" } : {}),
    "X-ZJ-Token": shareToken ?? "",
  };
}

// ------------------------------------------------------------------- api

export async function listShares(threadId: string): Promise<ShareRow[]> {
  const data = await fetchJson<{ shares: ShareRow[] }>(apiPath(`/shares?threadId=${encodeURIComponent(threadId)}`), {
    headers: headers(false),
  });
  return data.shares ?? [];
}

export async function createShare(threadId: string, expiresAt: number | null): Promise<ShareRow> {
  const data = await fetchJson<{ share: ShareRow }>(apiPath("/shares"), {
    body: JSON.stringify({ tk: shareToken ?? "", threadId, expiresAt }),
    headers: headers(true),
    method: "POST",
  });
  return data.share;
}

export async function revokeShare(id: string): Promise<void> {
  await fetchJson<{ ok: boolean }>(apiPath(`/shares/${encodeURIComponent(id)}`), {
    headers: headers(false),
    method: "DELETE",
  });
}

/** The share link a visitor opens: same origin, token in the path. */
export function shareUrl(token: string): string {
  return `${window.location.origin}/s/${encodeURIComponent(token)}`;
}

/** The PUBLIC lane (no tk -- the token IS the url): one share's live
    replay payload, normalized into the exact shapes `useAiSearch.resume`
    folds (loadThreadEvents' row contract + the attachments map). */
export async function loadShareContent(token: string): Promise<ShareContent> {
  const data = await fetchJson<{
    threadId: string;
    events: Array<{ runId: string; n: number; data: unknown; occurredAt: number }>;
    attachments: Record<string, AiSearchAttachment[]>;
  }>(`/s/${encodeURIComponent(token)}`, { method: "POST" });
  return {
    threadId: String(data.threadId ?? ""),
    events: (data.events ?? []).map((row) => ({
      runId: String(row.runId),
      n: Number(row.n) || 0,
      event: row.data && typeof row.data === "object" ? row.data : safeParse(String(row.data ?? "{}")),
      at: Number(row.occurredAt) || 0,
    })),
    attachments: new Map(Object.entries(data.attachments ?? {})),
  };
}
