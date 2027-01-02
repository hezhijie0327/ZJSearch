// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Button } from "@hezhijie0327/zjdesign";
import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { SendButton } from "@hezhijie0327/zjdesign/chat";
import { cn, SEGMENT } from "@hezhijie0327/zjdesign/styles";
import { LoaderCircle, Search, Sparkles } from "lucide-react";
import type { KeyboardEvent, ReactNode } from "react";
import { SearchBox } from "@/components/SearchBox.tsx";
import { AttachmentPicker } from "@/features/ai/engine/AttachmentPicker.tsx";
import { DepthControls } from "@/features/ai/engine/depth.tsx";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import type { AiSearchMode } from "@/features/ai/engine/useAiSearch.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useNavPending } from "@/lib/useNavPending.ts";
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
const AI_MODE_COUNT = 2;

/** APG radiogroup roving-keyboard contract for the icon-only mode circles:
 *  arrows wrap selection + focus, Home/End jump to the ends, IME composition
 *  keys never move selection. */
function onModeRadioKeyDown(
  event: KeyboardEvent<HTMLButtonElement>,
  index: number,
  onSelectIndex: (next: number) => void,
): void {
  if (event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) {
    return;
  }
  let next: number;
  switch (event.key) {
    case "ArrowRight":
    case "ArrowDown":
      next = (index + 1) % AI_MODE_COUNT;
      break;
    case "ArrowLeft":
    case "ArrowUp":
      next = (index - 1 + AI_MODE_COUNT) % AI_MODE_COUNT;
      break;
    case "Home":
      next = 0;
      break;
    case "End":
      next = AI_MODE_COUNT - 1;
      break;
    default:
      return;
  }
  event.preventDefault();
  onSelectIndex(next);
  event.currentTarget.parentElement?.querySelectorAll<HTMLElement>('[role="radio"]')[next]?.focus();
}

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
  const option = (label: string, active: boolean, nextAi: boolean, icon: ReactNode, index: number) => (
    <button
      aria-checked={active}
      aria-label={label}
      className={cn(
        "grid place-items-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink",
        "size-8",
        active && "bg-surface text-accent shadow-card",
      )}
      onClick={() => onChange(nextAi)}
      onKeyDown={(event) => {
        onModeRadioKeyDown(event, index, (nextIndex) => onChange(nextIndex === 1));
      }}
      role="radio"
      tabIndex={active ? 0 : -1}
      title={label}
      type="button"
    >
      {icon}
    </button>
  );
  return (
    <div aria-label={t("search_mode")} className={cn(SEGMENT, inset && "bg-surface-2/70")} role="radiogroup">
      {option(t("mode_classic"), !ai, false, <Search aria-hidden="true" className="size-4" />, 0)}
      {option(t("mode_ai"), ai, true, <Sparkles aria-hidden="true" className="size-4" />, 1)}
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
  className?: string;
  /** the results-column tier: tighter paddings and gap — the hero keeps
      the landing-page proportions, the results card must not tower over
      the list it leads */
  compact?: boolean;
}) {
  const t = useT();
  const sendKeyLabels = useSendKeyLabels();
  // the classic disc's pending face: the navigation to the results page
  // (spinner until the landing payload applies)
  const { pending, markSubmitted } = useNavPending();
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
    markSubmitted();
    onSubmit(trimmed);
  };
  return (
    <div className={cn("relative z-20 w-full", className)}>
      {/* An input tool is a solid surface on the page (material law: glass
          floats above content as chrome; tape belongs to torn paper notes,
          not to a glass card). */}
      <div
        className={cn(
          "relative rounded-card border border-line bg-surface shadow-card transition-all dur-base focus-within:border-accent/60 focus-within:ring-2 focus-within:ring-accent/20",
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
              <Button
                aria-label={t("search")}
                className={`size-9 shrink-0 rounded-full px-0 py-0 ${SEND_PRESS}`}
                disabled={pending || !query.trim()}
                onClick={() => {
                  submit(query);
                }}
                title={t("search")}
                type="button"
                variant="primary"
              >
                {pending ? (
                  <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
                ) : (
                  <Search aria-hidden="true" className="size-4" />
                )}
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
