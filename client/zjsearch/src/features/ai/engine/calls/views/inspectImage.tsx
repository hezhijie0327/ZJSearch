// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useImgFallback } from "@hezhijie0327/zjdesign/hooks";
import { LightboxViewer } from "@hezhijie0327/zjdesign/media";
import { Eye, ImageOff } from "lucide-react";
import { useState } from "react";
import type { ToolView } from "@/features/ai/engine/calls/types.ts";
import { useT } from "@/lib/i18n/instance.ts";

/** The inspect_image body: the fetched image on the machine-voice ground
    (padded, centered, never edge-to-edge); clicking opens the FAMILY
    lightbox for a closer read (zoom/pan). */
function ViewImageBody({ url }: { url: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [failed, markFailed] = useImgFallback(url);
  return (
    <div className="mt-1 rounded-lg bg-surface-2/50 p-2">
      <button
        aria-label={t("ai_attach_preview")}
        className="block w-full cursor-zoom-in overflow-hidden rounded border border-line/60"
        onClick={() => {
          setOpen(true);
        }}
        type="button"
      >
        {failed ? (
          <span className="mx-auto flex h-40 w-full items-center justify-center gap-2 rounded-xl border border-line bg-surface-2/50 text-xs text-ink-3">
            <ImageOff aria-hidden="true" className="size-4" />
            <span>{t("ai_attach_preview")}</span>
          </span>
        ) : (
          <img alt="" className="mx-auto max-h-72 object-contain" onError={markFailed} src={url} />
        )}
      </button>
      <p className="mt-1.5 text-center text-xs text-ink-3">{t("ai_attach_preview")}</p>
      {open ? (
        <LightboxViewer initialIndex={0} items={[{ alt: url, kind: "img", src: url }]} onClose={() => setOpen(false)} />
      ) : null}
    </div>
  );
}

/** The inspect_image view (the researcher's eyes on a result's chart/diagram):
    the row expands to the fetched image itself. */
export const inspectImageView: ToolView = {
  Icon: Eye,
  label: ({ call, t }) => call.q || (call.args?.url ? String(call.args.url).slice(0, 80) : t("attach_files")),
  metric: () => null,
  Content: ({ call }) => (call.args?.url ? <ViewImageBody url={String(call.args.url)} /> : null),
  expandable: ({ call }) => Boolean(call.args?.url),
};
