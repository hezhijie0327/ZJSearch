// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The one HTTP client of the server-side knowledge base: every lib/kb
    module speaks through these five calls (list / search / recall /
    ingest / delete), each carrying the page-data HMAC token.  One round
    trip per user action; the server owns the transaction boundaries. */

import { apiPath, fetchJson } from "@/lib/http.ts";
import { knowledgeTokenValue } from "@/lib/kb/shared.ts";

async function post<T>(path: string, payload: Record<string, unknown>): Promise<T> {
  return fetchJson<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tk: knowledgeTokenValue() ?? "", ...payload }),
  });
}

export async function listOp<T>(op: string, extra: Record<string, unknown> = {}): Promise<T> {
  return post<T>(apiPath("/kb/query"), { op, ...extra });
}

export async function searchOp<T>(q: string, limit: number, kinds?: readonly string[]): Promise<T> {
  return post<T>(apiPath("/kb/search"), { q, limit, kinds });
}

export async function recallOp<T>(q: string, limit: number, kinds?: readonly string[], rerank = true): Promise<T> {
  return post<T>(apiPath("/kb/recall"), { q, limit, kinds, rerank });
}

export async function ingestOp(op: string, payload: Record<string, unknown> = {}): Promise<void> {
  await post<{ ok: boolean }>(apiPath("/kb/ingest"), { op, payload });
}

export async function deleteOp(op: string, extra: Record<string, unknown> = {}): Promise<void> {
  // the item deletes are DELETE on the items collection (the selector
  // rides the body); the whole-library reset is DELETE /api/v1/kb
  await fetchJson<{ ok: boolean }>(apiPath("/kb/items"), {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tk: knowledgeTokenValue() ?? "", op, ...extra }),
  });
}

export async function resetOp(): Promise<void> {
  await fetchJson<{ ok: boolean }>(apiPath("/kb"), {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tk: knowledgeTokenValue() ?? "" }),
  });
}
