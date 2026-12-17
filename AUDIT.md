# AUDIT.md — ZJSearch audit playbook

The reusable methodology for a full-theme audit. One round is:
bootstrap → gates → test matrix → measurements → fixes → regress → docs.

**The playbook holds METHODOLOGY only.** Per-round findings (what was
broken, what was fixed, which commit) belong in commit history. When an
audit round discovers a NEW durable check, fold it into §8 as a vector
under the matching dimension — and delete the narrative. The playbook
also stays in this repository's scope: the family contract (ZJDesign's
DESIGN.md) may be referenced, other repositories' histories may not.

Goal setting: audit in rounds until a round adds no findings. Every fix
re-runs the regression for its area AND the lint gates; every round ends
with durable lessons landed in AGENTS.md / DESIGN.md (§17 governance) so
the same mistake is never audited twice.

## 1. Environment bootstrap

```sh
# venv (first time only) + runtime deps; pinned dev tools are optional
./manage pyenv.install
local/py3-win/Scripts/pip install -r requirements.txt   # POSIX: local/py3/bin/pip
```

The dev instance runs the ZJSearch entrypoint — NOT `searx.webapp:app`
(that serves the pristine upstream application, with the anonymous API
surface intact):

```sh
SEARXNG_SETTINGS_PATH=$PWD/client/zjsearch/dev-settings.yml \
ZJSEARCH_AI_KEY='<key from the secret store, never into the repo>' \
  local/py3-win/Scripts/python.exe -m searx.zjsearch.webapp
```

`searx/zjsearch/webapp.py` imports the whole upstream bootstrap, clears
the upstream url_map (the anonymous SearXNG API surface does not exist)
and declares the ZJSearch route surface in full. `__main__` serves
granian on the settings' own `server.bind_address` / `server.port`
(default 8888); on a bare venv without granian the upstream dev runner
takes over. On Windows the `manage` wrappers re-run pip on every
invocation — start the entrypoint directly instead.

- `.local/settings` overrides: `client/zjsearch/dev-settings.yml` is the
  theme-work instance (all search formats, `default_theme: zjsearch`);
  `dev-settings.local.yml` / `real-settings.local.yml` hold the real
  keys locally. Never commit a key.
- `ZJSEARCH_AI_KEY` feeds the LLM transport (`zjsearch.llm` — the
  endpoint VALIDATES the bearer token; the placeholder `"none"` gets a
  401). `ZJSEARCH_EMBEDDING_KEY` is optional: the knowledge base's
  semantic search (drawer + the client-side recall that feeds the AI
  runs).
- One-time browser install for the built-in page reader (a system Chrome
  suffices):
  `local/py3-win/Scripts/python.exe -m searx.zjsearch.ai.browser.install`
- WhiteNoise snapshots the static dir at boot: after publishing new
  root-level assets, RESTART or new files 404 (existing files serve stale
  ETags for up to 30 s — reload twice before concluding anything). Jinja
  caches compiled templates (`debug: false`), so template edits need a
  restart too. On Windows a running instance answers conditional
  requests with 304 against the pre-rebuild ETag — restart after every
  build, always.
