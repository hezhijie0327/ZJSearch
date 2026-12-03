// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Snippet } from "@hezhijie0327/zjdesign";
import { type CardProps, EnginesLine, PrettyUrl, ResultArticle, Title } from "@/features/results/cardParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";

export function CodeCard({ result, globals }: CardProps) {
  const t = useT();
  return (
    <ResultArticle priority={result.priority}>
      <PrettyUrl globals={globals} result={result} />
      <div className="mt-1 flex flex-wrap items-baseline gap-x-3">
        <Title globals={globals} result={result} />
        {result.filename ? (
          <span className="text-xs text-ink-3">
            {t("filename")}: <code className="break-all font-mono">{result.filename}</code>
          </span>
        ) : null}
      </div>
      {result.repository ? (
        <p className="mt-1 text-xs text-ink-3">
          {t("repository")}:{" "}
          <a
            className="break-all text-accent hover:underline"
            href={result.repository}
            rel="noreferrer"
            target="_blank"
          >
            {result.repository}
          </a>
        </p>
      ) : null}
      {result.content_html ? <Snippet className="mt-1.5 max-w-prose" contentHtml={result.content_html} /> : null}
      {result.code_html ? (
        <pre
          className="mt-2 max-h-96 overflow-auto rounded-xl border border-line bg-surface-2 p-4 font-mono text-xs leading-relaxed"
          dangerouslySetInnerHTML={{ __html: result.code_html }}
          dir="ltr"
        />
      ) : null}
      <EnginesLine result={result} />
    </ResultArticle>
  );
}
