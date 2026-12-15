// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useImgFallback } from "@hezhijie0327/zjdesign/hooks";
import { FileText, Paperclip, X } from "lucide-react";
import { useCallback, useState } from "react";
import type { AiSearchAttachment } from "@/features/ai/engine/runModel.ts";
import { fetchJson } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { aiTokenValue } from "@/lib/kb/shared.ts";

/**
 * The AI composer's paperclip: pick (or paste) images AND documents.
 * Images compress client-side (canvas downscale to the vision sweet
 * spot, JPEG) and travel as data URLs; markdown/text documents are read
 * as TEXT and travel as their content; PDF / Word / PPT / Excel ship as
 * base64 bytes and the server converts them to markdown (markitdown).
 * Either way the local copy lands in the knowledge base's attachment
 * table at run start; the server stores nothing.
 */

const MAX_ATTACHMENTS = 4;
const MAX_EDGE = 1568;
const JPEG_QUALITY = 0.85;
const MAX_FILE_CHARS = 200_000;
const IS_MD = /\.(md|markdown|mdx|txt)$/i;
/** The binary document kinds the server converts -- exactly the
    markitdown service's file surface (core/convert.py). */
const CONVERT_MIMES: Record<string, string> = {
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  xls: "application/vnd.ms-excel",
};

const isImage = (file: File) => file.type.startsWith("image/");
const isDoc = (file: File) => IS_MD.test(file.name) || file.type === "text/markdown" || file.type === "text/plain";
/** The binary document kinds the server converts -- the mime or "" when
    the file is not one of them. */
const convertMime = (file: File): string => {
  const suffix = file.name.includes(".") ? (file.name.split(".").pop()?.toLowerCase() ?? "") : "";
  return CONVERT_MIMES[suffix] ?? "";
};

/** Downscale + re-encode through a canvas: a 4000px phone photo becomes a
    ~200-400KB data URL the vision model can actually use. */
async function compressImage(file: File): Promise<AiSearchAttachment> {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("decode failed"));
      el.src = url;
    });
    const scale = Math.min(1, MAX_EDGE / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    canvas.getContext("2d")?.drawImage(img, 0, 0, canvas.width, canvas.height);
    const data = canvas.toDataURL("image/jpeg", JPEG_QUALITY);
    return {
      kind: "image",
      mime: "image/jpeg",
      name: file.name,
      bytes: Math.round((data.length - data.indexOf(",") - 1) * 0.75),
      data,
    };
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Documents (text AND the binary kinds) upload to the server, whose ONE
    converter extracts the markdown -- the browser never base64-ships a PDF
    and the run start never pays for the conversion.  A failed upload
    degrades to reading the text kinds locally (the inline lane the ask
    payload still understands). */
async function uploadDocument(file: File): Promise<AiSearchAttachment | null> {
  const form = new FormData();
  form.set("tk", aiTokenValue() ?? "");
  form.append("files", file);
  try {
    const out = await fetchJson<{ files: Array<{ name?: string; mime?: string; text?: string; bytes?: number }> }>(
      "/api/v1/files/upload",
      { body: form, method: "POST" },
    );
    const hit = out.files?.[0];
    if (!hit?.text) {
      return null;
    }
    return {
      kind: "file",
      mime: hit.mime ?? "text/markdown",
      name: hit.name ?? file.name,
      bytes: hit.bytes ?? file.size,
      data: hit.text,
    };
  } catch {
    if (!isDoc(file)) {
      return null;
    }
    let text = await file.text();
    if (text.length > MAX_FILE_CHARS) {
      text = `${text.slice(0, MAX_FILE_CHARS)}

[... truncated by the client ...]`;
    }
    return {
      kind: "file",
      mime: IS_MD.test(file.name) ? "text/markdown" : "text/plain",
      name: file.name,
      bytes: file.size,
      data: text,
    };
  }
}

import { ImageOff } from "lucide-react";

function PickerThumb({ item, label }: { item: { data?: string; name?: string }; label: string }) {
  const [failed, markFailed] = useImgFallback(item.data);
  return failed ? (
    <span className="grid size-9 place-items-center rounded-lg border border-line bg-surface-2/50 text-ink-3">
      <ImageOff aria-hidden="true" className="size-4" />
    </span>
  ) : (
    <img
      alt={item.name ?? label}
      className="size-9 rounded-lg border border-line object-cover"
      onError={markFailed}
      src={item.data}
    />
  );
}

export function AttachmentPicker({
  items,
  onChange,
  disabled,
}: {
  items: AiSearchAttachment[];
  onChange: (next: AiSearchAttachment[]) => void;
  disabled?: boolean;
}) {
  const t = useT();
  const [busy, setBusy] = useState(false);

  const addFiles = useCallback(
    async (files: Iterable<File>) => {
      const room = MAX_ATTACHMENTS - items.length;
      if (room <= 0 || disabled) {
        return;
      }
      setBusy(true);
      try {
        const next = [...items];
        for (const file of files) {
          if (next.length >= MAX_ATTACHMENTS) {
            break;
          }
          if (isImage(file)) {
            // images stay client-side: the canvas downscale is the vision
            // sweet spot and the data URL is what the model consumes
            next.push(await compressImage(file));
          } else if (isDoc(file) || convertMime(file)) {
            const uploaded = await uploadDocument(file);
            if (uploaded) {
              next.push(uploaded);
            }
          }
        }
        if (next.length !== items.length) {
          onChange(next);
        }
      } finally {
        setBusy(false);
      }
    },
    [items, onChange, disabled],
  );

  return (
    <div className="flex items-center gap-1.5">
      {items.map((item, index) => (
        <span className="relative shrink-0" key={index}>
          {item.kind === "image" ? (
            <PickerThumb item={item} label={t("attach_files")} />
          ) : (
            <span
              className="grid size-9 place-items-center rounded-lg border border-line bg-surface-2/50 text-ink-2"
              title={item.name}
            >
              <FileText aria-hidden="true" className="size-4" />
            </span>
          )}
          <button
            aria-label={t("remove")}
            className="absolute -end-1.5 -top-1.5 grid size-4 place-items-center rounded-full border border-line bg-bg text-ink-3 transition-colors hover:text-danger"
            onClick={() => {
              onChange(items.filter((_, i) => i !== index));
            }}
            type="button"
          >
            <X aria-hidden="true" className="size-2.5" />
          </button>
        </span>
      ))}
      {items.length < MAX_ATTACHMENTS ? (
        // the visible-name-less wrapper carries NO aria-label of its own
        // (prohibited on a role-less label): the hidden input's
        // aria-label IS the control's accessible name
        <label
          className={`grid size-9 shrink-0 cursor-pointer place-items-center rounded-full text-ink-3 transition-colors hover:bg-surface-2/70 hover:text-ink ${disabled ? "pointer-events-none opacity-40" : ""}`}
          title={t("attach_files")}
        >
          <Paperclip aria-hidden="true" className="size-4" />
          <input
            accept="image/*,.md,.markdown,.mdx,.txt,.pdf,.docx,.pptx,.xlsx,.xls"
            aria-label={t("attach_files")}
            className="hidden"
            disabled={disabled || busy}
            multiple
            onChange={(event) => {
              void addFiles(event.target.files ?? []);
              event.target.value = "";
            }}
            type="file"
          />
        </label>
      ) : null}
    </div>
  );
}
