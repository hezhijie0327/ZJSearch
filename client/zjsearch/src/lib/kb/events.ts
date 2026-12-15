// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The run-event stream, now server-persisted.  The client still buffers
    and numbers the live events (the wire order is the client's), flushes
    them in debounced batches and reads them back for replays/resume. */

import { deleteOp, ingestOp, listOp } from "@/lib/kb/api.ts";
import { enqueue, safeParse } from "@/lib/kb/shared.ts";

const seqCounters = new Map<string, number>();
const evtBuffers = new Map<string, Array<{ n: number; event: unknown; at: number }>>();
let evtFlushTimer: number | null = null;

export function appendRunEvents(runId: string, events: unknown[]): void {
  if (events.length === 0) {
    return;
  }
  let seq = seqCounters.get(runId) ?? 0;
  const buffer = evtBuffers.get(runId) ?? [];
  for (const event of events) {
    seq += 1;
    buffer.push({ n: seq, event, at: Date.now() });
  }
  seqCounters.set(runId, seq);
  evtBuffers.set(runId, buffer);
  if (evtFlushTimer === null) {
    evtFlushTimer = window.setTimeout(() => {
      evtFlushTimer = null;
      void flushRunEvents();
    }, 1500);
  }
}

async function flushRun(runId: string): Promise<void> {
  const buffer = evtBuffers.get(runId);
  if (!buffer || buffer.length === 0) {
    return;
  }
  evtBuffers.delete(runId);
  try {
    await ingestOp("events", {
      runId,
      events: buffer.map((entry) => ({ n: entry.n, data: entry.event, occurredAt: entry.at })),
    });
  } catch (error) {
    const existing = evtBuffers.get(runId) ?? [];
    const merged = [...buffer, ...existing];
    merged.sort((a, b) => a.n - b.n);
    evtBuffers.set(runId, merged);
    throw error;
  }
}

export async function flushRunEventsBody(runId?: string): Promise<void> {
  const ids = runId ? [runId] : [...evtBuffers.keys()];
  for (const id of ids) {
    await flushRun(id);
  }
}

function flushRunEvents(runId?: string): Promise<void> {
  return enqueue(() => flushRunEventsBody(runId));
}

export async function loadRunEvents(runId: string): Promise<Array<{ n: number; event: unknown; at: number }>> {
  const response = await listOp<{ events: Array<{ n: number; data: unknown; occurredAt: number }> }>("events", {
    runId,
  });
  return (response.events ?? []).map((row) => ({
    n: Number(row.n) || 0,
    event: row.data && typeof row.data === "object" ? row.data : safeParse(String(row.data ?? "{}")),
    at: Number(row.occurredAt) || 0,
  }));
}

export function seedSeqCounter(runId: string, storedMax: number): void {
  if (storedMax > (seqCounters.get(runId) ?? 0)) {
    seqCounters.set(runId, storedMax);
  }
}

export async function seedSeqCounterFromStore(runId: string): Promise<void> {
  const rows = await loadRunEvents(runId);
  seedSeqCounter(
    runId,
    rows.reduce((max, row) => Math.max(max, row.n), 0),
  );
}

export async function loadThreadEvents(
  threadId: string,
): Promise<Array<{ runId: string; n: number; event: unknown; at: number }>> {
  const response = await listOp<{ events: Array<{ runId: string; n: number; data: unknown; occurredAt: number }> }>(
    "events",
    { threadId },
  );
  return (response.events ?? []).map((row) => ({
    runId: String(row.runId),
    n: Number(row.n) || 0,
    event: row.data && typeof row.data === "object" ? row.data : safeParse(String(row.data ?? "{}")),
    at: Number(row.occurredAt) || 0,
  }));
}

export async function saveRunCtx(runId: string, threadId: string, messages: unknown[]): Promise<void> {
  await ingestOp("resume_context", { runId, threadId, context: messages });
}

export async function loadRunCtx(runId: string): Promise<unknown[] | null> {
  const response = await listOp<{ resume: { context?: unknown } | null }>("resume", { runId });
  const context = response.resume?.context;
  return Array.isArray(context) ? context : null;
}

export async function clearRunCtx(runId: string): Promise<void> {
  await ingestOp("resume_clear", { runId });
}

export async function saveRunHost(runId: string, threadId: string, runKey: string): Promise<void> {
  await ingestOp("resume_key", { runId, threadId, resumeKey: runKey });
}

export async function loadRunHost(runId: string): Promise<string | null> {
  const response = await listOp<{ resume: { resumeKey?: string } | null }>("resume", { runId });
  return response.resume?.resumeKey ?? null;
}

export async function deleteRunData(threadId: string, runNo: number): Promise<void> {
  const runId = `${threadId}:${runNo}`;
  evtBuffers.delete(runId);
  seqCounters.delete(runId);
  await deleteOp("run", { id: runId });
}
