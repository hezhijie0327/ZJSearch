// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { SendButton } from "@hezhijie0327/zjdesign/chat";
import { Tape } from "@hezhijie0327/zjdesign/paper";
import { CARD_GLASS, cn } from "@hezhijie0327/zjdesign/styles";
import { Search, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { SearchBox } from "@/components/SearchBox.tsx";
import { AttachmentPicker } from "@/features/ai/engine/AttachmentPicker.tsx";
import { DepthControls } from "@/features/ai/engine/depth.tsx";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import type { AiSearchMode } from "@/features/ai/engine/useAiSearch.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useSendKeyLabels } from "@/lib/useSendKey.ts";

/**
 * The ask-card shared by the homepage hero and the results page: the ONE
 * search/ask entry of the theme (morphic's ask-anything card).  The input
 * on top (classic = a single-line native input, AI = the Lexical composer
 * with the toolbar + realtime markdown), the bottom row carries the
 * [classic|AI] switch, the mode's own control (research depth for AI, the
 * host's options toggle for classic), the attachment picker (AI) and the
 * split send button.  Raised stacking level (z-20): fade-up leaves a
 * residual transform (a stacking context) on animated siblings, which
 * would let the suggestion dropdown paint under them.
 */

/** The send edge's press feedback: the button sinks while held.  ONE press
    language for both modes — the classic disc and the AI split pill carry
    the same classes, so neither mode can drift from the other. */
const SEND_PRESS = "transition active:scale-95";

/** The [classic|AI] search-mode switch, morphic's icon-only circles: the
    active mode is a raised surface circle with an accent icon, the
    inactive one a muted icon.  Rendered only when the deployment ships
    the `ai_search` capability; the choice rides along with every search
    as the `ai` URL/body flag.  `inset` is the results pill's trailing
    well: a borderless recess on a 40px body — with the capsule's own 4px
    trailing inset the arcs share the capsule's center (48px shell, 4px
    top/bottom/right all around), so the edges ALIGN. */
export function AiModeSwitch({
  ai,
  inset = false,
  onChange,
}: {
  ai: boolean;
  inset?: boolean;
  onChange: (ai: boolean) => void;
}) {
  const t = useT();
  const option = (label: string, active: boolean, onSelect: () => void, icon: ReactNode) => (
    <button
      aria-checked={active}
      aria-label={label}
      className={cn(
        "grid place-items-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink",
        inset ? "size-8" : "size-9",
        active && "bg-surface text-accent shadow-card",
      )}
      onClick={onSelect}
      role="radio"
      title={label}
      type="button"
    >
      {icon}
    </button>
  );
  return (
    <div
      aria-label={t("search_mode")}
      className={cn(
        "inline-flex items-center gap-1 rounded-full",
        inset ? "h-10 bg-surface-2/70 p-1" : "border border-line/80 bg-bg/80 p-1 shadow-card backdrop-blur-md",
      )}
      role="radiogroup"
    >
      {option(t("mode_classic"), !ai, () => onChange(false), <Search aria-hidden="true" className="size-4" />)}
      {option(t("mode_ai"), ai, () => onChange(true), <Sparkles aria-hidden="true" className="size-4" />)}
    </div>
  );
}

export function AskCard({
  initialQuery = "",
  query,
  onQueryChange,
  onSubmit,
  aiSearchCap = false,
  aiMode = false,
  onAiModeChange,
  aiDepth = "balanced",
  onAiDepthChange,
  attachments = [],
  onAttachmentsChange,
  sendKey,
  onSendKeyChange,
  optionsToggle = null,
  tapeSeed = "ask-card",
  className = "",
  compact = false,
}: {
  initialQuery?: string;
  query: string;
  onQueryChange: (q: string) => void;
  /** submit the trimmed query — the host owns the routing */
  onSubmit: (q: string) => void;
  /** the deployment ships the ai_search capability (the switch renders) */
  aiSearchCap?: boolean;
  aiMode?: boolean;
  onAiModeChange?: (ai: boolean) => void;
  aiDepth?: AiSearchMode;
  onAiDepthChange?: (mode: AiSearchMode) => void;
  attachments?: AiSearchAttachment[];
  onAttachmentsChange?: (items: AiSearchAttachment[]) => void;
  sendKey: SendKeyBehavior;
  onSendKeyChange: (key: SendKeyBehavior) => void;
  /** the classic-only options toggle (the homepage's search-options button) */
  optionsToggle?: ReactNode;
  tapeSeed?: string;
  className?: string;
  /** the results-column tier: tighter paddings and gap — the hero keeps
      the landing-page proportions, the results card must not tower over
      the list it leads */
  compact?: boolean;
}) {
  const t = useT();
  const sendKeyLabels = useSendKeyLabels();
  const submit = (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) {
      return;
    }
    // the staged attachments hand off through sessionStorage (the first
    // question is URL-borne and cannot carry bytes; the AI takeover picks
    // the hand-off up when it starts the run)
    if (aiMode && attachments.length) {
      window.sessionStorage.setItem(
        "zjs-attach-handoff",
        JSON.stringify(attachments.map(({ kind, mime, name, bytes, data }) => ({ kind, mime, name, bytes, data }))),
      );
    }
    onSubmit(trimmed);
  };
  return (
    <div className={cn("relative z-20 w-full", className)}>
      {/* the family pinned-note dress (§7): the tape is a SIBLING of the
          card; the card sits perfectly straight (§9: the micro-tilt +
          focus-within straighten read as a glitch on click) */}
      <Tape className="hidden w-24 bg-accent-soft/70 sm:block" corner="start" seed={tapeSeed} />
      <div
        className={cn(
          CARD_GLASS,
          "relative transition-all focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/30",
          compact ? "px-4 py-2.5" : "p-5",
        )}
      >
        <SearchBox
          compact={compact}
          disableAutocomplete={aiMode}
          initialQuery={initialQuery}
          onQueryChange={onQueryChange}
          onSubmitQuery={submit}
          placeholder={aiMode ? t("ai_hero_ask") : t("ai_hero_search")}
          plain={!aiMode}
          query={query}
          sendKey={sendKey}
          variant="bare"
        />
        <div className={`flex flex-wrap items-center justify-between gap-2 ${compact ? "mt-1.5" : "mt-4"}`}>
          <div className="flex flex-wrap items-center gap-2">
            {aiSearchCap && onAiModeChange ? <AiModeSwitch ai={aiMode} onChange={onAiModeChange} /> : null}
            {aiMode && onAiDepthChange ? (
              <DepthControls
                mode={aiDepth}
                onChange={(value) => {
                  onAiDepthChange(value);
                }}
              />
            ) : null}
            {aiMode ? null : optionsToggle}
          </div>
          <div className="flex items-center gap-2">
            {aiMode && onAttachmentsChange ? (
              <AttachmentPicker items={attachments} onChange={onAttachmentsChange} />
            ) : null}
            {aiMode ? (
              <SendButton
                className={SEND_PRESS}
                disabled={!query.trim()}
                labels={{ send: t("search") }}
                onSend={() => {
                  submit(query);
                }}
                onSendKeyChange={onSendKeyChange}
                sendKey={sendKey}
                sendKeyLabels={sendKeyLabels}
              />
            ) : (
              // classic: the SAME send disc as the AI mode's, only its
              // split picker disabled (a single-line input has no newline
              // to trade against Enter) — the chevron menu makes no sense
              <button
                aria-label={t("search")}
                className={`grid h-9 w-12 shrink-0 place-items-center rounded-full bg-accent-strong text-accent-contrast ${SEND_PRESS} hover:bg-accent-strong-hover disabled:pointer-events-none disabled:opacity-50`}
                disabled={!query.trim()}
                onClick={() => {
                  submit(query);
                }}
                title={t("search")}
                type="button"
              >
                <Search aria-hidden="true" className="size-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
