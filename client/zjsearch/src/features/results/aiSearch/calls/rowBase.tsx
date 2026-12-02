// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { type CallRowStatus, CallRow as PackageCallRow, DebugPane as PackageDebugPane } from "@hezhijie0327/zjdesign";
import { useImgFallback } from "@hezhijie0327/zjdesign/hooks";
import { BODY_CELL } from "@hezhijie0327/zjdesign/styles";
import { ArrowUpRight, Copy, Globe } from "lucide-react";
import type { ReactNode } from "react";
import type { AiSearchCall, AiSearchSource } from "@/features/results/aiSearch/useAiSearch.ts";
import { useCopyToast } from "@/lib/clipboard.ts";
import { useT } from "@/lib/i18n.ts";
import { HOVER_CHIP, READ_PANE, SCROLLBAR_NONE } from "@/lib/styles.ts";

/**
 * The shared tool-call row skeleton: every per-tool row in this directory
 * composes its row from these pieces so the rows can only drift in their
 * own icon/label/metric/body, never in the row language (status mark,
 * fold chevron, debug-args pane, reading pane, result-card strip).
 */

/** The model's raw tool-call arguments as the debug pane's text (null
    when the call carries no arguments). */
/** The source card's favicon cell (per-item state: the failed flag is
    the img's own onError, the result-thumbnail way). */
function SourceFavicon({ src }: { src: string }) {
  const [failed, markFailed] = useImgFallback(src);
  return failed ? (
    <Globe aria-hidden="true" className="size-3.5 shrink-0 text-ink-3" />
  ) : (
    <img alt="" aria-hidden="true" className="size-3.5 rounded object-contain" onError={markFailed} src={src} />
  );
}

export function rawArgsOf(call: AiSearchCall): string | null {
  return call.args && Object.keys(call.args).length > 0 ? JSON.stringify(call.args, null, 2) : null;
}

/** The row shell: status mark + the row's tool icon, label and status
    metric behind the fold toggle (aria-expanded + the rotating chevron
    when the row can fold), and -- beside the toggle, NOT nested in it --
    the BUG chip that reveals the debug panes (raw arguments, the model's
    receipt, the timing).  The chevron shows the RENDERED result; the bug
    shows how it was made.  Each per-tool row owns both states and passes
    them in. */
export function CallRowShell({
  call,
  expandable,
  open,
  onToggle,
  icon,
  label,
  metric,
  debuggable = false,
  debugOpen = false,
  onToggleDebug,
  children,
}: {
  call: AiSearchCall;
  expandable: boolean;
  open: boolean;
  onToggle: () => void;
  icon: ReactNode;
  label: string;
  metric: string;
  debuggable?: boolean;
  debugOpen?: boolean;
  onToggleDebug?: () => void;
  children?: ReactNode;
}) {
  void expandable; // the package row derives it from children + onToggle
  // the family CallRow owns the row language; this mapping is where the
  // wire call's dialect (status enum, ms) meets it
  return (
    <PackageCallRow
      debugContent={<DebugPanesInline call={call} rawArgs={rawArgsOf(call)} />}
      debuggable={debuggable}
      debugOpen={debugOpen}
      icon={icon}
      label={label}
      metric={metric || undefined}
      ms={call.ms}
      onToggle={onToggle}
      onToggleDebug={onToggleDebug}
      open={open}
      status={call.status as CallRowStatus}
    >
      {children}
    </PackageCallRow>
  );
}

/** The debug panes forwarded as the row's debugContent (args + receipt). */
function DebugPanesInline({ call, rawArgs }: { call: AiSearchCall; rawArgs: string | null }) {
  const response = call.raw ?? (call.raw === undefined ? call.feed : null);
  return (
    <>
      {rawArgs ? <DebugArgs rawArgs={rawArgs} /> : null}
      {response ? <DebugFeed error={call.status === "error"} feed={response} /> : null}
    </>
  );
}

/** The model's raw tool-call arguments pane (the package DebugPane at the
    args reading: code-shaped, ltr, the standard scroll cap). */
export function DebugArgs({ rawArgs }: { rawArgs: string }) {
  const t = useT();
  return <PackageDebugPane content={rawArgs} label={t("ai_debug_args")} />;
}

/** The executor's receipt pane: prose-shaped (dir=auto); a feed past the
    1000-char mark is the RAW channel's ground truth and gets the taller
    scroll cap. Error feeds wear the danger text. */
