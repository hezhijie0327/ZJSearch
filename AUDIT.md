# AUDIT.md — ZJSearch audit playbook

Reusable methodology, full-theme audit. One round:
bootstrap → gates → test matrix → measurements → fixes → regress → docs.

**Playbook holds METHODOLOGY only.** Per-round findings (what broke, what got
fixed, which commit) belong in commit history. Round discovering a NEW durable
check: fold into §8 as vector under matching dimension, delete narrative.
Playbook stays in this repository's scope: family contract (ZJDesign's
DESIGN.md) may be referenced, other repositories' histories may not.

Goal: audit in rounds until a round adds no findings. Every fix re-runs its
area regression AND lint gates; every round lands durable lessons in
AGENTS.md / DESIGN.md (§17 governance) so no mistake gets audited twice.

## 1. Environment bootstrap

```sh
# venv (first time only) + runtime deps; pinned dev tools are optional
./manage pyenv.install
local/py3-win/Scripts/pip install -r requirements.txt   # POSIX: local/py3/bin/pip
```

Dev instance runs ZJSearch entrypoint — NOT `searx.webapp:app` (serves
pristine upstream app, anonymous API surface intact):

```sh
SEARXNG_SETTINGS_PATH=$PWD/client/zjsearch/dev-settings.yml \
ZJSEARCH_AI_KEY='<key from the secret store, never into the repo>' \
  local/py3-win/Scripts/python.exe -m searx.zjsearch.webapp
```

`searx/zjsearch/webapp.py` imports whole upstream bootstrap, clears upstream
url_map (no anonymous SearXNG API surface), declares ZJSearch route surface in
full. `__main__` serves granian on settings' own `server.bind_address` /
`server.port` (default 8888); bare venv without granian → upstream dev runner.
On Windows `manage` wrappers re-run pip every invocation — start entrypoint
directly.

- `.local/settings` overrides: `client/zjsearch/dev-settings.yml` = theme-work
  instance (all search formats, `default_theme: zjsearch`);
  `dev-settings.local.yml` / `real-settings.local.yml` hold real keys
  locally. Never commit a key.
- `ZJSEARCH_AI_KEY` feeds LLM transport (`zjsearch.llm` — endpoint VALIDATES
  bearer token; placeholder `"none"` gets 401). `ZJSEARCH_EMBEDDING_KEY`
  optional: knowledge-base semantic search (drawer + client-side recall
  feeding AI runs).
- One-time browser install for built-in page reader (system Chrome suffices):
  `local/py3-win/Scripts/python.exe -m searx.zjsearch.ai.browser.install`
- WhiteNoise snapshots static dir at boot: publish new root-level assets →
  RESTART or new files 404 (existing files serve stale ETags up to 30 s —
  reload twice before concluding). Jinja caches compiled templates
  (`debug: false`) — template edits need restart too. On Windows running
  instance answers conditional requests with 304 against pre-rebuild ETag —
  restart after every build, always.
- Store (`searx/zjsearch/store/`) = SERVER-side knowledge base (SQLite +
  zvec). Browser-side PGlite engine GONE (2026-12, commit `3e60a6c3`): no
  worker, no WASM/FS bundle, no client boot progress UI. "Knowledge base
  missing" report starts at store health (`/api/v1/kb/health`, drawer library
  dot), never at browser storage inspector.
- `redis`/`valkey` optional; limiter off in dev settings.

### The shutdown/restart trap

