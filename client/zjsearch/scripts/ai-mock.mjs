// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Deterministic mock LLM for the zjsearch Lighthouse gate (`pnpm run audit`)
 * -- the AI counterpart of the zjaudit fixture engine.
 *
 * Speaks JUST enough of the OpenAI chat-completions wire protocol for the
 * theme's `openai.chat_completions` transport (searx/zjsearch/ai/llm/):
 * SSE chunks with content / reasoning_content / tool_calls deltas, plus
 * non-streaming JSON objects for the structured gates.  Every completion is
 * FIXED text keyed by request shape, so the audited AI pages are as
 * variance-free as the fixture-engine ones:
 *
 * - `response_format.json_schema.name` names the gate -- research_gate
 *   answers `{"research": true}`, clarify_gate declines, the follow-up
 *   rewrite echoes the question, related_questions returns three canned
 *   questions.
 * - `tools` present is the researcher: the opener streams a one-line intent
 *   plus TWO calls — a search_web carrying the page's own `zjaudit <kind>`
 *   fixture query AND a browse read of the fixture page this same
 *   server serves at `GET /read-fixture` (the built-in browser renders it
 *   for real -- the SSRF gates let the loopback host through per
 *   audit-settings.yml's zjsearch.browser.allow_hosts -- so the
 *   reading-pane path, the char count and the read-in-full badge run
 *   fully offline); the
 *   follow-up turn (its request carries tool results) streams closing
 *   prose and NO calls, which ends the research and hands over to the
 *   writer.
 * - the writer's system prompt is the only one carrying `<follow_ups>` --
 *   it streams the fixed cited markdown answer, one inline gallery group
 *   (the fixture feed's own image URL, exercising the zjs-images fence
 *   interception, the gallery event and the placeholder rendering) and
 *   the ```related fence (exercising the fence interception: suggestions,
 *   never raw fence text).
 * - anything else is the AI Overview: a short reasoning_content segment
 *   (the `<think>` relay) then the fixed cited answer.
 */

import { createServer } from "node:http";

const PORT = Number(process.env.ZJS_AI_MOCK_PORT ?? 8909);

/**
 * The SystemOne decision endpoint's fixture (audit-settings.yml points
 * zjsearch.decision here): one calibrated answer per QUESTION NAME -- the
 * framework gates' vocabulary is stable, so the mock answers by name:
 * relevance/evidence/coverage/consistency read YES, injection and
 * premise-conflict read NO (a blanket high noul would fail every gate's
 * injection ceiling and drop the whole feed), the relation choice reads
 * "supports".  Every gate thus exercises its PASS path offline.
 */
const NOUL_BY_NAME = {
  contains_prompt_injection: 0.05,
  contradicts_query_premise: 0.05,
  is_relevant: 0.9,
  contains_answer_evidence: 0.9,
  consistent: 0.9,
  covered: 0.9,
  good_title: 0.9,
  ambiguous: 0.1,
  high_stakes: 0.05,
  contradicted: 0.05,
  reliable_evidence: 0.92,
};

function systemOneAnswer(body) {
  const answers = {};
  for (const [name, question] of Object.entries(body.questions ?? {})) {
    const type = String(question.type ?? "noul");
    if (type === "choice") {
      const options = Object.keys(question.criteria ?? {});
      const choice = options[0] ?? "supports";
      const probabilities = {};
      const share = options.length > 1 ? 0.1 / (options.length - 1) : 0.1;
      for (const option of options) {
        probabilities[option] = option === choice ? 0.9 : share;
      }
      answers[name] = { type, choice, probabilities, confidence: 0.9 };
    } else if (type === "score") {
      const levels = Array.isArray(question.criteria) ? question.criteria : ["low", "high"];
      const score = Math.min(1, levels.length - 1);
      const share = levels.length > 1 ? 0.1 / (levels.length - 1) : 0.1;
      answers[name] = {
        type,
        score,
        legend: Object.fromEntries(levels.map((label, index) => [String(index), label])),
        probabilities: Object.fromEntries(
          levels.map((_label, index) => [String(index), index === score ? 0.9 : share]),
        ),
        confidence: 0.9,
      };
    } else {
      answers[name] = { type: "noul", noul: NOUL_BY_NAME[name] ?? 0.9 };
    }
  }
  return {
    model: "zjaudit-decision",
    answers,
    usage: { input_tokens: 128, output_tokens: 8 },
    latency_ms: 18,
  };
}

const RELATED = [
  "What else does the audit gate cover?",
  "How is the mock transport configured?",
  "Which fixture engine powers these results?",
];

const WRITER_ANSWER = `**ZJSearch audit answer** -- this page is produced by the deterministic mock transport, so the Lighthouse run measures the UI, not model variance.

