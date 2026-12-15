// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The run-event stream: persisted SERVER-SIDE by the run projection.  The
    client reads it back for replays and the continue path; it never writes
    an event row (a detached run keeps journaling on the server). */

import { deleteOp, listOp } from "@/lib/kb/api.ts";
import { safeParse } from "@/lib/kb/shared.ts";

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

export async function loadRunCtx(runId: string): Promise<unknown[] | null> {
  const response = await listOp<{ resume: { context?: unknown } | null }>("resume", { runId });
  const context = response.resume?.context;
  return Array.isArray(context) ? context : null;
}

export async function loadRunHost(runId: string): Promise<string | null> {
  const response = await listOp<{ resume: { resumeKey?: string } | null }>("resume", { runId });
  return response.resume?.resumeKey ?? null;
}

export async function deleteRunData(threadId: string, runNo: number): Promise<void> {
  const runId = `${threadId}:${runNo}`;
  await deleteOp("run", { id: runId });
}
