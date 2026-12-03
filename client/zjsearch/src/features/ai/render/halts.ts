// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
// Server settle-halt KEYS -> i18n. The server emits machine keys for its
// user-facing terminal states (loop.py's _STOP_HALT / _WRAP_HALT); the
// client owns the wording (the theme's i18n doctrine). Unknown values --
// transport error messages, legacy stored Chinese strings -- render
// verbatim, so old threads keep reading fine.
import type { StringKey, Translate } from "@/lib/i18n/instance.ts";

const HALT_KEYS = {
  stopped_by_user: "ai_halt_stopped_by_user",
  wrap_grace_ended: "ai_halt_wrap_grace_ended",
  // the settle's halt_reason machine keys (the guard-caused early ends
  // of the research -- wire.py's closed set)
  stalled: "ai_halt_stalled",
  time_budget: "ai_halt_time_budget",
  round_budget: "ai_halt_round_budget",
  loop_detected: "ai_halt_loop_detected",
} as const satisfies Record<string, StringKey>;

// the run footer's SHORT inline labels (the full sentence above rides the
// hover tooltip -- a guard note must not stretch the meta row)
const HALT_LABEL_KEYS = {
  stopped_by_user: "ai_halt_stopped_by_user_label",
  wrap_grace_ended: "ai_halt_wrap_grace_ended_label",
  stalled: "ai_halt_stalled_label",
  time_budget: "ai_halt_time_budget_label",
  round_budget: "ai_halt_round_budget_label",
  loop_detected: "ai_halt_loop_detected_label",
} as const satisfies Record<string, StringKey>;

export function haltText(halt: string, t: Translate): string {
  const key = HALT_KEYS[halt as keyof typeof HALT_KEYS];
  return key ? t(key) : halt;
}

export function haltReasonText(reason: string, t: Translate): string {
  const key = HALT_KEYS[reason as keyof typeof HALT_KEYS];
  return key ? t(key) : reason;
}

export function haltLabelText(reason: string, t: Translate): string {
  const key = HALT_LABEL_KEYS[reason as keyof typeof HALT_LABEL_KEYS];
  return key ? t(key) : reason;
}
