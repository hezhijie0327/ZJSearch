// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The scheduled tasks client: the page-data capability and the
    `/api/v1/schedules` calls.  A task is one AI research prompt on a
    cron clock; each run produces a standard AI thread. */

import { apiPath, fetchJson } from "@/lib/http.ts";

export type ScheduleMode = "speed" | "balanced" | "deep" | "report" | "deck";

export interface ScheduleSpec {
  q: string;
  mode: ScheduleMode;
  lang?: string;
}

export interface ScheduleRun {
  id: string;
  scheduleId: string;
  trigger: "cron" | "manual";
  scheduledFor: number | null;
  startedAt: number;
  finishedAt: number | null;
  status: string;
  threadId: string | null;
  runId: string | null;
  summary: string;
  detail: { error?: string } & Record<string, unknown>;
}

export interface Schedule {
  id: string;
  name: string;
  kind: string;
  enabled: boolean;
  cron: string;
  timezone: string;
  spec: ScheduleSpec;
  nextRunAt: number | null;
  lastRunAt: number | null;
  lastStatus: string;
  created: number;
  updated: number;
  latestRun: ScheduleRun | null;
}

// ------------------------------------------------------------- capability

let scheduleToken: string | null = null;

/** The page-data capability (``globals.schedule``): absent hides the tab. */
export function configureSchedule(cap: { tk?: string; modes?: string[] } | null | undefined): void {
  scheduleToken = cap?.tk ?? null;
}

export function scheduleAvailable(): boolean {
  return scheduleToken !== null;
}

function token(): string {
  return scheduleToken ?? "";
}

function headers(json: boolean): Record<string, string> {
  return {
    ...(json ? { "Content-Type": "application/json" } : {}),
    "X-ZJ-Token": token(),
  };
}

// ------------------------------------------------------------------- api

export async function listSchedules(): Promise<Schedule[]> {
  const data = await fetchJson<{ schedules: Schedule[] }>(apiPath("/schedules"), { headers: headers(false) });
  return data.schedules ?? [];
}

export async function createSchedule(input: {
  name: string;
  cron: string;
  timezone: string;
  enabled: boolean;
  spec: ScheduleSpec;
}): Promise<Schedule> {
  const data = await fetchJson<{ schedule: Schedule }>(apiPath("/schedules"), {
    method: "POST",
    headers: headers(true),
    body: JSON.stringify({ kind: "ai", ...input }),
  });
  return data.schedule;
}

export async function updateSchedule(
  id: string,
  patch: {
    name?: string;
    cron?: string;
    timezone?: string;
    enabled?: boolean;
    spec?: ScheduleSpec;
  },
): Promise<Schedule> {
  const data = await fetchJson<{ schedule: Schedule }>(apiPath(`/schedules/${encodeURIComponent(id)}`), {
    method: "PATCH",
    headers: headers(true),
    body: JSON.stringify(patch),
  });
  return data.schedule;
}

export async function deleteSchedule(id: string): Promise<void> {
  await fetchJson<{ ok: boolean }>(apiPath(`/schedules/${encodeURIComponent(id)}`), {
    method: "DELETE",
    headers: headers(true),
  });
}

export async function listRuns(id: string, limit = 30): Promise<ScheduleRun[]> {
  const data = await fetchJson<{ runs: ScheduleRun[] }>(
    apiPath(`/schedules/${encodeURIComponent(id)}/runs?limit=${limit}`),
    { headers: headers(false) },
  );
  return data.runs ?? [];
}

export async function triggerSchedule(id: string): Promise<ScheduleRun> {
  const data = await fetchJson<{ run: ScheduleRun }>(apiPath(`/schedules/${encodeURIComponent(id)}/runs`), {
    method: "POST",
    headers: headers(true),
    body: JSON.stringify({}),
  });
  return data.run;
}

export async function previewSchedule(cron: string, timezone: string): Promise<number[]> {
  const data = await fetchJson<{ nextRuns: number[] }>(apiPath("/schedules/preview"), {
    method: "POST",
    headers: headers(true),
    body: JSON.stringify({ cron, timezone }),
  });
  return data.nextRuns ?? [];
}