`pkill -f "granian searx.webapp"` never matches (pattern not contiguous in
granian's own command line) — "restarts" silently stack second worker on same
port, requests round-robin old and new code. Kill by entrypoint name, verify
ONE listener before concluding anything about server-side changes:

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
cd client/zjsearch && pnpm run lint         # biome + tsc --noEmit + audit-cjk + audit-deps
pnpm run audit                              # Lighthouse gate — home + every result
                                            # presentation + the AI surfaces + no-JS + 404
```

- `lint:deps` (`scripts/audit-deps.py`) = MECHANICAL coupling gate behind §8
  dimension 0: builds both real import graphs, checks every edge against
  declared layer order — server ranks
  `api → runs → tools → agent → {llm, browser, prompts} → core`, client
  `lib → components → features → pages` — plus cycle detection (SCC) and
  `@/`-alias rule. Exit 1 on any HARD finding; WARN-level (undeclared
  features→features lateral edges) print but do not fail. Two sanctioned
  shared surfaces (overlay context, `@hezhijie0327/zjdesign` presentation
  domains) encoded in script; third requires AGENTS.md contract change
  first.
- `package.json` pins **exact** `@hezhijie0327/zjdesign` (never `"latest"`),
  commits matching `pnpm-lock.yaml` — bump via
  `pnpm install @hezhijie0327/zjdesign@<exact> --save-exact` in
  `client/zjsearch`, spec and lockfile snapshot move together.
- Lighthouse gate page list lives in `scripts/audit.mjs` (`SEARCH_PATHS`,
  `THREAD_PATH`, `PATHS`); must track ROUTE SURFACE: thread `/thread/<id>`,
  debug stage `/debug/thread`, drawers `/knowledge` · `/preferences` ·
  `/stats` — retired `/zjsearch/*` address in gate audits a 404, reports
  KNOWN-RED forever.
- Gate carries page-level KNOWN-RED mechanism: documented standing load
  failure reports loudly with AUDIT.md pointer instead of failing run — page
  leaves that map by being FIXED, never by being quiet.
- ZJSearch client = pnpm workspace (`pnpm-lock.yaml` + `packageManager`);
  `pnpm install --frozen-lockfile` only install path in scripts. Upstream
  simple theme stays on npm — never mix the two lockfiles.

Python (only when `searx/` changed; exact manage-pinned options, Windows
variants in AGENTS.md):

```sh
local/py3-win/Scripts/python.exe -m black --check --target-version py311 --line-length 120 \
  --skip-string-normalization --exclude "(searx/static|searx/languages.py)" \
  --include 'searxng.msg|\.pyi?$' <changed .py files>
local/py3-win/Scripts/python.exe -m pylint --rcfile .pylintrc --ignore-paths=searx/engines <changed .py files>
```

Theme python packages (`searx/zjsearch/`, `searx/plugins/stock_quote.py`)
carry family SPDX header (`Apache-2.0 WITH Commons-Clause-1.0`); upstream
files keep theirs.

## 3. Dependency updates (every audit round)

pnpm — `pnpm outdated` lists what moved; apply in-range updates via

```sh
cd client/zjsearch && pnpm outdated
pnpm update                                  # in-range updates, refreshes pnpm-lock.yaml
pnpm add -D @biomejs/biome@<new pin>         # for exactly-pinned dev deps
pnpm install @hezhijie0327/zjdesign@<exact> --save-exact # pin exact package.json version + lockfile
```

- HOLD major jumps for separate decision — never ride a major through
  unrelated audit (typescript Go-based rewrite left unadopted this way; read
  release notes, adopt deliberately, full matrix re-run).
- After updating: `pnpm run lint` + `make themes.zjsearch`, RESTART (new
  hashes), regress surfaces exercising moved packages — AI overview
  (react-markdown / remark-* / katex / mermaid / lucide-react),
  knowledge-base + preferences drawers, grid page (ol), streamed boot (vite
  output shape feeds static-root publishing contract).
- ZJDesign bump = CONSUMER change: walk package playground (`cd ../ZJDesign
  && pnpm dev`, :5199) or ZJSearch debug stage for components the round
  touches — visual regression in shared component is OUR regression too.

python — AI SDK transports live in requirements.txt as exact pins; bump only
when index ahead, then reinstall, restart, re-run live AI test (only
consumers: SDK factories in `searx/zjsearch/ai/llm/sdk/`). Other own pins
(bm25s = reranker plugin, mcp = tool-server bridge,
`markitdown[pdf,docx,pptx,xlsx]` = ONE document converter behind
`core/convert` — attachments, native PDF reads, reader HTML pass all ride it,
`camoucat[geoip]` = render engine) follow same rule, each with area
regression: §4 plugin matrix for bm25s, one real MCP tool call for mcp, one
FILE-attachment upload (a docx — conversion receipt must land a 资料 row) for
markitdown, one browser open+read for camoucat.

```sh
local/py3-win/Scripts/pip index versions openai
local/py3-win/Scripts/pip index versions anthropic
local/py3-win/Scripts/pip index versions google-genai
local/py3-win/Scripts/pip index versions bm25s
local/py3-win/Scripts/pip index versions mcp
local/py3-win/Scripts/pip index versions markitdown
local/py3-win/Scripts/pip index versions camoucat
```

- Rest of requirements.txt is upstream-owned: check for awareness, update
  only with upstream reason (an upstream commit needing it) — keeps rebases
  conflict-free.

## 4. Functional test matrix

Offline fixtures first (deterministic, no network): queries with `zjaudit`
token hit `searx/engines/zjsearch_fixtures.py` — token list in module
(`zjaudit general`, `zjaudit images`, `zjaudit videos`, `zjaudit music`,
`zjaudit files`, `zjaudit science`, `zjaudit packages`, `zjaudit apps`);
`&categories=` forces single-category layout. Append cache-buster
(`&r=Date.now()`) when re-testing after rebuild.

### 4.1 Search & result presentations

| Surface | Query / URL | Expect |
|---|---|---|
| Direct URL boot | `/search?q=test` (no homepage hop) | React mounts, results render |
| AI boot skeleton | `/search?q=…&ai=1` (strip scripts on early chunk for static leg) | skeleton renders TAKEOVER shape (real-query title, open research box, sources rail) — never classic tabs/filters/card bars; AI POST fires without waiting for payload swap |
| POST-mode AI Search | preferences → HTTP 方法 = POST, then hero AI search | hidden-form POST navigates (type `navigate`, url `/search` bare), takeover boots (payload `globals.ai_mode`, no query string needed), run streams; follow-up appends in-place; classic POST search (`/search`, results render) = sibling regression |
| SPA search (homepage) | submit from ask-card | leaves hero IMMEDIATELY (pending skeleton), results swap when engines settle; page never sits on homepage or shows a ghost of it |
| SPA re-search (results) | new query from results header | pending skeleton with NEW query — never previous query's results/input text |
| Race | submit query B while A streams | B wins; A's late payload dropped (seq guard) |
| Back/forward | back from search B to A | content matches URL (pending skeleton → A's results), never a foreign page |
| Zero results | `zzxxqq11223344 +notpresentwordxyz` (`+` = `%2B`) | engines panel open, NO pager, Sorry state |
| Themes | `simple_style=light/dark/black` cookie | palette flips, skeleton included |
| Mobile 390×844 — general | `/search?q=...` | brand hidden (<30rem), category tabs wrap to two rows, filter row swipes, NO horizontal pan (scrollWidth == 390), result cards keep fixed slot anatomy |
| Mobile — grids | images / videos / files URLs | masonry tiles flow 2-up-ish by container query; videos drop to ONE column under `@[24rem]`, files keep two compact columns; no pan |
| Mobile — AI takeover | `?...&ai=1` | timeline + task card + answer + follow-up composer all fit; no pan |
| Mobile — knowledge drawer | header button | FULL-WIDTH sheet (w==390), opaque `bg-bg` ground; judge by DOM geometry — IAB screenshot pipeline serves stale frames here routinely (§6) |
| Mobile — AI Overview | `?...&ai_overview=1` | card auto-opens at 16px margins, citations + run footer render |
| Wide | 1920 / centered-mode toggle | container-query grids re-step |
| All result layouts | `zjaudit` fixture kinds | each presentation renders in full (infobox rail, suggestions, image masonry, video/music/apps grids, torrent grid, science papers, package cards) |
| Infinite scroll | fixture query with pager | page 2 appends under same query; query change mid-flight never pastes page 2 into new list |
| Bangs | `!imdb`, `!movies`, `!!w` | engine bang → `none` category + presentation category derived; external bang redirects off-site (full page load correct) |

### 4.2 Auth & accounts (oidc mode; the sealed route surface)

Two deployment modes: `zjsearch.auth.mode` = `anonymous` (today's default —
one shared public account, cookies carry preferences) or `oidc` (session
cookie + `Authorization: Bearer zjsk_…` API keys, FULL capability). Mirror
every check in BOTH modes.

| Surface | Action | Expect |
|---|---|---|
| Anonymous baseline | boot `/` and any page | no dialog, no sign-out entry; `/api/v1/me` answers shared account; preferences ride cookies |
| Sealed API | `curl /autocompleter`, `/config`, `/metrics`, `/healthz`, `/info/…`, `/rss.xsl`, `/clear_cookies`, `/favicon_proxy`, `/zjsearch/*` | 404 — upstream url_map cleared; only `/api/v1/*` and declared pages exist |
| Unauthenticated page | `/` or deep page in oidc mode | non-`/` pages 302 to `/?auth=required`; home shell boots, sign-in dialog appears |
| Unauthenticated API | `curl /api/v1/me`, `/api/v1/kb/*`, `/api/v1/runs` in oidc mode | 401 JSON `{"error": "authentication required"}` (HMAC-gated run routes answer 403 without a token) |
| Sign-in dialog | oidc mode, unauthenticated | undismissable pinned note: no X, no backdrop dismissal, no Escape; SSO pill links `/login/start`; dialog focus-trapped, named |
| Login round trip | `/login/start` → provider → `/login/callback` | signed state + verifier; callback sets session cookie, display name; rejected code/state lands `/?auth=failed`, dialog shows failed line |
| Logout | `POST /logout` (client posts hidden form) | session cookie dropped, dialog returns next gated page; GET answers 405 (SameSite=Lax still sends cookie on top-level GET — GET logout is CSRF-able by link) |
| Identity | `GET /api/v1/me` | account, display, mode, admin flag — admin-only UI entries gate on it |
| API keys | `GET/POST /api/v1/keys`, `DELETE /api/v1/keys/<id>` | create returns key ONCE; list shows label/created/revoked; revoked key answers 401; `Bearer zjsk_…` request carries FULL capability |
| Admin accounts | `GET /api/v1/accounts`, `DELETE /api/v1/accounts/<account>` | list every account's footprint (shared anonymous row included); delete drops that account's rows, index docs, attachment files; non-admin gets 403 |
| Admin stats reset | `DELETE /api/v1/stats` | re-initializes metric storages (configured keys survive — bare clear() would make next search raise), clears recorded errors; non-admin 403 |
| Admin entry visibility | `/stats` as admin | reset lever renders — `globals.auth.admin` must be SERIALIZED into page-data (client gates on it); missing key silently hides every admin affordance |
| Tenancy | two accounts, one thread each | each `/api/v1/kb/*` answer scoped to caller; no cross-account row, source, memory or attachment visible |
| Account centre | header avatar → me drawer | identity banner + role badge; storage tiles; usage strip; API keys (oidc); admin list (admin only); every delete confirms; first paint is ghost, never blank pane or false empty state |

### 4.3 Preferences & stats drawers (store-backed)

`/preferences` and `/stats` are CLIENT routes: visiting the address boots
home shell, client opens drawer from pathname (payload = `/api/v1` twin —
`payload_of` renders upstream view once, lifts its `#page-data` out, so JSON
and retired HTML shell share one assembly path).

| Surface | Query / URL | Expect |
|---|---|---|
| Preferences drawer | `/preferences` direct + header entry | drawer opens with payload; autosave toast; failed save shows red toast, next change re-fires |
| Preferences API | `GET /api/v1/preferences` | catalogue + account document + resolved `ui_locale`; `Cache-Control: no-cache` |
| Preferences PATCH | cookie grammar (`{"language": "…"}`) AND form grammar (`engine_<name>__<cat>`, `plugin_<id>`, `category_*`) | both accepted; absent booleans false; **`engine_*`/`plugin_*` are REVERSED — a posted key marks it disabled**, every omitted key re-enabled |
| Preferences DELETE | `DELETE /api/v1/preferences` | account document cleared; `ui_locale` falls back to Accept-Language |
| UI language | PATCH `ui_locale` | en/zh-CN only (422 otherwise); UI flips live, survives reload; `ui.default_locale` never consulted |
| Stats drawer | `/stats` direct + header entry | tables render; admin reset visible only to admin; reset clears tables |
| Stats engine detail | row's engine link INSIDE drawer | detail view (`?engine=` view) opens — panel fetch must keep address QUERY, not only pathname |
| Drawer address release | open `/knowledge` by URL, close with Escape / backdrop / X | drawer closes AND address bar returns to `/` (replaceState) — close path skipping `releasePanel` strands drawer URL |
| Stats API | `GET /api/v1/stats` | statistics payload as JSON; `DELETE` gated as §4.2 |

### 4.4 Knowledge base (server store)

Knowledge base = SERVER store (`searx/zjsearch/store/`, SQLite + zvec) — no
browser database, no worker, no client boot progress/retry surface. Drawer =
ONE shell.

| Surface | Query / URL | Expect |
|---|---|---|
| Drawer entry | header drawer icon | opens `/knowledge`; kind tabs (研究 / 资料 / 记忆 / 模板 / 账户) -- tag GRAPH is VIEW over reading kinds (tag chip in inspector opens it), not a tab |
| Listings | each tab | every row on shared row anatomy; every empty state on package EmptyState; every loading face on BootRowsCard (never lone spinner/ellipsis); every delete confirms |
| Search | drawer search box | filters its tab; hybrid search across kinds answers |
| Store health | `GET /api/v1/kb/health` with `X-ZJ-Token` | `{ready: true}` on configured store; route HMAC-gated like siblings (GET carries no body — token rides header; absent/bad → 403); degraded store answers fixed `detail` line (never raw exception: it carries db path) |
| List/query | `POST /api/v1/kb/query` | paginated rows per kind |
| Search/recall | `POST /api/v1/kb/search`, `/api/v1/kb/recall` | recall joins embed/rerank lanes; zero-hit answer = real empty state |
| Ingest | `POST /api/v1/kb/ingest` | run/reading/memory projections upsert-idempotent; stopped/failed run lands SAME projections as done run |
| Delete | `DELETE /api/v1/kb/items`, `DELETE /api/v1/kb` | item delete drops row + index doc; whole-library reset drops rows, index docs, attachment bytes |
| Tag graph | 图谱 tab | graph renders same tags rows carry; empty graph = real empty state |
| Memory | 记忆 tab | memory table CRUD, all sanitized against advertised shape; save appears WITHOUT reload |
| No PGlite residue | inspect built bundle + browser storage | no worker/WASM/FS artifact, no `pg_` storage; old boot-progress UI must not render |

### 4.5 AI surfaces

| Surface | Query / URL | Expect |
|---|---|---|
| AI Overview | results page → AI Overview trigger | stream, thinking fold, [n] chips, show more, regen, copy |
| AI Overview deep link | `?q=zjaudit+general&ai_overview=1` (mock or live) | card auto-opens WITHOUT interaction — Lighthouse gate's overview page |
| AI Search takeover | `?q=searxng&ai=1` (live model) / `?q=zjaudit+general&ai=1` (audit mock) | research timeline (think → intent → parallel call rows incl. page read: row char count, reading pane, read-in-full badge), cited synthesis with inline gallery strip, related, own source rail; follow-ups continue [n] numbering. Research box OPEN through research phase, FOLDS when writer takes over (explicit user toggle wins); follow-up box unlocks on `settle` (never trailing related/memory); audited timeline must show NO error row (§7 tripwire) |
| AI browser session | debug stage (`/debug/thread` → 浏览器登录协作 scenario) | ALL rows settle; open renders location line + interactive-element outline (e1/e2/e3 chips); wait_user AUTO-OPENS takeover, window-end frame retires countdown; below lg fixed bottom bar opens same takeover; screenshot row renders its shot; replaying stored thread NEVER shows live card nor auto-opens (resume nulls `browser`) |
| AI browser live | `browse open` run (live model) | settlement mints [n] source writer cites; settlement's `img` never reaches evt log |
| AI 引导/干预 | debug stage → 引导 scenario (drained/preempt/discarded three states), then LIVE | Enter queues steer (pending chip → next boundary injects it); Shift+Enter / ⚡ preempts (in-flight turn cancels, run CONTINUES steered); steer typed after write phase opened flips chip to 未送达 |
| AI 子代理 | debug stage → 子代理 scenario, then LIVE deep + depth rung | delegation row, folded sub row, re-open must NOT duplicate it; sub row folds to one line, opens mini-timeline; digest arrives as delegation row's receipt; promoted facts land in findings card; batch cap's last delegation refuses with merge-nudge. Run settling with child batch in flight leaves ZERO spinning rows |
| AI 浏览器多会话 | delegating run whose subagents drive browse | rail card grows TAB STRIP; ACTIVE tab streams, background tabs freeze on last frame; takeover = LEAD tab's surface only (input endpoint 422s non-lead sessions); finished subagent's tab disappears; single-session run renders pre-strip card |
| AI clarify / ask_user | ambiguous query (live), or mock's clarify fixture | clarify modal with question form (提交 / 跳过); answering seeds clarify step at timeline head; mid-research ask_user renders as call row + same modal |
| AI memory | any researched run (live model) | stored facts ride run's `<memory>` block; memory save renders memory row AFTER settle; extractor saves appear in drawer 记忆 tab WITHOUT reload |
| Thread page | `/thread/<id>` direct boot + REFRESH | run replays with timeline; refresh must NEVER flash 找不到该会话 (resume awaits store fallback, not just per-tab mirror) |
| Print view | 📄 on settled run, in EVERY theme (light/dark/black) | print sheet mounts visible immediately; light on pure white in all themes; live page never re-renders; saved filename mirrors MD export (§6 recipe 5) |
| MD thread export | copy-as-Markdown action on run actions row | valid markdown document for answer/report: sources at foot, gallery placeholders NEVER appear (each becomes its images' markdown figures); NO file download |
| AI failure UX (overview) | point `zjsearch.llm.base_url` at dead port | 502 body reason readable under card failed label |
| AI failure UX (search) | settled run with NO answer | failed box with reason + retry + classic fallback — researched-then-empty run must NEVER settle as silent nothing (stopped runs exempt) |
| Stop → store | stop run mid-research, then open drawer 研究 tab | thread_head + run row landed (run meta carries stopped flag) |
| Attachment upload — file | hero paperclip: .docx, then a question | run timeline shows attachment; AFTER settle 资料 tab gains 「全文」 row titled with filename; follow-up in SAME thread inherits file |
| Attachment upload — image | .png/.jpg via paperclip | image compresses client-side, rides FIRST turn as vision part; NOT in 资料, does NOT inherit |
| Deliverable flip | deep/balanced run: pick 报告 mid-run | picker lights TOC + DocumentView at write boundary; 直接回答 withdraws pending flip (mode folds BACK to birth tier); settled record keeps card as FORMAT RECORD |
| Paid-engine gate | api_key engine disabled-by-default; ask model for it by NAME | search settles as approval (待用户确认 row), run parks `awaiting`; confirming re-runs with `paid_ok`, whole run stays approved; restart re-asks |
| Pasted brief | paste multi-KB brief into follow-up composer | pane auto-grows then internal-scrolls; Shift+Enter = newline idle / PREEMPT steer streaming; run title clamps at THREE lines; tab title caps at first line / 80 chars |
| Debug stage | `/debug/thread` → every scenario | QA routes opt-in (`zjsearch.feature.debug.enabled: true` in deployment settings — default OFF, client-settable theme preference alone is not a fence); every scenario settles through REAL fold via real section renderer; `/debug/overview` and `/debug/spend` answer their payloads (latter = process-wide spend readout) |
| HMAC gates | POST run route WITHOUT `tk` | 403 safe; every AI route carries token gate |

### 4.6 Shell, documents & error faces

| Surface | Query / URL | Expect |
|---|---|---|
| Boot skeleton | every shape: classic / ai / thread / doc / hero / note | static skeleton mirrors LOADED page (geometry in boot.css's `.zjs-boot*`); three-way swap never shifts; server paints user palette with zero JS |
| Drawer addresses | `/preferences`, `/stats` direct | home + drawer; address bar keeps drawer URL until close, then hands `/` back, no refetch |
| Documents | `/robots.txt`, `/manifest.json`, `/opensearch.xml`, `/favicon.ico`, `/sw.js` | served; RSS alternate link points at API endpoint |
| Favicon API | `GET /api/v1/favicon` (signed bytes), `POST /api/v1/favicon` (mint) | valid signature serves; bad signature fails safe |
| Image proxy | `/api/v1/image?...` | signed bytes; `image_proxy: false` passes raw URLs |
| 404 | `/nonexistent` | canonical notice (EmptyState/NotFound family, no top nav) |
| No-JS | noscript block | readable results notice, no blank/script-dependent text |
| RSS | `/api/v1/search?q=…&format=rss` | valid feed; `/search?format=rss` does NOT serve page (UI address answers UI shape only) |
| PWA | install prompt / `sw.js` | service worker registers; manifest icons resolve |

### 4.7 Plugin answers (server-side; test via curl §7, not the browser)

| Query | Expected answer `kind` |
|---|---|
| `md5 hello` / `sha256 abc` | hash |
| `time tokyo` AND `time in tokyo` | time (filler word regression) |
| `random string` / `random int` | value (+swatch) |
| `min 2 8` / `max 1 5 3` / `avg 4 6` | stats |
| `1 lb to oz`, `usd to cny` | unit_conversion (upstream symbol table has no `kg` — mass pairs spell `lb`/`oz`/`g`) |
| `5 usd to eur in gbp` | unit_conversion → **usd→eur**, never usd→gbp |
| `$AAPL` (=`%24AAPL`), `AAPL stock` | stock (mind URL encoding!) |
| `user-agent`, `ip` | self |
| `python site:docs.python.org` | only that domain survives |
| `test -wikipedia.org` | **zero** wikipedia hits (-domain promotion) |
| `"finite state machine"` | exact phrase |

Result-ordering plugin (curl, not browser):

| Check | Expect |
|---|---|
| `python tutorial` vs same + `&disabled_plugins=bm25_reranker` | both 200 with results; enabled run rewrites `positions` (order may differ; zero-signal query → engine order STANDS) |

## 5. Visual approval (the design-contract gate)

Every user-reachable surface is VISUALLY APPROVED before round closes.
Contract: ZJDesign's DESIGN.md (tokens, fragments, paper language, page
frame, motion scale); this section = approval procedure, not second design.

### 5.1 The ZJDesign adoption rule

Package `@hezhijie0327/zjdesign` = ONE home of family visual language.
ZJSearch change inventing a visual block MUST compose package pieces or
promote block into package IN THE SAME CHANGE — then update package DESIGN.md
§7 ledger, playground demo, tests:

- components/atoms/elements/layout/brand/paper: import from package, never
  re-implement (`Modal`, `Drawer`, `EmptyState`, `SettingsCard`/`SectionLabel`/
  `SettingRow`, `Segmented`, `Statistic`, `SettingsCard`, `Tape`, `Wordmark`,
  `FRAME`, `CHIP*`, `SCROLLBAR_NONE`, `META_ROW`, `ICON_BTN`).
- AI presentation domain = `@hezhijie0327/zjdesign/ai` (overview card,
  `MarkdownAnswer`, `ThinkScroll`, run footer, galleries, attachment
  lightbox, halt labels, deck/report views) — second implementation in
  `features/ai` is the bug the domain exists to prevent.
- page-PRIVATE composition stays in page (DESIGN.md §12 placement doctrine);
  visual block a SECOND surface could consume = package material, not page
  material.
- promotion gate (package side): playground demo + three-tier visual check
  (light/dark/black) + vitest test when behavior-bearing, then version bump +
  `pnpm update @hezhijie0327/zjdesign` in every consumer.
- change promoting a component also removes page-local copy — no dual
  maintenance window.

### 5.2 Per-surface checklist (every surface, every round)

Judge on DOM geometry + computed styles, never eye alone (§6 traps):

- **Palette** — light / dark / black: surfaces, ink tiers (≥4.5:1 on surface
  text sits on), accent-strong as FILL only, `accent-contrast` on fills
  incl. hover states.
- **Responsive ladder** — 390 / 1024 / 1920: no horizontal pan
  (`scrollWidth == viewport`), no dropped control without equivalent
  disclosure, page frame + content measure hold (chrome on
  `--frame-measure`, body in 80rem column), container-query grids re-step by
  own container.
- **States** — loading (ghost mirroring REAL geometry, never lone
  spinner/ellipsis), empty (EmptyState family: icon disc + heading + one
  line + ONE action), error (failed-box language + real recovery action),
  full (longest realistic content does not break slot).
- **Motion** — every conditional render animates in/out or is documented
  instant swap; disclosures carry `aria-expanded` + rotating chevron;
  `prefers-reduced-motion` respected; settled page carries ZERO looping
  animations.
- **A11y** — icon-only buttons labelled, dialogs named + focus-trapped
  (`useDialogFocus` with open flag as `active`), `alt` on images, ARIA
  tablists walk with arrows, Escape ownership per dialog.
- **Typography/rhythm** — fixed slot anatomy for result cards + grid tiles,
  family margin language (`mt-1` / `mt-1.5` / `mt-2`), golden-ratio type
  ladder; no hand-typed one-off sizes where token exists.
- **Icon language** — same concept = same icon; X = dismiss only; failed
  rows wear alert family.
- **Copy** — zh-CN full-width punctuation (，。：；？！), `…` never `...`,
  interpunct `·`; no hardcoded literals outside catalogs (i18n sweep §8
  dimension 19).

### 5.3 Surfaces requiring approval this round (new since the last audit)

These shipped WITHOUT visual-approval round, must be walked explicitly (both
auth modes where applicable):

| Surface | Where | What to approve |
|---|---|---|
| Sign-in dialog | `features/auth/AuthGate.tsx` (package `SignInDialog`) | pinned-note dress (Wordmark, tape CENTERED via tape's own `center` composition -- never caller translate on top), amber-gold FILL pill (`bg-accent-strong` + `accent-contrast`, never `bg-accent`), plain "Sign in" label, failed line, undismissable posture, mobile 390 |
| Credential sign-in | package `PasswordSignInDialog` (ZJDesign playground's `#/feedback/signIn`) | same note shell hosting username/password pair, label/`htmlFor` association, busy lock on submit, opt-in dismissal (X / backdrop / Escape) |
| Account centre | me drawer (`MePage` + `features/knowledge/AccountView.tsx`) | identity banner + role badge, storage tiles, usage strip (token spend separated from footprint), API keys card, admin account list, every confirm/empty/loading state |
| Statistics drawer | `pages/StatsPage.tsx` | tables' row anatomy, error tables, admin reset lever, empty/loading faces |
| Template manager | `pages/TemplateManager.tsx` | list/detail layout, create/edit/delete affordances, empty state |
| Knowledge drawer | `features/knowledge/*` | kind tabs, row anatomy, inspector reading pane, memory surface, tag graph, management panel |
| Preferences tabs | `pages/preferences/tabs/*` | general/UI/engines/plugins/about panels, instance parts, autosave toast |
| Auth-failure face | `/?auth=failed` | dialog failed state reads as real error, not dead retry |

An approval = screenshot set (light + dark at 390 and 1280, plus black theme
for surface key state) attached to round review; defect found here is fixed
in SAME round.

### 5.4 The approval walkthrough

1. Start instance (§1) with real settings (or audit settings for
   deterministic data), rebuild first (§2), restart.
2. Per surface: open, capture light/dark/black at 390 and 1280, force
   loading state (throttle or cold chunk), empty state (fixture query /
   empty account), error state (dead LLM for AI surfaces, failed login for
   auth).
3. Check DOM truths of §5.2 (contrast via computed colors, geometry via
   getBoundingClientRect, no looping animations via `document.getAnimations()`).
4. Fix → rebuild → restart → re-walk touched surface only.
5. Shared-component defect goes to ZJDesign (DESIGN.md §7 ledger + playground
   demo + test), then consumer bump — never local override.

## 6. Browser measurement recipes (browser-use)

In-app browser failure modes fake product bugs. Probe
BEFORE concluding anything:

1. **Jammed compositor** (rAF starvation): transitions snap, rAF-driven opens
   never fire, timers clamp, screenshots serve stale frames. Probe:
   `await Promise.race([new Promise(r => requestAnimationFrame(r)),
   new Promise(r => setTimeout(() => r("JAMMED"), 1500))])`. Jammed → close
   tab, open fresh one, re-measure. **Measurements taken in a jam are
   void**.
2. **Stale screenshot frames**: DOM can be correct while capture lags.
   Verify state via DOM (`aria-expanded`, computed `gridTemplateRows`,
   `getBoundingClientRect().height`); screenshots only for final visual
   confirmation. Nudge with `scrollBy(0, 1)` + wait before capturing.
   Repeated capture timeouts = jammed backend — close and reopen tab.
3. **Smooth scrolling silently disabled**: webview drops EVERY native smooth
   scroll — `scrollIntoView({behavior:"smooth"})`,
   `window.scrollTo({behavior:"smooth"})`, CSS `scroll-behavior:smooth` all
   no-op while instant scrolling, CSS transitions and rAF stay healthy.
   Theme's own `animateScroll` tween (`@hezhijie0327/zjdesign/hooks`) exists
   because of it — never call a "broken" animation until this probe is
   clean.
4. **Dead locators / dead keyboard injection**: Playwright locator clicks
   time out while `elementsFromPoint` shows target on top → fall back to CUA
   coordinates; synthetic keydown never reaches page → CUA `type`/`keypress`
   carries real input events. Long multi-step browser cells also jam
   pipeline — split verification into one-action cells with fresh-tab
   recovery.
5. **The print dialog cannot be automated**: verify print view by no-op
   patching `window.print` BEFORE clicking 📄, then inspecting
   `#zjs-print-view-root` and — for colors — setting tokens to `initial` on
   `<html>` with `html.style.transition = "none"` FIRST. `afterprint` only
   detaches listener -- teardown happens on close control / Escape / unmount;
   drive those, assert `body.zjs-print-view` removed.
6. **Phantom "still loading"**: ask the page, not the eye —
   `document.getAnimations().filter(a => a.playState === "running")` names
   the exact animation still running. Permanently-running CSS animation can
   also stall screenshot pipelines waiting for paint idle.
7. **The store is server-side now**: "nothing persisted" report triaged at
   `/api/v1/kb/health` + server store directory, never in browser
   IndexedDB/localStorage.

Animation measurement (reusable sampler — attach BEFORE the action):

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

Healthy 300 ms Collapse shows first≈146 → min 0 (or reverse), 2+ events.
Judge disclosure state by `aria-expanded` + panel height, never by eye.

Streamed pages: never trust `goto` (late chunk can exceed navigation
timeouts) — poll `document.querySelector("#app")` innerText for
`/Found \d+ results|找到 \d+ 条/` at 1.5–2 s intervals.

CSS transition FROZEN at start value (computed `grid-template-rows: 0px`
while inline style says `1fr`) = the JAM, not theme bug: trust DOM truth —
Collapse's 120 ms timeout fallback already committed end state; only paint
missing.

## 7. Server-side inspection (answers & contracts)

Plugin/answer testing bypasses browser — answer is fully formed in
page-data:

```sh
curl -s -m 60 "http://127.0.0.1:8888/search?q=<urlencoded>" | python -c "
import sys, json, re
html = sys.stdin.read()
m = re.search(r'<script id=\"page-data\" type=\"application/json\">(.*?)</script>', html, re.DOTALL)
data = json.loads(m.group(1))
print(json.dumps(data.get('answers') or [], ensure_ascii=False)[:400])
print('results:', len(data.get('results') or []))"
```

Watch for multiple `#page-data` blocks (stream-recovery path — client
prefers LAST parseable one). Contract sync checks: walk
`searx/templates/zjsearch/data/macros.html` vs
`client/zjsearch/src/lib/types.ts` field-by-field per result template and
answer kind; check every serialized key has consumer.

### 7.1 The route surface (the sealed contract)

`/search` = UI address (streamed page shell); API = `/api/v1/search`
(`format=json|csv|rss`). Deployment-served routes are declared in
`searx/zjsearch/webapp.py` + package `install()` functions; anything else =
404 BY DESIGN (upstream url_map cleared). Request "should work" but 404s →
inspect url_map first:

```sh
curl -s http://127.0.0.1:8888/api/v1/search?q=test\&format=json | head -c 400
```

### 7.2 The AI wire regression

Fastest full-stack check of both AI endpoints — event ALPHABET is CLOSED
server-side, so malformed producer crashes loudly instead of shipping silent
drift. Extract per-capability HMAC token from page-data globals, replay
NDJSON, CHECK THE EVENT ORDER:

```sh
TOKEN=$(curl -s 'http://127.0.0.1:8888/search?q=audit' | python -c "
import sys, re, json
html = sys.stdin.read()
m = re.search(r'<script id=\"page-data\" type=\"application/json\">(.*?)</script>', html, re.DOTALL)
print(json.loads(m.group(1))['globals']['ai_search']['tk'])")
curl -s -X POST 'http://127.0.0.1:8888/api/v1/runs' -H 'Content-Type: application/json' \
  -d "{\"q\":\"<question>\",\"tk\":\"$TOKEN\",\"mode\":\"balanced\",\"lang\":\"zh-CN\"}"
```

- Closed alphabet + EVENTS set live in CORE leaf `core/wire_format.py`
  (`agent.wire` re-exports) — unknown event raises server-side.
- Research run shape: `open` (kind research, round N) → `think`/`say` deltas
  carrying THAT entry id → `calls` (batch) → one `call` settlement per tool
  → `close` → next round … → `open` (kind write) → `answer` deltas →
  `settle` `{status: done|awaiting|error, finish,
  usage, model, halt}`. `tasks`/`findings`/`plan` snapshots and `sources`
  ([n] registry) ride along as authoritative state — client never
  reconstructs anything.
- AFTER `settle` only `title` / `related` / `memory` / `tags` / `usage` may
  trail (late set — follow-up box unlocks on settle, not on them; client
  LATE_KINDS gate is authority).
- `ask` = clarify gate AND mid-research ask_user (same schema); ask branch
  emits tool's call row BEFORE ask event.
- Greeting-style run skips research: `open` (kind write) → `answer` deltas
  → `settle`.
- Overview endpoint streams SAME event set (token `globals.ai_overview.tk`);
  `think` markers and tail meta sentinel its card renders are synthesized
  CLIENT-side.
- Stream dying before first content event answers plain-text 502 (route
  primes stream before responding).
- **THE MOCK MUST TRACK THE TOOL VOCABULARY** (`scripts/ai-mock.mjs`): tool
  surface renames (web_search→search_web, web_browser→browse,
  calculator→calculate, task_write→update_plan, learnings→record_findings)
  leave a stale mock speaking dead names — every audited AI page folds error
  rows while Lighthouse gate stays green. THE REPLAY'S ERROR-ROW COUNT IS
  THE TRIPWIRE: `zjaudit general&ai=1` replay must settle with ZERO error
  rows. Manual wire replay boot alone:
  `node -e "import('./scripts/ai-mock.mjs').then(m => m.startAiMock())"`
  from `client/zjsearch`.
- Audit instance variant (:8907 + `zjaudit` queries + mock transport on
  :8909) replays SAME checks with zero model variance, milliseconds
  latency — use when failure is in SERVER plumbing, not the model.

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

404 on a route the source declares = entrypoint in use is NOT the hijacked
one (check process command line); 401/403 in oidc mode = credential lane,
not route.

## 8. Code audit dimensions (the sweep)

Dispatch parallel read-only Explore agents (client / server) with layer rules
and shared-token inventory from AGENTS.md, covering:

0. **Structure/naming/reuse** — duplicated JSX blocks, hand-typed tokens
   (CHIP/PILL/SEGMENT_*/BODY_ROW), reinvented hostname/date/number formatting,
   dead exports (grep-verify each claim), layer inversions. Layer inversions
   and import cycles: MECHANICAL — `pnpm run lint:deps`
   (`scripts/audit-deps.py`) checks both import graphs against declared
   contract every lint round; Explore sweep covers only what script cannot
   see (naming, duplication, dead exports). Placement doctrine (DESIGN.md
   §12): `components/` CROSS-PAGE only; features own real domains; lib
   modules lowercase topics; zero default exports. REUSE-FIRST: new
   list-shaped tool bodies compose package shared furniture
   (`@hezhijie0327/zjdesign` CapList, BodyRow, DirectoryGrid -- ONLY copy, no
   local duplicate), never re-typed grounds — run orphan-export scan and
   legacy-compat sweep each round (stored-legacy unions die with their era).
