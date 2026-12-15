// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge base's write projections, now HTTP: start/settle/archive/
    delete.  The shapes are the run snapshot the AI Search engine hands in;
    the server owns the transaction and the counters. */

import { deleteOp, ingestOp } from "@/lib/kb/api.ts";
import { enqueue } from "@/lib/kb/shared.ts";

export interface RunSnapshot {
  runNo: number;
  q: string;
  status: string;
  mode?: string;
  error?: string | null;
  answer?: string;
  startedAt?: number;
  endedAt?: number | null;
  stopped?: boolean;
  finish?: string | null;
  model?: string | null;
  usage?: unknown;
  halted?: unknown;
  title?: string;
  sources?: Array<{
    n?: number;
    url?: string;
    title?: string;
    netloc?: string;
    host?: string;
    favicon?: string;
    img?: string;
    category?: string;
    content?: string;
  }>;
  plan?: Array<{ title?: string; status?: string }>;
  sections?: Record<string, string>;
  sectionThink?: Record<string, string>;
  deck?: boolean;
  findings?: unknown[];
  gaps?: unknown[];
  clarify?: string | null;
  tags?: string[];
  stages?: string[];
  outline?: {
    title?: string;
    subtitle?: string;
    sections?: Array<{ id?: string; title?: string; status?: string }>;
  };
  steps?: Array<{
    kind: string;
    round?: number;
    calls?: Array<{
      id?: number;
      tool?: string;
      q?: string;
      url?: string;
      status?: string;
      chars?: number;
      text?: string;
      args?: Record<string, unknown>;
    }>;
  }>;
}

export interface OverviewUsage {
  model?: string | null;
  finish?: string | null;
  input?: number | null;
  output?: number | null;
  thoughts?: number | null;
  cached?: number | null;
  cache_write?: number | null;
  rerank?: { calls: number; tokens: number };
  decision?: { calls: number; tokens: number };
  embedding?: { calls: number; tokens: number };
}

export function startRun(threadId: string, run: { runNo: number; q: string; mode?: string; startedAt?: number }): void {
  void enqueue(() =>
    ingestOp("start", {
      threadId,
      runNo: run.runNo,
      q: run.q,
      mode: run.mode,
      startedAt: run.startedAt ?? Date.now(),
    }),
  );
}

/** Flatten the run's step calls into the server's call rows. */
function callsOf(run: RunSnapshot): Array<Record<string, unknown>> {
  const calls: Array<Record<string, unknown>> = [];
  for (const step of run.steps ?? []) {
    for (const call of step.calls ?? []) {
      if (call.id === undefined) {
        continue;
      }
      calls.push({
        id: String(call.id),
        tool: call.tool ?? step.kind,
        round: step.round ?? null,
        label: call.q ?? call.url ?? call.tool ?? "",
        text: call.text ?? "",
        status: call.status ?? "done",
      });
    }
  }
  return calls;
}

function reportOf(run: RunSnapshot): Record<string, unknown> | null {
  if (!run.outline) {
    return null;
  }
  return {
    title: run.outline.title ?? "",
    subtitle: run.outline.subtitle ?? "",
    deck: Boolean(run.deck),
    sections: run.outline.sections ?? [],
  };
}

export function settleRun(threadId: string, run: RunSnapshot): void {
  void enqueue(() =>
    ingestOp("settle", {
      threadId,
      runNo: run.runNo,
      q: run.q,
      status: run.status,
      mode: run.mode,
      model: run.model ?? null,
      answer: run.answer ?? "",
      usage: run.usage ?? null,
      phases: run.stages ?? [],
      sections: { texts: run.sections ?? {}, think: run.sectionThink ?? {} },
      report: reportOf(run),
      sources: run.sources ?? [],
      tags: run.tags ?? [],
      findings: run.findings ?? [],
      clarify: run.clarify ?? "",
      plan: run.plan ?? [],
      calls: callsOf(run),
      startedAt: run.startedAt ?? Date.now(),
      settledAt: run.endedAt ?? Date.now(),
    }),
  );
}

export function archiveDocument(url: string, title: string, markdown: string): void {
  if (!url || !markdown) {
    return;
  }
  void enqueue(() => ingestOp("archive", { url, title, body: markdown }));
}

export function archiveAttachments(
  threadId: string,
  runId: string,
  docs: Array<{ name: string; mime: string; text: string }>,
): Promise<void> {
  if (!docs.length) {
    return Promise.resolve();
  }
  return enqueue(() =>
    ingestOp("attachment_save", {
      threadId,
      runId,
      items: docs.map((doc) => ({
        kind: "file",
        mime: doc.mime,
        name: doc.name,
        data: doc.text,
      })),
    }),
  );
}

/** The embedding backfill is the server's job now (one writer thread). */
export async function embedPending(): Promise<void> {}

export async function renameThread(threadId: string, title: string): Promise<void> {
  await enqueue(() => ingestOp("rename_thread", { threadId, title }));
}

export function deleteItem(id: string): void {
  void enqueue(() => deleteOp("item", { id }));
}

export function deleteThread(threadId: string): void {
  void enqueue(() => deleteOp("thread", { id: threadId }));
}

export function deleteSource(url: string): void {
  void enqueue(() => deleteOp("source", { url }));
}

export function resetAll(): void {
  void enqueue(() => deleteOp("reset"));
}
