// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { base, call, calls, settled, sourceBook, usage } from "@/features/ai/engine/debug/shared.ts";
import type { DebugScenario } from "@/features/ai/engine/debug/types.ts";

const QUESTION = "纸飞机用多重的纸飞得最远?";
const S = sourceBook();

/** A lookup-shaped question answered after ONE research round: the
    duplicate settle (a re-search whose hits were all numbered already)
    beside a normal one, then the single write. */
export const DONE_STAGE: DebugScenario = {
  id: "done",
  name: "单轮作答",
  label: "single-write done (balanced)",
  q: QUESTION,
  mode: "balanced",
  events: [
    { e: "client.start", runNo: 1, q: QUESTION, mode: "balanced" },
    { ...base },
    { e: "phase", name: "research" },
    { e: "say", id: 1, t: "这是一个查数型问题,一轮两条检索即可。" },
    calls([
      call(1, "search_web", "A4 纸 克重 纸飞机 距离", { query: "A4 纸 克重 纸飞机 距离" }),
      call(2, "search_web", "纸张重量 滑翔 距离", { query: "纸张重量 滑翔 距离" }),
    ]),
    S.join({ round: 1, id: 1 }, "weight"),
    {
      // the AUTHORITATIVE LANES as sources: an engine infobox and a
      // direct answer, both numbered like results -- the rail's lane
      // cards (the AnswerSurface mini panel included) sit beside the
      // result card, and the answer's [n] chips land on them
      e: "sources",
      items: [
        {
          n: 2,
          round: 1,
          id: 1,
          kind: "infobox",
          title: "纸飞机",
          url: "https://en.wikipedia.org/wiki/Paper_plane",
          netloc: "en.wikipedia.org",
          favicon: "",
          content: "纸飞机是纸折成的玩具飞机，常见于手工课与飞行距离比赛。",
          engines: ["wikipedia"],
        },
        {
          n: 3,
          round: 1,
          id: 1,
          kind: "answer",
          slot: 0,
          title: "The current time in Asia/Tokyo is 12:00:00 JST.",
          url: "",
          netloc: "",
          favicon: "",
          content: "The current time in Asia/Tokyo is 12:00:00 JST.",
          engines: ["plugin: time_zone"],
        },
      ],
    },
    {
      e: "call",
      id: 1,
      call: 1,
      status: "ok",
      n: 4,
      ms: 1420,
      feed: `plan: 5 deep lines ${S.cite("weight")}`,
      // the direct-answers lane, one example per surface family: the live
      // clock, the IP check and the hash fingerprint blocks — the same
      // AnswerSurface the results page draws, at the compact size
      direct_answers: [
        {
          kind: "time",
          engine: "plugin: time_zone",
          text: "The current time in Asia/Tokyo is 12:00:00 JST.",
          data: { zone: "Asia/Tokyo", time: "12:00:00", abbr: "JST" },
        },
        {
          kind: "self",
          engine: "plugin: self_info",
          text: "Your IP is: 127.0.0.1",
          data: { label: "Your IP is: ", value: "127.0.0.1" },
        },
        {
          kind: "hash",
          engine: "plugin: hash_plugin",
          text: "SHA-256 of hello is 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
          data: {
            kind: "hash",
            algo: "SHA-256",
            digest: "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
          },
        },
      ],
      // the entity infobox lane, the same shape the settlement carries
      infoboxes: [
        {
          title: "纸飞机",
          content: "纸飞机是纸折成的玩具飞机，常见于手工课与飞行距离比赛。",
          url: "https://en.wikipedia.org/wiki/Paper_plane",
          netloc: "en.wikipedia.org",
          favicon: "",
        },
      ],
    },
    {
      e: "call",
      id: 1,
      call: 2,
      status: "duplicate",
      ms: 1300,
      dupes: [S.number("weight")],
      feed: `duplicate: all hits already numbered ${S.cite("weight")}`,
    },
    { e: "close", id: 1 },
    { e: "open", id: 2, kind: "write", round: 0 },
    { e: "phase", name: "write" },
    {
      e: "think",
      id: 2,
      t: [
        "**写作要点**",
        "",
        "- 只有一条实测来源,直接给数字",
        "- 标明口径:`80g` 对 `70g`、滑翔形、20 次平均",
        `- 引用放在可核实的数字后,例如 ${S.cite("weight")}`,
      ].join("\n"),
    },
    {
      e: "answer",
      t: `在社团的实测里,**80g 的 A4 纸**飞得最远:同样折成滑翔形,比 70g 纸平均多飞 **1.8 米**(15.8 米对 14.0 米),滞空也多 0.8 秒${S.cite("weight")}。测试时钟见[3],纸飞机的定义见[2]。`,
    },
    { e: "close", id: 2 },
    settled(usage(4210, 186, 220, 2048)),
  ],
};