1. **Performance** — bundle sizes, eager graph, lazy boundaries, memo on hot
   trees (results during AI streaming).
2. **Animation completeness** — every conditional render animates in/out or
   is sanctioned instant swap; every disclosure has `aria-expanded` +
   rotating chevron through Collapse; hover/press transitions on every
   interactive element; dismissals through `useExitPresence`; content swaps
   (tab panels, pagination) get enter animation; settled page carries ZERO
   looping animations.
3. **Plugin behaviour** — two converters share ONE measure lane
   (`searx/plugins/_measure.py`: measure grammar + first-keyword split +
   value parse — no duplicated copies across unit_converter /
   currency_convert); currency rate fetch fails SILENT (`None`, never
   raising into plugin hook); USER-PROVIDED regexes (`/regex/` syntax lane)
   compile through ReDoS fence: length cap + nested-quantifier shape refuse
   to ESCAPED literal — compiled pattern can backtrack catastrophically, pin
   the 16-thread pool (match runs in C, thread cannot interrupt it). §4.7
   matrix + edge cases (CJK terms, multi-keyword queries, unknown locations
   = silence).
4. **Icons** — same concept = same icon everywhere; X = dismiss only; failed
   rows wear alert family; every remote/volatile image and media element
   dies through one door (`useImgFallback` / `MediaFailedChip`); text-only
   controls next to icon-paired siblings; sizes on icon tiers.