The fixture search returned ten cited sources [1, 2]; the synthesis renders the shared markdown surface. A list:

- first audited point, cited [3]
- second audited point, cited [4]

and a small comparison table:

| Surface | Audited |
| --- | --- |
| Research timeline | yes |
| Cited synthesis | yes |

Grounding stays honest: anything beyond the sources would carry [*] [5].`;

/** The inline image group: the fixture feed's own image URL (result #1
    carries it), verbatim -- the wire layer validates every fence URL
    against the run's registry, so this exercises the gallery event, the
    `{{zjs-gallery:0}}` placeholder and the client's AnswerGallery path
    offline.  The fence rides after the FIRST paragraph: a group that
    lands mid-answer shifts less settled content below it. */
const GALLERY_FENCE = '```zjs-images\n["/static/themes/zjsearch/img/512.png"]\n```';

const OVERVIEW_ANSWER = `**Audit overview** -- the quick answer card renders the fixture context with citations [1, 2] and a short closing line [3].`;

const CLOSING_PROSE = "The fixture search answered the question; the writer can cite these sources as they are.";

/** The reader's fixture page (GET /read-fixture): a small fixture
    document whose headings/list/table survive the reader's markdown
    extraction -- the model receives real condensed markdown, the
    client's call row shows a real character count. */
const PAGE_HTML = `<!doctype html>
<html>
<head><title>Audit fixture result #1</title></head>
<body>
<article>
<h1>Audit fixture result #1</h1>
<p>The page reader renders this fixture document in the built-in browser
and condenses it to markdown for the model -- the reading pane under the
call row shows exactly this text.</p>
<ul>
<li>headings, lists and emphasis survive extraction</li>
<li>tables condense to GFM</li>
</ul>
<table>
<tr><th>Field</th><th>Value</th></tr>
<tr><td>Kind</td><td>offline fixture</td></tr>
<tr><td>Render</td><td>built-in browser</td></tr>
</table>
<h2>Extended section (progressive disclosure fixture)</h2>
<p>This trailing section pushes the extracted markdown past the reading
pane's preview threshold, so the call row stages its content: a fixed
preview first, one expand control, then the scroll-capped full text.
Each numbered paragraph below adds bulk.</p>
<p>Paragraph 1: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 2: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 3: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 4: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 5: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 6: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 7: deterministic filler for the audit run's reading pane.</p>
<p>Paragraph 8: deterministic filler for the audit run's reading pane.</p>
</article>
</body>
</html>`;

/** Split text into token-ish deltas so the client's streaming render path
    (per-chunk state updates, the fence holdback) is really exercised. */
function textPieces(text, size = 7) {
  const out = [];
  for (let i = 0; i < text.length; i += size) {
    out.push({ content: text.slice(i, i + size) });
  }
  return out;
}

function sseChunk(delta, finish = null) {
  return `data: ${JSON.stringify({
    id: "chatcmpl-zjaudit",
    object: "chat.completion.chunk",
    created: 0,
    model: "zjaudit-mock",
    choices: [{ index: 0, delta, finish_reason: finish }],
  })}\n\n`;
}

function streamChunks(res, pieces, finish) {
  res.writeHead(200, {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache",
    Connection: "keep-alive",
  });
  res.write(sseChunk({ role: "assistant" }));
  for (const piece of pieces) {
    res.write(sseChunk(piece));
  }
  res.write(sseChunk({}, finish));
  // the openai usage contract: a terminal chunk with stream_options
  // include_usage carries the totals (+ the cache/reasoning breakout the
  // run footer renders) and NO choices
  res.write(
    `data: ${JSON.stringify({
      id: "chatcmpl-zjaudit",
      object: "chat.completion.chunk",
      created: 0,
      model: "zjaudit-mock",
      choices: [],
      usage: {
        prompt_tokens: 9876,
        completion_tokens: 7123,
        total_tokens: 16999,
        cache_creation_input_tokens: 1234,
        prompt_tokens_details: { cached_tokens: 3210 },
        completion_tokens_details: { reasoning_tokens: 2444 },
      },
    })}\n\n`,
  );
  res.write("data: [DONE]\n\n");
  res.end();
}

function jsonCompletion(res, obj) {
  res.writeHead(200, { "Content-Type": "application/json" });
  res.end(
    JSON.stringify({
      id: "chatcmpl-zjaudit",
      object: "chat.completion",
      created: 0,
      model: "zjaudit-mock",
      choices: [{ index: 0, message: { role: "assistant", content: JSON.stringify(obj) }, finish_reason: "stop" }],
      usage: { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2 },
    }),
  );
}

function textOf(message) {
  const content = message?.content;
  if (typeof content === "string") {
    return content;
  }
  if (Array.isArray(content)) {
    return content.map((part) => String(part?.text ?? "")).join("\n");
  }
  return "";
}

/** The audited page's own question (`<q>zjaudit general</q>`) -- the mock
    searches exactly it, so the fixture engine keys. */
function questionOf(messages) {
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i]?.role !== "user") {
      continue;
    }
    const match = textOf(messages[i]).match(/<q>([\s\S]*?)<\/q>/);
    if (match) {
      return match[1].trim();
    }
  }
  return "";
}

function gate(name, messages, res) {
  if (name === "clarify_gate") {
    jsonCompletion(res, { ask: false, intro: "", questions: [] });
    return;
  }
  if (name === "standalone_question") {
    const question = questionOf(messages)
      .match(/<follow_up>([\s\S]*?)<\/follow_up>/)?.[1]
      ?.trim();
    jsonCompletion(res, { question: question || "" });
    return;
  }
  if (name === "related_questions") {
    jsonCompletion(res, { questions: RELATED });
    return;
  }
  if (name === "user_memory_extract") {
    // the post-settle extractor: exercises the LATE memory + tags events
    // (the client persists the facts, the run parks the tags) offline
    jsonCompletion(res, {
      facts: ["The zjaudit fixture corpus answers fixture-token queries offline."],
      tags: ["zjaudit", "fixture"],
    });
    return;
  }
  if (name === "tag_normalize") {
    // the knowledge base's tag normalization (POST /zjsearch/knowledge/tags
    // upstream): the deterministic answer is the IDENTITY -- every row
    // keeps its raw tags and the count matches the input exactly (the
    // route 502s on any count mismatch)
    const items = [];
    for (const m of messages) {
      const match = textOf(m).match(/<items>([\s\S]*?)<\/items>/);
      if (!match) {
        continue;
      }
      try {
        for (const item of JSON.parse(match[1])) {
          items.push({ tags: Array.isArray(item.tags) ? item.tags : [] });
        }
      } catch {
        // unparsable batch: the empty items list 502s the route fail-open
        // (raw tags stay), which is the honest verdict for corrupt input
      }
    }
    jsonCompletion(res, { items });
    return;
  }
  // research_gate and anything unknown: research on (the fail-open verdict)
  jsonCompletion(res, { research: true });
}

function researcher(answered, messages, res, tools = [], port = PORT) {
  if (answered) {
    // the round after the tool results: STOP researching (no tool calls)
    // -- the writer phase takes over
    streamChunks(res, textPieces(CLOSING_PROSE), "stop");
    return;
  }
  const args = JSON.stringify({ query: questionOf(messages) || "zjaudit general" });
  const half = Math.ceil(args.length / 2);
  // the SESSION lane's rhythm in ONE call (read is a session action now:
  // bare read(url) is document-only) -- the multi exercises the open ->
  // read chain, the per-step summaries and the read pane's char count
  const pageArgs = JSON.stringify({
    action: "multi",
    steps: [{ action: "open", url: `http://127.0.0.1:${port}/read-fixture` }, { action: "read" }],
  });
  const pageHalf = Math.ceil(pageArgs.length / 2);
  // the RAG round only when the server REGISTERED the tool (the client
  // pre-sends the index; a fresh audit browser has an empty corpus) --
  // an unregistered call would land as an error row on the audited page,
  // so the fixture falls back to a plain search with its own query
  const hasRag = tools.some((tool) => (tool?.function?.name ?? tool?.name) === "recall_history");
  streamChunks(
    res,
    [
      // reasoning deltas FIRST (multiple pieces -- the think relay must
      // deliver every one of them; a swallowed relay once left the client's
      // think segment holding only the first delta)
      ...textPieces("The request carries a fixture token, so one search and one page read cover it. ", 12).map(
        ({ content }) => ({ reasoning_content: content }),
      ),
      ...textPieces("Reading the request, then opening the fixture page the search will number. "),
      {
        tool_calls: [
          { index: 0, id: "call-zjaudit-1", type: "function", function: { name: "search_web", arguments: "" } },
        ],
      },
      { tool_calls: [{ index: 0, function: { arguments: args.slice(0, half) } }] },
      { tool_calls: [{ index: 0, function: { arguments: args.slice(half) } }] },
      {
        tool_calls: [
          {
            index: 1,
            id: "call-zjaudit-2",
            type: "function",
            function: { name: "browse", arguments: "" },
          },
        ],
      },
      // the arguments split across TWO continuation chunks (the same
      // split-assembly the search call exercises -- the name chunk's own
      // full args + the slices used to concatenate into INVALID json and
      // the audited read row died as "the browse action is required")
      { tool_calls: [{ index: 1, function: { arguments: pageArgs.slice(0, pageHalf) } }] },
      { tool_calls: [{ index: 1, function: { arguments: pageArgs.slice(pageHalf) } }] },
      // the calculator round: exercises the exact-eval tool offline (spec
      // visibility, executor branch, the calc wire event, the result row)
      {
        tool_calls: [
          { index: 2, id: "call-zjaudit-3", type: "function", function: { name: "calculate", arguments: "" } },
        ],
      },
      // the recall_history round: exercises the RAG search over the
      // browser's knowledge base offline (the client pre-sends the index;
      // matches become history sources) -- falls back to a plain search
      // when the corpus (and with it the tool) is empty
      {
        tool_calls: [
          {
            index: 3,
            id: "call-zjaudit-4",
            type: "function",
            function: { name: hasRag ? "recall_history" : "search_web", arguments: "" },
          },
        ],
      },
      // the decomposition rounds: the living task card writes then closes
      {
        tool_calls: [
          { index: 4, id: "call-zjaudit-5", type: "function", function: { name: "update_plan", arguments: "" } },
        ],
      },
      {
        tool_calls: [
          {
            index: 4,
            function: {
              arguments:
                '{"items": [{"title": "Fixture subtask A", "status": "pending"}, {"title": "Fixture subtask B", "status": "pending"}]}'.slice(
                  0,
                  30,
                ),
            },
          },
        ],
      },
      {
        tool_calls: [
          {
            index: 4,
            function: {
              arguments:
                '{"items": [{"title": "Fixture subtask A", "status": "pending"}, {"title": "Fixture subtask B", "status": "pending"}]}'.slice(
                  30,
                ),
            },
          },
        ],
      },
      {
        // the SECOND update_plan (the status update): a proper declaration
        // plus the full done-list args in two chunks -- the previous tail
        // chunks never declared the tool and parsed as garbage, leaving a
        // bogus failed row on the audited timeline
        tool_calls: [
          {
            index: 5,
            id: "call-zjaudit-6",
            type: "function",
            function: { name: "update_plan", arguments: "" },
          },
        ],
      },
      {
        tool_calls: [
          {
            index: 5,
            function: {
              arguments:
                '{"items": [{"title": "Fixture subtask A", "status": "done"}, {"title": "Fixture subtask B", "status": "done"}]}'.slice(
                  0,
                  30,
                ),
            },
          },
        ],
      },
      {
        tool_calls: [
          {
            index: 5,
            function: {
              arguments:
                '{"items": [{"title": "Fixture subtask A", "status": "done"}, {"title": "Fixture subtask B", "status": "done"}]}'.slice(
                  30,
                ),
            },
          },
        ],
      },
      // the findings ledger: exercises the record_findings tool, the wire
      // snapshot event and the client's findings card offline
      {
        tool_calls: [
          { index: 6, id: "call-zjaudit-7", type: "function", function: { name: "record_findings", arguments: "" } },
        ],
      },
      {
        tool_calls: [
          {
            index: 6,
            function: {
              arguments:
                '{"facts": ["The zjaudit fixture page is served at https://example.com/zjaudit/general/1."]}'.slice(
                  0,
                  40,
                ),
            },
          },
        ],
      },
      {
        tool_calls: [
          {
            index: 6,
            function: {
              arguments:
                '{"facts": ["The zjaudit fixture page is served at https://example.com/zjaudit/general/1."]}'.slice(40),
            },
          },
        ],
      },
      {
        tool_calls: [{ index: 3, function: { arguments: '{"query": "audit fixture"}'.slice(0, 14) } }],
      },
      {
        tool_calls: [{ index: 3, function: { arguments: '{"query": "audit fixture"}'.slice(14) } }],
      },
      {
        tool_calls: [{ index: 2, function: { arguments: '{"expression": "12 * 1.08", "precision": 2}'.slice(0, 24) } }],
      },
      { tool_calls: [{ index: 2, function: { arguments: '{"expression": "12 * 1.08", "precision": 2}'.slice(24) } }] },
    ],
    "tool_calls",
  );
}

