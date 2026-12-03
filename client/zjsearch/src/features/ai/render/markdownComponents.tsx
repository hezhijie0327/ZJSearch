// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useImgFallback } from "@hezhijie0327/zjdesign/hooks";
import { codeTextOf, MD, MermaidBlock } from "@hezhijie0327/zjdesign/markdown";
import { HOVER_CHIP } from "@hezhijie0327/zjdesign/styles";
import { Copy, ImageOff } from "lucide-react";
import { Children, isValidElement, type ReactNode, useRef } from "react";
import type { AiSourceMeta } from "@/features/ai/render/aiOverview.ts";
import { CitationChip, CitationGroupChip } from "@/features/ai/render/citationChips.tsx";
import { useCopyToast } from "@/lib/clipboard.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { CITE_CHIP_PHANTOM } from "@/lib/styles.ts";

/** The props react-markdown hands to component overrides (hast props, whose
    shape varies per tag -- hence the index signature). */
type MdProps = {
  alt?: string;
  children?: ReactNode;
  className?: string;
  href?: string;
  src?: string;
  [key: string]: unknown;
};

const CODE_BLOCK = MD.pre;

/** A fenced code block with a hover copy button (ZJBlog's code-card
    language): the shared clipboard+toast path in a corner chip. */
function CodeBlock({ children }: { children: ReactNode }) {
  const t = useT();
  const copyToast = useCopyToast();
  const ref = useRef<HTMLPreElement | null>(null);
  return (
    <div className="group relative">
      <pre className={CODE_BLOCK} ref={ref}>
        {children}
      </pre>
      <button
        aria-label={t("copy")}
        className={`absolute end-2 top-2 ${HOVER_CHIP}`}
        onClick={() => {
          copyToast(ref.current?.textContent ?? "");
        }}
        title={t("copy")}
        type="button"
      >
        <Copy className="size-3.5" />
      </button>
    </div>
  );
}

// the family editorial levels (DESIGN.md §5.1): serif, weighted by depth.
// MODULE LEVEL so the component identity is stable across renders (biome's
// noComponentHookFactories: a heading factory rebuilt per render remounts
// every heading subtree on every streaming chunk). An incoming class rides
// along -- the GFM footnotes' sr-only section label is the one producer,
// and stripping it would paint an a11y-only heading in full serif
function MdHeading({ children, className, level }: MdProps & { level: "h1" | "h2" | "h3" | "h4" | "h5" | "h6" }) {
  const Tag = level as "h3";
  return (
    <Tag className={className ? `${MD[level]} ${className}` : MD[level]} dir="auto">
      {children}
    </Tag>
  );
}

/** Markdown figure images (remote answer sources): a dead URL swaps to
    the failed glyph -- same door as every other image site. */
function MdImage({ alt, src }: { alt?: string; src?: string }) {
  const [failed, markFailed] = useImgFallback(src);
  return failed ? (
    <span className="my-2 flex items-center gap-2 rounded-lg border border-line bg-surface-2/60 px-3 py-2 text-xs text-ink-3">
      <ImageOff aria-hidden="true" className="size-4 shrink-0" />
      <span className="min-w-0 truncate">{alt || "image unavailable"}</span>
    </span>
  ) : (
    <img alt={alt ?? ""} className={MD.img} loading="lazy" onError={markFailed} src={src} />
  );
}

/** The settled ```mermaid fence: the package MermaidBlock (viewport gate,
    palette watch, print trigger) with the answer-side wiring — the
    localized figure label, the run palette's wider dark vocabulary
    (html.black), and the reading-pane lightbox marker. */
function AnswerMermaidBlock({ chart, lightbox }: { chart: string; lightbox: boolean }) {
  const t = useT();
  return (
    <MermaidBlock
      chart={chart}
      isDark={() =>
        document.documentElement.classList.contains("dark") || document.documentElement.classList.contains("black")
      }
      label={t("ai_figure")}
      lightbox={lightbox}
    />
  );
}

