// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The scheduled tasks tab in Me: the user's cron-driven AI research
    tasks, their next/last run state and their run history.  The list row
    language mirrors the memory/template tabs (band eyebrow + new chip,
    KNOWLEDGE_ROW list, FormDialog creation, EmptyState/BootRowsCard): a
    quiet metadata eyebrow, the serif title, the one-line prompt, a compact
    state row, and the latest result as one subtle link.  The run history
    folds open into a timeline whose rows open their thread directly. */

import { Collapse, ConfirmDialog, EmptyState, Pagination, Switch, toast } from "@hezhijie0327/zjdesign";
import { CHIP_BTN, CHIP_OUTLINE, CHIP_OUTLINE_IDLE, cn, EYEBROW } from "@hezhijie0327/zjdesign/styles";
import { ArrowUpRight, Gauge, History, Pencil, Play, Plus, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import {
  KNOWLEDGE_KIND_ICONS,
  KNOWLEDGE_ROW,
  KNOWLEDGE_ROW_META,
  KNOWLEDGE_ROW_TITLE,
  META_CHIP,
  MODE_GEAR,
  modeGearKey,
  RowActions,
} from "@/features/knowledge/rowParts.tsx";
import {
  browserTimezone,
  cronFromForm,
  describeCron,
  formatDateTime,
  scheduleStatusKey,
  scheduleStatusTone,
} from "@/features/schedules/cronPresets.ts";
import {
  emptyScheduleForm,
  ScheduleFormDialog,
  type ScheduleFormState,
  scheduleFormFromSchedule,
} from "@/features/schedules/ScheduleFormDialog.tsx";
import { errorMessage } from "@/lib/http.ts";
import { themeLocaleTag, useLocale, useT } from "@/lib/i18n/instance.ts";
import { usePaged } from "@/lib/paging.ts";
import {
  createSchedule,
  deleteSchedule,
  listRuns,
  listSchedules,
  type Schedule,
  type ScheduleMode,
  type ScheduleRun,
  triggerSchedule,
  updateSchedule,
} from "@/lib/schedules.ts";

function statusDotClass(status: string): string {
  switch (scheduleStatusTone(status)) {
    case "ok":
      return "bg-ok";
    case "danger":
      return "bg-danger";
    case "pending":
    case "demo":
      return "bg-accent-strong";
    default:
      return "bg-ink-3";
  }
}

function statusTextClass(status: string): string {
  switch (scheduleStatusTone(status)) {
    case "ok":
      return "text-ok";
    case "danger":
      return "text-danger";
    case "pending":
    case "demo":
      return "text-accent";
    default:
      return "text-ink-3";
  }
}

export function SchedulesSection({ onOpenThread }: { onOpenThread: (threadId: string) => void }) {
  const t = useT();
  const locale = useLocale();
  const [schedules, setSchedules] = useState<Schedule[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState<ScheduleFormState | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState<Schedule | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [runs, setRuns] = useState<Record<string, ScheduleRun[] | null>>({});

  const refresh = () => {
    void listSchedules()
      .then((rows) => {
        setSchedules(rows);
        setLoadFailed(false);
      })
      .catch(() => {
        // the poll loop owns the initial failure face; a later refresh
        // failure keeps the last good list on screen
      });
  };

  useEffect(() => {
    let alive = true;
    let loaded = false;
    const load = () => {
      void listSchedules()
        .then((rows) => {
          if (!alive) return;
          loaded = true;
          setSchedules(rows);
          setLoadFailed(false);
        })
        .catch((err: unknown) => {
          if (alive && !loaded) {
            setLoadError(errorMessage(err));
            setLoadFailed(true);
          }
        });
    };
    load();
    const timer = window.setInterval(load, 3000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (!expanded) {
      return;
    }
    let alive = true;
    const load = () => {
      void listRuns(expanded)
        .then((rows) => {
          if (alive) {
            setRuns((prev) => ({ ...prev, [expanded]: rows }));
          }
        })
        .catch(() => {
          if (alive) {
            setRuns((prev) => ({ ...prev, [expanded]: [] }));
          }
        });
    };
    load();
    const timer = window.setInterval(load, 3000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [expanded]);

  const openNew = () => {
    setFormError(null);
    setForm({ ...emptyScheduleForm(browserTimezone()) });
  };

  const openEdit = (schedule: Schedule) => {
    setFormError(null);
    setForm(scheduleFormFromSchedule(schedule));
  };

  const closeForm = () => {
    setForm(null);
    setFormError(null);
    setBusy(false);
  };

  const save = () => {
    if (!form || busy) {
      return;
    }
    const name = form.name.trim();
    const q = form.q.trim();
    const cron = cronFromForm(form);
    const timezone = form.timezone.trim();
    if (!name || !q) {
      setFormError(t("schedule_form_required"));
      return;
    }
    if (!cron || !timezone) {
      setFormError(t("schedule_invalid_schedule"));
      return;
    }
    const spec = { q, mode: form.mode as ScheduleMode, lang: themeLocaleTag(locale) };
    setBusy(true);
    setFormError(null);
    const request = form.id
      ? updateSchedule(form.id, { name, cron, timezone, enabled: form.enabled, spec })
      : createSchedule({ name, cron, timezone, enabled: form.enabled, spec });
    void request
      .then(() => {
        setForm(null);
        setBusy(false);
        toast(t("saved"), "ok");
        refresh();
      })
      .catch((err: unknown) => {
        setBusy(false);
        setFormError(errorMessage(err));
      });
  };

  const toggleEnabled = (schedule: Schedule) => {
    const next = !schedule.enabled;
    setSchedules((prev) => prev?.map((row) => (row.id === schedule.id ? { ...row, enabled: next } : row)) ?? prev);
    void updateSchedule(schedule.id, { enabled: next })
      .then(() => {
        refresh();
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
        refresh();
      });
  };

  const runNow = (schedule: Schedule) => {
    void triggerSchedule(schedule.id)
      .then(() => {
        toast(t("schedule_run_started"), "accent");
        refresh();
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
        refresh();
      });
  };

  const confirmDelete = () => {
    const target = deleting;
    if (!target) {
      return;
    }
    setDeleting(null);
    void deleteSchedule(target.id)
      .then(() => {
        toast(t("knowledge_deleted"), "accent");
        if (expanded === target.id) {
          setExpanded(null);
        }
        refresh();
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
      });
  };

  const rows = schedules ?? [];
  const paged = usePaged(rows, rows.map((schedule) => schedule.id).join(","));

  return (
    <div className="animate-fade-in">
      <section aria-label={t("knowledge_tab_schedules")}>
        <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-2 pt-1">
          <p className={cn(EYEBROW, "min-w-0")}>
            {t("knowledge_tab_schedules")} · {rows.length}
          </p>
          <button className={cn(CHIP_OUTLINE, CHIP_OUTLINE_IDLE)} onClick={openNew} type="button">
            <Plus aria-hidden="true" className="size-3.5" />
            {t("schedule_new")}
          </button>
        </div>
        {schedules === null && !loadFailed ? (
          <BootRowsCard rows={3} />
        ) : loadFailed ? (
          <EmptyState
            className="py-4"
            icon={<TriangleAlert />}
            line={loadError || t("save_failed")}
            title={t("no_data_available")}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            className="py-4"
            icon={<KNOWLEDGE_KIND_ICONS.schedules />}
            line={t("schedule_empty_line")}
            title={t("knowledge_kind_empty")}
          />
        ) : (
          <div className="space-y-2">
            {paged.items.map((schedule) => {
              const latest = schedule.latestRun;
              const status = latest?.status || schedule.lastStatus || "";
              const running = latest?.status === "running";
              const gear = MODE_GEAR[modeGearKey(schedule.spec?.mode ?? "balanced")] ?? {
                icon: Gauge,
                label: "mode_balanced" as const,
              };
              const GearIcon = gear.icon;
              const history = runs[schedule.id];
              const historyOpen = expanded === schedule.id;
              return (
                <div className={KNOWLEDGE_ROW} key={schedule.id}>
                  <div className="min-w-0 flex-1">
                    <span className="flex min-w-0 items-center gap-1.5 text-xs text-ink-3">
                      <span className="flex shrink-0 items-center gap-1">
                        <GearIcon aria-hidden="true" className="size-3.5 shrink-0" />
                        {t(gear.label)}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span className="min-w-0 truncate">
                        {describeCron(schedule.cron, t)} · {schedule.timezone}
                      </span>
                    </span>
                    <button
                      className="mt-1 block w-full min-w-0 text-start"
                      onClick={() => {
                        openEdit(schedule);
                      }}
                      type="button"
                    >
                      <span className={KNOWLEDGE_ROW_TITLE}>{schedule.name}</span>
                    </button>
                    <p className="mt-0.5 line-clamp-1 text-xs leading-relaxed text-ink-3">{schedule.spec?.q ?? ""}</p>
                    <span className={KNOWLEDGE_ROW_META}>
                      {status ? (
                        <span className={META_CHIP}>
                          <span aria-hidden="true" className={cn("size-1.5 rounded-full", statusDotClass(status))} />
                          {t(scheduleStatusKey(status))}
                        </span>
                      ) : null}
                      <span>
                        {schedule.enabled && schedule.nextRunAt
                          ? t("schedule_next_run", { time: formatDateTime(schedule.nextRunAt, locale) })
                          : t("schedule_paused")}
                      </span>
                      <button
                        aria-expanded={historyOpen}
                        className={cn(
                          "inline-flex items-center gap-1 transition-colors hover:text-ink",
                          historyOpen ? "text-ink" : "text-ink-3",
                        )}
                        onClick={() => {
                          setExpanded(historyOpen ? null : schedule.id);
                        }}
                        type="button"
                      >
                        <History aria-hidden="true" className="size-3" />
                        {t("schedule_history")}
                      </button>
                    </span>
                    {latest?.threadId ? (
                      <button
                        className="mt-1.5 flex w-full min-w-0 items-center gap-1 text-start text-xs font-medium text-accent transition-colors hover:underline"
                        onClick={() => {
                          onOpenThread(latest.threadId ?? "");
                        }}
                        type="button"
                      >
                        <span className="truncate">
                          {running ? t("schedule_open_running") : latest.summary || t("schedule_view_result")}
                        </span>
                        <ArrowUpRight aria-hidden="true" className="size-3 shrink-0" />
                      </button>
                    ) : latest?.status === "error" && latest.summary ? (
                      <p className="mt-1.5 line-clamp-1 text-xs text-danger">{latest.summary}</p>
                    ) : null}
                    <Collapse className={historyOpen ? "mt-2" : ""} open={historyOpen}>
                      {history === null || history === undefined ? (
                        <BootRowsCard rows={2} />
                      ) : history.length === 0 ? (
                        <p className="px-1 text-xs text-ink-3">{t("schedule_history_empty")}</p>
                      ) : (
                        <div className="space-y-0.5 border-s border-line/70 ps-2">
                          {history.map((run) => {
                            const body = (
                              <>
                                <span className="shrink-0 font-mono text-ink-3">
                                  {formatDateTime(run.startedAt, locale)}
                                </span>
                                <span className={cn("shrink-0", statusTextClass(run.status))}>
                                  {t(scheduleStatusKey(run.status))}
                                </span>
                                <span
                                  className={cn(
                                    "min-w-0 flex-1 truncate",
                                    run.status === "error" ? "text-danger" : "text-ink-2",
                                  )}
                                >
                                  {run.summary || (run.trigger === "manual" ? t("schedule_trigger_manual") : "")}
                                </span>
                                {run.threadId ? (
                                  <ArrowUpRight aria-hidden="true" className="size-3 shrink-0 text-ink-3" />
                                ) : null}
                              </>
                            );
                            return run.threadId ? (
                              <button
                                className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-start text-xs transition-colors hover:bg-surface-2/50"
                                key={run.id}
                                onClick={() => {
                                  onOpenThread(run.threadId ?? "");
                                }}
                                type="button"
                              >
                                {body}
                              </button>
                            ) : (
                              <div className="flex items-center gap-2 px-2 py-1 text-xs" key={run.id}>
                                {body}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </Collapse>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-2">
                    <Switch
                      checked={schedule.enabled}
                      label={t("schedule_enabled")}
                      onChange={() => {
                        toggleEnabled(schedule);
                      }}
                    />
                    <div className="flex items-center gap-0.5">
                      <button
                        aria-label={t("schedule_run_now")}
                        className={cn(CHIP_BTN, "disabled:cursor-default disabled:opacity-40")}
                        disabled={running}
                        onClick={() => {
                          runNow(schedule);
                        }}
                        title={t("schedule_run_now")}
                        type="button"
                      >
                        <Play aria-hidden="true" className="size-3.5" />
                      </button>
                      <RowActions
                        onRemove={() => {
                          setDeleting(schedule);
                        }}
                      >
                        <button
                          aria-label={t("schedule_edit")}
                          className={CHIP_BTN}
                          onClick={() => {
                            openEdit(schedule);
                          }}
                          title={t("schedule_edit")}
                          type="button"
                        >
                          <Pencil aria-hidden="true" className="size-3.5" />
                        </button>
                      </RowActions>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
        {rows.length > 0 && paged.pages > 1 ? (
          <div className="mt-4">
            <Pagination
              label={t("pagination")}
              labels={{ next: t("next_page"), prev: t("previous_page") }}
              onPageChange={(next) => paged.setPage(next - 1)}
              page={paged.page + 1}
              pageCount={paged.pages}
            />
          </div>
        ) : null}
      </section>

      <ScheduleFormDialog
        busy={busy}
        error={formError}
        form={form}
        onCancel={closeForm}
        onChange={(next) => {
          setForm(next);
        }}
        onSubmit={save}
      />

      <ConfirmDialog
        cancelLabel={t("ai_delete_cancel")}
        confirmLabel={t("ai_delete_ok")}
        message={t("schedule_delete_body", { name: deleting?.name ?? "" })}
        onCancel={() => {
          setDeleting(null);
        }}
        onConfirm={confirmDelete}
        open={deleting !== null}
        title={t("ai_delete_title")}
      />
    </div>
  );
}
