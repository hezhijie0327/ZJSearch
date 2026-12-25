// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

// Domain wordbook module: aiDebug. Composed in en.ts — add keys here and in the matching zh module.
export const enAiDebug = {
  ai_debug: "Debug",
  ai_debug_overview: "AI Overview debug stage",
  ai_debug_stage: "AI debug stage",
  ai_debug_steer_lab: "Steer queue lab",
  ai_debug_steer_add: "Queue a steering message (Enter) -- host semantics: FIFO, cap 3",
  ai_debug_steer_boundary: "Drain at next boundary",
  ai_debug_steer_settle: "Settle the run",
  ai_debug_steer_reset: "Reset the lab",
  ai_debug_steer_host: "Host queue (delivery order)",
  ai_debug_steer_delivered: "Delivered",
  ai_debug_steer_full: "Queue full -- the endpoint answers 422 (the chip turns red)",
  ai_debug_steer_stale: "Stale queue view -- the endpoint answers 409 (the order reverts)",
  ai_debug_play: "Replay from here",
  ai_debug_pause: "Pause",
  ai_debug_step_back: "One event back",
  ai_debug_step_fwd: "One event forward",
  ai_debug_restart: "Restart scenario",
  ai_debug_timeline: "Event timeline",
  ai_debug_error: "Error",
  ai_debug_raw: "Raw response (unrendered)",
  ai_debug_args: "Raw arguments",
  ai_debug_feed: "Model receipt",
} as const;