export function DebugFeed({ feed, error = false }: { feed: string; error?: boolean }) {
  const t = useT();
  const full = feed.length > 1000;
  return (
    <PackageDebugPane
      content={feed}
      dir="auto"
      error={error}
      label={error ? t("ai_debug_error") : full ? t("ai_debug_raw") : t("ai_debug_feed")}
      maxH={full ? "max-h-96" : "max-h-40"}
    />
  );
}

/** The row's debug expansion composition: the raw-arguments pane, the
    RAW response pane (the FULL tool output, uncapped -- the developer's
    ground truth) and the call's wall time, in contract order.  The
    800-char feed head only renders for legacy replays that predate the
    raw channel.  Rows render it inside their fold when ANY piece exists
    -- the expandable conditions OR the pieces (rawArgs / call.feed /
    call.raw / results). */
export function DebugPanes({ call, rawArgs }: { call: AiSearchCall; rawArgs: string | null }) {
  const response = call.raw ?? (call.raw === undefined ? call.feed : null);
  return (
    <>
      {rawArgs ? <DebugArgs rawArgs={rawArgs} /> : null}
      {response ? <DebugFeed error={call.status === "error"} feed={response} /> : null}
    </>
  );
}

/** A tool row's content pane (a read's page markdown, an MCP
    result) under PROGRESSIVE DISCLOSURE: a fixed-height preview first --
    bottom-faded, one expand-full-text pill -- expanding into the scroll-capped
    full text on demand.  Short content skips the staging entirely.
    The corner chips (hover, the CodeBlock pattern) carry the
    external-open and copy paths. */
export function CallContent({ call }: { call: AiSearchCall }) {
  const t = useT();
  const copyToast = useCopyToast();
  const text = call.text ?? "";
  // NO progressive disclosure: the pane is the row's point and it scrolls
  // INTERNALLY (max-h-96) -- a preview-then-expand second fold is friction
  // the internal scroll already solves
  return (
    <div className="group relative mt-1">
      <div className={`relative ${READ_PANE} max-h-96 overflow-y-auto overscroll-contain`} dir="auto">
        {text}
      </div>
      <div className="absolute end-2 top-2 flex gap-0.5">
        {call.url ? (
          <a
            aria-label={t("open_source")}
            className={`${HOVER_CHIP} hover:text-accent`}
            href={call.url}
            rel="noreferrer"
            target="_blank"
            title={t("open_source")}
          >
            <ArrowUpRight aria-hidden="true" className="size-3.5" />
          </a>
        ) : null}
        <button
          aria-label={t("copy")}
          className={HOVER_CHIP}
          onClick={() => {
            copyToast(text);
          }}
          title={t("copy")}
          type="button"
        >
          <Copy aria-hidden="true" className="size-3.5" />
        </button>
      </div>
    </div>
  );
}

/** One settled search's result cards (DeltaV's expandable tool row): a
    swipe strip of small title + favicon + domain cards, each opening the
    result page.  Fed from the run's [n] registry slice for that call --
    the DEFAULT expansion body (every row whose content is neither a
    reading pane nor a bare args pane falls through to it). */
export { BODY_CELL as BODY_ROW };
/** One tool-row body's ITEM ground -- the search_web result card's
    vocabulary at list scale: items are OBJECTS on the box (their own
    elevated card, one gap step between), never text lines on a slab.
    Every list-shaped tool body composes this. */

export function CallResults({ results }: { results: AiSearchSource[] }) {
  return (
    <div className={`mt-1 flex gap-2 overflow-x-auto pb-1 ${SCROLLBAR_NONE} [&>*]:shrink-0`}>
      {results.map((source) => (
        <a
          className="w-44 rounded-lg bg-surface-2/70 p-2 transition-colors hover:bg-surface-2"
          href={source.url}
          key={source.n}
          rel="noreferrer"
          target="_blank"
        >
          <p className="line-clamp-2 text-xs font-medium leading-snug text-ink" dir="auto">
            {source.title}
          </p>
          <span className="mt-1.5 flex min-w-0 items-center gap-1">
            {source.favicon ? (
              <SourceFavicon src={source.favicon} />
            ) : (
              <Globe aria-hidden="true" className="size-3.5 shrink-0 text-ink-3" />
            )}
            <span className="truncate text-xs text-ink-3">{source.netloc}</span>
          </span>
        </a>
      ))}
    </div>
  );
}
