// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { DONE_STAGE } from "@/features/ai/engine/debug/done.ts";
import { SUB_STAGE } from "@/features/ai/engine/debug/sub.ts";
import type { DebugScenario } from "@/features/ai/engine/debug/types.ts";

type WireEvent = Record<string, unknown>;
const DELTAS = new Set(["think", "say", "answer"]);

/** The entry a text event belongs to: a subagent's turns share the row's
    id, so theirs are told apart by ``turn`` (as the loop's own text
    channels are -- a close carries ITS turn's text, never a later or an
    earlier one). */
function ownerKey(event: WireEvent): string {
  return event.turn === undefined ? String(event.id) : `${event.id}#${event.turn}`;
}

/** A research turn the model ends WITHOUT a tool call: it narrates, thinks
    and the loop moves on to the writer.  The entry has no `calls` step, so
    a delta-free replay has no anchor for its text (the shape that once put
    a narrate step at the top of the timeline).  The narrate arrives BEFORE
    the think: the other channel order. */
const CLOSING_TURN: WireEvent[] = [
  { e: "open", id: 2, kind: "research", round: 2 },
  { e: "say", id: 2, t: "只有一条实测来源,已够回答,不再检索。" },
  { e: "think", id: 2, t: "One measured source answers the question. No further calls." },
  { e: "close", id: 2 },
];

/** `done`'s wire script with the closing turn inserted before the write.
    The loop numbers entries in order, so the write entry moves up one id. */
function withClosingTurn(events: WireEvent[]): WireEvent[] {
  const write = events.findIndex((event) => event.e === "open" && event.kind === "write");
  const writeId = events[write]?.id;
  return [
    ...events.slice(0, write),
    ...CLOSING_TURN,
    ...events.slice(write).map((event) => (event.id === writeId ? { ...event, id: Number(writeId) + 1 } : event)),
  ];
}

/** The LIVE-shaped source of `REPLAY_STAGE`: what the stream carries. */
export const REPLAY_LIVE_EVENTS: WireEvent[] = withClosingTurn(DONE_STAGE.events);

/** The server's durable-boundary encoding of a wire script, inverted onto
    a fixture: the text deltas leave the stream and each entry's whole text
    rides its `close` -- `think` / `say` for a research entry, `answer` for
    the write entry, listed in first-arrival order exactly as the loop
    lists them.  This is the shape `run_events` and the run journal keep,
    so the fold must rebuild the identical timeline from it. */
function toReplayShape(events: WireEvent[]): WireEvent[] {
  const texts = new Map<unknown, { order: string[]; text: Record<string, string> }>();
  let writeEntry: unknown = null;
  const out: WireEvent[] = [];
  for (const event of events) {
    const kind = String(event.e);
    if (kind === "open" && event.kind === "write") writeEntry = event.id;
    if (DELTAS.has(kind)) {
      const owner = kind === "answer" ? String(writeEntry) : ownerKey(event);
      if (owner === null || owner === undefined) continue;
      const slot = texts.get(owner) ?? { order: [], text: {} };
      slot.text[kind] = (slot.text[kind] ?? "") + String(event.t ?? "");
      if (!slot.order.includes(kind)) slot.order.push(kind);
      texts.set(owner, slot);
      continue;
    }
    if (kind === "close") {
      const slot = texts.get(ownerKey(event));
      const close: WireEvent = { ...event };
      // key insertion order is the channel order the fold reads
      if (slot) {
        for (const channel of slot.order) close[channel] = slot.text[channel];
      }
      out.push(close);
      continue;
    }
    out.push(event);
  }
  return out;
}

/** The DURABLE-BOUNDARY replay: a live script in the shape the store and
    the journal keep it (no deltas, the whole text on every close) -- what
    the thread page, the share lane and a late reattach render.  The stage
    shows the same timeline as the live script, built from the closes. */
export const REPLAY_STAGE: DebugScenario = {
  ...DONE_STAGE,
  id: "replay",
  name: "回放形态",
  label: "durable-boundary replay (no deltas, text on close)",
  events: toReplayShape(REPLAY_LIVE_EVENTS),
};

/** The same boundary over a SUBAGENT row: every child turn shares the
    row's gid, so a delta-free replay must rebuild EACH turn's text off
    its own close (the live stream interleaves several think segments per
    turn; the replay yields the turn's whole think and narration). */
export const REPLAY_SUB_STAGE: DebugScenario = {
  ...SUB_STAGE,
  id: "replay-sub",
  name: "回放 · 子代理",
  label: "durable-boundary replay of a delegated run (every child turn rebuilt from its close)",
  events: toReplayShape(SUB_STAGE.events),
};