export function markdownComponents(
  meta: AiSourceMeta[],
  onCite: ((index: number) => void) | undefined,
  settled: boolean,
  figureLightbox: boolean,
): Record<string, (props: MdProps) => ReactNode> {
  const external = ({ children, href }: MdProps) => (
    <a className={MD.a} href={href} rel="noreferrer" target="_blank">
      {children}
    </a>
  );
  return {
    a: ({ children, href }) => {
      const g = /^#refs-([\d.]+)$/.exec(href ?? "");
      if (g) {
        // the citation GROUP pill (citations.ts emits one #refs-a.b link
        // per [a,b] match): members resolve positionally like single chips
        const nums = (g[1] ?? "")
          .split(".")
          .map((part) => Number.parseInt(part, 10))
          .filter((n) => Number.isInteger(n) && n > 0);
        const sources = nums.map((n) => meta[n - 1]);
        if (nums.length > 1 && sources.some(Boolean)) {
          return <CitationGroupChip nums={nums} onCite={onCite} sources={sources} />;
        }
        return external({ children, href });
      }
      const m = /^#ref-(\d+)$/.exec(href ?? "");
      if (!m) {
        // an in-page anchor (the GFM footnotes' refs and back-refs are the
        // chain's producers): a plain same-document jump -- external's
        // target="_blank" would open this very page in a new tab
        if (href?.startsWith("#")) {
          return (
            <a className={MD.a} href={href}>
              {children}
            </a>
          );
        }
        return external({ children, href });
      }
      const n = Number.parseInt(m[1] ?? "", 10);
      if (Number.isNaN(n)) {
        return external({ children, href });
      }
      const source = meta[n - 1];
      if (!source) {
        return <span className={CITE_CHIP_PHANTOM}>[{n}]</span>;
      }
      // compact [n] whose hover opens the source preview panel
      return <CitationChip n={n} onCite={onCite} source={source} />;
    },
    code: ({ className, children }) =>
      className ? <code className={className}>{children}</code> : <code className={MD.code}>{children}</code>,
    h1: ({ children, className }) => (
      <MdHeading className={className} level="h1">
        {children}
      </MdHeading>
    ),
    h2: ({ children, className }) => (
      <MdHeading className={className} level="h2">
        {children}
      </MdHeading>
    ),
    h3: ({ children, className }) => (
      <MdHeading className={className} level="h3">
        {children}
      </MdHeading>
    ),
    h4: ({ children, className }) => (
      <MdHeading className={className} level="h4">
        {children}
      </MdHeading>
    ),
    h5: ({ children, className }) => (
      <MdHeading className={className} level="h5">
        {children}
      </MdHeading>
    ),
    h6: ({ children, className }) => (
      <MdHeading className={className} level="h6">
        {children}
      </MdHeading>
    ),
    img: ({ alt, src }) => <MdImage alt={alt} src={src} />,
    li: ({ children }) => (
      <li className={MD.li} dir="auto">
        {children}
      </li>
    ),
    p: ({ children, className }) => (
      <p className={className ? `${MD.p} ${className}` : MD.p} dir="auto">
        {children}
      </p>
    ),
    pre: ({ children }) => {
      // a settled ```mermaid fence becomes the package diagram block --
      // while the stream is still growing into the fence it stays a code
      // block (a diagram re-rendered on every chunk reads as flicker);
      // every other block keeps the mono chrome of the 12px tier
      const child = Children.toArray(children).find(isValidElement);
      const props = child?.props as { children?: ReactNode; className?: string } | undefined;
      if ((props?.className ?? "").includes("language-mermaid")) {
        if (!settled) {
          return <pre className={CODE_BLOCK}>{props?.children}</pre>;
        }
        // the lightbox follows the reading pane -- the data-zjs-figure
        // marker is LightboxRoot delegation's entry (the blog side's same
        // wiring: the Prose mount passes lightbox)
        return <AnswerMermaidBlock chart={codeTextOf(props?.children)} lightbox={figureLightbox} />;
      }
      return <CodeBlock>{children}</CodeBlock>;
    },
    section: ({ children, className }) =>
      // the GFM footnotes block (the shared chain's only section
      // producer): the answer's asides collect at the 0.875em tier under
      // a hairline, per the §4 footnote area; the sr-only "Footnotes"
      // label keeps speaking through the heading merge
      className?.includes("footnotes") ? (
        <section className="mt-4 border-t border-line pt-2 text-[0.875em] text-ink-2">{children}</section>
      ) : (
        <section className={className}>{children}</section>
      ),
    table: ({ children }) => (
      // a wide table scrolls INSIDE its block (same language as the code
      // blocks) — a bare table's min-content width would push the whole
      // page into a horizontal pan on narrow screens
      <div className={MD.tableWrap} dir="auto">
        <table className={MD.table}>{children}</table>
      </div>
    ),
  };
}