function route(body, res) {
  const messages = Array.isArray(body.messages) ? body.messages : [];
  const system = messages
    .filter((m) => m?.role === "system")
    .map((m) => textOf(m))
    .join("\n");
  const schemaName = body.response_format?.json_schema?.name ?? body.response_format?.name;
  if (schemaName) {
    gate(schemaName, messages, res);
    return;
  }
  if (Array.isArray(body.tools) && body.tools.length > 0) {
    researcher(
      messages.some((m) => m?.role === "tool"),
      messages,
      res,
      body.tools,
    );
    return;
  }
  if (system.includes("<follow_ups>")) {
    // the gallery fence LEADS the writer's output: the tile then inserts
    // into an answer column that is still empty, so the fixture shifts
    // nothing (a fence that lands below streamed prose displaces it --
    // inherent to the feature, and the exact mid-answer placements stay
    // valid for real models).  The related fence is LAST (the prompt's
    // own ordering rule).
    streamChunks(
      res,
      textPieces(
        `${GALLERY_FENCE}\n\n${WRITER_ANSWER}\n\n\`\`\`related\n${JSON.stringify({ title: "ZJSearch Audit Briefing", questions: RELATED })}\n\`\`\``,
      ),
    );
    return;
  }
  // the AI Overview: a reasoning segment first (the <think> relay), then
  // the cited answer
  streamChunks(res, [
    ...textPieces("The user asks about the audited query; the numbered context is the fixture set. ", 10).map(
      ({ content }) => ({ reasoning_content: content }),
    ),
    ...textPieces(OVERVIEW_ANSWER),
  ]);
}

