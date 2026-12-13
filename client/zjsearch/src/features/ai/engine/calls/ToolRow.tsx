// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { AiTranslate } from "@hezhijie0327/zjdesign/ai";
import { CallContent, CallResults, CallRowShell, rawArgsOf, TOOL_VIEWS } from "@hezhijie0327/zjdesign/ai";
import { memo, useState } from "react";
import type { AiSearchCall, AiSearchSource } from "@/features/ai/engine/useAiSearch.ts";

/** The host translator wears the package's wide shape at this boundary. */
function asAiT(t: Translate): AiTranslate {
  return t as unknown as AiTranslate;
}

import { type Translate, useT } from "@/lib/i18n/instance.ts";

/**
 * The ONE tool-call row kernel: state machine (chevron fold + debug
 * fold), the shared row shell, and the collapse wiring -- identical for
 * every tool kind.  The per-tool vocabulary comes from the settlement
 * view (`registry.ts`); adding a tool is one view file + one registry
 * entry, and an unknown tool falls back to the search view's shape.
 */

/** Memoized: during the write turn every answer delta replaces the run
    object: asAiT(t), and the timeline folds re-map the steps array -- the settled
    rows' `call` and `results` identities hold, so a memo row skips the
    per-token re-render (the audit round's hot-tree finding, 2026-11). */
export const ToolRow = memo(function ToolRow({ call, results }: { call: AiSearchCall; results: AiSearchSource[] }) {
  const t = useT();
  // MUTUALLY EXCLUSIVE expansions: the rendered result and the debug panes
  // never open together -- opening one collapses the other (the row speaks
  // with one voice at a time)
  const [open, setOpen] = useState(false);
  const [debug, setDebug] = useState(false);
  const view = TOOL_VIEWS[call.tool] ?? TOOL_VIEWS.search_web;
  const props = { call, results, t: asAiT(t) };
  const rawArgs = rawArgsOf(call);
  // DEBUG IS UNIVERSAL: every row exposes the raw arguments + the model's
  // receipt (a feed-bearing call of ANY kind renders its receipt -- the
  // old 7-vs-3 debug fork is gone)
  const debuggable = rawArgs !== null || Boolean(call.feed);
  const custom = view.Content?.(props) ?? null;
  const defaultBody = call.text ? (
    <CallContent call={call} />
  ) : results.length > 0 || call.more_results?.length ? (
    // the display-only tail (hits past the model's feed window) rides
    // beside the fed cells: the strip shows the whole set the count names
    <CallResults more={call.more_results} results={results} />
  ) : null;
  const body = custom ?? defaultBody;
  const expandable = view.expandable ? view.expandable(props) : body !== null;
  const always = view.alwaysContent?.(props) ?? null;
  // the settled tails (interrupted / duplicate / approval / failed) are
  // the package row's own vocabulary now -- only pending + ok rows ask the
  // view for a metric
  const metric = call.status === "pending" || call.status === "ok" ? view.metric(props) : undefined;
  return (
    <div>
      <CallRowShell
        call={call}
        debuggable={debuggable}
        debugOpen={debug}
        expandable={expandable}
        icon={view.iconFor ? view.iconFor(props) : <view.Icon aria-hidden="true" className="size-3 shrink-0" />}
        label={view.label(props)}
        metric={metric ?? ""}
        onToggle={() => {
          setOpen(!open);
          if (!open) {
            setDebug(false);
          }
        }}
        onToggleDebug={() => {
          setDebug(!debug);
          if (!debug) {
            setOpen(false);
          }
        }}
        open={open}
      >
        {body}
      </CallRowShell>
      {always}
    </div>
  );
});
