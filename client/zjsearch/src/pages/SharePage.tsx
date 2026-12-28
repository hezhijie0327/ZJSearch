// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { NotFound } from "@hezhijie0327/zjdesign";
import type { AiSourceMeta } from "@hezhijie0327/zjdesign/ai";
import { SCROLLBAR_NONE } from "@hezhijie0327/zjdesign/styles";
import { MessageCircleQuestion } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { BootRunBody } from "@/components/BootGhosts.tsx";
import { Shell } from "@/components/Shell.tsx";
import { AiSearchRunSection } from "@/features/ai/engine/AiSearchRunSection.tsx";
import { useAiSearch } from "@/features/ai/engine/useAiSearch.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { loadShareContent } from "@/lib/shares.ts";
import type { SharePageData } from "@/lib/types.ts";
import { useWheelForwarding } from "@/lib/wheelChain.ts";

const EMPTY_META: AiSourceMeta[] = [];

/** The PUBLIC read-only share page (`/s/<token>`): the token in the url IS
    the credential -- the content POST answers the thread's LIVE event log
    and it folds through the SAME reducer the owner's thread page replays
    with.  No composer, no mutation callbacks: a visitor reads the whole
    research process, they never continue it.  A dead token (invalid,
    expired, revoked, thread gone) renders the share's own not-found face. */

/** The replay ghost (page-private): while the content POST is in flight
    the main column must not read blank -- the same boot-ghost blocks the
    server shell boots with, so the shell → real swap never shifts. */
function ShareGhost() {
  const t = useT();
  return (
    <div aria-busy="true" className="mt-4 animate-fade-up">
      <p className="mb-3 text-xs text-ink-3">{t("thread_resuming")}</p>
      <BootRunBody />
    </div>
  );
}

export function SharePage({ data }: { data: SharePageData }) {
  const globals = data.globals;
  const t = useT();
  const aiSearch = useAiSearch(globals.ai_search);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  useWheelForwarding(true, () => scrollRef.current);
  // the cross-run citation locate (the thread page's chain, read-only half):
  // a chip naming another run's source routes to the owning section
  const [citeRequest, setCiteRequest] = useState<{ runNo: number; n: number; seq: number } | null>(null);
  const citeSeq = useRef(0);
  // the page title IS the research title (the thread page's rule)
  const threadQuestion = aiSearch.runs[0]?.q ?? "";
  useEffect(() => {
    const line = (threadQuestion.split("\n", 1)[0] || threadQuestion).trim();
    if (!line) {
      return;
    }
    const plain = line
      .replace(/[*_`#>~]/g, "")
      .replace(/\s+/g, " ")
      .trim();
    const title = plain.length > 80 ? `${plain.slice(0, 80).trimEnd()}…` : plain;
    document.title = `${title} - ${globals.instance_name}`;
  }, [threadQuestion, globals.instance_name]);

  // restore once per page instance: the content POST resolves the token
  // (invalid / expired / revoked / thread gone -> an empty fold, which the
  // not-found face below answers once the wait is over)
  const restored = useRef(false);
  const [resuming, setResuming] = useState(true);
  useEffect(() => {
    if (restored.current) {
      return;
    }
    restored.current = true;
    loadShareContent(data.share.token)
      .then((content) => aiSearch.resume(content.threadId, content))
      .catch(() => {})
      .finally(() => {
        setResuming(false);
      });
    // no dependency array on purpose: the guard ref fires it once
  });

  const hasThread = aiSearch.runs.length > 0;
  const showMissing = !resuming && !hasThread;
  // citation chips of run N resolve against that run's own sources (the
  // thread page's identity-stability memo, verbatim)
  const runSourceMetas = useMemo(() => {
    const out: AiSourceMeta[][] = [];
    aiSearch.runs.forEach((run, index) => {
      out[index] = run.sources.map((source) => ({
        favicon: source.favicon ?? "",
        domain: source.kind === "answer" ? (source.engines?.[0] ?? "") : (source.netloc ?? ""),
        n: source.n,
        kind: source.kind === "answer" ? ("answer" as const) : undefined,
        t: source.title,
        u: source.url,
      })) as AiSourceMeta[];
    });
    return out;
  }, [aiSearch.runs]);

  return (
    <Shell globals={globals} hideFooter>
      {/* the thread page's fixed workspace geometry verbatim (the rail's
          sticky constraint lives on it) -- only the composer lane is gone */}
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-16 pt-6 sm:px-6 lg:max-w-[68rem] xl:max-w-[72rem] lg:flex lg:flex-none lg:h-[calc(100dvh-3.5rem-1px-env(safe-area-inset-top))] lg:flex-col lg:overflow-hidden lg:pb-0 lg:pt-4">
        {resuming ? (
          <ShareGhost />
        ) : hasThread ? (
          <div
            className={`mt-4 space-y-8 lg:mt-0 lg:min-h-0 lg:flex-1 lg:overflow-y-auto ${SCROLLBAR_NONE}`}
            data-zjs-scroller=""
            ref={scrollRef}
          >
            {aiSearch.runs.map((run, index) => (
              <AiSearchRunSection
                isFirst={index === 0}
                isLast={index === aiSearch.runs.length - 1}
                key={run.runNo}
                live={false}
                locateRequest={citeRequest && citeRequest.runNo === run.runNo ? citeRequest : null}
                onCite={(n) => {
                  // a chip this run never gathered: the thread's registry
                  // numbers sources ACROSS runs -- hand the locate to the
                  // owning section (the read-only navigation chain)
                  const owner = aiSearch.runs.find((item) => item.sources.some((source) => source.n === n));
                  if (!owner) {
                    return;
                  }
                  citeSeq.current += 1;
                  setCiteRequest({ runNo: owner.runNo, n, seq: citeSeq.current });
                }}
                run={run}
                sourceMeta={runSourceMetas[index] ?? EMPTY_META}
              />
            ))}
          </div>
        ) : showMissing ? (
          <NotFound
            actionLabel={t("back_to_search")}
            className="pb-12 pt-16"
            description={t("share_not_found_hint")}
            icon={<MessageCircleQuestion className="size-7" />}
            onAction={() => {
              window.location.assign("/");
            }}
            title={t("share_not_found_title")}
          />
        ) : null}
      </main>
    </Shell>
  );
}
