// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The schedule form's frequency + timezone fields: a preset dropdown that
    derives the cron expression, its per-preset inputs (paired with the
    timezone in two-column rows to keep the dialog compact), an optional
    custom expression, and a live next-run preview from the server. */

import { Dropdown, Field, Input, TimePicker } from "@hezhijie0327/zjdesign";
import { type ReactNode, useEffect, useState } from "react";
import {
  type CronFormState,
  cronFromForm,
  formatDateTime,
  PRESET_OPTIONS,
  type SchedulePreset,
  timezoneOptions,
  WEEKDAY_KEYS,
} from "@/features/schedules/cronPresets.ts";
import { errorMessage } from "@/lib/http.ts";
import { useLocale, useT } from "@/lib/i18n/instance.ts";
import { previewSchedule } from "@/lib/schedules.ts";

export function SchedulePicker({
  value,
  onChange,
  timezone,
  onTimezoneChange,
  modeControl,
}: {
  value: CronFormState;
  onChange: (next: CronFormState) => void;
  timezone: string;
  onTimezoneChange: (timezone: string) => void;
  /** The research-depth control, seated beside the frequency preset row */
  modeControl?: ReactNode;
}) {
  const t = useT();
  const locale = useLocale();
  const cron = cronFromForm(value);
  const [preview, setPreview] = useState<number[] | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      const expr = cron.trim();
      const tz = timezone.trim();
      if (!expr || !tz) {
        setPreview(null);
        setPreviewError(null);
        return;
      }
      void previewSchedule(expr, tz)
        .then((runs) => {
          if (!cancelled) {
            setPreview(runs);
            setPreviewError(null);
          }
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            setPreview(null);
            setPreviewError(errorMessage(err));
          }
        });
    }, 350);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [cron, timezone]);

  const tzField = (
    <Field hint={t("schedule_timezone_hint")} label={t("schedule_timezone")}>
      <Dropdown
        ariaLabel={t("schedule_timezone")}
        onChange={onTimezoneChange}
        options={timezoneOptions(timezone).map((zone) => ({ label: zone, value: zone }))}
        value={timezone}
        variant="field"
      />
    </Field>
  );
  const timeField = (
    <Field label={t("schedule_time")}>
      <TimePicker
        label={t("schedule_time")}
        onValueChange={(time) => {
          onChange({ ...value, time });
        }}
        value={value.time}
      />
    </Field>
  );

  return (
    <>
      <div className="grid grid-cols-2 items-start gap-3">
        {modeControl ? <Field label={t("schedule_mode")}>{modeControl}</Field> : null}
        <Field label={t("schedule_cron")}>
          <Dropdown
            ariaLabel={t("schedule_cron")}
            onChange={(next) => {
              onChange({ ...value, preset: next as SchedulePreset });
            }}
            options={PRESET_OPTIONS.map((option) => ({ label: t(option.labelKey), value: option.value }))}
            value={value.preset}
            variant="field"
          />
        </Field>
      </div>
      {value.preset === "minutes" ? (
        <div className="grid grid-cols-2 items-start gap-3">
          <Field htmlFor="schedule-minutes" label={t("schedule_interval_minutes")}>
            <Input
              id="schedule-minutes"
              inputMode="numeric"
              max={59}
              min={1}
              onChange={(event) => {
                onChange({ ...value, minutes: event.target.value });
              }}
              type="number"
              value={value.minutes}
            />
          </Field>
          {tzField}
        </div>
      ) : null}
      {value.preset === "hours" ? (
        <div className="grid grid-cols-2 items-start gap-3">
          <Field htmlFor="schedule-hours" label={t("schedule_interval_hours")}>
            <Input
              id="schedule-hours"
              inputMode="numeric"
              max={23}
              min={1}
              onChange={(event) => {
                onChange({ ...value, hours: event.target.value });
              }}
              type="number"
              value={value.hours}
            />
          </Field>
          {tzField}
        </div>
      ) : null}
      {value.preset === "daily" || value.preset === "weekdays" ? (
        <div className="grid grid-cols-2 items-start gap-3">
          {timeField}
          {tzField}
        </div>
      ) : null}
      {value.preset === "weekly" ? (
        <>
          <div className="grid grid-cols-2 items-start gap-3">
            <Field label={t("schedule_weekday")}>
              <Dropdown
                ariaLabel={t("schedule_weekday")}
                onChange={(next) => {
                  onChange({ ...value, weekday: Number(next) % 7 });
                }}
                options={WEEKDAY_KEYS.map((key, day) => ({ label: t(key), value: String(day) }))}
                value={String(value.weekday)}
                variant="field"
              />
            </Field>
            {timeField}
          </div>
          {tzField}
        </>
      ) : null}
      {value.preset === "custom" ? (
        <>
          <Field hint={t("schedule_cron_hint")} htmlFor="schedule-custom" label={t("schedule_custom_cron")}>
            <Input
              className="font-mono"
              id="schedule-custom"
              onChange={(event) => {
                onChange({ ...value, custom: event.target.value });
              }}
              placeholder="0 9 * * 1-5"
              value={value.custom}
            />
          </Field>
          {tzField}
        </>
      ) : null}
      {value.preset === "hourly" ? tzField : null}
      {previewError ? (
        <p className="text-xs text-danger">{previewError}</p>
      ) : preview && preview.length > 0 ? (
        <p className="text-xs text-ink-3">
          {t("schedule_next_runs", { times: preview.map((ms) => formatDateTime(ms, locale)).join(" · ") })}
        </p>
      ) : null}
    </>
  );
}
