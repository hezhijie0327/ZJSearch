// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { formatLength, imageAlt, Snippet } from "@hezhijie0327/zjdesign";
import { useState } from "react";
import {
  type CardProps,
  EmbedFrame,
  EnginesLine,
  MediaCollapse,
  MediaFailedChip,
  MetaLine,
  PrettyUrl,
  ResultArticle,
  ResultLink,
  Thumb,
  Title,
} from "@/features/results/cardParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";

/** News results share the DefaultCard anatomy (thumbnail on the right, same
    slot rhythm) so with-image and without-image news stay structurally
    identical to every other result. */

export function DefaultCard({ eager, result, globals }: CardProps) {
  const t = useT();
  const [mediaFailed, setMediaFailed] = useState(false);
  return (
    <ResultArticle priority={result.priority}>
      <div className="flex gap-4">
        {/* the 2xl cap keeps list lines readable beside the thumbnail; a row
            without one drops the cap — the image slot folds back into the
            text instead of sitting empty */}
        <div className={`min-w-0 w-full ${result.thumbnail ? "max-w-2xl" : ""}`}>
          <PrettyUrl globals={globals} result={result} />
          <div className="mt-1">
            <Title globals={globals} result={result} />
          </div>
          <div className="mt-1">
            <MetaLine result={result} />
          </div>
          {result.iframe_src ? (
            <div className="mt-2">
              <MediaCollapse hideLabel={t("hide_media")} showLabel={t("show_media")}>
                {() => <EmbedFrame src={result.iframe_src ?? ""} />}
              </MediaCollapse>
            </div>
          ) : null}
          <Snippet className="mt-1.5" contentHtml={result.content_html || t("no_description")} />
          {result.audio_src ? (
            mediaFailed ? (
              <MediaFailedChip />
            ) : (
              <audio
                className="mt-2 w-full max-w-md"
                controls
                onError={() => {
                  setMediaFailed(true);
                }}
                preload="none"
                src={result.audio_src}
              />
            )
          ) : null}
        </div>
        {result.thumbnail ? (
          <ResultLink className="ms-auto shrink-0 self-start" globals={globals} result={result}>
            <Thumb
              alt={imageAlt(result)}
              className="h-24 w-28 sm:w-40"
              eager={eager}
              lengthDisplay={formatLength(result.length_display, result.length_seconds)}
              src={result.thumbnail}
            />
          </ResultLink>
        ) : null}
      </div>
      <EnginesLine result={result} />
    </ResultArticle>
  );
}
