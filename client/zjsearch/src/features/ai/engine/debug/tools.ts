// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { CALENDAR_DATE, CALENDAR_FIND, CALENDAR_NOW, CALENDAR_TERMS } from "@/features/ai/engine/debug/calendar.ts";
import { base, call, calls, settled, sourceBook, usage } from "@/features/ai/engine/debug/shared.ts";
import type { DebugScenario } from "@/features/ai/engine/debug/types.ts";

const QUESTION = "纸飞机比赛日安排在哪天合适?";
const S = sourceBook();
// the table and the image call cite pages their own round gathers: number
// them before the events are built
S.reserve("folds", "weight", "venue");

// Three noul verdicts (multi-question evaluate): the rail's decisions card
// receives ONE judgment record per question (three cards, count 3), and the
// tool row folds to "模型判定 (3)" with verdict details inside its fold.
const EVAL_Q = [
  { name: "distance_support", instructions: `滑翔形实测平均距离 15.8 米是否得到 ${S.cite("folds")} 的支持?` },
  { name: "wind_assumption", instructions: `社团备赛方案依赖的“无风场地”假设是否与 ${S.cite("weight")} 冲突?` },
  {
    name: "fold_repeatable",
    instructions: `任务指纹 e4365534d3c64bbf893f5329beabd698d3c65fb93964d01d2b0a2f7c1dd0e9ab 对应的滞空结论是否与 ${S.cite("folds")} 一致?`,
  },
];
const EVAL_ANSWERS = [
  { type: "noul", noul: 0.99 },
  { type: "noul", noul: 0.01 },
  { type: "noul", noul: 1 },
] as const;
const VERDICT = {
  distance_support: EVAL_ANSWERS[0],
  wind_assumption: EVAL_ANSWERS[1],
  fold_repeatable: EVAL_ANSWERS[2],
};

const TABLE = {
  title: "三种折法实测对比",
  columns: ["折法", "平均距离", "平均滞空", "上手难度"],
  rows: [
    { cells: ["镖形", "12.4 米", "3.1 秒", "容易"] },
    { cells: ["滑翔形", "15.8 米", "6.4 秒", "中等"] },
    { cells: ["特技形", "8.2 米", "4.8 秒", "较难"] },
  ],
  note: "社团 20 次投掷的平均值",
};

/** The DETERMINISTIC tools in one round: calculate, the clock, the
    calendar's four modes (now · date · auspicious-day scan · term
    vocabulary), evaluate, build_table (ok with its artifact, and the
    error), inspect_image, an ask_user that only records, the four memory
    verbs and an MCP call -- closed by the round's decision card. */
