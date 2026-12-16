// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge client's shared foundation: the capability token, the
    ordered write queue and the row/item shapes.  The store itself is now
    server-side (SQLite + zvec); this module keeps the client's queue and
    the JSON contract the UI consumes. */

// ------------------------------------------------------------- capability

let aiToken: string | null = null;
let knowledgeToken: string | null = null;

/** The page-data capabilities: the AI token (unused by the new store but
    kept for the ai package seam), the embed model label and the knowledge
    API token.  Called at boot and on every landing payload. */
export function configureKnowledge(tokens: { aiToken?: string; knowledgeToken?: string }): void {
  if (tokens.aiToken !== undefined) {
    aiToken = tokens.aiToken;
  }
  if (tokens.knowledgeToken !== undefined) {
    knowledgeToken = tokens.knowledgeToken;
  }
}

export function aiTokenValue(): string | null {
  return aiToken;
}

/** The HMAC token of the server knowledge API (page-data ``globals.knowledge``). */
export function knowledgeTokenValue(): string | null {
  return knowledgeToken;
}

// ------------------------------------------------------------------- rows

/** A fresh conversation identity (the thread url's uuid). */
export function newThreadId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(16)}-${Math.random().toString(16).slice(2, 10)}-4${Math.random().toString(16).slice(2, 11)}`;
}

/** The standalone AI thread page's address (this app owns its routes). */
export function threadUrl(id: string): string {
  return `/thread/${encodeURIComponent(id)}`;
}

export type KnowledgeKind = "run" | "source" | "document" | "call" | "task" | "clarify" | "template" | "memory";

/** One knowledge row as the UI consumes it (the server returns this shape
    verbatim -- camelCase, parsed JSON fields). */
export interface KnowledgeItem {
  id: string;
  kind: KnowledgeKind;
  threadId: string | null;
  runId: string | null;
  url: string | null;
  urlHash: string | null;
  host: string | null;
  title: string;
  body: string;
  tags: string[];
  status: string;
  n: number | null;
  refs: number;
  cited: number;
  updated: number;
  meta: Record<string, unknown>;
}

export function rowToItem(row: Record<string, unknown>): KnowledgeItem {
  let tags: string[] = [];
  try {
    const parsed = typeof row.tags === "string" ? JSON.parse(row.tags) : row.tags;
    if (Array.isArray(parsed)) {
      tags = parsed.map(String);
    }
  } catch {
    /* malformed json stays empty */
  }
  return {
    meta: (row.meta ?? {}) as Record<string, unknown>,
    id: String(row.id),
    kind: String(row.kind) as KnowledgeKind,
    threadId: row.threadId ? String(row.threadId) : null,
    runId: row.runId ? String(row.runId) : null,
    url: row.url ? String(row.url) : null,
    urlHash: row.urlHash ? String(row.urlHash) : null,
    host: row.host ? String(row.host) : null,
    title: String(row.title ?? ""),
    body: String(row.body ?? ""),
    tags,
    status: String(row.status ?? "done"),
    n: row.n === null || row.n === undefined ? null : Number(row.n),
    refs: Number(row.refs) || 0,
    cited: Number(row.cited) || 0,
    updated: Number(row.updated) || 0,
  };
}

// ---------------------------------------------------------- ordered queue

let queue: Promise<void> = Promise.resolve();

/** The client's ordered write path: mutations run in submission order so
    a settle never overtakes its start.  A failed task surfaces in the
    console (fire-and-forget callers would otherwise swallow it). */
export function enqueue<T>(task: () => Promise<T>): Promise<T> {
  const run = queue.then(task);
  queue = run.then(
    () => undefined,
    (err: unknown) => {
      console.warn("zjsearch knowledge: write failed", err);
    },
  );
  return run;
}

// ------------------------------------------------------------------ decode

export function safeParse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return {};
  }
}
