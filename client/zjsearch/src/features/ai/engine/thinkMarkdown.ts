// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import {
  type AiSourceMeta,
  type CitationMap,
  citedSourceRows,
  citeToLinks,
  markdownComponents,
} from "@hezhijie0327/zjdesign/ai";
import { useCallback, useMemo, useRef } from "react";

/** Thinking-chain markdown props for `ThinkPane`: the SAME citation pipeline
 *  the answer body uses (`citeToLinks` + citation-chip `markdownComponents`
 *  over the run's source meta). The copy chip still copies the raw text. */
export function useThinkMarkdownProps(
  sourceMeta: AiSourceMeta[],
  citationMap: CitationMap,
  onCite?: (n: number) => void,
) {
  const citeRef = useRef(onCite);
  citeRef.current = onCite;
  const stableOnCite = useCallback((n: number) => citeRef.current?.(n), []);
  const meta = useMemo(() => citedSourceRows(citationMap, sourceMeta), [citationMap, sourceMeta]);
  const components = useMemo(() => markdownComponents(meta, stableOnCite, true, false), [meta, stableOnCite]);
  const transformMarkdown = useCallback((text: string) => citeToLinks(text, citationMap), [citationMap]);
  return useMemo(
    () => ({ markdown: true as const, markdownComponents: components, transformMarkdown }),
    [components, transformMarkdown],
  );
}
