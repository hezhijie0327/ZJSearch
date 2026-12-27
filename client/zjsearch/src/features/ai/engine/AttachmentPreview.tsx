// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Modal } from "@hezhijie0327/zjdesign";
import { MarkdownAnswer } from "@hezhijie0327/zjdesign/ai";
import { useRef } from "react";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import { useT } from "@/lib/i18n/instance.ts";

/**
 * The document attachment's preview: one attached .md/.txt file, its TEXT
 * rendered (markdown -> the standard answer pipeline) inside the canonical
 * package Modal (shared overlay-stack Escape ownership, focus trap/return,
 * reference-counted scroll lock, paper exit window).  The header stays
 * pinned while the body scrolls internally.
 */

export function AttachmentPreview({
  attachment,
  onClose,
}: {
  attachment: AiSearchAttachment | null;
  onClose: () => void;
}) {
  const t = useT();
  // hold the last non-null attachment through Modal's own exit window so
  // the sheet and its content fade out together instead of blanking first
  const lastAttachment = useRef<AiSearchAttachment | null>(null);
  if (attachment) {
    lastAttachment.current = attachment;
  }
  const shown = attachment ?? lastAttachment.current;
  if (!shown) {
    return null;
  }

  return (
    <Modal
      className="max-w-3xl"
      closeLabel={t("close")}
      label={shown.name || t("attach_files")}
      onClose={onClose}
      open={attachment !== null}
      showClose
    >
      <div className="flex max-h-[calc(100dvh-4rem)] flex-col">
        <div className="flex h-14 shrink-0 items-center border-b border-line ps-5 pe-14">
          <p className="min-w-0 truncate text-sm font-semibold text-ink" dir="auto">
            {shown.name || t("attach_files")}
          </p>
        </div>
        <div className="zjs-answer-body min-h-0 flex-auto overflow-y-auto overscroll-contain px-5 py-4 text-sm leading-relaxed text-ink">
          <MarkdownAnswer
            figureLightbox
            galleries={[]}
            markdown={shown.data ?? ""}
            meta={[]}
            onCite={() => {}}
            settled
          />
        </div>
      </div>
    </Modal>
  );
}
