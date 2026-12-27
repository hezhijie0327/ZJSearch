// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { SendButton } from "@hezhijie0327/zjdesign/chat";
import { TipTapEditor } from "@hezhijie0327/zjdesign/editor";
import { useRef, useState } from "react";
import { AttachmentPicker } from "@/features/ai/engine/AttachmentPicker.tsx";
import { DepthControls } from "@/features/ai/engine/depth.tsx";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import type { AiSearchMode } from "@/features/ai/engine/useAiSearch.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useSendKeyBehavior, useSendKeyLabels } from "@/lib/useSendKey.ts";

/**
 * The AI overview card's follow-up composer — the takeover composer's
 * full shape (toolbar editor + research depth + attachments + the split
 * send button) living INSIDE the overview card: this is the quick entry
 * into a research run from the classic results page.  The submit rides
 * the OverviewCard's hand-off ({q, thread, mode, attachments} through
 * sessionStorage) and the thread page fires the takeover's first
 * follow-up with it.  Enter submits per the shared send-key choice,
 * Shift+Enter is a newline; IME composition owns Enter.
 */
export function OverviewFollowup({
  onSubmit,
}: {
  onSubmit: (q: string, mode: AiSearchMode, attachments: AiSearchAttachment[]) => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState("");
  const [mode, setMode] = useState<AiSearchMode>("balanced");
  const [attachments, setAttachments] = useState<AiSearchAttachment[]>([]);
  const [sendKey, setSendKey] = useSendKeyBehavior();
  const sendKeyLabels = useSendKeyLabels();
  const formRef = useRef<HTMLFormElement>(null);

  const send = () => {
    const value = draft.trim();
    if (!value) {
      return;
    }
    setDraft("");
    setAttachments([]);
    onSubmit(value, mode, attachments);
  };

  return (
    // a RECESSED field nested inside OverviewCard's paper face: bounded
    // semantic radius-field + field-optics (no raised shadow-card), accent
    // focus ring winning over hover (matching Input / SearchBox field)
    <form
      aria-label={t("ai_search_followup")}
      className="field-optics overflow-hidden rounded-field border border-line bg-surface transition-colors dur-base focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/25 focus-within:hover:border-accent"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
      ref={formRef}
    >
      <TipTapEditor
        className="border-0 focus-within:border-transparent"
        label={t("ai_search_followup")}
        maxHeight="12rem"
        onChange={setDraft}
        onKeyDownCapture={(event) => {
          if (event.nativeEvent.isComposing || event.key !== "Enter") {
            return;
          }
          const sends = sendKey === "shift-enter-send" ? event.shiftKey : !event.shiftKey;
          if (!sends) {
            return;
          }
          // capture phase + stopPropagation: Lexical never sees the
          // committing Enter, so its paragraph split cannot fire
          event.preventDefault();
          event.stopPropagation();
          send();
        }}
        placeholder={t("ai_search_followup")}
        value={draft}
      />
      {/* the takeover composer's EXACT bottom row (px-5 pb-4): the overview
          card's follow-up must be pixel-identical to the AI-mode one */}
      <div className="px-5 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <DepthControls
            mode={mode}
            onChange={(value) => {
              setMode(value);
            }}
          />
          <div className="flex items-center gap-2">
            <AttachmentPicker items={attachments} onChange={setAttachments} />
            <SendButton
              disabled={!draft.trim()}
              labels={{ send: t("ai_search_followup") }}
              onSend={() => {
                send();
              }}
              onSendKeyChange={setSendKey}
              sendKey={sendKey}
              sendKeyLabels={sendKeyLabels}
            />
          </div>
        </div>
      </div>
    </form>
  );
}