5. **Design tokens & skeletons** — light/dark/black sweeps,
   widescreen/centered, contrast tiers (gate boundary nodes are shipped
   bugs: 4.2:1 text wrong even when last run passed), skeleton geometry vs
   real page in ALL shapes (classic card-list, AI takeover, thread, doc,
   hero, note — hand-synced); surface loading states on BootRowsCard/doc
   ghosts, never lone spinner or ellipsis; KNOWN-RED map honest.
6. **Result cards** — snippet lane strips RAW MARKDOWN before highlight
   (`_strip_result_markdown` in search_page.py: headings, images, link
   syntax, separator-only table rows, emphasis, backticks — fetcher-class
   engines return converted document; folded single-line doc hides `## `
   mid-line, strip covers it). Every category layout renders full
   presentation; field-shape tolerance (filesize string|number, timedelta
   variants); fixed slot anatomy + margin language.
7. **Interface uniformity & surface words** — every empty state on
   EmptyState; every capped list on package CapList; panel furniture from
   SettingsCard / SectionLabel / SettingRow; chip/pill ladders (CHIP_OUTLINE
   13px clickable pair / CHIP_BTN 28px round actions / CHIP_SOLID·CHIP_DANGER
   solids / SEGMENT_* rows); per-mode tool rows speak VERB PHRASE per mode;
   listing rows on shared row anatomy.
