// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { base, call, calls, settled, usage } from "@/features/ai/engine/debug/shared.ts";
import type { DebugScenario } from "@/features/ai/engine/debug/types.ts";

const QUESTION = "把「我们的纸飞机社团每周三下午在体育馆活动」翻译成英文";

const ANSWER = "Our paper-plane club meets every Wednesday afternoon in the gymnasium.";

/** The no-research exit: the model answers in its FIRST turn through the
    `direct_answer` control tool -- one row (its metric is the answer's
    length), then the write entry streams the submitted text and the run
    settles.  No search, no writer turn, nothing to cite.  The closes carry
    their text as the live wire does (the fold takes the deltas' text and
    the close's is a no-op). */
export const DIRECT_STAGE: DebugScenario = {
  id: "direct",
  name: "直接作答",
  label: "direct_answer · no research · the submitted text is the answer",
  q: QUESTION,
  mode: "balanced",
  events: [
    { e: "client.start", runNo: 1, q: QUESTION, mode: "balanced" },
    { ...base },
    { e: "phase", name: "plan" },
    { e: "say", id: 1, t: "这是一句社团活动的介绍,翻译即可,不需要检索。" },
    calls([call(1, "direct_answer", "", { answer: ANSWER })]),
    { e: "call", id: 1, call: 1, status: "ok", chars: ANSWER.length },
    { e: "close", id: 1, say: "这是一句社团活动的介绍,翻译即可,不需要检索。" },
    { e: "phase", name: "write" },
    { e: "open", id: 2, kind: "write", round: 0 },
    { e: "answer", t: ANSWER },
    { e: "close", id: 2, answer: ANSWER },
    settled(usage(1840, 96, 210, 1024)),
    { e: "title", text: "社团活动介绍(英译)" },
    { e: "related", items: ["这句话还有更口语的译法吗?", "招新海报上的活动时间怎么写更醒目?"] },
  ],
};