export function startAiMock(port = PORT) {
  return new Promise((resolve, reject) => {
    const server = createServer((req, res) => {
      const path = (req.url ?? "").split("?")[0];
      if (req.method === "GET" && path === "/read-fixture") {
        // the reader's fixture page: the built-in browser navigates here
        // (audit-settings.yml exempts 127.0.0.1 via
        // zjsearch.browser.allow_hosts) and the extraction takes it from
        // there
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(PAGE_HTML);
        return;
      }
      if (req.method === "POST" && path.endsWith("/systemone")) {
        // the decision model's fixture endpoint (typesafe-sdk posts
        // .../v1/systemone): one calibrated answer per question name
        let decisionRaw = "";
        req.on("data", (chunk) => {
          decisionRaw += chunk;
        });
        req.on("end", () => {
          let body = {};
          try {
            body = JSON.parse(decisionRaw || "{}");
          } catch {
            // an unparseable body answers empty
          }
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(JSON.stringify(systemOneAnswer(body)));
        });
        return;
      }
      if (req.method !== "POST" || !path.endsWith("/chat/completions")) {
        res.writeHead(404, { "Content-Type": "text/plain" });
        res.end("not found");
        return;
      }
      let raw = "";
      req.on("data", (chunk) => {
        raw += chunk;
      });
      req.on("end", () => {
        let body = {};
        try {
          body = JSON.parse(raw || "{}");
        } catch {
          // an unparseable body routes as an empty completion
        }
        route(body, res);
      });
    });
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => resolve(server));
  });
}