8. **AI feature** — live-model test (stream, citations, thinking, regenerate,
   copy) + backend review. Explicit check per resilience contract: writer's
   empty-stream retry; fence-last prompt rule; settled-run-without-answer
   failed box; spawn recursion guard; memory pair; MCP bridge degradation;
   print view's off-screen mermaid render (§6 recipe 5); GOAL LOOP (ends on
   ledger closing or stalled run); ask_user SHAPE EQUALITY;
   HUMAN-IN-THE-LOOP posture; recall DUAL INDEX; OVERVIEW accuracy path;
   spine FIGURES rule; cross-session badge (PRE-run recall — never badges
   itself); WIRE PRODUCER check (every yielded tuple in closed EVENTS set);
   client live-fold accepts LATE set; gallery whitelist mirrors feed;
   settle-path checks; interrupt semantics THREE-VALUED (died ≠ interrupted
   ≠ ok); continue chain (attach-probe first, 404 → ctx replay, seq
   watermark seeded from store, stopped-run continue pill); resume keeps
   run's OWN mode, revalidates stored outline; dedup keys describe search AS
   EXECUTED; reader launch parameters ride QUERY string; subagent rows never
   duplicate on re-open, digest lists ACTIVE facts only; STREAM BOUNDARY
   yields pre-encoded BYTES (lone-surrogate scrub).