export const TOOLS_STAGE: DebugScenario = {
  id: "tools",
  name: "确定性工具",
  label: "calculate · clock · calendar ×4 · evaluate (long hash wrap) · table · image · memory · mcp · decisions",
  q: QUESTION,
  mode: "balanced",
  events: [
    { e: "client.start", runNo: 1, q: QUESTION, mode: "balanced" },
    { ...base },
    { e: "phase", name: "research" },
    { e: "say", id: 1, t: "先用日历看比赛日,再把折法数据算一遍、记下来。" },
    calls(
      [
        call(1, "calculate", "12.4 + 3.4", { expression: "12.4 + 3.4", precision: 4 }),
        call(2, "clock", "", {}),
        call(3, "calendar", "12-05", { date: "12-05" }),
        call(4, "calendar", "宴会", { find_suited: "宴会" }),
        call(5, "calendar", "", { list_terms: true }),
        call(6, "evaluate", EVAL_Q.map((q) => q.instructions).join(" / "), {
          // the by-reference lane: gathered sources named by number
          sources: [S.number("folds"), S.number("weight")],
          questions: EVAL_Q.map((q) => ({ ...q, type: "noul" })),
        }),
        call(7, "build_table", TABLE.title, {
          title: TABLE.title,
          columns: TABLE.columns,
          rows: [
            { ...TABLE.rows[0], refs: [S.number("folds")] },
            { ...TABLE.rows[1], refs: [S.number("folds"), S.number("weight")] },
            { ...TABLE.rows[2], refs: [S.number("folds")] },
          ],
          note: TABLE.note,
        }),
        call(8, "build_table", "", { title: "缺少列的表" }),
        call(9, "inspect_image", "", { url: "https://lab.example.org/angle-chart.png", n: S.number("folds") }),
        call(10, "ask_user", "", {
          intro: "报告更偏比赛策略还是活动筹备?",
          questions: [{ q: "报告的主要用途?", type: "single", options: ["比赛策略", "活动筹备", "社团招新"] }],
        }),
        call(11, "memory", "纸飞机", { action: "search", query: "纸飞机" }, "search"),
        call(12, "memory", "", { action: "save", kind: "fact", content: "用户是学校纸飞机社团成员" }, "save"),
        call(
          13,
          "memory",
          "",
          { action: "update", target: "纸飞机社团", content: "用户在社团里负责比赛报名" },
          "update",
        ),
        call(14, "memory", "", { action: "save", content: "用户偏好表格对比" }, "reinforce"),
        call(15, "mcp", "示例体育馆", { address: "示例体育馆" }, "demo_maps_geo"),
      ],
      1,
    ),
    S.join({ round: 1, id: 1 }, "folds", "weight", "venue"),
    {
      e: "call",
      id: 1,
      call: 1,
      status: "ok",
      ms: 3,
      result: "15.8",
      feed: '{"expression": "12.4 + 3.4", "result": "15.8"}',
    },
    {
      e: "call",
      id: 1,
      call: 2,
      status: "ok",
      ms: 2,
      calendar: CALENDAR_NOW,
      feed: JSON.stringify({ clock: CALENDAR_NOW }),
    },
    {
      e: "call",
      id: 1,
      call: 3,
      status: "ok",
      ms: 2,
      calendar: CALENDAR_DATE,
      feed: JSON.stringify({ calendar: CALENDAR_DATE }),
    },
    {
      e: "call",
      id: 1,
      call: 4,
      status: "ok",
      ms: 6,
      calendar: CALENDAR_FIND,
      feed: JSON.stringify({ calendar: CALENDAR_FIND }),
    },
    {
      e: "call",
      id: 1,
      call: 5,
      status: "ok",
      ms: 40,
      calendar: CALENDAR_TERMS,
      feed: JSON.stringify({ calendar: CALENDAR_TERMS }),
    },
    {
      e: "call",
      id: 1,
      call: 6,
      status: "ok",
      n: EVAL_Q.length,
      ms: 940,
      result: "是 99% · 否 99% · 是 100%",
      refs: [S.number("folds"), S.number("weight")],
      answers: VERDICT,
      preview: "decision model: 3 noul verdicts",
    },
    { e: "call", id: 1, call: 7, status: "ok", n: TABLE.rows.length, ms: 6, feed: "table 1 recorded" },
    {
      e: "call",
      id: 1,
      call: 8,
      status: "error",
      ms: 2,
      feed: "error: build_table needs a title, 2+ columns and at least one row -- a table the writer can cite.",
    },
    {
      e: "call",
      id: 1,
      call: 9,
      status: "ok",
      ms: 1200,
      preview: "https://lab.example.org/angle-chart.png",
      feed: `image attached (inline) -- it is visible to you in the next turn (source ${S.cite("folds")}).`,
    },
    {
      e: "call",
      id: 1,
      call: 10,
      status: "ok",
      ms: 300,
      feed: "ask recorded -- the run continues on the user's best interpretation",
    },
    { e: "call", id: 1, call: 11, status: "ok", n: 1, ms: 4, preview: "- 用户是学校纸飞机社团成员" },
    {
      e: "call",
      id: 1,
      call: 12,
      status: "ok",
      ms: 6,
      label: "用户是学校纸飞机社团成员",
      feed: "saved: 用户是学校纸飞机社团成员",
    },
    {
      e: "call",
      id: 1,
      call: 13,
      status: "ok",
      ms: 5,
      label: "用户在社团里负责比赛报名",
      feed: "updated: 用户在社团里负责比赛报名",
    },
    {
      e: "call",
      id: 1,
      call: 14,
      status: "ok",
      ms: 3,
      label: "用户偏好表格对比",
      feed: "reinforced: 用户偏好表格对比",
    },
    {
      e: "call",
      id: 1,
      call: 15,
      status: "ok",
      ms: 460,
      preview:
        '{\n  "country": "示例国",\n  "province": "示例省",\n  "city": "示例市",\n  "district": "城东区",\n  "adcode": "000000",\n  "location": "0.0000,0.0000"\n}',
    },
    { e: "artifact", id: 1, item: TABLE },
    {
      e: "decisions",
      items: EVAL_Q.map((q, i) => ({
        id: `dec-eval-${i + 1}`,
        purpose: "evaluate",
        question: q.instructions,
        answers: { [q.name]: EVAL_ANSWERS[i] },
        record_questions: [{ name: q.name, instructions: q.instructions }],
        ms: 940,
      })),
    },
    { e: "close", id: 1 },
    { e: "open", id: 2, kind: "write", round: 0 },
    { e: "phase", name: "write" },
    {
      e: "answer",
      t: `比赛日定在 **12 月 5 日(周六)**最合适:它正是黄历里宜「宴会」的日子,赛后聚餐可以排在同一天。场地订示例体育馆的周末场,300 元/小时${S.cite("venue")}。`,
    },
    { e: "close", id: 2 },
    { e: "related", items: ["12 月还有哪些天宜宴会?", "体育馆周末场怎么预约?"] },
    settled(usage(9600, 420, 360, 5100)),
  ],
};
