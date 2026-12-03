// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useDialogFocus } from "@hezhijie0327/zjdesign/hooks";
import { X } from "lucide-react";
import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import { MarkdownAnswer } from "@/features/ai/render/MarkdownAnswer.tsx";
import { useT } from "@/lib/i18n/instance.ts";

/**
 * The document attachment's preview: one attached .md/.txt file, its TEXT
 * rendered (markdown -> the standard answer pipeline) inside a scrollable
 * dialog.  Same contract as the image lightbox: portal, aria-modal,
 * Escape/backdrop close, focus in and out.
 */

export function AttachmentPreview({
  attachment,
  closing = false,
  onClose,
}: {
  attachment: AiSearchAttachment;
  /** the exit-presence phase — the overlay plays its fade-out and turns
      inert, focus has already returned (the lightbox contract) */
  closing?: boolean;
  onClose: () => void;
}) {
  const t = useT();
  // focus hands back the moment closing starts, not at unmount
  const dialogRef = useDialogFocus<HTMLDivElement>(!closing);

  useEffect(() => {
    if (closing) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose, closing]);

  return createPortal(
    <div
      className={`fixed inset-0 z-50 flex items-center justify-center p-4 ${closing ? "animate-fade-out" : ""}`}
      inert={closing || undefined}
    >
      <div
        aria-hidden="true"
        className="absolute inset-0 animate-fade-in bg-ink/60 backdrop-blur-[2px]"
        onClick={onClose}
      />
      <div
        aria-modal="true"
        className="relative z-10 flex max-h-full w-full max-w-3xl animate-fade-up flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-card"
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
      >
        <div className="flex shrink-0 items-center justify-between gap-2 border-b border-line px-5 py-3">
          <p className="min-w-0 truncate text-sm font-semibold text-ink" dir="auto">
            {attachment.name || t("attach_files")}
          </p>
          <button
            aria-label={t("close")}
            className="grid size-8 shrink-0 place-items-center rounded-full bg-surface-2/80 text-ink-2 transition-colors hover:text-ink"
            data-dialog-close
            onClick={onClose}
            type="button"
          >
            <X aria-hidden="true" className="size-4" />
          </button>
        </div>
        <div className="zjs-answer-body min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4 text-sm leading-relaxed text-ink">
          <MarkdownAnswer
            figureLightbox
            galleries={[]}
            markdown={attachment.data ?? ""}
            meta={[]}
            onCite={() => {}}
            settled
          />
        </div>
      </div>
    </div>,
    document.body,
  );
}