9. **A11y** — icon-only buttons labelled, dialogs named + focus-trapped
   (`useDialogFocus` with open flag as `active`), `alt` on images, keyboard
   reachability (ARIA tablists walk with arrows; Escape ownership: nested
   dialog in its inert exit window owns next Escape); absolute dropdowns
   render inside POSITIONED root; in-panel fallback's escape is real
   navigation, never an anchor the click-capture can loop.
10. **Prompts & tool instructions (BOTH channels, structure AND content)** —
    STRUCTURE: spine fragments COMPOSED, never hand-copied; round policy
    lives ONLY in depth branches of `runs/profile.py`; reply language = DATA
    TABLE from catalog tag → language name; search tool exposes
    deployment-supported parameters + precision operators + bang escape
    hatch + empty-result fallback; per-run material rides USER message
    `<run_context>` — per-run blocks in system prompt break cross-run
    prefix cache; tool-conditional blocks key off registered `toolset`
    frozenset. CONTENT (drift sweep): (a) VOCABULARY: every tool name /
    action / parameter / surface term quoted in ANY prompt module
    (`prompts/*.py`) and every tool's description + INSTRUCTIONS must
    exist in CURRENT spec — script it; (b) TWO-CHANNEL PARITY: description
    and INSTRUCTIONS must not contradict; (c) WEIGHT: flag heavyweight spec
    descriptions + INSTRUCTIONS; (d) BYTE-STABILITY: two same-day builds
    with different round budgets / depth grades must yield IDENTICAL
    system prefix; per-run blocks (sources base note, delegation, direct
    lane clock) ride AFTER every byte-stable block, BEFORE per-run USER
    context — mid-spine per-run block cuts every follow-up
    run's cached prefix at the largest stable blocks behind it (99% target
    lives or dies here); (e) STALE DOCTRINE: prompts teaching RETIRED
    behavior (pooled one-shot read lane, removed write-audit phase, retired
    payload keys, OLD `/zjsearch/*` route names) must read as dead — grep
    prompt text against removed feature vocabulary; (f) LANGUAGE RULES:
    directive table, memory locale rule, honesty notes (`notes.py`) speak
    run UI locale; halt notes cover every `halt_reason` value in closed
    set (i18n keys too).