- The store (`searx/zjsearch/store/`) is the SERVER-side knowledge base
  (SQLite + zvec). The browser-side PGlite engine is GONE (2026-12,
  commit `3e60a6c3`): no worker, no WASM/FS bundle, no client boot
  progress UI. A "knowledge base missing" report starts at the store's
  own health (`/api/v1/kb/health`, the drawer's library dot), never at a
  browser storage inspector.
- `redis`/`valkey` is optional; the limiter is off in the dev settings.

### The shutdown/restart trap

`pkill -f "granian searx.webapp"` never matches (the pattern is not
contiguous in granian's own command line) — "restarts" silently stack a
second worker on the same port and requests round-robin between old and
new code. Kill with the entrypoint's name and verify ONE listener before
concluding anything about server-side changes:

```sh
# POSIX — the ONLY reliable kill: by PORT. Granian renames its processes
# with setproctitle ("zjsearch"), so pkill -f "searx.zjsearch.webapp"
# misses the workers and "restarts" silently stack instances on the same
# port (requests round-robin old/new code — a "flaky" fix is the symptom).
for pid in $(lsof -ti :8888 -sTCP:LISTEN); do kill -9 $pid; done
ps -eo pid,etime,command | grep granian
# Windows
taskkill //F //IM python.exe   # or inspect the py3-win process list first
```

## 2. Quality gates (every round, before browser work)

```sh
make themes.zjsearch                        # pnpm install + vite build -> searx/static/themes/zjsearch
cd client/zjsearch && pnpm run lint         # biome + tsc --noEmit + audit-cjk + audit-zjdesign + audit-deps
pnpm run audit                              # Lighthouse gate — home + every result
                                            # presentation + the AI surfaces + no-JS + 404
```

- `lint:deps` (`scripts/audit-deps.py`) is the MECHANICAL coupling gate
  behind §8 dimension 0: it builds both real import graphs and checks
  every edge against the declared layer order — server ranks
  `api → runs → tools → agent → {llm, browser, prompts} → core`, client
  layers `lib → components → features → pages` — plus cycle detection
  (SCC) and the `@/`-alias rule. Exit 1 on any HARD finding; WARN-level
  findings (undeclared features→features lateral edges) print but do not
  fail. The two sanctioned shared surfaces (the overlay context and the
  `@hezhijie0327/zjdesign` presentation domains) are encoded in the
  script; adding a third requires an AGENTS.md contract change first.
- `lint:zjdesign` (`scripts/audit-zjdesign.mjs`) forces
  `"@hezhijie0327/zjdesign": "latest"` in package.json — a stale
  `pnpm-lock.yaml` keeps the INSTALL at the old resolved version until
  an explicit `pnpm update @hezhijie0327/zjdesign` runs in
  `client/zjsearch`. The gate locks the SPEC, not the install.
- The Lighthouse gate's page list lives in `scripts/audit.mjs`
  (`SEARCH_PATHS`, `THREAD_PATH`, `PATHS`). It must track the ROUTE
  SURFACE: the thread page is `/thread/<id>`, the debug stage
  `/debug/thread`, the drawers `/knowledge` · `/preferences` · `/stats`
  — a retired `/zjsearch/*` address in the gate audits a 404 and
  reports KNOWN-RED forever.
- The gate carries a page-level KNOWN-RED mechanism: a documented
  standing load failure reports loudly with its AUDIT.md pointer instead
  of failing the run — a page leaves that map by being FIXED, never by
  being quiet.
- The ZJSearch client is a pnpm workspace (`pnpm-lock.yaml` +
  `packageManager`); `pnpm install --frozen-lockfile` is the only
  install path in scripts. The upstream simple theme stays on npm —
  never let the two lockfiles mix.

Python (only when `searx/` changed; exact manage-pinned options, Windows
variants in AGENTS.md):

```sh
local/py3-win/Scripts/python.exe -m black --check --target-version py311 --line-length 120 \
  --skip-string-normalization --exclude "(searx/static|searx/languages.py)" \
  --include 'searxng.msg|\.pyi?$' <changed .py files>
local/py3-win/Scripts/python.exe -m pylint --rcfile .pylintrc --ignore-paths=searx/engines <changed .py files>
```

The theme's own python packages (`searx/zjsearch/`, `searx/plugins/stock_quote.py`)
carry the family SPDX header
(`Apache-2.0 WITH Commons-Clause-1.0`); upstream files keep theirs.

## 3. Dependency updates (every audit round)

pnpm — `pnpm outdated` lists what moved; apply in-range updates via

```sh
cd client/zjsearch && pnpm outdated
pnpm update                                  # in-range updates, refreshes pnpm-lock.yaml
pnpm add -D @biomejs/biome@<new pin>         # for exactly-pinned dev deps
pnpm update @hezhijie0327/zjdesign           # the package pin is "latest"
```

- HOLD major jumps for a separate decision — never ride a major through
  an unrelated audit (the typescript Go-based rewrite was left unadopted
  this way; read its release notes and adopt deliberately, with the full
  matrix re-run).
- After updating: `pnpm run lint` + `make themes.zjsearch`, RESTART the
  instance (new hashes), then regress the surfaces that exercise the
  moved packages — the AI overview (react-markdown / remark-* / katex /
  mermaid / lucide-react), the knowledge-base drawer and the
  preferences drawer, a grid page (ol), and the streamed boot (vite
  output shape feeds the static-root publishing contract).
- The ZJDesign bump is a CONSUMER change: walk the package's own
  playground (`cd ../ZJDesign && pnpm dev`, :5199) or the ZJSearch debug
  stage for the components the round touches — a visual regression in a
  shared component is OUR regression too.

python — the AI SDK transports live in requirements.txt as exact pins;
bump only when the index is actually ahead, then reinstall, restart, and
re-run the live AI test (their only consumers are the SDK factories in
`searx/zjsearch/ai/llm/sdk/`). The theme's other own pins (bm25s = the
reranker plugin, mcp = the tool-server bridge,
`markitdown[pdf,docx,pptx,xlsx]` = the ONE document converter behind
`core/convert` — attachments, native PDF reads and the reader's HTML
pass all ride it, `camoucat[geoip]` = the render engine) follow the same
rule, each with its area's regression: the §4 plugin matrix for bm25s,
one real MCP tool call for mcp, one FILE-attachment upload (a docx — the
conversion receipt must land a 资料 row) for markitdown, one browser
open+read for camoucat.

```sh
local/py3-win/Scripts/pip index versions openai
local/py3-win/Scripts/pip index versions anthropic
local/py3-win/Scripts/pip index versions google-genai
local/py3-win/Scripts/pip index versions bm25s
local/py3-win/Scripts/pip index versions mcp
local/py3-win/Scripts/pip index versions markitdown
local/py3-win/Scripts/pip index versions camoucat
```

- The rest of requirements.txt is upstream-owned: check for awareness,
  update only with an upstream reason (an upstream commit that needs it),
  so rebases stay conflict-free.

## 4. Functional test matrix

Offline fixtures first (deterministic, no network): queries containing
the `zjaudit` token hit `searx/engines/zjsearch_fixtures.py` — see the
module for the token list (`zjaudit general`, `zjaudit images`, `zjaudit
videos`, `zjaudit music`, `zjaudit files`, `zjaudit science`, `zjaudit
packages`, `zjaudit apps`); `&categories=` forces the single-category
layout. Append a cache-buster (`&r=Date.now()`) when re-testing after a
rebuild.

### 4.1 Search & result presentations

| Surface | Query / URL | Expect |
|---|---|---|
| Direct URL boot | `/search?q=test` (no homepage hop) | React mounts, results render |
| AI boot skeleton | `/search?q=…&ai=1` (strip scripts on the early chunk for the static leg) | the skeleton renders the TAKEOVER's shape (real-query title, open research box, sources rail) — never classic tabs/filters/card bars; the AI POST fires without waiting for the payload swap |
| POST-mode AI Search | preferences → HTTP 方法 = POST, then a hero AI search | the hidden-form POST navigates (navigation type `navigate`, url `/search` bare), the takeover still boots (payload `globals.ai_mode`, no query string needed), the run streams; a follow-up appends in-place; the classic POST search (`/search`, results render) is the sibling regression |
| SPA search (homepage) | submit from the ask-card | leaves the hero IMMEDIATELY (pending skeleton), results swap in when engines settle; the page must never sit on the homepage or show a ghost of it |
| SPA re-search (results) | new query from the results header | pending skeleton with the NEW query — never the previous query's results/input text |
| Race | submit query B while query A streams | B wins; A's late payload is dropped (seq guard) |
| Back/forward | back from search B to search A | content matches the URL (pending skeleton → A's results), never a foreign page |
| Zero results | `zzxxqq11223344 +notpresentwordxyz` (`+` = `%2B`) | engines panel open, NO pager, Sorry state |
| Themes | `simple_style=light/dark/black` cookie | palette flips, skeleton included |
| Mobile 390×844 — general | `/search?q=...` | brand hidden (<30rem), category tabs wrap to two rows, filter row swipes, NO horizontal pan (scrollWidth == 390), result cards keep the fixed slot anatomy |
| Mobile — grids | images / videos / files URLs | masonry tiles flow 2-up-ish by container query; videos drop to ONE column under `@[24rem]`, files keep two compact columns; no pan |
| Mobile — AI takeover | `?...&ai=1` | timeline + task card + answer + the follow-up composer all fit; no pan |
| Mobile — knowledge drawer | header button | FULL-WIDTH sheet (w==390) with an opaque `bg-bg` ground; judge by DOM geometry — the IAB screenshot pipeline serves stale frames here routinely (§6) |
| Mobile — AI Overview | `?...&ai_overview=1` | card auto-opens at the 16px page margins, citations + run footer render |
| Wide | 1920 / centered-mode toggle | container-query grids re-step |
| All result layouts | the `zjaudit` fixture kinds | each presentation renders in full (infobox rail, suggestions, image masonry, video/music/apps grids, torrent grid, science papers, package cards) |
| Infinite scroll | a fixture query with the pager | page 2 appends under the same query; a query change mid-flight never pastes page 2 into the new list |
| Bangs | `!imdb`, `!movies`, `!!w` | engine bang → `none` category + presentation category derived; external bang redirects off-site (full page load is correct) |

### 4.2 Auth & accounts (oidc mode; the sealed route surface)

Two deployment modes: `zjsearch.auth.mode` is `anonymous` (today's
default — one shared public account, cookies carry preferences) or
`oidc` (session cookie + `Authorization: Bearer zjsk_…` API keys, FULL
capability). Mirror every check in BOTH modes.

| Surface | Action | Expect |
|---|---|---|
| Anonymous baseline | boot `/` and any page | no dialog, no sign-out entry; `/api/v1/me` answers the shared account; preferences ride cookies |
| Sealed API | `curl /autocompleter`, `/config`, `/metrics`, `/healthz`, `/info/…`, `/rss.xsl`, `/clear_cookies`, `/favicon_proxy`, `/zjsearch/*` | 404 — the upstream url_map was cleared; only `/api/v1/*` and the declared pages exist |
| Unauthenticated page | `/` or a deep page in oidc mode | non-`/` pages 302 to `/?auth=required`; the home shell boots and the sign-in dialog appears |
| Unauthenticated API | `curl /api/v1/me`, `/api/v1/kb/*`, `/api/v1/runs` in oidc mode | 401 JSON `{"error": "authentication required"}` (HMAC-gated run routes answer 403 without a token) |
| Sign-in dialog | oidc mode, unauthenticated | undismissable pinned note: no X, no backdrop dismissal, no Escape; the SSO pill links `/login/start`; the dialog is focus-trapped and named |
| Login round trip | `/login/start` → provider → `/login/callback` | a signed state + verifier; callback sets the session cookie and the display name; a rejected code/state lands `/?auth=failed` and the dialog shows the failed line |
| Logout | `POST /logout` (the client posts a hidden form) | session cookie dropped, dialog returns on the next gated page; a GET answers 405 (SameSite=Lax still sends the cookie on a top-level GET — a GET logout is CSRF-able by a link) |
| Identity | `GET /api/v1/me` | account, display, mode, admin flag — the admin-only UI entries gate on it |
| API keys | `GET/POST /api/v1/keys`, `DELETE /api/v1/keys/<id>` | create returns the key ONCE; the list shows label/created/revoked; a revoked key answers 401; a `Bearer zjsk_…` request carries FULL capability |
| Admin accounts | `GET /api/v1/accounts`, `DELETE /api/v1/accounts/<account>` | list every account's footprint (the shared anonymous row included); delete drops that account's rows, index docs and attachment files; a non-admin gets 403 |
| Admin stats reset | `DELETE /api/v1/stats` | re-initializes the metric storages (configured keys survive — a bare clear() would make the next search raise) and clears recorded errors; non-admin 403 |
| Admin entry visibility | `/stats` as an admin | the reset lever renders — `globals.auth.admin` must be SERIALIZED into page-data (the client gates on it); a missing key silently hides every admin affordance |
| Tenancy | two accounts, one thread each | each `/api/v1/kb/*` answer is scoped to the caller; no cross-account row, source, memory or attachment is visible |
| Account centre | header avatar → me drawer | identity banner + role badge; storage tiles; usage strip; API keys (oidc); admin list (admin only); every delete confirms; the first paint is a ghost, never a blank pane or a false empty state |

### 4.3 Preferences & stats drawers (store-backed)

`/preferences` and `/stats` are CLIENT routes: visiting the address
boots the home shell and the client opens the drawer from the pathname
(the payload is the `/api/v1` twin — `payload_of` renders the upstream
view once and lifts its `#page-data` out, so JSON and the retired HTML
shell share one assembly path).

| Surface | Query / URL | Expect |
|---|---|---|
| Preferences drawer | `/preferences` direct + header entry | drawer opens with the payload; autosave toast; a failed save shows the red toast and the next change re-fires |
| Preferences API | `GET /api/v1/preferences` | the catalogue + the account document + the resolved `ui_locale`; `Cache-Control: no-cache` |
| Preferences PATCH | cookie grammar (`{"language": "…"}`) AND form grammar (`engine_<name>__<cat>`, `plugin_<id>`, `category_*`) | both accepted; absent booleans are false; **`engine_*`/`plugin_*` are REVERSED — a posted key marks it disabled**, every omitted key re-enabled |
| Preferences DELETE | `DELETE /api/v1/preferences` | account document cleared; `ui_locale` falls back to Accept-Language |
| UI language | PATCH `ui_locale` | en/zh-CN only (422 otherwise); the UI flips live and survives a reload; `ui.default_locale` is never consulted |
| Stats drawer | `/stats` direct + header entry | tables render; admin reset visible only to an admin; reset clears the tables |
| Stats engine detail | a row's engine link INSIDE the drawer | the detail view (the `?engine=` view) opens — the panel fetch must keep the address's QUERY, not only its pathname |
| Drawer address release | open `/knowledge` by URL, close with Escape / backdrop / the X | the drawer closes AND the address bar returns to `/` (replaceState) — a close path that skips `releasePanel` strands the drawer URL |
| Stats API | `GET /api/v1/stats` | the statistics payload as JSON; `DELETE` gated as §4.2 |

### 4.4 Knowledge base (server store)

The knowledge base is the SERVER store (`searx/zjsearch/store/`, SQLite +
zvec) — there is no browser database, no worker, no client boot
progress/retry surface. The drawer is the ONE shell.

| Surface | Query / URL | Expect |
|---|---|---|
| Drawer entry | header drawer icon | opens `/knowledge`; the kind tabs (研究 / 资料 / 记忆 / 模板 / 账户) -- the tag GRAPH is a VIEW over the reading kinds (a tag chip in the inspector opens it), not a tab |
| Listings | each tab | every row on the shared row anatomy; every empty state on the package's EmptyState; every loading face on BootRowsCard (never a lone spinner/ellipsis); every delete confirms |
| Search | the drawer's search box | filters its tab; hybrid search across kinds answers |
| Store health | `GET /api/v1/kb/health` with `X-ZJ-Token` | `{ready: true}` on a configured store; the route is HMAC-gated like its siblings (a GET carries no body — the token rides the header; absent/bad → 403); a degraded store answers a fixed `detail` line (never the raw exception: it carries the db path) |
| List/query | `POST /api/v1/kb/query` | paginated rows per kind |
| Search/recall | `POST /api/v1/kb/search`, `/api/v1/kb/recall` | recall joins the embed/rerank lanes; a zero-hit answer is a real empty state |
| Ingest | `POST /api/v1/kb/ingest` | run/reading/memory projections are upsert-idempotent; a stopped/failed run lands the SAME projections as a done run |
| Delete | `DELETE /api/v1/kb/items`, `DELETE /api/v1/kb` | item delete drops the row + its index doc; the whole-library reset drops rows, index docs and attachment bytes |
| Tag graph | 图谱 tab | the graph renders the same tags the rows carry; an empty graph is a real empty state |
| Memory | 记忆 tab | the memory table's CRUD, all sanitized against the advertised shape; a save appears WITHOUT a reload |
| No PGlite residue | inspect the built bundle + the browser's storage | no worker/WASM/FS artifact, no `pg_` storage; the old boot-progress UI must not render |

### 4.5 AI surfaces

| Surface | Query / URL | Expect |
|---|---|---|
| AI Overview | results page → AI Overview trigger | stream, thinking fold, [n] chips, show more, regen, copy |
| AI Overview deep link | `?q=zjaudit+general&ai_overview=1` (mock or live) | card auto-opens WITHOUT interaction — the Lighthouse gate's overview page |
| AI Search takeover | `?q=searxng&ai=1` (live model) / `?q=zjaudit+general&ai=1` (audit mock) | research timeline (think → intent → parallel call rows incl. a page read: the row's char count, the reading pane, the read-in-full badge), cited synthesis with the inline gallery strip, related, own source rail; follow-ups continue the [n] numbering. The research box is OPEN through the research phase and FOLDS when the writer takes over (an explicit user toggle wins); the follow-up box unlocks on `settle` (never on the trailing related/memory); the audited timeline must show NO error row (§7 tripwire) |
| AI browser session | the debug stage (`/debug/thread` → the 浏览器登录协作 scenario) | ALL rows settle; open renders the location line + the interactive-element outline (e1/e2/e3 chips); wait_user AUTO-OPENS the takeover and the window-end frame retires the countdown; below lg a fixed bottom bar opens the same takeover; the screenshot row renders its shot; replaying a stored thread NEVER shows the live card nor auto-opens (resume nulls `browser`) |
| AI browser live | a `browse open` run (live model) | the settlement mints a [n] source the writer cites; the settlement's `img` never reaches the evt log |
| AI 引导/干预 | the debug stage → the 引导 scenario (drained/preempt/discarded three states), then LIVE | Enter queues a steer (pending chip → the next boundary injects it); Shift+Enter / ⚡ preempts (the in-flight turn cancels, the run CONTINUES steered); a steer typed after the write phase opened flips the chip to 未送达 |
| AI 子代理 | the debug stage → the 子代理 scenario, then LIVE deep + depth rung | the delegation row, the folded sub row, the re-open that must NOT duplicate it; each sub row folds to one line and opens the mini-timeline; the digest arrives as the delegation row's receipt; promoted facts land in the findings card; the batch cap's last delegation refuses with the merge-nudge. A run settling with a child batch in flight leaves ZERO spinning rows |
| AI 浏览器多会话 | a delegating run whose subagents drive browse | the rail card grows the TAB STRIP; the ACTIVE tab streams, background tabs freeze on their last frame; the takeover is the LEAD tab's surface only (the input endpoint 422s non-lead sessions); a finished subagent's tab disappears; a single-session run renders the pre-strip card |
| AI clarify / ask_user | an ambiguous query (live), or the mock's clarify fixture | the clarify modal with the question form (提交 / 跳过); answering seeds a clarify step at the timeline head; a mid-research ask_user renders as a call row + the same modal |
| AI memory | any researched run (live model) | stored facts ride the run's `<memory>` block; a memory save renders a memory row AFTER settle; the extractor's saves appear in the drawer's 记忆 tab WITHOUT a reload |
| Thread page | `/thread/<id>` direct boot + REFRESH | the run replays with its timeline; a refresh must NEVER flash 找不到该会话 (resume awaits the store fallback, not just the per-tab mirror) |
| Print view | 📄 on a settled run, in EVERY theme (light/dark/black) | the print sheet mounts visible immediately; light on pure white in all themes; the live page never re-renders; the saved filename mirrors the MD export (§6 recipe 5) |
| MD thread export | the copy-as-Markdown action on the run actions row | a valid markdown document for the answer/report: sources at the foot, gallery placeholders NEVER appear (each becomes its images' markdown figures); there is NO file download |
| AI failure UX (overview) | point `zjsearch.llm.base_url` at a dead port | 502 body reason readable under the card's failed label |
| AI failure UX (search) | a settled run with NO answer | the failed box with reason + retry + classic fallback — a researched-then-empty run must NEVER settle as silent nothing (stopped runs are exempt) |
| Stop → store | stop a run mid-research, then open the drawer's 研究 tab | the thread_head + run row landed (the run meta carries the stopped flag) |
| Attachment upload — file | hero paperclip: a .docx, then a question | the run's timeline shows the attachment; AFTER settle the 资料 tab gains a 「全文」 row titled with the filename; a follow-up in the SAME thread inherits the file |
| Attachment upload — image | a .png/.jpg via the paperclip | the image compresses client-side, rides the FIRST turn as a vision part; it does NOT appear in 资料 and does NOT inherit |
| Deliverable flip | a deep/balanced run: pick 报告 mid-run | the picker lights the TOC + DocumentView at the write boundary; 直接回答 withdraws a pending flip (mode folds BACK to the birth tier); a settled record keeps the card as its FORMAT RECORD |
| Paid-engine gate | an api_key engine disabled-by-default; ask the model for it by NAME | the search settles as approval (待用户确认 row), the run parks `awaiting`; confirming re-runs with `paid_ok` and the whole run stays approved; a restart re-asks |
| Pasted brief | paste a multi-KB brief into a follow-up composer | the pane auto-grows then internal-scrolls; Shift+Enter = newline while idle / PREEMPT steer while streaming; the run title clamps at THREE lines; the tab title caps at the first line / 80 chars |
| Debug stage | `/debug/thread` → every scenario | the QA routes are an opt-in (`zjsearch.feature.debug.enabled: true` in the deployment settings — default OFF, the client-settable theme preference alone is not a fence); every scenario settles through the REAL fold via the real section renderer; `/debug/overview` and `/debug/spend` answer their payloads (the latter is the process-wide spend readout) |
| HMAC gates | POST a run route WITHOUT `tk` | 403 safe; every AI route carries the token gate |

### 4.6 Shell, documents & error faces

| Surface | Query / URL | Expect |
|---|---|---|
| Boot skeleton | every shape: classic / ai / thread / doc / hero / note | the static skeleton mirrors the LOADED page (geometry lives in boot.css's `.zjs-boot*`); the three-way swap never shifts; the server paints the user's palette with zero JS |
| Drawer addresses | `/preferences`, `/stats` direct | home + drawer; the address bar keeps the drawer URL until close, then hands `/` back with no refetch |
| Documents | `/robots.txt`, `/manifest.json`, `/opensearch.xml`, `/favicon.ico`, `/sw.js` | served; the RSS alternate link points at the API endpoint |
| Favicon API | `GET /api/v1/favicon` (signed bytes), `POST /api/v1/favicon` (mint) | a valid signature serves; a bad signature fails safe |
| Image proxy | `/api/v1/image?...` | signed bytes; `image_proxy: false` passes raw URLs |
| 404 | `/nonexistent` | the canonical notice (EmptyState/NotFound family, no top nav) |
| No-JS | the noscript block | a readable results notice, no blank/script-dependent text |
| RSS | `/api/v1/search?q=…&format=rss` | valid feed; `/search?format=rss` does NOT serve the page (the UI address answers the UI shape only) |
| PWA | install prompt / `sw.js` | the service worker registers; the manifest icons resolve |

### 4.7 Plugin answers (server-side; test via curl §7, not the browser)

| Query | Expected answer `kind` |
|---|---|
| `md5 hello` / `sha256 abc` | hash |
| `time tokyo` AND `time in tokyo` | time (filler word regression) |
| `random string` / `random int` | value (+swatch) |
| `min 2 8` / `max 1 5 3` / `avg 4 6` | stats |
| `1 lb to oz`, `usd to cny` | unit_conversion (the upstream symbol table has no `kg` — mass pairs spell `lb`/`oz`/`g`) |
| `5 usd to eur in gbp` | unit_conversion → **usd→eur**, never usd→gbp |
| `$AAPL` (=`%24AAPL`), `AAPL stock` | stock (mind the URL encoding!) |
| `user-agent`, `ip` | self |
| `python site:docs.python.org` | only that domain survives |
| `test -wikipedia.org` | **zero** wikipedia hits (-domain promotion) |
| `"finite state machine"` | exact phrase |

Result-ordering plugin (curl, not the browser):

| Check | Expect |
|---|---|
| `python tutorial` vs the same + `&disabled_plugins=bm25_reranker` | both 200 with results; the enabled run rewrites `positions` (order may differ; on a zero-signal query the engine order STANDS) |

## 5. Visual approval (the design-contract gate)

Every surface a user can reach is VISUALLY APPROVED before a round
closes. The contract is ZJDesign's DESIGN.md (tokens, fragments, paper
language, page frame, motion scale); this section is the approval
procedure, not a second design.

### 5.1 The ZJDesign adoption rule

The package `@hezhijie0327/zjdesign` is the ONE home of the family's
visual language. A ZJSearch change that invents a visual block MUST
either compose the package's pieces or promote the new block into the
package IN THE SAME CHANGE — and then update the package's DESIGN.md §7
ledger, its playground demo and its tests:

- components/atoms/elements/layout/brand/paper: import from the package,
  never re-implement (`Modal`, `Drawer`, `EmptyState`, `SettingsCard`/`SectionLabel`/
  `SettingRow`, `Segmented`, `Statistic`, `SettingsCard`, `Tape`, `Wordmark`, `FRAME`,
  `CHIP*`, `SCROLLBAR_NONE`, `META_ROW`, `ICON_BTN`).
- the AI presentation domain is `@hezhijie0327/zjdesign/ai` (overview
  card, `MarkdownAnswer`, `ThinkScroll`, run footer, galleries,
  attachment lightbox, halt labels, deck/report views) — a second
  implementation in `features/ai` is the bug the domain exists to
  prevent.
- page-PRIVATE composition stays in the page (DESIGN.md §12 placement
  doctrine); a visual block that a SECOND surface could consume is
  package material, not page material.
- promotion gate (package side): playground demo + the three-tier visual
  check (light/dark/black) + a vitest test when behavior-bearing, then
  a version bump and `pnpm update @hezhijie0327/zjdesign` in every
  consumer.
- a change that promotes a component also removes the page-local copy —
  no dual maintenance window.

### 5.2 Per-surface checklist (every surface, every round)

Judge on DOM geometry + computed styles, never the eye alone (§6 traps):

- **Palette** — light / dark / black: surfaces, ink tiers (≥4.5:1 on the
  surface the text actually sits on), accent-strong as a FILL only,
  `accent-contrast` on fills including hover states.
- **Responsive ladder** — 390 / 1024 / 1920: no horizontal pan
  (`scrollWidth == viewport`), no dropped control without an equivalent
  disclosure, the page frame and the content measure hold (chrome on
  `--frame-measure`, body in the 80rem column), container-query grids
  re-step by their own container.
- **States** — loading (a ghost mirroring the REAL geometry, never a
  lone spinner/ellipsis), empty (the EmptyState family: icon
  disc + heading + one line + ONE action), error (the failed-box
  language + a real recovery action), full (the longest realistic
  content does not break a slot).
- **Motion** — every conditional render animates in/out or is a
  documented instant swap; disclosures carry `aria-expanded` + the
  rotating chevron; `prefers-reduced-motion` respected; a settled page
  carries ZERO looping animations.
- **A11y** — icon-only buttons labelled, dialogs named + focus-trapped
  (`useDialogFocus` with the open flag as `active`), `alt` on images,
  ARIA tablists walk with arrows, Escape ownership per dialog.
- **Typography/rhythm** — the fixed slot anatomy for result cards and
  grid tiles, the family margin language (`mt-1` / `mt-1.5` / `mt-2`),
  the golden-ratio type ladder; no hand-typed one-off sizes where a
  token exists.
- **Icon language** — same concept = same icon; X = dismiss only;
  failed rows wear the alert family.
- **Copy** — zh-CN full-width punctuation (，。：；？！), `…` never
  `...`, the interpunct `·`; no hardcoded literals outside the catalogs
  (i18n sweep §8 dimension 19).

### 5.3 Surfaces requiring approval this round (new since the last audit)

These shipped WITHOUT a visual-approval round and must be walked
explicitly (in both auth modes where applicable):

| Surface | Where | What to approve |
|---|---|---|
| Sign-in dialog | `features/auth/AuthGate.tsx` (the package's `SignInDialog`) | the pinned-note dress (Wordmark, tape CENTERED via the tape's own `center` composition -- never a caller translate on top of it), the amber-gold FILL pill (`bg-accent-strong` + `accent-contrast`, never `bg-accent`), the plain "Sign in" label, the failed line, the undismissable posture, mobile 390 |
| Credential sign-in | the package's `PasswordSignInDialog` (the ZJDesign playground's `#/feedback/signIn`) | the same note shell hosting the username/password pair, the label/`htmlFor` association, the busy lock on submit, the opt-in dismissal (X / backdrop / Escape) |
| Account centre | me drawer (`MePage` + `features/knowledge/AccountView.tsx`) | identity banner + role badge, storage tiles, usage strip (token spend separated from footprint), API keys card, admin account list, every confirm/empty/loading state |
| Statistics drawer | `pages/StatsPage.tsx` | the tables' row anatomy, the error tables, the admin reset lever, empty/loading faces |
| Template manager | `pages/TemplateManager.tsx` | list/detail layout, create/edit/delete affordances, empty state |
| Knowledge drawer | `features/knowledge/*` | kind tabs, row anatomy, inspector reading pane, memory surface, tag graph, management panel |
| Preferences tabs | `pages/preferences/tabs/*` | general/UI/engines/plugins/about panels, the instance parts, the autosave toast |
| Auth-failure face | `/?auth=failed` | the dialog's failed state reads as a real error, not a dead retry |

An approval is a screenshot set (light + dark at 390 and 1280, plus the
black theme for the surface's key state) attached to the round's review;
a defect found here is fixed in the SAME round.

### 5.4 The approval walkthrough

1. Start the instance (§1) with the real settings (or the audit
   settings for deterministic data), rebuild first (§2), restart.
2. For each surface: open it, capture light/dark/black at 390 and 1280,
   force the loading state (throttle or a cold chunk), the empty state
   (fixture query / empty account) and the error state (dead LLM for
   AI surfaces, failed login for auth).
3. Check the DOM truths of §5.2 (contrast via computed colors, geometry
   via getBoundingClientRect, no looping animations via
   `document.getAnimations()`).
4. Fix → rebuild → restart → re-walk the touched surface only.
5. A shared-component defect goes to ZJDesign (DESIGN.md §7 ledger +
   playground demo + test), then the consumer bump — never a local
   override.

## 6. Browser measurement recipes (browser-use)

The in-app browser has documented failure modes that fake product
bugs. Probe BEFORE concluding anything:

1. **Jammed compositor** (rAF starvation): transitions snap, rAF-driven
   opens never fire, timers clamp, screenshots serve stale frames.
   Probe: `await Promise.race([new Promise(r => requestAnimationFrame(r)),
   new Promise(r => setTimeout(() => r("JAMMED"), 1500))])`. If jammed →
   close the tab, open a fresh one, re-measure. **Measurements taken in a
   jam are void**.
2. **Stale screenshot frames**: DOM can be correct while the capture lags.
   Verify state via DOM (`aria-expanded`, computed `gridTemplateRows`,
   `getBoundingClientRect().height`), use screenshots only for final
   visual confirmation. Nudge with `scrollBy(0, 1)` + wait before
   capturing. When captures start timing out repeatedly the backend is
   jammed — close and reopen the tab.
3. **Smooth scrolling silently disabled**: this webview drops EVERY
   native smooth scroll — `scrollIntoView({behavior:"smooth"})`,
   `window.scrollTo({behavior:"smooth"})` and CSS
   `scroll-behavior:smooth` all no-op while instant scrolling, CSS
   transitions and rAF stay healthy. The theme's own `animateScroll`
   tween (`@hezhijie0327/zjdesign/hooks`) exists precisely because of
   it — never call a "broken" animation until this probe is clean.
4. **Dead locators / dead keyboard injection**: if Playwright locator
   clicks time out but `elementsFromPoint` shows the target on top, fall
   back to CUA coordinates; if synthetic keydown never reaches the page,
   CUA `type`/`keypress` carries real input events. Long multi-step
   browser cells also jam the pipeline — split verification into
   one-action cells with fresh-tab recovery.
5. **The print dialog cannot be automated**: verify the print view by
   no-op patching `window.print` BEFORE clicking 📄, then inspecting
   `#zjs-print-view-root` and — for colors — setting the tokens to
   `initial` on `<html>` with `html.style.transition = "none"` FIRST.
   `afterprint` only detaches the listener -- teardown happens on the
   close control / Escape / unmount, so drive those and assert
   `body.zjs-print-view` is removed.
6. **Phantom "still loading"**: ask the page, not the eye —
   `document.getAnimations().filter(a => a.playState === "running")`
   names the exact animation still running. A permanently-running CSS
   animation can also stall screenshot pipelines that wait for paint
   idle.
7. **The store is server-side now**: a "nothing persisted" report is
   triaged at `/api/v1/kb/health` + the server's store directory, never
   in the browser's IndexedDB/localStorage.

Animation measurement (the reusable sampler — attach BEFORE the action):

```js
const panel = /* the Collapse wrapper: '[class*="grid-template-rows"]' */;
const events = [];
["transitionrun", "transitionend", "transitioncancel"].forEach(ev =>
  panel.addEventListener(ev, e => events.push(ev + "@" + e.elapsedTime.toFixed(2)), true));
const samples = []; const t0 = performance.now();
(function sample() { samples.push(Math.round(panel.getBoundingClientRect().height));
  if (performance.now() - t0 < 800) requestAnimationFrame(sample); })();
trigger.click();  // then compare: first vs min vs last sample + events non-empty
```

A healthy 300 ms Collapse shows first≈146 → min 0 (or reverse), 2+ events.
Judge disclosure state by `aria-expanded` + panel height, never by eye.

Waiting for streamed pages: never trust `goto` (the late chunk can exceed
navigation timeouts) — poll `document.querySelector("#app")` innerText
for `/Found \d+ results|找到 \d+ 条/` in 1.5–2 s intervals.

A CSS transition FROZEN at its start value (computed
`grid-template-rows: 0px` while the inline style says `1fr`) is the JAM,
not a theme bug: trust the DOM truth — Collapse's 120 ms timeout fallback
has already committed the end state; only the paint is missing.

## 7. Server-side inspection (answers & contracts)

Plugin/answer testing bypasses the browser — the answer is fully formed
in page-data:

```sh
curl -s -m 60 "http://127.0.0.1:8888/search?q=<urlencoded>" | python -c "
import sys, json, re
html = sys.stdin.read()
m = re.search(r'<script id=\"page-data\" type=\"application/json\">(.*?)</script>', html, re.DOTALL)
data = json.loads(m.group(1))
print(json.dumps(data.get('answers') or [], ensure_ascii=False)[:400])
print('results:', len(data.get('results') or []))"
```

Watch for multiple `#page-data` blocks (stream-recovery path — the client
prefers the LAST parseable one). Contract sync checks: walk
`searx/templates/zjsearch/data/macros.html` vs
`client/zjsearch/src/lib/types.ts` field-by-field per result template and
answer kind; check every serialized key has a consumer.

### 7.1 The route surface (the sealed contract)

`/search` is the UI's address (the streamed page shell); the API is
`/api/v1/search` (`format=json|csv|rss`). Every route a deployment
serves is declared in `searx/zjsearch/webapp.py` + the package
`install()` functions; anything else is a 404 BY DESIGN (the upstream
url_map was cleared). When a request "should work" and 404s, inspect the
url_map first:

```sh
curl -s http://127.0.0.1:8888/api/v1/search?q=test\&format=json | head -c 400
```

### 7.2 The AI wire regression

The fastest full-stack check of both AI endpoints — the event ALPHABET
is CLOSED server-side, so a malformed producer crashes loudly instead of
shipping silent drift. Extract the per-capability HMAC token from
page-data globals, then replay the NDJSON and CHECK THE EVENT ORDER:

```sh
TOKEN=$(curl -s 'http://127.0.0.1:8888/search?q=audit' | python -c "
import sys, re, json
html = sys.stdin.read()
m = re.search(r'<script id=\"page-data\" type=\"application/json\">(.*?)</script>', html, re.DOTALL)
print(json.loads(m.group(1))['globals']['ai_search']['tk'])")
curl -s -X POST 'http://127.0.0.1:8888/api/v1/runs' -H 'Content-Type: application/json' \
  -d "{\"q\":\"<question>\",\"tk\":\"$TOKEN\",\"mode\":\"balanced\",\"lang\":\"zh-CN\"}"
```

- The closed alphabet + EVENTS set live in the CORE leaf
  `core/wire_format.py` (`agent.wire` re-exports) — an unknown event
  raises server-side.
- Research run shape: `open` (kind research, round N) → `think`/`say`
  deltas carrying THAT entry id → `calls` (the batch) → one `call`
  settlement per tool → `close` → next round … → `open` (kind write) →
  `answer` deltas → `settle` `{status: done|awaiting|error, finish,
  usage, model, halt}`. `tasks`/`findings`/`plan` snapshots and
  `sources` (the [n] registry) ride along as authoritative state — the
  client never reconstructs anything.
- AFTER `settle` only `title` / `related` / `memory` / `tags` / `usage`
  may trail (the late set — the follow-up box unlocks on settle, not on
  them; the client's LATE_KINDS gate is the authority).
- `ask` is the clarify gate AND the mid-research ask_user (same schema);
  the ask branch emits the tool's call row BEFORE the ask event.
- A greeting-style run skips research: `open` (kind write) → `answer`
  deltas → `settle`.
- The overview endpoint streams the SAME event set (its token is
  `globals.ai_overview.tk`); the `think` markers and the tail meta
  sentinel its card renders are synthesized CLIENT-side.
- A stream that dies before its first content event answers plain-text
  502 (the route primes the stream before responding).
- **THE MOCK MUST TRACK THE TOOL VOCABULARY** (`scripts/ai-mock.mjs`):
  when the tool surface renames (web_search→search_web,
  web_browser→browse, calculator→calculate, task_write→update_plan,
  learnings→record_findings), a stale mock speaks dead names — every
  audited AI page folds error rows while the Lighthouse gate stays
  green. THE REPLAY'S ERROR-ROW COUNT IS THE TRIPWIRE: a `zjaudit general&ai=1`
  replay must settle with ZERO error rows. For a manual wire replay
  boot it alone:
  `node -e "import('./scripts/ai-mock.mjs').then(m => m.startAiMock())"`
  from `client/zjsearch`.
- The audit instance variant (:8907 + `zjaudit` queries + the mock
  transport on :8909) replays the SAME checks with zero model variance
  and milliseconds of latency — use it when the failure is in the SERVER
  plumbing rather than the model.

### 7.3 Auth/store inspection

```sh
# identity + mode (anonymous | oidc)
curl -s http://127.0.0.1:8888/api/v1/me

# the store's own health (the Library dot's source of truth)
curl -s http://127.0.0.1:8888/api/v1/kb/health

# preferences: the account document + the resolved UI locale
curl -s http://127.0.0.1:8888/api/v1/preferences | head -c 400

# an API key request (oidc): full capability, no cookie
curl -s -H "Authorization: Bearer zjsk_…" http://127.0.0.1:8888/api/v1/kb/query \
  -H 'Content-Type: application/json' -d '{"op":"threads","limit":5}'
```

A 404 on a route that the source declares means the entrypoint in use is
NOT the hijacked one (check the process command line); a 401/403 in
oidc mode means the credential lane, not the route.

## 8. Code audit dimensions (the sweep)

Dispatch parallel read-only Explore agents (client / server) with the
layer rules and the shared-token inventory from AGENTS.md, covering:

0. **Structure/naming/reuse** — duplicated JSX blocks, hand-typed tokens
   (CHIP/PILL/SEGMENT_*/BODY_ROW), reinvented hostname/date/number
   formatting, dead exports (grep-verify each claim), layer inversions.
   Layer inversions and import cycles are MECHANICAL now:
   `pnpm run lint:deps` (`scripts/audit-deps.py`) checks both import
   graphs against the declared contract on every lint round — the
   Explore sweep only covers what the script cannot see (naming,
   duplication, dead exports). The placement doctrine (DESIGN.md §12)
   governs: `components/` is CROSS-PAGE only; features own real
   domains; lib modules are lowercase topics; zero default exports.
   REUSE-FIRST: new list-shaped tool bodies compose the package's
   shared furniture (`@hezhijie0327/zjdesign` CapList, BodyRow,
   DirectoryGrid -- the package is the ONLY copy; no local duplicate) instead of re-typing grounds — run the orphan-export
   scan and the legacy-compat sweep each round (stored-legacy unions die
   with their era).
1. **Performance** — bundle sizes, eager graph, lazy boundaries, memo on
   hot trees (results during AI streaming).
2. **Animation completeness** — every conditional render either animates
   in/out or is a sanctioned instant swap; every disclosure has
   `aria-expanded` + the rotating chevron through Collapse; hover/press
   transitions on every interactive element; dismissals through
   `useExitPresence`; content swaps (tab panels, pagination) covered by
   the enter animation; a settled page carries ZERO looping animations.
3. **Plugin behaviour** — the two converters share ONE measure lane (`searx/plugins/_measure.py`: the measure grammar + the first-keyword split + the value parse — no duplicated copies across unit_converter / currency_convert); the currency plugin's rate fetch fails SILENT (`None`, never raising into the plugin hook); USER-PROVIDED regexes (the `/regex/` syntax lane) compile through a ReDoS fence: a length cap + the nested-quantifier shape refuse to the ESCAPED literal — a compiled pattern can backtrack catastrophically and pin the 16-thread pool (match runs in C, a thread cannot interrupt it). The §4.7 matrix plus edge cases (CJK terms,
   multi-keyword queries, unknown locations = silence).
4. **Icons** — same concept = same icon everywhere; X = dismiss only;
   failed rows wear the alert family; every remote/volatile image and
   media element dies through the one door (`useImgFallback` /
   `MediaFailedChip`); text-only controls next to icon-paired siblings;
   sizes on the icon tiers.
5. **Design tokens & skeletons** — light/dark/black sweeps,
   widescreen/centered, contrast tiers (the gate's boundary nodes are
   shipped bugs: a 4.2:1 text is wrong even when the last run passed),
   skeleton geometry vs real page in ALL shapes (classic card-list,
   AI takeover, thread, doc, hero, note — all kept in sync by hand);
   every surface's loading state on BootRowsCard/doc ghosts, never a
   lone spinner or ellipsis; the KNOWN-RED map honest.
6. **Result cards** — the snippet lane strips RAW MARKDOWN before highlight (`_strip_result_markdown` in search_page.py: headings, images, link syntax, separator-only table rows, emphasis, backticks — fetcher-class engines return the converted document; a folded single-line doc hides `## ` mid-line, the strip covers it). Every category layout renders its full
   presentation; field-shape tolerance (filesize string|number,
   timedelta variants); the fixed slot anatomy + margin language.
7. **Interface uniformity & surface words** — every empty state on
   EmptyState; every capped list on the package's CapList; panel furniture from
   SettingsCard / SectionLabel / SettingRow; chip/pill ladders (CHIP_OUTLINE 13px clickable pair /
   CHIP_BTN 28px round actions / CHIP_SOLID·CHIP_DANGER solids /
   SEGMENT_* rows); per-mode tool rows speak a VERB PHRASE per mode;
   listing rows on the shared row anatomy.
8. **AI feature** — live-model test (stream, citations, thinking,
   regenerate, copy) + backend review. Each resilience contract gets an
   explicit check: the writer's empty-stream retry; the fence-last
   prompt rule; the settled-run-without-answer failed box; the spawn
   recursion guard; the memory pair; the MCP bridge degradation; the
   print view's off-screen mermaid render (§6 recipe 5); the GOAL LOOP
   (ends on the ledger closing or a stalled run); the ask_user SHAPE
   EQUALITY; the HUMAN-IN-THE-LOOP posture; the recall DUAL INDEX; the
   OVERVIEW accuracy path; the spine FIGURES rule; the cross-session
   badge (PRE-run recall — never badges itself); the WIRE PRODUCER
   check (every yielded tuple in the closed EVENTS set); the client
   live-fold accepts the LATE set; the gallery whitelist mirrors the
   feed; settle-path checks; interrupt semantics THREE-VALUED (died ≠
   interrupted ≠ ok); the continue chain (attach-probe first, 404 → ctx
   replay, seq watermark seeded from the store, the stopped-run continue
   pill); resume keeps the run's OWN mode and revalidates the stored
   outline; dedup keys describe the search AS EXECUTED; reader launch
   parameters ride the QUERY string; subagent rows never duplicate on
   re-open and the digest lists ACTIVE facts only; the STREAM BOUNDARY
   yields pre-encoded BYTES (the lone-surrogate scrub).
9. **A11y** — icon-only buttons labelled, dialogs named + focus-trapped
   (`useDialogFocus` with the open flag as `active`), `alt` on images,
   keyboard reachability (ARIA tablists walk with arrows; Escape
   ownership: a nested dialog in its inert exit window owns the next
   Escape); absolute dropdowns render inside a POSITIONED root; an
   in-panel fallback's escape is a real navigation, never an anchor the
   click-capture can loop.
10. **Prompts & tool instructions (BOTH channels, structure AND
    content)** — STRUCTURE: the spine fragments COMPOSED, never
    hand-copied; round policy lives ONLY in the depth branches of
    `runs/profile.py`; the reply language is a DATA TABLE from catalog
    tag → language name; the search tool exposes the parameters the
    deployment supports + the precision operators + the bang escape
    hatch + the empty-result fallback; per-run material rides the USER
    message's `<run_context>` — per-run blocks in the system prompt
    break the cross-run prefix cache; tool-conditional blocks key off
    the registered `toolset` frozenset. CONTENT (the drift sweep):
    (a) VOCABULARY: every tool name / action / parameter / surface term
    quoted in ANY prompt module (`prompts/*.py`) and in every tool's
    description + INSTRUCTIONS must exist in the CURRENT spec — script
    it; (b) TWO-CHANNEL PARITY: description and INSTRUCTIONS must not
    contradict; (c) WEIGHT: flag the heavyweight spec descriptions +
    INSTRUCTIONS; (d) BYTE-STABILITY: two same-day builds with
    different round budgets / depth grades must produce an IDENTICAL
    system prefix; the per-run blocks (sources base note, delegation,
    the direct lane's clock) ride AFTER every byte-stable block and
    BEFORE the per-run USER context — a per-run block interpolated
    mid-spine cuts every follow-up run's cached prefix at the largest
    stable blocks behind it (the 99% target lives or dies here); (e) STALE DOCTRINE: prompts teaching a RETIRED
    behavior (the pooled one-shot read lane, the removed write-audit
    phase, retired payload keys, the OLD `/zjsearch/*` route names) must
    read as dead — grep the prompt text against the removed feature's
    vocabulary; (f) LANGUAGE RULES: the directive table, the memory
    locale rule, and the honesty notes (`notes.py`) speak the run's UI
    locale; halt notes cover every `halt_reason` value in the closed set
    (i18n keys too).
11. **Knowledge store & the RAG archive lane** — the ONE-ROW-PER-PAGE
    doctrine; the retrieval head-bias contract (the first ~600 chars serve both
    the identity and the recall head, the body keeps 60k); the embedding
    backfill (embed_model IS NULL over source/document kinds); attachment rows join every document surface while IMAGES
    stay out; the attachment bytes sweep on deleteThread/reset;
    projections are upsert-idempotent; stopped/failed runs land the SAME
    projections as done runs.
12. **The tripartite memory** — the `memory` OWN table; FULL CRUD
    sanitized against the advertised shape; the consolidation organ
    writes through the SAME projections; the dedup floor cannot eat a
    DISTINCT fact; site recipes host-bound and browse-lane-only; every
    memory lands in the UI locale; all written kinds survive the read.
13. **Recovery & journal ladder** — every run registers `linger`; the
    journal fails OPEN on every consumer, rebuilds at a generation
    path, TTL + rank sweep enforced on an HOURLY cadence (not once per
    process — a long-lived worker outgrew the TTL and run cap),
    the thread-index carries the run
    ORDINAL; the resume chain probes live host → journal → interrupted
    state; excluded classes stay excluded. Client: the watchdog ceiling
    above every server quiet bound AND the idle clock ARMS AT
    RESPONSE-HEADER TIME; the wait_user stand-down carries a CAP; the
    reattach ladder covers the detach grace; the failed box's 继续
    attach-probes first; the server store's `/health` endpoint drives
    the Library dot — a degraded/unconfigured store must never silently
    fake a real library.
14. **Static-root publishing & the build contract** — after EVERY
    build: the gzip/brotli siblings exist; the dist dedup freed the
    rebuilt copies (rm -rf + cp, no dedup guard); the hashed assets publish under
    `assets/` (the immutable prefix); the results chunk keeps its STABLE
    name; extra root-level CSS chunks resolve as siblings; the build
    stays warning-free with the onwarn filter scoped to node_modules
    authors.
15. **Route-level control flows** — the deliverable flip's priority
    chain and the direct pick's OUTRANK; the paid gate (hold → ask →
    sticky `paid_ok`, children inherit, restart re-asks SAFE);
    `available_categories()` derives from `searx.engines`; every new AI
    route carries the HMAC tk gate — a no-tk POST must 403 safe.
16. **LLM service budgets & caches** — every side-model leg bounded and
    fail-open (rerank pool 4-worker/20s, embeds chunked + LRU + 8s,
    decision images fetched concurrently); the suggestions fan-out runs
    EVERY provider — the single-provider default included — on the pool
    under the timeout budget (never a synchronous inline fetch); the
    ranking cascade and the
    MCP calls ride the ROUND POOL; the run-spend account takes a lock;
    the writer-build bridge is bounded; SDK clients cached per (family,
    base, api_key); an anthropic thinking-retry re-stamps the cache
    tail; jsongate's tiers degrade downward never upward.
17. **Browser-use session** — spec/parser parity per action ONE BY ONE;
    the download ledger's lock/sweep/drain; uploads source from the
    LEDGER ONLY; a multi rejects wait_user up front; a multi-index read
    attributes its LAST section explicitly; the popup net + idempotent
    tab registration; snapshot/annotation pierce open shadow roots;
    `window.stop()` settles every navigation lane; the takeover's wheel
    forwards both axes; wait frames ride the lean quality.
18. **Tool design & progressive disclosure** — the TWO-CHANNEL doctrine;
    MCP tools inline at ≤4, the discovery tool past it; matched schemas
    capped IN THE FEED; discovery handshakes concurrent with a
    PER-SERVER budget; settlement payload keys all consumed and every
    settlement carries the debug contract (`raw`). NAME-FITNESS: every
    tool name is a verb (+ object) naming its dominant facet; an
    ACCEPTED mismatch is recorded in the spec itself; verb consistency
    holds across the surface; GROUND keys keep one meaning across modes.
19. **i18n catalogs** — the scripted sweep (extract both catalogs):
    key parity EXACT, placeholder parity EXACT, dead keys deleted,
    hardcoded literals outside the catalogs flagged, zh punctuation
    full-width, ellipsis `…` never `...`, the interpunct `·`; the
    CASING LADDER by role (controls Capitalized / meta vocabulary
    lowercase / title lines sentences).
20. **Client rendering contract** — the mirror contract (the prompt
    teaches exactly the grammar the chain renders — DESIGN.md §5.1);
    the separator seam (single-dollar inline math OFF); forbidden raw
    HTML degrades VISIBLY; `holdBackTail` applied at the render sites,
    never in the event fold; the writer's single-oversized-block split.
21. **Auth & tenancy (the new surface)** — the `before_request`
    identity bind runs FIRST (prefs reads the bound account); every
    store read/write goes through `current_account()`; background
    executors (driver thread, projection defer queue, tag worker)
    capture the account at submit and restore it via
    `auth.service.run_as` — a new out-of-request executor that forgets
    this writes rows onto the SHARED account (the leak class);
    `PUBLIC_PREFIXES`/`PUBLIC_SUFFIXES` stay the minimal set (an exact
    suffix like `.css` hands auth bypass to ANY route whose id ends that
    way — never a bare extension); `/logout` is POST-only (a top-level
    hidden form); the
    session cookie is HttpOnly + SameSite=Lax + Secure when the base
    URL is https; API keys are stored hashed (never the raw secret) and
    revocation is immediate; the OIDC state/verifier round trip is
    single-use; a failed callback never sets a cookie.
22. **Preferences & the store document** — the harvest hook strips
    preference cookies in oidc mode (the anonymous deployment keeps
    them — one shared row would leak between visitors); `ui_locale`
    resolves the account document → the browser, never
    `ui.default_locale`; PATCH's two grammars (form vs cookie) and the
    REVERSED engine/plugin semantics; the `simple_style` theme cookie
    and session cookies are never harvested; `/api/v1/preferences`'
    payload rides the ONE assembly path (`payload_of`).
23. **The closed surface & the un-migrated endpoint sweep** — grep the
    tree for retired addresses (`/zjsearch/`, `/autocompleter`,
    `/config`, `/metrics`, `/info/`, `/rss.xsl`, `/favicon_proxy`,
    `/healthz`, `/clear_cookies`, `/ask/`, `/search` as an API path) and
    classify each hit: a legitimate CLIENT fallback for an old server, a
    stale script/doc, or dead code. Sweep EVERY caller class: client
    `src/`, `scripts/`, `tools/`, server docstrings, templates'
    `url_for` endpoint names, the mock server, the debug pages, README /
    AGENTS / AUDIT. `scripts/audit.mjs`'s page list and the debug
    router's docstrings are the two repeat offenders.
24. **API security (the `/api/v1` surface)** — every route classified by
    its auth lane (public / authenticated / admin / HMAC token); no route
    relies on the UI to hide it (an API caller is the threat model); the
    token gates validate the HMAC, enforce the TTL and answer 403 without
    a token (a GET route reads `X-ZJ-Token` — never the query string);
    EVERY `/kb` route carries the gate, the health probe included; the
    `/debug/*` QA surface is an opt-in feature flag
    (`zjsearch.feature.debug.enabled`, default OFF), never a
    client-settable preference; state-changing routes are CSRF-safe under
    cookie auth
    (SameSite=Lax, no cross-site form target) while API-key bearer
    requests bypass cookies by design; the session cookie is HttpOnly +
    Secure-on-https; uploads enforce a size/type allowlist and never
    write outside the store's attachment dir (filename traversal /
    injected names); the signed image/favicon proxies reject unsigned and
    cross-host signatures; SQL is parameterized (never string-built); the
    error bodies leak no stack/path/secret; the limiter's before_request
    hook still runs; API keys are stored hashed and shown once; logs
    never carry a raw key or the LLM key. An HMAC token reaches the
    client in page-data — a page that serializes it for a capability the
    caller cannot use is a leak, not a convenience.
25. **REST contract** — nouns in paths, methods as verbs: GET reads
    (safe, cacheable), POST creates/actions, PATCH partial update,
    DELETE removal; 201 + Location on creation where a resource exists,
    ONE documented deletion shape, and ONE error shape across every
    route (`{"error": "…"}` today — change it once, never per-route);
    405 for a wrong method, 404 for an unknown resource, 401 vs 403
    split by credential-vs-permission; list endpoints document their
    pagination (`limit`/`cursor`) and filters; `Cache-Control` explicit
    on every GET (the drawer payloads are no-cache; identity reads are
    private; the API search's json/csv/rss lanes each set theirs — the
    borrowed upstream `/api/v1/config` + `/api/v1/engines` views too);
    an unknown `format=` is a 404, never a silent fallthrough to an
    existing shape; NDJSON streams negotiate via `Accept`, and the
    `format=` lane exists ONLY on the search endpoint; one `/api/v1` prefix, no
    unversioned twin; a renamed resource is a NEW path and the old one
    404s — never the same path with changed semantics.

## 9. Known environment traps

- `pnpm run audit` needs a Chromium browser — the script FALLS BACK to
  the Microsoft Edge app bundles on its own; `CHROME_PATH` still wins
  for anything exotic. Headless Edge/Chrome sometimes DIES mid-run; the
  audit script relaunches it and carries on.
- `manage`-anything re-runs pip; a mirror serving 0-byte wheels fails
  the hash check → start the entrypoint directly (§1) and/or pin `-i` to
  a working index (the CERNET mirror in this environment).
- Template edits need an instance restart (Jinja caches compiled
  templates); python edits too (no reload in this start mode). After
  killing the dev instance the built-in browser can LINGER and hold the
  persistent profile's lock — the engine self-heals (kills the stale
  holder of the exact profile path + retries once).
- **THE DOUBLE-INSTANCE TRAP**: a backgrounded restart that does not
  actually kill the old worker stacks a second granian on the same port
  and every python change "didn't take" while requests round-robin
  between old and new code. Always verify ONE listener.
- `$AAPL` is `%24AAPL` — a mis-encoded test vector once sent the audit
  chasing a non-existent stock-plugin bug. Double-check encodings before
  suspecting the code.
- A rebuild while an instance is RUNNING can serve the new chunk
  TRUNCATED at the old file's byte length — `curl` the chunk and `cmp`
  it against disk; if they differ, RESTART the instance.
- A drawer address 404ing (knowledge) or `/api/v1/kb/*` answering
  `not_found` on the LOCAL instance is usually the settings file, not a
  regression: the kb routes register only when `zjsearch.store.enabled`
  AND zvec imports — `dev-settings.local.yml` must carry the
  `store:` block (the tracked dev-settings.yml does), else the whole
  library lane silently vanishes and the drawer address 404s.
- dev-settings.yml ships PLACEHOLDER keys (the tree is public) — a
  fresh clone has NO working LLM/embedding/MCP endpoint until the real
  keys are pasted locally; "the AI test failed with 401/403" on a new
  machine is the placeholder, not a regression.
- **The anonymous-mode cookie rule**: in `anonymous` mode preferences
  are cookies (the shared account must not carry one visitor's
  settings); in `oidc` mode they are the store document and the
  preference cookies are stripped. A test that flips the mode without
  clearing cookies reads the previous mode's state.
- The OIDC provider round trip needs the deployment's `base_url` to
  match the provider's registered redirect URI exactly; a mismatch
  surfaces as `/?auth=failed` with the provider's error logged under
  `zjsearch_oidc` — read the log before touching the client.
- Windows/WSL specifics (the `pwd` stub, the WSL venv trap, the
  silent-403 recipe) live in AGENTS.md's debugging notes.

## 10. Closing the loop

1. Fix → rebuild (`make themes.zjsearch`) → restart instance (WhiteNoise
   + Jinja caches) → regress the touched area in the browser AND the
   plugin matrix via curl.
2. Lint gates (§2) until clean; pylint must hold 10.00/10 (or a
   documented pre-existing baseline for files not touched this round).
3. Land every durable lesson in AGENTS.md / DESIGN.md (§17 governance)
   — the playbook itself gains nothing: new CHECKS fold into §8 as
   vectors, findings stay in commit history.
4. A visual defect in a SHARED component is fixed in ZJDesign (package
   test + playground + DESIGN.md §7 ledger), then every consumer bumps —
   never a page-local override.
5. Commit in the house style — Conventional Commits (`feat(zjsearch): …`
   not the upstream bracket style); docs separate from code; never
   commit build output; batch and push ONCE per unit of work.

- **Transport convergence status (2026-12)**: the package's
  `useWireStream` now owns the full recovery machinery the host
  `engine/runStream.ts` reimplemented (watchdog with beat-verdict
  acceleration, exponential-backoff re-attach ladder, break-on-status
  for the gone-handle 404, background kick, `hold()` for wait_user
  windows) — contract-tested on the package side. The host adoption is a
  PLANNED per-run refactor, not a mechanical swap: `useAiSearch` drives
  concurrent runs through a Map of seq watermarks and its own
  keepalive/beat wiring, and `useWireStream` is single-run per instance.
  The TRANSPORT PARSER is unified — all three `fetchEventStream` call
  sites (primary open, kick attach, journal replay) read the package's
  `openWireStream`, with error mapping at the `HttpError`/`WireStreamError`
  boundary (`httpStatus` helper).
- **The latest gate locks the SPEC, not the snapshot.** `client/zjsearch`
  is its own pnpm workspace with its own lockfile; `audit-zjdesign.mjs`
  only forces `"@hezhijie0327/zjdesign": "latest"` in package.json — a
  stale `pnpm-lock.yaml` keeps the INSTALL at the old resolved version
  until an explicit `pnpm update @hezhijie0327/zjdesign` runs in
  `client/zjsearch`. After a package release that a client fix depends
  on, refresh the client lockfile in the same round.