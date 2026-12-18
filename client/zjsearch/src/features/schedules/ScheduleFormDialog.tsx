// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The scheduled-task create / edit form: ONE FormDialog for both faces
    (the memory/TemplateManager pattern) -- name, prompt, research depth
    (the shared DepthControls) and the schedule picker.  The form's shape
    IS the stored task: name, spec (q/mode/lang), cron, timezone. */

import { Field, FormDialog, Input, Segmented, Textarea } from "@hezhijie0327/zjdesign";
import type { AiSearchMode } from "@/features/ai/engine/runModel.ts";
import { type CronFormState, defaultCronForm, formFromCron } from "@/features/schedules/cronPresets.ts";
import { SchedulePicker } from "@/features/schedules/SchedulePicker.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { Schedule } from "@/lib/schedules.ts";

export interface ScheduleFormState extends CronFormState {
  id: string | null;
  name: string;
  q: string;
  mode: AiSearchMode;
  timezone: string;
  enabled: boolean;
}

export function emptyScheduleForm(timezone: string): ScheduleFormState {
  return {
    id: null,
    name: "",
    q: "",
    mode: "balanced",
    ...defaultCronForm(),
    timezone,
    enabled: true,
  };
}

export function scheduleFormFromSchedule(schedule: Schedule): ScheduleFormState {
  return {
    id: schedule.id,
    name: schedule.name,
    q: schedule.spec?.q ?? "",
    mode: schedule.spec?.mode ?? "balanced",
    ...formFromCron(schedule.cron),
    timezone: schedule.timezone,
    enabled: schedule.enabled,
  };
}

function modeSegment(mode: AiSearchMode): "speed" | "balanced" | "deep" {
  if (mode === "speed") return "speed";
  if (mode === "balanced") return "balanced";
  return "deep";
}

export function ScheduleFormDialog({
  form,
  error,
  busy,
  onChange,
  onSubmit,
  onCancel,
}: {
  form: ScheduleFormState | null;
  error: string | null;
  busy: boolean;
  onChange: (next: ScheduleFormState) => void;
  onSubmit: () => void;
  onCancel: () => void;
}) {
  const t = useT();
  return (
    <FormDialog
      busy={busy}
      cancelLabel={t("ai_delete_cancel")}
      className="max-w-xl"
      description={form?.id ? undefined : t("schedule_form_desc")}
      onCancel={onCancel}
      onSubmit={onSubmit}
      open={form !== null}
      submitLabel={t("schedule_save")}
      title={form?.id ? t("schedule_edit") : t("schedule_new")}
    >
      {form ? (
        <>
          <Field htmlFor="schedule-name" label={t("schedule_name")} required>
            <Input
              id="schedule-name"
              maxLength={80}
              onChange={(event) => {
                onChange({ ...form, name: event.target.value });
              }}
              placeholder={t("schedule_name_ph")}
              value={form.name}
            />
          </Field>
          <Field htmlFor="schedule-prompt" label={t("schedule_prompt")} required>
            <Textarea
              id="schedule-prompt"
              maxLength={4000}
              onChange={(event) => {
                onChange({ ...form, q: event.target.value });
              }}
              placeholder={t("schedule_prompt_ph")}
              rows={3}
              value={form.q}
            />
          </Field>
          <SchedulePicker
            modeControl={
              <Segmented
                className="max-w-full flex-wrap"
                label={t("schedule_mode")}
                onChange={(next) => {
                  onChange({
                    ...form,
                    mode: next === "speed" || next === "balanced" ? next : "report",
                  });
                }}
                options={[
                  { label: t("mode_speed"), value: "speed" },
                  { label: t("mode_balanced"), value: "balanced" },
                  { label: t("mode_deep"), value: "deep" },
                ]}
                value={modeSegment(form.mode)}
              />
            }
            onChange={(next) => {
              onChange({ ...form, ...next });
            }}
            onTimezoneChange={(timezone) => {
              onChange({ ...form, timezone });
            }}
            timezone={form.timezone}
            value={{
              preset: form.preset,
              minutes: form.minutes,
              hours: form.hours,
              time: form.time,
              weekday: form.weekday,
              custom: form.custom,
            }}
          />
          {error ? <p className="text-xs text-danger">{error}</p> : null}
        </>
      ) : null}
    </FormDialog>
  );
}