11. **Knowledge store & the RAG archive lane** — ONE-ROW-PER-PAGE doctrine;
    retrieval head-bias contract (first ~600 chars serve identity + recall
    head, body keeps 60k); embedding backfill (embed_model IS NULL over
    source/document kinds); attachment rows join every document surface,
    IMAGES stay out; attachment bytes sweep on deleteThread/reset;
    projections upsert-idempotent; stopped/failed runs land SAME projections
    as done runs.
12. **The tripartite memory** — `memory` OWN table; FULL CRUD sanitized
    against advertised shape; consolidation organ writes through SAME
    projections; dedup floor cannot eat DISTINCT fact; site recipes
    host-bound, browse-lane-only; every memory lands in UI locale; all
    written kinds survive read.
13. **Recovery & journal ladder** — every run registers `linger`; journal
    fails OPEN on every consumer, rebuilds at generation path; TTL + rank
    sweep on HOURLY cadence (not once per process — long-lived
    worker outgrew TTL and run cap); thread-index carries run ORDINAL;
    resume chain probes live host → journal → interrupted state; excluded
    classes stay excluded. Client: watchdog ceiling above every server
    quiet bound AND idle clock ARMS AT RESPONSE-HEADER TIME; wait_user
    stand-down carries CAP; reattach ladder covers detach grace; failed
    box 继续 attach-probes first; server store `/health` endpoint drives
    Library dot — degraded/unconfigured store must never silently fake
    real library.
14. **Static-root publishing & the build contract** — after EVERY build:
    gzip/brotli siblings exist; dist dedup freed rebuilt copies (rm -rf +
    cp, no dedup guard); hashed assets publish under `assets/` (immutable
    prefix); results chunk keeps STABLE name; extra root-level CSS chunks
    resolve as siblings; build stays warning-free with onwarn filter scoped
    to node_modules authors.
15. **Route-level control flows** — deliverable flip's priority chain +
    direct pick's OUTRANK; paid gate (hold → ask → sticky `paid_ok`,
    children inherit, restart re-asks SAFE); `available_categories()`
    derives from `searx.engines`; every new AI route carries HMAC tk gate —
    no-tk POST must 403 safe.
16. **LLM service budgets & caches** — every side-model leg bounded,
    fail-open (rerank pool 4-worker/20s, embeds chunked + LRU + 8s, decision
    images fetched concurrently); suggestions fan-out runs EVERY provider —
    single-provider default included — on pool under timeout budget (never
    synchronous inline fetch); ranking cascade + MCP calls ride ROUND POOL;
    run-spend account takes lock; writer-build bridge bounded; SDK clients
    cached per (family, base, api_key); anthropic thinking-retry re-stamps
    cache tail; jsongate tiers degrade downward never upward.
17. **Browser-use session** — spec/parser parity per action ONE BY ONE;
    download ledger's lock/sweep/drain; uploads source from LEDGER ONLY;
    multi rejects wait_user up front; multi-index read attributes its LAST
    section explicitly; popup net + idempotent tab registration;
    snapshot/annotation pierce open shadow roots; `window.stop()` settles
    every navigation lane; takeover wheel forwards both axes; wait frames
    ride lean quality.
18. **Tool design & progressive disclosure** — TWO-CHANNEL doctrine; MCP
    tools inline at ≤4, discovery tool past it; matched schemas capped IN
    THE FEED; discovery handshakes concurrent with PER-SERVER budget;
    settlement payload keys all consumed, every settlement carries debug
    contract (`raw`). NAME-FITNESS: every tool name is verb (+ object)
    naming its dominant facet; ACCEPTED mismatch recorded in spec itself;
    verb consistency holds across surface; GROUND keys keep one meaning
    across modes.
19. **i18n catalogs** — scripted sweep (extract both catalogs): key parity
    EXACT, placeholder parity EXACT, dead keys deleted, hardcoded literals
    outside catalogs flagged, zh punctuation full-width, ellipsis `…` never
    `...`, interpunct `·`; CASING LADDER by role (controls Capitalized /
    meta vocabulary lowercase / title lines sentences).
20. **Client rendering contract** — mirror contract (prompt teaches exactly
    the grammar the chain renders — DESIGN.md §5.1); separator seam
    (single-dollar inline math OFF); forbidden raw HTML degrades VISIBLY;
    `holdBackTail` applied at render sites, never in event fold; writer's
    single-oversized-block split.
21. **Auth & tenancy (the new surface)** — `before_request` identity bind
    runs FIRST (prefs reads bound account); every store read/write goes
    through `current_account()`; background executors (driver thread,
    projection defer queue, tag worker) capture account at submit, restore
    via `auth.service.run_as` — out-of-request executor forgetting this
    writes rows onto SHARED account (the leak class);
    `PUBLIC_PREFIXES`/`PUBLIC_SUFFIXES` stay minimal set (exact suffix like
    `.css` hands auth bypass to ANY route whose id ends that way — never
    bare extension); `/logout` POST-only (top-level hidden form); session
    cookie HttpOnly + SameSite=Lax + Secure when base URL is https; API
    keys stored hashed (never raw secret), revocation immediate; OIDC
    state/verifier round trip single-use; failed callback never sets
    cookie.
22. **Preferences & the store document** — harvest hook strips preference
    cookies in oidc mode (anonymous deployment keeps them — one shared row
    would leak between visitors); `ui_locale` resolves account document →
    browser, never `ui.default_locale`; PATCH's two grammars (form vs
    cookie) + REVERSED engine/plugin semantics; `simple_style` theme cookie
    and session cookies never harvested; `/api/v1/preferences` payload
    rides ONE assembly path (`payload_of`).
