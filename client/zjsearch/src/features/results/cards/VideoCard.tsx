// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { formatLength, imageAlt, Snippet } from "@hezhijie0327/zjdesign";
import { TILE_ACTION_DARK } from "@hezhijie0327/zjdesign/styles";
import { Play } from "lucide-react";
import { useState } from "react";
import {
  type CardProps,
  EnginesLine,
  MediaPreview,
  MetaLine,
  PrettyUrl,
  ResultArticle,
  ResultLink,
  Thumb,
  Title,
} from "@/features/results/cardParts.tsx";
import { TileCloseAction } from "@/features/results/tileParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";

export function VideoCard({ eager, result, globals }: CardProps) {
  const t = useT();
  const [previewOpen, setPreviewOpen] = useState(false);
  const hasMedia = Boolean(result.iframe_src);
  return (
    <ResultArticle priority={result.priority}>
      <div className="flex gap-4">
        {/* same doctrine as DefaultCard: no thumbnail, no 2xl cap */}
        <div className={`min-w-0 w-full ${result.thumbnail ? "max-w-2xl" : ""}`}>
          <PrettyUrl globals={globals} result={result} />
          <div className="mt-1">
            <Title globals={globals} result={result} />
          </div>
          <div className="mt-1">
            <MetaLine result={result} />
          </div>
          {!result.thumbnail && hasMedia && previewOpen ? (
            <div className="mt-2 animate-fade-in">
              <MediaPreview src={result.iframe_src ?? ""} video />
            </div>
          ) : null}
          <Snippet className="mt-1.5" contentHtml={result.content_html || t("no_description")} />
        </div>
        {result.thumbnail ? (
          // the player replaces the thumbnail in place - same behaviour as
          // the video grid, never expanding below the text; on phones the
          // wide size would eat the whole text column, so it stays w-40
          <div className={`relative ms-auto shrink-0 transition-all ${previewOpen && hasMedia ? "sm:w-72" : "w-40"}`}>
            <div className="relative aspect-video overflow-hidden rounded-xl bg-surface-2">
              <ResultLink className="block size-full" globals={globals} result={result}>
                <Thumb
                  alt={imageAlt(result)}
                  className="size-full"
                  eager={eager}
                  lengthDisplay={formatLength(result.length_display, result.length_seconds)}
                  src={result.thumbnail}
                />
              </ResultLink>
              {hasMedia && previewOpen ? (
                <>
                  <iframe
                    allowFullScreen
                    className="absolute inset-0 size-full animate-fade-in"
                    referrerPolicy="origin"
                    src={result.iframe_src ?? ""}
                    title={result.title_text}
                  />
                  <TileCloseAction
                    label={t("hide_video")}
                    onClick={() => {
                      setPreviewOpen(false);
                    }}
                  />
                </>
              ) : hasMedia ? (
                <button
                  aria-label={t("play")}
                  className="absolute inset-0 z-10 grid size-full place-items-center rounded-xl bg-black/0 text-white transition-colors hover:bg-black/30"
                  onClick={() => {
                    setPreviewOpen(true);
                  }}
                  title={t("play")}
                  type="button"
                >
                  {/* the family dark disc (was a size-9 local copy without
                      the hover-scale language) */}
                  <span className={TILE_ACTION_DARK + " size-9 shadow-pop"}>
                    <Play className="size-4.5 translate-x-px" />
                  </span>
                </button>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
      <EnginesLine result={result} />
    </ResultArticle>
  );
}
