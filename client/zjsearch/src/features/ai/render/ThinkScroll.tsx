// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

// KaTeX typography for the math pipeline (lazy-loaded plugins, css is small
// enough to ride the results stylesheet; the woff2 fonts load on demand)
import "katex/dist/katex.min.css";

import { useTailFollow } from "@hezhijie0327/zjdesign/hooks";
import { HOVER_CHIP, READ_PANE } from "@hezhijie0327/zjdesign/styles";

import { Copy } from "lucide-react";
import type { ReactNode } from "react";
import { useCopyToast } from "@/lib/clipboard.ts";
import { useT } from "@/lib/i18n/instance.ts";

/** The streaming ANSWER's bounded pane: the growth lives INSIDE the
    scroll box (tail-follow like the think pane; scrolling back unpins,
    the bottom re-pins) -- an uncapped streaming card sits ABOVE the
    result list and pushed it down on every delta (the audit's CLS
    finding).  The cap matches the settled preview (OVERVIEW_PREVIEW_PX),
    so the settle hands over to ClampReveal without a jump. */
export function AnswerStreamPane({ active, children }: { active: boolean; children: ReactNode }) {
  const { onScroll, ref } = useTailFollow<HTMLDivElement>(active);
  return (
    <div className="max-h-56 overflow-y-auto overscroll-contain" onScroll={onScroll} ref={ref}>
      {children}
    </div>
  );
}

export function ThinkScroll({ active, text }: { active: boolean; text: string }) {
  const t = useT();
  const copyToast = useCopyToast();
  // tail-follow must not fight the reader: while streaming the tail is
  // followed ONLY until the user scrolls away from it; scrolling back to
  // the bottom re-pins (the classic live-log pattern) — the package
  // useTailFollow owns the pin/unpin state machine
  const { onScroll, ref } = useTailFollow<HTMLDivElement>(active);
  return (
    <div className="group relative">
      <div
        // the machine-voice chrome: the reasoning stream sits on the same
        // boxed ground as the reading pane and the args debug pane -- THINK
        // (12px ink-3 on surface-2) vs CONTENT (14px ink on the plain
        // ground) distinguishes at a glance
        className={`${READ_PANE} max-h-40 overflow-y-auto overscroll-contain px-3 text-ink-3`}
        dir="auto"
        onScroll={onScroll}
        ref={ref}
      >
        {text.trim()}
      </div>
      {/* the corner copy chip (the CodeBlock pattern): the reasoning is
          feed material the user carries elsewhere */}
      <button
        aria-label={t("copy")}
        className={`absolute end-2 top-2 ${HOVER_CHIP}`}
        onClick={() => {
          copyToast(text.trim());
        }}
        title={t("copy")}
        type="button"
      >
        <Copy aria-hidden="true" className="size-3.5" />
      </button>
    </div>
  );
}
