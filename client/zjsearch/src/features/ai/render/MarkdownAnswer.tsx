// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Markdown as FamilyMarkdown } from "@hezhijie0327/zjdesign/markdown";
import { LightboxRoot } from "@hezhijie0327/zjdesign/media";
// The packaged family renderer (@hezhijie0327/zjdesign/markdown): the
// SHARED_REMARK chain, the lazy KaTeX pipeline (singleDollarTextMath OFF —
// unaudited model output, `$$..$$` only) and the CJK emphasis normalization
// all live there; this file carries only the answer's business mapping
// (citation chips, mermaid, galleries) via the components override.
import { memo } from "react";
import { AnswerGallery, renderWithGalleries } from "@/features/ai/render/AnswerGallery.tsx";
import type { AiSearchGallery, AiSourceMeta } from "@/features/ai/render/aiOverview.ts";
import { markdownComponents } from "@/features/ai/render/markdownComponents.tsx";

/** The answer body, memoized: the card re-renders on every clamp
    measurement (contentPx), and a fresh components object made
    react-markdown rebuild the whole tree each time -- which remounted
    MermaidBlock and reset its svg/failed state on every tick, flickering
    the answer (and any diagram) for as long as the content height kept
    changing.  Stable props (markdown text, per-result meta, settled) keep
    the subtree untouched by measurement churn. */
export const MarkdownAnswer = memo(function MarkdownAnswer({
  markdown,
  meta,
  onCite,
  settled,
  galleries,
  figureLightbox = false,
}: {
  markdown: string;
  meta: AiSourceMeta[];
  onCite?: (index: number) => void;
  settled: boolean;
  /** the run's validated inline image groups -- the answer's
      {{zjs-gallery:i}} placeholders render these in place */
  galleries?: AiSearchGallery[][];
  /** The reading pane turns ON the figure lightbox (the ZJBlog Prose
      family mechanism): body images + rendered
      mermaid cards form one document-order mixed gallery.  Self-managed
      surfaces (the deck's own paging semantics) do not pass it */
  figureLightbox?: boolean;
}) {
  const components = markdownComponents(meta, onCite, settled, figureLightbox);
  const body = (text: string, key: string) => (
    <FamilyMarkdown components={components} key={key} normalize>
      {text}
    </FamilyMarkdown>
  );
  const content = renderWithGalleries(markdown, galleries, body, (index, key) => (
    <AnswerGallery gallery={galleries?.[index] ?? EMPTY_GALLERY} key={key} onCite={onCite} />
  ));
  if (!figureLightbox) {
    return content;
  }
  return <LightboxRoot>{content}</LightboxRoot>;
});

const EMPTY_GALLERY: AiSearchGallery[] = [];
