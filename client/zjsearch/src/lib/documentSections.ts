// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Single-write report / deck -> DocumentView / DeckView projection.
 *
 * The unified writer streams ONE `answer` buffer (never per-section
 * deltas):
 * - Report shape (prompts/report.py): optional `# ` title + 1-2 sentence
 *   lead, then every outline section under its `## ` title in order.
 *   DocumentView renders its own ReportPaper H1 cover and per-section `<h2>`
 *   headings, so this mapper strips the document H1 and each matched `## `
 *   heading and assigns section bodies back to their outline section ids.
 * - Deck shape (prompts/deck.py): chapter slides separated by `---` with
 *   `# ` slide headlines and no cover (DeckView mints the cover itself and
 *   compiles each entry of `sections` in `outline.sections` order, so one
 *   `__slides__` body partition renders every slide in model order).
 */

type DocSectionStatus = "pending" | "writing" | "done" | "failed";

interface DocOutlineSection {
  id: string;
  title: string;
  status: DocSectionStatus;
}

interface DocOutline {
  title: string;
  subtitle?: string;
  sections: DocOutlineSection[];
}

interface ParsedReport {
  lead: string;
  blocks: Array<{ title: string; raw: string; body: string }>;
}

const FENCE_RE = /^\s*(`{3,}|~{3,})/;
const H2_RE = /^##\s+(.+?)\s*$/;

function normalizeHeading(text: string): string {
  return text
    .replace(/[*_`~]/g, "")
    .replace(/\s+/g, " ")
    .replace(/[。.:：\s]+$/u, "")
    .trim()
    .toLowerCase();
}