23. **The closed surface & the un-migrated endpoint sweep** — grep tree for
    retired addresses (`/zjsearch/`, `/autocompleter`, `/config`,
    `/metrics`, `/info/`, `/rss.xsl`, `/favicon_proxy`, `/healthz`,
    `/clear_cookies`, `/ask/`, `/search` as API path); classify each hit:
    legitimate CLIENT fallback for old server, stale script/doc, or dead
    code. Sweep EVERY caller class: client `src/`, `scripts/`, `tools/`,
    server docstrings, templates' `url_for` endpoint names, mock server,
    debug pages, README / AGENTS / AUDIT. `scripts/audit.mjs` page list +
    debug router docstrings = the two repeat offenders.
24. **API security (the `/api/v1` surface)** — every route classified by
    auth lane (public / authenticated / admin / HMAC token); no route
    relies on UI to hide it (API caller is the threat model); token gates
    validate HMAC, enforce TTL, answer 403 without token (GET route reads
    `X-ZJ-Token` — never query string); EVERY `/kb` route carries gate,
    health probe included; `/debug/*` QA surface is opt-in feature flag
    (`zjsearch.feature.debug.enabled`, default OFF), never client-settable
    preference; state-changing routes CSRF-safe under cookie auth
    (SameSite=Lax, no cross-site form target) while API-key bearer requests
    bypass cookies by design; session cookie HttpOnly + Secure-on-https;
    uploads enforce size/type allowlist, never write outside store
    attachment dir (filename traversal / injected names); signed
    image/favicon proxies reject unsigned and cross-host signatures; SQL
    parameterized (never string-built); error bodies leak no
    stack/path/secret; limiter before_request hook still runs; API keys
    stored hashed, shown once; logs never carry raw key or LLM key. HMAC
    token reaches client in page-data — page serializing it for a
    capability the caller cannot use is a leak, not a convenience.
25. **REST contract** — nouns in paths, methods as verbs: GET reads (safe,
    cacheable), POST creates/actions, PATCH partial update, DELETE removal;
    201 + Location on creation where a resource exists, ONE documented
    deletion shape, ONE error shape across every route
    (`{"error": "…"}` today — change once, never per-route); 405 wrong
    method, 404 unknown resource, 401 vs 403 split by
    credential-vs-permission; list endpoints document pagination
    (`limit`/`cursor`) + filters; `Cache-Control` explicit on every GET
    (drawer payloads no-cache; identity reads private; API search's
    json/csv/rss lanes each set theirs — borrowed upstream
    `/api/v1/config` + `/api/v1/engines` views too); unknown `format=` =
    404, never silent fallthrough to existing shape; NDJSON streams
    negotiate via `Accept`, `format=` lane exists ONLY on search endpoint;
    one `/api/v1` prefix, no unversioned twin; renamed resource = NEW path,
    old one 404s — never same path with changed semantics.

## 9. Known environment traps

- `pnpm run audit` needs Chromium browser — script FALLS BACK to Microsoft
  Edge app bundles on its own; `CHROME_PATH` still wins for anything
  exotic. Headless Edge/Chrome sometimes DIES mid-run; audit script
  relaunches and carries on.
- `manage`-anything re-runs pip; mirror serving 0-byte wheels fails hash
  check → start entrypoint directly (§1) and/or pin `-i` to working index
  (CERNET mirror in this environment).
- Template edits need instance restart (Jinja caches compiled templates);
  python edits too (no reload in this start mode). Killing dev instance:
  built-in browser can LINGER holding persistent profile lock — engine
  self-heals (kills stale holder of exact profile path + retries once).
- **THE DOUBLE-INSTANCE TRAP**: backgrounded restart that does not kill old
  worker stacks a second granian on same port; every python change "didn't
  take" while requests round-robin old and new code. Always verify ONE
  listener.
- `$AAPL` is `%24AAPL` — mis-encoded test vector once sent audit chasing
  non-existent stock-plugin bug. Double-check encodings before suspecting
  code.
- Rebuild while instance RUNNING can serve new chunk TRUNCATED at old
  file's byte length — `curl` the chunk, `cmp` against disk; differ →
  RESTART instance.
- Drawer address 404ing (knowledge) or `/api/v1/kb/*` answering `not_found`
  on LOCAL instance is usually settings file, not regression: kb routes
  register only when `zjsearch.store.enabled` AND zvec imports —
  `dev-settings.local.yml` must carry `store:` block (tracked
  dev-settings.yml does), else whole library lane silently vanishes, drawer
  address 404s.
- dev-settings.yml ships PLACEHOLDER keys (tree is public) — fresh clone
  has NO working LLM/embedding/MCP endpoint until real keys pasted locally;
  "the AI test failed with 401/403" on new machine = placeholder, not
  regression.
- **The anonymous-mode cookie rule**: `anonymous` mode preferences are
  cookies (shared account must not carry one visitor's settings); `oidc`
  mode uses store document, preference cookies stripped. Test flipping mode
  without clearing cookies reads previous mode's state.
- OIDC provider round trip needs deployment `base_url` to match provider's
  registered redirect URI exactly; mismatch surfaces as `/?auth=failed`,
  provider error logged under `zjsearch_oidc` — read log before touching
  client.
- Windows/WSL specifics (`pwd` stub, WSL venv trap, silent-403 recipe) live
  in AGENTS.md debugging notes.

## 10. Closing the loop

1. Fix → rebuild (`make themes.zjsearch`) → restart instance (WhiteNoise
   + Jinja caches) → regress touched area in browser AND plugin matrix via
   curl.
2. Lint gates (§2) until clean; pylint must hold 10.00/10 (or documented
   pre-existing baseline for files not touched this round).
3. Land every durable lesson in AGENTS.md / DESIGN.md (§17 governance) —
   playbook itself gains nothing: new CHECKS fold into §8 as vectors,
   findings stay in commit history.
4. Visual defect in SHARED component: fix in ZJDesign (package test +
   playground + DESIGN.md §7 ledger), then every consumer bumps — never
   page-local override.
5. Commit in house style — Conventional Commits (`feat(zjsearch): …` not
   upstream bracket style); docs separate from code; never commit build
   output; batch and push ONCE per unit of work.

- **Transport convergence status (2026-12)**: package `useWireStream` now
  owns full recovery machinery host `engine/runStream.ts` reimplemented
  (watchdog with beat-verdict acceleration, exponential-backoff re-attach
  ladder, break-on-status for gone-handle 404, background kick, `hold()`
  for wait_user windows) — contract-tested on package side. Host adoption
  is PLANNED per-run refactor, not mechanical swap: `useAiSearch` drives
  concurrent runs through Map of seq watermarks + own keepalive/beat
  wiring, `useWireStream` is single-run per instance. TRANSPORT PARSER
  unified — all three `fetchEventStream` call sites (primary open, kick
  attach, journal replay) read package `openWireStream`, error mapping at
  `HttpError`/`WireStreamError` boundary (`httpStatus` helper).
- **Exact zjdesign pin, committed lockfile.** `client/zjsearch` is its own
  pnpm workspace with own lockfile; `package.json` carries exact
  `@hezhijie0327/zjdesign` version (never `"latest"`). After a package
  release a client fix depends on, run
  `pnpm install @hezhijie0327/zjdesign@<exact> --save-exact` in
  `client/zjsearch`, commit both `package.json` and `pnpm-lock.yaml` in one
  change.
