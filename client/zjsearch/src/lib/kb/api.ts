// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The one HTTP client of the server-side knowledge base: every lib/kb
    module speaks through these five calls (list / search / recall /
    ingest / delete), each carrying the page-data HMAC token.  One round
    trip per user action; the server owns the transaction boundaries. */

import { fetchJson } from "@/lib/http.ts";
import { knowledgeTokenValue } from "@/lib/kb/shared.ts";

async function post<T>(path: string, payload: Record<string, unknown>): Promise<T> {
  return fetchJson<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tk: knowledgeTokenValue() ?? "", ...payload }),
  });
}

export async function listOp<T>(op: string, extra: Record<string, unknown> = {}): Promise<T> {
  return post<T>("/zjsearch/knowledge/list", { op, ...extra });
}

export async function searchOp<T>(q: string, limit: number, kinds?: readonly string[]): Promise<T> {
  return post<T>("/zjsearch/knowledge/search", { q, limit, kinds });
}

export async function recallOp<T>(q: string, limit: number, kinds?: readonly string[], rerank = true): Promise<T> {
  return post<T>("/zjsearch/knowledge/recall", { q, limit, kinds, rerank });
}

export async function ingestOp(op: string, payload: Record<string, unknown> = {}): Promise<void> {
  await post<{ ok: boolean }>("/zjsearch/knowledge/ingest", { op, payload });
}

export async function deleteOp(op: string, extra: Record<string, unknown> = {}): Promise<void> {
  await post<{ ok: boolean }>("/zjsearch/knowledge/delete", { op, ...extra });
}