function stripLeadingH1(answer: string): string {
  return answer.replace(/^\s*#[ \t]+[^\n]*(\n+|$)/, "");
}

function parseReport(answer: string): ParsedReport {
  const lines = answer.replace(/\r\n/g, "\n").split("\n");
  const preamble: string[] = [];
  const blocks: Array<{ title: string; rawLines: string[]; bodyLines: string[] }> = [];
  let currentBody = preamble;
  let currentRaw: string[] | null = null;
  let inFence = false;
  let fenceChar = "";
  let h1Stripped = false;

  for (const rawLine of lines) {
    const fm = FENCE_RE.exec(rawLine);
    if (fm) {
      const ch = (fm[1] ?? "").charAt(0);
      if (!inFence) {
        inFence = true;
        fenceChar = ch;
      } else if (ch === fenceChar) {
        inFence = false;
      }
      currentBody.push(rawLine);
      currentRaw?.push(rawLine);
      continue;
    }
    if (!inFence) {
      if (!h1Stripped && blocks.length === 0 && /^#[ \t]+/.test(rawLine)) {
        h1Stripped = true;
        continue;
      }
      const h2 = H2_RE.exec(rawLine);
      if (h2) {
        const bodyLines: string[] = [];
        const rawLines = [rawLine];
        blocks.push({ title: (h2[1] ?? "").trim(), rawLines, bodyLines });
        currentBody = bodyLines;
        currentRaw = rawLines;
        continue;
      }
    }
    currentBody.push(rawLine);
    currentRaw?.push(rawLine);
  }

  return {
    lead: preamble.join("\n").trim(),
    blocks: blocks.map((b) => ({
      title: b.title,
      raw: b.rawLines.join("\n").trim(),
      body: b.bodyLines.join("\n").trim(),
    })),
  };
}

function reportSectionsFromAnswer(
  answer: string,
  outlineSections: ReadonlyArray<{ id: string; title: string }>,
): Record<string, string> {
  const result: Record<string, string> = {};
  const firstSection = outlineSections[0];
  if (!firstSection) {
    return result;
  }
  for (const sec of outlineSections) {
    result[sec.id] = "";
  }
  const { lead, blocks } = parseReport(answer);
  const assigned = new Map<number, number>();
  const usedOutline = new Set<number>();

  // Pass 1: exact normalized titles, matched forward in outline order.
  let cursor = 0;
  blocks.forEach((block, bi) => {
    const nt = normalizeHeading(block.title);
    if (!nt) {
      return;
    }
    for (const [oi, sec] of outlineSections.entries()) {
      if (oi < cursor || usedOutline.has(oi)) {
        continue;
      }
      if (normalizeHeading(sec.title) === nt) {
        assigned.set(bi, oi);
        usedOutline.add(oi);
        cursor = oi + 1;
        break;
      }
    }
  });

  // Pass 2: a non-verbatim title fills an unfilled slot ONLY when that slot
  // lies strictly between its nearest matched neighbours -- an exact match
  // is never shifted by a paraphrased or extra heading.
  blocks.forEach((_, bi) => {
    if (assigned.has(bi)) {
      return;
    }
    let prevO = -1;
    for (let j = bi - 1; j >= 0; j--) {
      const v = assigned.get(j);
      if (v !== undefined) {
        prevO = v;
        break;
      }
    }
    let nextO = outlineSections.length;
    for (let j = bi + 1; j < blocks.length; j++) {
      const v = assigned.get(j);
      if (v !== undefined) {
        nextO = v;
        break;
      }
    }
    const candidate = prevO + 1;
    if (candidate < nextO && candidate < outlineSections.length && !usedOutline.has(candidate)) {
      assigned.set(bi, candidate);
      usedOutline.add(candidate);
    }
  });

  const slotChunks = new Map<number, string[]>();
  let lastSlot = 0;
  blocks.forEach((block, bi) => {
    const oi = assigned.get(bi);
    if (oi !== undefined) {
      const prev = slotChunks.get(oi) ?? [];
      prev.push(block.body);
      slotChunks.set(oi, prev);
      lastSlot = oi;
      return;
    }
    // Overflow (an extra unlisted appendix heading before any matched
    // section, or trailing text after the skeleton ended): keep its heading
    // and text attached to the last section rather than dropping it.
    const prev = slotChunks.get(lastSlot) ?? [];
    prev.push(block.raw);
    slotChunks.set(lastSlot, prev);
  });

  for (const [oi, sec] of outlineSections.entries()) {
    result[sec.id] = (slotChunks.get(oi) ?? [])
      .map((t) => t.trim())
      .filter(Boolean)
      .join("\n\n");
  }

  if (lead) {
    const firstTarget = outlineSections.find((sec) => result[sec.id]?.trim()) ?? firstSection;
    result[firstTarget.id] = [lead, result[firstTarget.id] ?? ""].filter(Boolean).join("\n\n").trim();
  }

  if (!Object.values(result).some((t) => t.trim())) {
    const stripped = stripLeadingH1(answer).trim();
    if (stripped) {
      result[firstSection.id] = stripped;
    }
  }
  return result;
}

export function resolveReportDocumentView(opts: {
  outline: DocOutline;
  answer: string;
  settled: boolean;
}): { outline: DocOutline; sections: Record<string, string> } | null {
  if (!opts.answer.trim()) {
    return null;
  }
  const sections = reportSectionsFromAnswer(opts.answer, opts.outline.sections);
  const filledIds = new Set(
    opts.outline.sections.filter((sec) => Boolean((sections[sec.id] ?? "").trim())).map((sec) => sec.id),
  );
  const filledList = opts.outline.sections.filter((sec) => filledIds.has(sec.id));
  const writingId = opts.settled ? "" : (filledList[filledList.length - 1]?.id ?? "");
  const outline: DocOutline = {
    ...opts.outline,
    sections: opts.outline.sections.map((sec) => {
      let status: DocSectionStatus = "pending";
      if (filledIds.has(sec.id)) {
        status = sec.id === writingId ? "writing" : "done";
      } else if (sec.status === "failed") {
        status = "failed";
      }
      return { ...sec, status };
    }),
  };
  return { outline, sections };
}

export function resolveDeckDocumentView(opts: {
  outline: DocOutline;
  answer: string;
  settled: boolean;
}): { outline: DocOutline; sections: Record<string, string> } | null {
  if (!opts.answer.trim()) {
    return null;
  }
  const bodyId = "__slides__";
  return {
    outline: {
      ...opts.outline,
      sections: [{ id: bodyId, title: opts.outline.title, status: opts.settled ? "done" : "writing" }],
    },
    sections: { [bodyId]: opts.answer },
  };
}
