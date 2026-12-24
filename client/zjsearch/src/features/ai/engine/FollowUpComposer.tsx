// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { IconButton } from "@hezhijie0327/zjdesign";
import { SendButton, type SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { TipTapEditor } from "@hezhijie0327/zjdesign/editor";
import { cn } from "@hezhijie0327/zjdesign/styles";
import { ChevronDown, FastForward } from "lucide-react";
import type { ComponentProps, RefObject } from "react";
import { AttachmentPicker } from "@/features/ai/engine/AttachmentPicker.tsx";
import { DepthControls } from "@/features/ai/engine/depth.tsx";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import { SteerChips } from "@/features/ai/engine/SteerChips.tsx";
import type { AiSearchMode } from "@/features/ai/engine/useAiSearch.ts";
import type { AiSteerChip } from "@/features/ai/engine/useAiSteer.ts";
import { useT } from "@/lib/i18n/instance.ts";

export interface FollowUpComposerProps {
  attachments: AiSearchAttachment[];
  onAttachmentsChange: (items: AiSearchAttachment[]) => void;
  /** true once the thread is idle/done and can accept a follow-up run */
  canFollowup: boolean;
  query: string;
  onQueryChange: (value: string) => void;
  researchMode: AiSearchMode;
  onResearchModeChange: (mode: AiSearchMode) => void;
  sendKey: SendKeyBehavior;
  onSendKeyChange: (key: SendKeyBehavior) => void;
  sendKeyLabels: ComponentProps<typeof SendButton>["sendKeyLabels"];
  steerChips: AiSteerChip[];
  onSteerReorder: (next: AiSteerChip[]) => void;
  onSteerRetract: (text: string) => void;
  /** true while the run streams -- typing steers the live run instead of
      launching a new follow-up */
  steering: boolean;
  /** host submit body: preempt=false -> boundary guide steer / followup,
      preempt=true -> immediate mid-turn steer (steering only) */
  onSend: (preempt?: boolean) => void;
  followupFormRef: RefObject<HTMLFormElement | null>;
  /** optional jump-to-latest chip above the composer */
  onJumpLatest?: () => void;
}

/** The ONE follow-up / steer composer shared by the AI takeover on
    ResultsPage and the standalone AiThreadPage (previously two ~85-line
    copy-pasted forms that drifted).
    Keeps the TipTap realtime-markdown input, SteerChips, DepthControls,
    AttachmentPicker and SendButton -- and separates the steer LANES cleanly:
    - primary send key (Enter in enter-send, Shift+Enter in shift-enter-send)
      and main SendButton submit a boundary GUIDE steer while streaming;
    - Ctrl/Cmd+Enter or the FastForward button send an immediate PREEMPT.
    (Previously with sendKey = "shift-enter-send" every keyboard send passed
    preempt = event.shiftKey = true, so keyboard users could never guide.) */
export function FollowUpComposer({
  attachments,
  onAttachmentsChange,
  canFollowup,
  query,
  onQueryChange,
  researchMode,
  onResearchModeChange,
  sendKey,
  onSendKeyChange,
  sendKeyLabels,
  steerChips,
  onSteerReorder,
  onSteerRetract,
  steering,
  onSend,
  followupFormRef,
  onJumpLatest,
}: FollowUpComposerProps) {
  const t = useT();
  const editorLabel = steering
    ? sendKey === "shift-enter-send"
      ? t("ai_steer_placeholder_shift")
      : t("ai_steer_placeholder")
    : t("ai_search_followup");
  return (
    <>
      {onJumpLatest ? (
        <div className="relative z-10 mb-2 flex justify-center">
          <IconButton label={t("ai_scroll_latest")} onClick={onJumpLatest}>
            <ChevronDown aria-hidden="true" className="size-4.5" />
          </IconButton>
        </div>
      ) : null}
      <form
        aria-label={editorLabel}
        className={cn(
          "overflow-hidden rounded-card border bg-surface shadow-card transition-colors dur-base focus-within:border-accent",
          steering ? "border-accent/60" : "border-line",
        )}
        onSubmit={(event) => {
          event.preventDefault();
          onSend(false);
        }}
        ref={followupFormRef}
      >
        <TipTapEditor
          className="border-0 focus-within:border-transparent"
          label={editorLabel}
          maxHeight="12rem"
          onChange={onQueryChange}
          onKeyDownCapture={(event) => {
            if (event.nativeEvent.isComposing || event.key !== "Enter") {
              return;
            }
            // Immediate-preempt gestures while steering: Ctrl/Cmd+Enter
            // always; Shift+Enter too when it is NOT the primary send key
            // (enter-send). In shift-enter-send mode Shift+Enter IS the
            // primary send and submits a boundary GUIDE steer, so keyboard
            // users can guide without hard-interrupting every turn.
            const preemptGesture =
              steering && (event.ctrlKey || event.metaKey || (event.shiftKey && sendKey === "enter-send"));
            if (preemptGesture) {
              event.preventDefault();
              event.stopPropagation();
              onSend(true);
              return;
            }
            const sends = sendKey === "shift-enter-send" ? event.shiftKey : !event.shiftKey;
            if (!sends) {
              return;
            }
            event.preventDefault();
            event.stopPropagation();
            onSend(false);
          }}
          placeholder={editorLabel}
          value={query}
        />
        <div className="px-4 pt-1 pb-3">
          <SteerChips chips={steerChips} onReorder={onSteerReorder} onRetract={onSteerRetract} />
          <div className={cn("mt-2.5 flex flex-wrap items-center gap-2", steering ? "justify-end" : "justify-between")}>
            {steering ? null : <DepthControls mode={researchMode} onChange={onResearchModeChange} />}
            <div className="flex items-center gap-2">
              <AttachmentPicker disabled={!canFollowup} items={attachments} onChange={onAttachmentsChange} />
              {steering ? (
                <IconButton
                  className="text-accent hover:bg-accent-soft hover:text-accent"
                  label={t("ai_steer_send")}
                  onClick={() => {
                    onSend(true);
                  }}
                  size="sm"
                >
                  <FastForward aria-hidden="true" className="size-4" />
                </IconButton>
              ) : null}
              <SendButton
                disabled={!query.trim() || (steering ? false : !canFollowup)}
                labels={{ send: steering ? t("ai_steer_send") : t("ai_search_followup") }}
                onSend={() => {
                  followupFormRef.current?.requestSubmit();
                }}
                onSendKeyChange={onSendKeyChange}
                sendKey={sendKey}
                sendKeyLabels={sendKeyLabels}
              />
            </div>
          </div>
        </div>
      </form>
    </>
  );
}
