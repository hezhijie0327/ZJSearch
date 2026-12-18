// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The schedule form's preset grammar: a small set of human frequency
    presets that derive a 5-field cron expression, plus the reverse parse
    (an existing cron prefills the matching preset) and the list-row
    description.  Custom expressions pass through verbatim. */

import type { StringKey, Translate } from "@/lib/i18n/instance.ts";

export type SchedulePreset = "minutes" | "hours" | "hourly" | "daily" | "weekdays" | "weekly" | "custom";

export interface CronFormState {
  preset: SchedulePreset;
  minutes: string;
  hours: string;
  time: string;
  /** cron day-of-week: 0 = Sunday .. 6 = Saturday */
  weekday: number;
  custom: string;
}

const DEFAULT_TIME = "09:00";

export const PRESET_OPTIONS: Array<{ value: SchedulePreset; labelKey: StringKey }> = [
  { value: "minutes", labelKey: "schedule_preset_minutes" },
  { value: "hours", labelKey: "schedule_preset_hours" },
  { value: "hourly", labelKey: "schedule_preset_hourly" },
  { value: "daily", labelKey: "schedule_preset_daily" },
  { value: "weekdays", labelKey: "schedule_preset_weekdays" },
  { value: "weekly", labelKey: "schedule_preset_weekly" },
  { value: "custom", labelKey: "schedule_preset_custom" },
];

export const WEEKDAY_KEYS: readonly StringKey[] = [
  "weekday_sun",
  "weekday_mon",
  "weekday_tue",
  "weekday_wed",
  "weekday_thu",
  "weekday_fri",
  "weekday_sat",
];

export function defaultCronForm(): CronFormState {
  return { preset: "daily", minutes: "30", hours: "2", time: DEFAULT_TIME, weekday: 1, custom: "0 9 * * *" };
}

export function browserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

const FALLBACK_TIMEZONES = [
  "UTC",
  "Asia/Shanghai",
  "Asia/Hong_Kong",
  "Asia/Taipei",
  "Asia/Tokyo",
  "Asia/Seoul",
  "Asia/Singapore",
  "Europe/London",
  "Europe/Paris",
  "Europe/Berlin",
  "Europe/Moscow",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Australia/Sydney",
  "Pacific/Auckland",
];

/** The timezone picker's option list: the browser's full IANA set (when
    ``Intl.supportedValuesOf`` exists), with the current value kept in the
    list even when a trimmed runtime omits it. */
export function timezoneOptions(current: string): string[] {
  let zones: string[] = [];
  try {
    const intl = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
    if (typeof intl.supportedValuesOf === "function") {
      zones = intl.supportedValuesOf("timeZone");
    }
  } catch {
    zones = [];
  }
  if (!zones.length) {
    zones = [...FALLBACK_TIMEZONES];
  }
  const set = new Set(zones);
  const merged = [...zones];
  if (!set.has("UTC")) {
    merged.unshift("UTC");
  }
  if (current && !set.has(current)) {
    merged.unshift(current);
  }
  return merged;
}

export function parseTime(value: string): { hour: number; minute: number } | null {
  const match = /^(\d{1,2}):(\d{2})$/.exec(value.trim());
  if (!match) {
    return null;
  }
  const hour = Number(match[1]);
  const minute = Number(match[2]);
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
    return null;
  }
  return { hour, minute };
}

function toTimeString(hour: number, minute: number): string {
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

export function formFromCron(cron: string): CronFormState {
  const form = defaultCronForm();
  form.custom = cron;
  const fields = cron.trim().split(/\s+/);
  if (fields.length !== 5) {
    form.preset = "custom";
    return form;
  }
  const [minute = "", hour = "", dom = "", month = "", dow = ""] = fields;
  let match = /^\*\/(\d+)$/.exec(minute);
  if (match && hour === "*" && dom === "*" && month === "*" && dow === "*") {
    return { ...form, preset: "minutes", minutes: match[1] ?? "1" };
  }
  match = /^\*\/?(\d+)$/.exec(hour);
  if (minute === "0" && match && dom === "*" && month === "*" && dow === "*") {
    return { ...form, preset: "hours", hours: match[1] ?? "1" };
  }
  if (minute === "0" && hour === "*" && dom === "*" && month === "*" && dow === "*") {
    return { ...form, preset: "hourly" };
  }
  if (/^\d+$/.test(minute) && /^\d+$/.test(hour) && dom === "*" && month === "*") {
    const h = Number(hour);
    const m = Number(minute);
    if (h > 23 || m > 59) {
      form.preset = "custom";
      return form;
    }
    const time = toTimeString(h, m);
    if (dow === "*") {
      return { ...form, preset: "daily", time };
    }
    if (dow === "1-5") {
      return { ...form, preset: "weekdays", time };
    }
    if (/^[0-7]$/.test(dow)) {
      return { ...form, preset: "weekly", time, weekday: Number(dow) % 7 };
    }
  }
  form.preset = "custom";
  return form;
}

export function cronFromForm(state: CronFormState): string {
  switch (state.preset) {
    case "minutes": {
      const n = Math.max(1, Math.min(59, Number(state.minutes) || 1));
      return `*/${n} * * * *`;
    }
    case "hours": {
      const n = Math.max(1, Math.min(23, Number(state.hours) || 1));
      return `0 */${n} * * *`;
    }
    case "hourly":
      return "0 * * * *";
    case "daily":
    case "weekdays":
    case "weekly": {
      const parsed = parseTime(state.time) ?? { hour: 9, minute: 0 };
      const prefix = `${parsed.minute} ${parsed.hour}`;
      if (state.preset === "weekdays") {
        return `${prefix} * * 1-5`;
      }
      if (state.preset === "weekly") {
        return `${prefix} * * ${state.weekday % 7}`;
      }
      return `${prefix} * * *`;
    }
    default:
      return state.custom.trim();
  }
}

export function describeCron(cron: string, t: Translate): string {
  const form = formFromCron(cron);
  switch (form.preset) {
    case "minutes":
      return t("schedule_desc_minutes", { n: form.minutes });
    case "hours":
      return t("schedule_desc_hours", { n: form.hours });
    case "hourly":
      return t("schedule_desc_hourly");
    case "daily":
      return t("schedule_desc_daily", { time: form.time });
    case "weekdays":
      return t("schedule_desc_weekdays", { time: form.time });
    case "weekly":
      return t("schedule_desc_weekly", {
        day: t(WEEKDAY_KEYS[form.weekday] ?? "weekday_sun"),
        time: form.time,
      });
    default:
      return cron;
  }
}

export function formatDateTime(ms: number, locale: string): string {
  try {
    return new Intl.DateTimeFormat(locale, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(ms));
  } catch {
    return new Date(ms).toLocaleString();
  }
}

export function scheduleStatusTone(status: string): "ok" | "pending" | "demo" | "idle" | "danger" {
  switch (status) {
    case "running":
      return "pending";
    case "done":
      return "ok";
    case "awaiting":
      return "demo";
    case "error":
      return "danger";
    default:
      return "idle";
  }
}

export function scheduleStatusKey(status: string): StringKey {
  switch (status) {
    case "running":
      return "schedule_status_running";
    case "done":
      return "schedule_status_done";
    case "awaiting":
      return "schedule_status_awaiting";
    case "error":
      return "schedule_status_error";
    case "skipped":
      return "schedule_status_skipped";
    default:
      return "schedule_status_none";
  }
}
