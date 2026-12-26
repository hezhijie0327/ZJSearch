// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { AiTranslate } from "@hezhijie0327/zjdesign/ai";
import { ToolCallRow } from "@hezhijie0327/zjdesign/ai";
import { memo, useState } from "react";
import type { AiSearchCall, AiSearchSource } from "@/features/ai/engine/useAiSearch.ts";
import { type Translate, useT } from "@/lib/i18n/instance.ts";

/** The host translator wears the package's wide shape at this boundary. */
function asAiT(t: Translate): AiTranslate {
  return t as unknown as AiTranslate;
}

/** The ONE tool-call row kernel on the package's `ToolCallRow` (shared TOOL_VIEWS
 *  resolution, expandable-from-body predicate, CallDebugPanes) — the host keeps
 *  only the mutually exclusive expansion policy (result fold XOR debug fold)
 *  and memoization across per-token run updates. */
export const ToolRow = memo(function ToolRow({
  call,
  results,
  onCite,
}: {
  call: AiSearchCall;
  results: AiSearchSource[];
  onCite?: (n: number) => void;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [debug, setDebug] = useState(false);
  return (
    <ToolCallRow
      call={call}
      debugOpen={debug}
      onCite={onCite}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) setDebug(false);
      }}
      onToggleDebug={(next) => {
        setDebug(next);
        if (next) setOpen(false);
      }}
      open={open}
      results={results}
      t={asAiT(t)}
    />
  );
});
