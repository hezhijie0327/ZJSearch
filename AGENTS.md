# AGENTS.md

ZJSearch is a fork of SearXNG carrying a from-scratch React + TypeScript theme and an AI research agent. Read this file before modifying code.

## HANDOVER.md

When a multi-step task is interrupted, write progress to `HANDOVER.md` so the next session can pick up where you left off. Include: what was done, what remains, key decisions made, and the next concrete step. Delete the file when the task is complete.

## Behavioral Guidelines

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it — don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

**Additional rules:**
- Be concise in output but thorough in reasoning.
- Do not re-read files you have already read.
- User instructions always override this file.
- Don't wrestle with indentation in the Edit tool — focus on logic, let the project's formatter fix formatting. Use `sed` or `python3` freely when the Edit tool struggles with whitespace.

## Git commit convention

Every commit subject starts with a type prefix — `feat` / `fix` / `chore` / `docs` / `revert` / `refactor` / `perf` / `test` / `build` — optionally scoped: `fix(toolbar): ...`. Subject: imperative, lowercase start, no trailing period, aim ≤ 72 chars; detail goes in the body after a blank line (why, not what); breaking changes take `!` before the colon or a `BREAKING CHANGE:` body footer. Never rewrite pushed history.

- Commit incrementally — one logical change per commit, after lint and tests pass. Present changes for review before committing.
- PRs: link the issue, summarize the change and verification (tests/benchmarks), and include config/log/pprof evidence for bug fixes.

### Co-Author Format

- Always add co-author information. If closing an issue in commit text, verify against `main` first: `gh issue view <issue-id>`.
- Only ONE co-author line is allowed. If multiple agents contributed, aggregate into ONE entry.

Format: `Co-authored-by: <HarnessName> (<ModelName>) <Email>`

Example:

```text
Co-authored-by: OpenCode (Kimi K3.2 Flash) <noreply@opencode.ai>
```

**Every commit we author** — features, fixes, docs, and the periodic upstream
force-pull alike — follows the same style; only commits that arrive *from*
upstream keep the upstream `[fix] ...` format, and history is never rewritten.

- Format: `type(scope): subject` — types are `feat` / `fix` / `chore` / `docs` / `revert` / `refactor` / `perf` / `test` / `build`; subject is imperative, lowercase start, no trailing period, aim ≤ 72 chars; detail goes in the body after a blank line (why, not what); breaking changes take `!` before the colon.
- **Scope is required whenever the change lands in one identifiable area** of the fork; omit it only for repo-wide or cross-cutting changes (e.g. a lockfile-wide security bump stays `chore(deps)`).

| scope | covers |
|---|---|
| `theme` | `searx/static/themes/zjsearch` (templates + static assets) |
| `client` | `client/zjsearch` (frontend source) |
| `engine/<name>` | a specific engine, e.g. `fix(engine/boardreader): refresh session ID after it expires` |
| `brand` | favicons / app icons / naming |
| `deps` | dependency overrides and lockfile bumps |
| *(none)* | repo-wide or cross-cutting changes |

Sync commits follow the same style and name the upstream range in the subject:
`chore: force-pull upstream master into zjsearch (theme delta rides as one commit)`.

A force-pull re-lands the whole accumulated fork delta as EXACTLY ONE commit on
the new upstream master: the previous landing AND every fork commit authored
since it squash into that single landing, so after every sync the branch reads
as upstream history + one theme commit. Between syncs, ordinary feat/fix/docs
commits may accumulate on top of the landing; the next force-pull folds them
all in.

Examples:

- `feat(theme): dark brand ground for the ZJSearch tiles`
- `fix(engine/boardreader): refresh session ID after it expires`
- `fix(client): keep the upload format when saving settings`
- `chore(deps): override glob ^13.0.6 → ^14.0.2 (CVE-2026-118773)`
- `docs(agents): conventional prefixes for our commits, upstream format untouched`
- `chore: force-pull upstream master into zjsearch (theme delta rides as one commit)`
- ✗ `[mod] theme zjsearch: forcepull onto upstream master` — upstream bracket format, no type prefix: fine in history, not going forward

## Documentation format

Family-wide Markdown rules, shared verbatim across all ZJ projects:

- **Language**: AGENTS.md, AUDIT.md, DESIGN.md and other agent-facing docs are English; README.md is Chinese (human-facing). Keep literal UI strings and code identifiers verbatim.
- **AGENTS.md skeleton** — generic sections first, then project; omit sections that don't apply, keep the order:
  `# AGENTS.md` → 1–2 sentence intro (what the project is + key doc links) → Behavioral Guidelines → Git commit convention → Documentation format → Project → Commands → Architecture → Conventions (Gotchas as a subsection) → project-specific sections → Key Docs.
- **README.md skeleton**: `# <project>` → badge block → one-line positioning + stack + key links → 特性 → 快速开始 → 配置 / 用法 → 文档 → License (omit as needed).
- **README badges** (shields.io, after the title, in order): Version (only where a real version exists, linked to the repo's GitHub releases), License (Apache 2.0 with Commons Clause — every project), primary-language badge (Go / TypeScript / Bash / Python / Docker), Biome for TypeScript projects; pure data/config repos get License only. Version links use the real GitHub repo name.
- **Formatting**: ATX headings (`#`), never skip a level; code fences always carry a language tag (`bash`, `go`, `json`, `text` for trees); tables for structured reference; no decorative emoji in headings or bullets; bold for key terms only.

## Project

Fork of [SearXNG](https://github.com/searxng/searxng) (metasearch engine, Python/Flask + Jinja2).
Branch: `zjsearch`. Purpose: custom theme **ZJSearch** — from-scratch React + TypeScript UI —
alongside upstream `simple` theme. Theme follows family design contract **DESIGN.md** (ZJBlog
repository): palette tokens and shared fragments family-wide — token retunes and new fragments
update DESIGN.md first, then both implementations. Python changes are exception, not rule: only
when user explicitly asks (e.g. structured `data` payloads special-query answers
carry for theme — see `searx/result_types/answer.py`, hash/self-info/time-zone plugins,
random/statistics answerers).

**`searx/settings.yml` is upstream-frozen — NEVER edit it on this branch**
(no zjsearch defaults block, no engine tweaks, not even comments): theme ships
zero settings defaults; configuration lives in deployment's own settings file
(`client/zjsearch/dev-settings.yml` for dev instance) and code-side fallbacks.
After merge/rebase or stray edit, force-restore:
`git checkout origin/master -- searx/settings.yml`.

Licensing: every theme-authored file — client sources and tools,
`searx/templates/zjsearch/`, our python additions (`searx/plugins/stock_quote.py`,
`searx/zjsearch/` package, future additions included) — carries
`SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0`, matching
`client/zjsearch/package.json`. Upstream files keep original licenses; never copy
upstream SPDX header into theme-authored file.

Key directories:

- `searx/` — SearXNG core (webapp.py, search, engines). Avoid editing unless user directs;
  templates under `searx/templates/zjsearch/` fair game.
- `searx/templates/zjsearch/` — ZJSearch theme templates ("data shells").
- `searx/templates/zjsearch/data/macros.html` — server → client data contract.
- `client/zjsearch/` — React 19 + TS + Vite 8 + Tailwind v4 workspace for ZJSearch.
- `client/simple/`, `searx/templates/simple/` — upstream theme, do not refactor.
- `searx/static/themes/simple/` — upstream theme built assets (committed to git, like upstream).
  `searx/static/themes/zjsearch/` is **git-ignored** (`.gitignore`) — never commit ZJSearch build
  output.
- `utils/lib_sxng_themes.sh`, `utils/lib_sxng_vite.sh` — make targets for themes.

## Commands

```sh
make themes.zjsearch        # pnpm install + vite build -> searx/static/themes/zjsearch
make themes.zjsearch.lint   # biome + tsc --noEmit + audit-cjk + audit-deps (run inside client/zjsearch;
                            # audit-deps = scripts/audit-deps.py, the coupling gate — see AUDIT.md §8)
make themes.zjsearch.dev    # vite dev server (HMR), proxies API calls to :8888
make run                    # dev instance on http://127.0.0.1:8888 (granian, reloads ./searx)
pnpm run audit              # Lighthouse gate (inside client/zjsearch): boots its own instance
                            # on :8907 with audit-settings.yml and thresholds per category/page

Package manager: the ZJSearch client is a PNPM workspace (`pnpm-lock.yaml`,
`packageManager` field in package.json) — use pnpm for every install/run
inside client/zjsearch; the upstream simple theme stays on npm (its own
lockfile, untouched).
```

- Local instance for theme work (default_theme: zjsearch, all search formats on):
  `SEARXNG_SETTINGS_PATH=$PWD/client/zjsearch/dev-settings.yml ./manage webapp.run`
- First setup: `./manage pyenv.install` (Python venv in `./local/py3`).
- PyPI goes through CERNET mirror here — append
  `-i https://mirrors.cernet.edu.cn/pypi/web/simple` to every pip install
  (direct PyPI stalls/times out); owner's standing instruction, applies to
  dependency updates too.
- One-time browser install for built-in page reader (system Chrome suffices,
  no download): `./local/py3/bin/python -m searx.zjsearch.ai.browser.install`
- No test infrastructure by design: `client/zjsearch` has no vitest/jest setup,
  must not gain `*.test.*` files or test dependencies (user decision). Quality
  gates: `make themes.zjsearch.lint` (biome + tsc + audit-cjk + audit-deps —
  import-graph coupling gate, AUDIT.md §8) plus successful `make themes.zjsearch`
  build.
- Theme changes require `make themes.zjsearch`; browser caches assets 30 s
  (WhiteNoise) — reload twice or wait after rebuilding. On Windows also RESTART
  dev server after every rebuild: running instance answers browser conditional
  requests with 304 against pre-rebuild ETag (fresh non-conditional requests do
  return new bytes), so page keeps executing stale bundle until restart.
  Template edits need restart too: Jinja caches compiled templates (`debug:
  false` in `dev-settings.yml`), so `searx/templates/zjsearch/**` changes show
  only after restart.
- Deploy to another host: `client/zjsearch/make-patch.sh` (PowerShell twin
  `make-patch.ps1`, keep both in sync) exports whole theme delta vs master —
  client sources, ZJSearch templates AND every `searx/` python change except
  `searx/static` — as ignored `zjsearch-theme.patch` for `git apply` + `pnpm run
  build` on target. Templates and python must ship together: new templates
  reading `answer.data` against old python only log jinja2 Undefined warnings,
  render raw-text answers.  Reader's render engine ships IN Docker image:
  `client/zjsearch/Dockerfile` bakes browser bundle at build (installer + font
  trim + runtime library set).  EVERY push to `zjsearch` triggers image build --
  batch commits, push ONCE per unit of work (push per commit rebuilds image N
  times for one change, races layer cache).

## Architecture

Server renders **no UI**: every ZJSearch Jinja template is a thin shell serializing
render context into `<script id="page-data" type="application/json">`, boots
`zjsearch.min.js`; React renders 100% of interface.

- THE ENTRYPOINT IS OURS (`searx/zjsearch/webapp.py`, the hijack): imports
  `searx.webapp` for WHOLE infrastructure bootstrap
  (settings/engines/plugins/limiter/valkey/jinja — zero re-implementation), then
  clears upstream url_map (anonymous SearXNG API surface does not exist),
  declares ZJSearch routes in full. `searx/webapp.py` carries NO fork changes
  (running it directly yields pristine upstream app).  SURFACE CLOSED: paths are
  NOUNS, METHOD is verb; every route below is served.
  - pages: `/` · `/search` · `/preferences` · `/stats` · `/knowledge` ·
    `/thread/<id>` · `/debug/{thread,overview,spend}` (opt-in:
    `zjsearch.feature.debug.enabled: true`, default OFF — QA stages) ·
    `/s/<token>` (PUBLIC share lane, anonymous-accessible via auth public
    prefix: GET renders read-only shell, POST answers thread's live replay
    payload — token IS credential, robots-disallowed) · `/login/start` ·
    `/login/callback` · `/logout` (POST only)
    (NO `/login` page: sign-in is client's AuthGate dialog)
  - documents: `/robots.txt` · `/manifest.json` · `/opensearch.xml` ·
    `/favicon.ico` · `/sw.js` · `/static/*` (WhiteNoise)
  - `/api/v1`: `search` (PROGRAMMATIC lane: `format=json|csv|rss`;
    HTML page is `/search`, API answers 404 for `format=html`),
    `suggest`, `config`, `engines` (descriptions),
    `me`, `keys` (+ `<id>` DELETE), `preferences` (GET/PATCH/DELETE),
    `accounts` (+ `<account>` DELETE, admin), `stats` (GET, + DELETE =
    admin reset), `favicon` (GET signed bytes / POST mint), `image`,
    `runs` (+ `<key>/{stream,control,keepalive,journal}`; control `state`
    restores pending steer/template/shape plane), `decision`,
    `embeddings`, `rerank`, `browser` (POST input / state rehydration),
    `files/upload`,
    `kb/{health,query,search,recall,ingest}` (+ `DELETE /kb/items`,
    `DELETE /kb`),
    `shares` (POST create / GET `?threadId=` list / `<id>` DELETE revoke;
    thread_shares table lives in store DB — share package
    `searx/zjsearch/share/` owns rows and public `/s/<token>` lane;
    delete_thread + db.reset cascade).
  THE TWO DRAWER ADDRESSES (`/preferences`, `/stats`) SERVE APP SHELL: payload
  is `/api/v1` twin (`page_payload.payload_of` renders upstream view once, lifts
  its `#page-data` out — JSON and retired HTML share ONE assembly path, no
  mirrored context to drift); client opens drawer from pathname
  (`lib/panelApi.ts` maps address to endpoint; router boot effect and `load()`
  both read it).  Preferences payload also carries account document,
  resolved `ui_locale`.  `POST /api/v1/files/upload` is attachment lane: every
  picked attachment (images AND documents) uploads AT PICK TIME, returns opaque
  descriptor; run POST carries only ids, server builds model payload from
  stored bytes (data URL for image, converted markdown for document).  Images
  still downscaled client-side before upload; unclaimed uploads swept after
  24h — no upload lifecycle for client.  RETIRED (do not reintroduce):
  `/info/*`, `/healthz`, `/client<token>.css`, `/rss.xsl`, `/clear_cookies`,
  `/favicon_proxy`, `/image`, `/engine_descriptions.json`,
  `/autocompleter`, `/config`, `/metrics`, `/stats/errors`, `/logo/*`,
  `/zjsearch/*` (AI package owns no routes: ZJSearch installs transport through
  `configureAiTransport`, see client section).  PREFS DOCUMENT LIVES IN STORE
  (`searx/zjsearch/prefs.py`): upstream Preferences serializer still runs
  untouched, but preferences view's `Set-Cookie` output is HARVESTED into
  account row, STRIPPED from response (`oidc` mode; `anonymous` deployment
  keeps cookies — one shared row would leak between visitors).
  `GET|PATCH|DELETE /api/v1/preferences` is programmatic twin; PATCH accepts
  form grammar (`engine_*`/`plugin_*`/`category_*`, absent booleans false) AND
  cookie grammar.  UI LANGUAGE is NOT deployment setting: `zjs_ui_locale()`
  resolves account's `ui_locale`, else browser's `Accept-Language` — never
  `ui.default_locale`.  ADMIN SURFACE (`searx/zjsearch/admin.py`) owns
  `GET /api/v1/stats`, `DELETE /api/v1/stats` (ADMIN-only:
  `searx/zjsearch/engine_stats.py` swaps upstream's in-memory metric storages
  for SQLite-backed ones in store DB — migration 0011 — so all users'/workers'
  requests aggregate, survive restart; reset wipes persisted rows, re-creates
  configured keys), `GET /api/v1/accounts`,
  `DELETE /api/v1/accounts/<account>` (every account wipeable, shared
  anonymous one included).  ENTRYPOINT SERVES: `python -m
  searx.zjsearch.webapp` runs upstream dev runner against hijacked app;
  container CMD is granian (`requirements-server.txt`) — module without
  `__main__` block starts, prints banner, EXITS: container restart loop.  AUTH
  PACKAGE (`searx/zjsearch/auth/`) owns account contextvar that
  `store/core/db.py::current_account()` resolves — `zjsearch.auth.mode` is
  `anonymous` (one shared public account, today's behaviour) or `oidc`
  (session cookie + `Authorization: Bearer zjsk_…` API keys, FULL capability;
  OIDC authorization-code flow discovery-driven, unauthenticated requests 302
  to `/?auth=required` -- client pops AuthGate dialog -- or answer 401 on
  API).  Background executors (driver thread, projection defer queue, tag
  worker) capture account at submit time, restore via `auth.service.run_as` —
  new out-of-request executor MUST do same or rows land on shared account.
- Search HTML responses **stream** (`searx/zjsearch/search_page.py`,
  first-class `search` view of hijacked entrypoint): head + static boot
  skeleton (`zjsearch/skeleton.html`, inside `#app` via base.html's
  `app_skeleton` block) flush immediately, app **boots right away** into
  pending payload (`#boot-data`, `page_boot` macro, `pending: true` —
  `import()` from classic inline script evaluates before document finishes
  parsing) — header and search box interactive while engines run. Late
  chunk emits real payload through `#page-data` (`results.html` reads search
  data only through lazy `streamed` runner — first property access triggers
  search) plus notify script; `RouterProvider` consumes pushed payload
  (`window.__zjsPageData` / `zjs:page-data` event), never re-fetches.  SPA
  navigations stream too: router `load()` consumes response body incrementally
  — moment early chunk's boot-data parses, applies pending payload, pushes
  history, paints skeleton (`extractBootPageData`; classic search boots exactly
  like AI takeover instead of waiting for engines), then completed
  `#page-data` settles real data.  ResultsPage shows skeletons while
  `data.pending`.  STREAMING ANSWER NEVER RENDERS HALF MARKDOWN, NEW TEXT
  FADES IN: package's `MarkdownAnswer` splits text into top-level remark
  blocks (streamdown doctrine --
  `@hezhijie0327/zjdesign/markdown`'s `splitBlocks`/`holdBackTail`), mounts
  each under stable startOffset key inside `animate-fade-up` wrapper (new
  block fades in once, frozen blocks never re-animate), holds open tail back
  while `settled=false` -- last unpaired ``` fence, last unpaired `$$` math
  block, last line ending in unterminated `[text](url` link; `settled` always
  renders full string.  Hold lives INSIDE MarkdownAnswer (one place): callers
  pass RAW stream text through `citeToLinks`, never holdBackTail themselves --
  never hold inside event fold, reducer stays replay-deterministic (scira's
  markdownJoinerTransform, renderer's own terms).  Redirects (external
  bangs, instant-redirect) and mid-stream search errors arrive as late
  payloads (`page_redirect` / `page_error` macros → `globals.page:
  "redirect"` / `"error"`, handled at boot in `main.tsx` or by pending
  consumer in router; no-JS gets `<meta http-equiv="refresh">` / error text in
  noscript block).  Keep `<!--zjs-shell-->` end marker in results.html (end of
  early chunk) — server coalesces shell into one chunk there.
  RSS/JSON/CSV, other themes, parse errors fall through to upstream view
  unchanged.  `_render_context` in module mirrors `webapp.render`'s context
  building — re-sync it if upstream changes `render`.
- FEATURE GATES: every AI product reads `zjsearch.feature.<name>.enabled`
  (default TRUE) through `llm.feature_enabled`; page-data capability is None
  unless flag on AND `zjsearch.llm` configured -- client hides entry point off
  that None.  `ai_search=false` + `ai_overview=false` is GLOBAL AI OFF: ask
  card degrades to classic search box alone, results page drops AI Overview
  card, thread/debug pages 404, knowledge-drawer button hides with `ai_search`
  (store capability hides it independently: no `zjsearch.store` means no
  library entry AND a 404 page -- AI research keeps running, just without
  persistence, recall, memory, primers or tag normalization).  Anything else
  degrades fail-open server-side (decision -> chat fallback, rerank/embedding
  -> BM25-only), carries no UI entry to gate.
- AI stack (`searx/zjsearch/ai/`) is layered package layout --
  core / llm / browser / agent / prompts / tools / runtime / tasks / api;
  dependencies point strictly downwards (api -> tasks -> runtime
  -> tools -> agent -> llm -> core, browser beside llm: tools ->
  browser -> core; prompts is material consumed by tasks and tools):

  - **core/** — cross-cutting foundations, zero AI semantics:
    settings-block readers (`config`), HMAC token gate (`security`),
    shared text guards (`text`), ONE SSRF gate (`guard`),
    shared calendar primitives (`dates` — fixed English weekday
    table, tolerant IANA resolve; `spine`'s `<today>`/`<now>`
    blocks and `calendar` tool both consume it, so zone-fallback
    and weekday doctrines never drift), shared NDJSON stream wrapper
    (`ndjson`), ONE document converter (`convert` — markitdown behind
    single `to_markdown(data, extension)` call: reader's HTML pass,
    `web_reader`'s native PDF reads, uploaded attachments
    PDF/Word/PPT/Excel all ride it; RAISE contract, caller owns
    degradation).
  - **browser/** — built-in render engine: ONE Camoucat
(formerly Camoucat -- rebranded upstream; package, CLI, bundled
    executable, env vars all answer to camoucat/CAMOUCAT now,
    cache dir keeps camoucat name) (anti-detect Firefox) in PERSISTENT
    context (cookie store survives runs — login stages build on it),
    behind reader's rendered-HTML seam; `extract.py` is RENDERED-PAGE
    EXTRACTION (markitdown over whole markup + bs4 title/links pass —
    engine renders AND extracts; `tools.web_reader.extract` re-exports
    it, tools→browser is legal edge, `browser.session` must never
    reach up into tools for it).  `config` reads opt-in `zjsearch.browser`
    block (enabled/mode/profile/adblock/proxy/allow_hosts/budgets +
    `params` -- 1:1 passthrough into camoucat's launch_options whose
    identity/security keys (os/block_webrtc/humanize/persistent_context/
    user_data_dir/headless/proxy/geoip/args/exclude_addons) are
    code-owned, warn-drop), owns availability gate (`ready()` — enabled
    AND `camoucat` package importable, warn-once otherwise); `gate` is
    REQUEST-level SSRF fence (`context.route("**/*")`: string checks via
    shared `core.guard` + resolve-and-demand-global-address per host +
    `allow_hosts` exemption both gates honor — Browser-use semantics:
    NOTHING rejected by resource type, every page loads
    stylesheets/images/fonts/media normally because open renders, read
    extracts, two never conflict; browser starving own resources is
    itself bot signal, captchas need them); `engine` lazy-launches
    persistent context (Camoucat: C++-level fingerprint coherence,
    no CDP — strongest open position against login-walled JS-heavy
    pages reader exists for; `block_webrtc` closes one un-routable
    leak; uBlock Origin rides along as default addon = adblock,
    `adblock: false` excludes it; cert errors accepted at launch —
    `ignore_https_errors: True` is engine default, params restores
    strict validation — external trust sources measured dead end for
    now, see debugging note).  CONTEXT IS PER ACCOUNT (2026-12,
    multi-user cookie-isolation contract): cookie store IS an identity,
    so every account browses in own profile
    `<profile>/<sha256(account)[:16]>`, two users' site logins never
    see each other — account resolved on WORKER side, passed in
    explicitly (loop task's contextvar is loop thread's, never
    caller's).  LIVE-CONTEXT CAP: `zjsearch.browser.max_contexts`
    (default 2) closes least-recently-used context WITHOUT live pages
    before launch past cap -- one warm camoucat per account that ever
    browsed cannot all stay warm; cap bounds memory without killing
    active browse session (profile survives, next action relaunches
    same store); idle sweep stays no-launch fallback.  DRIVER IS ONE
    per process (per-launch `async_playwright().start()` LEAKED node
    subprocess per relaunch); launch raises process's soft fd limit
    toward 8192 -- browser child inherits it, two accounts browsing
    together died with "too many open files" on stock 256-1024 limits.
    Identity OS is the HOST's own (camoucat's default since camoucore
    0.10: a standard build renders as this machine does, and the
    former `os: "windows"` pin now raises UnsupportedOSSpoof unless
    the caller accepts a measurable foreign fingerprint); the image
    is Linux, so its identity is, and the Docker build trims the font
    groups linux does not read (upstream ships all seven groups in
    every package and only gates them through fontconfig -- ~850 MB
    dead weight, `fonts/groups.json` readBy; move identity and trim
    together), bridges every call onto shared network loop via
    `run_coroutine_threadsafe` (mcp tool's pattern); `install` is
    build-time browser downloader
    (`python -m searx.zjsearch.ai.browser.install`): reads the
    Official repo's raw release listing (ONE GitHub API call -- the
    CLI `sync` asks every source and downloads each release's
    manifest.json, twice per install through `fetch`'s own re-sync,
    and a shared proxy exit exhausts the anonymous 60/hour quota),
    picks the numeric latest, runs `camoucat fetch <version-build>`
    (one more API call, by tag); an unreachable listing falls back to
    the package-paired build (zero listing).  `fetch` itself
    provisions GeoIP databases, BrowserForge model data and uBlock
    Origin -- the module's GeoIP prefetch is only the fallback leg
    (fail-open; the db still ages on camoucat's own re-check
    schedule).  The Dockerfile takes an optional `GITHUB_TOKEN`
    build arg for the API quota.  Engine RENDERS AND EXTRACTS, nothing more:
    sign-in wall is model's judgment on returned content (web_reader
    spec says so), not engine heuristic.  Display tiers
    (`zjsearch.browser.mode`): `headless` default everywhere, `virtual`
    (camoucat Xvfb) for display-less Linux servers, `headed` (real
    window) on desktops — strongest tier, login stage's interaction
    carrier.  `session` is ONE interactive page ``browse`` tool drives
    (serialized lane, cookie store shared with nothing else since
    pooled one-shot read lane retired): snapshot refs via injected
    `data-zjs-ref` attributes (interactive elements FIRST, then
    sizeable visible `img` elements — alt/src-basename named — so aimed
    screenshot has targets; scan walks CHILD FRAMES too, refs prefixed
    `f1e5` under `-- frame f1 host --` header — embedded
    captcha/payment widgets addressable), click/type/press returning
    FRESH outline automatically when action navigated (refs die on
    navigation — re-snapshot doctrine automatic; ref dead to plain
    re-render fails FAST with recovery recipe), coordinate primitives
    for widget interiors a ref cannot name (`click` with x/y, `drag`
    from→to with mouse.move interpolation — slider-captcha primitive,
    humanize riding on top), `hover` (menus), `select` (native
    `<select>` — synthetic clicks never open native picker), native
    text extraction over live DOM (`read` — reader's pipeline, reader's
    `max_chars` cap), raw input primitives user's Lightbox takeover
    forwards.  Session also carries TAB STRIP (`tab`
    op=new/switch/close/list — refs PER-PAGE, switch rides page's own
    fresh outline; active page is mirror's frame), TARGETED SCROLL
    (`scroll` with `text=` brings first matching region into view,
    element's box riding action mark), VIEWPORT SWITCH (`viewport` with
    free width/height — session page re-flows to model-chosen window,
    e.g. 440×956 phone shape, no reload; sizes clamp to 240–16384 per
    side (platform itself clamps nothing — probe-verified — usable
    window is ours), ONLY fixed shape left is 1920×1080 fallback —
    launch default and no-dimensions reset — fresh outline rides
    because re-layout mints and kills elements wholesale, later tabs
    inherit size, pinned `windows` identity does NOT move — hard UA
    sniffer still sees desktop), BATCHED `multi` (up to 5 action
    objects executed in order under one call, first failure stopping
    batch — latency tool for mechanical chains, never for steps needing
    judgment between them; settlement carries per-step summaries —
    action/status/label/url/title/chars, read step carries full
    document `text` — so client renders each step like STANDALONE row:
    real outbound link for landing page, click-open reading pane per
    read step, folded by default per reading-pane doctrine; read steps
    also join client's document archive exactly like standalone reads).
    Click is GUARDED: landing-point elementFromPoint probe fails fast
    with occluder's own description when overlay covers target (no 15s
    actionability timeout); spawned popup (target=_blank) pulled into
    tab set, activated with own outline.  `history` (op=back / forward /
    reload) mirrors takeover's history lane onto tool surface.
    `upload` attaches CAPTURED DOWNLOAD to page (form's file input by
    ref, or intercepted filechooser a click just opened) -- ledger is
    ONLY file source, so readable-documents gate holds in reverse,
    model-invented path never resolves (round trip: page offers pdf →
    captured → `upload` puts it into portal's form).  DOWNLOADS gated
    by converter: only readable documents (pdf / office / text / data,
    max 20 MB) ever saved -- anything else deleted unread, refusal
    SPOKEN into feed (`REJECTED download ...`) -- capture read back
    with `read` + `download=<filename>`, read once-then-destroyed
    (bytes leave disk moment converted); ledger takes own lock (capture
    tasks append from event loop, drains advance cursor from workers
    -- two-statement drain could silently drop REJECTED line),
    wait_user window drains downloads into post-window feed, every
    launch sweeps orphaned `zjs-dl-*` files past 6h.  EVERY action
    landing fresh outline registers page into [n] registry (open,
    click-through, tab new/switch, popup alike) -- explored page
    citable even when model never ran explicit open on it;
    context-level popup net (`adopt_page`) catches pages spawned
    OUTSIDE a click (window.open during load, redirect scripts),
    registers them same way (`_register_tab` is idempotent -- net and
    click path may both reach popup).  Snapshot + annotation scans
    PIERCE OPEN SHADOW ROOTS (web-component internals get refs;
    Playwright's own CSS engine already pierced them -- only first 3
    child FRAMES scanned, which spec now states).  `screenshot` action
    is AIMED: without `ref` it is whole viewport, with `ref` captures
    ONE element as close-up (`locator.screenshot`, auto-scrolls;
    captcha/canvas/chart use — crop IS what model sees next turn
    through same user-message image injection both shapes ride); every
    injected screenshot spends per-run budget (`_MAX_MODEL_SHOTS` 8,
    viewport + close-ups together) — past it settlement errors
    honestly instead of turning context into image carousel.  BARCODE
    READER (`core/barcodes.py`, ONE zxing-cpp home — vision cannot
    read code pixels, so QR's url reaches model only as decoded text)
    serves THREE channels: `decode` action reads codes on session page
    same three ways as screenshot (ref close-up / x-y-w-h region /
    viewport — no image injection, no shot budget); `decode_code` is
    payload-only TOOL over any public image url (fetches through
    inspect_image's gated fetch, text-only result — registered beside
    inspect_image on research_tier/has_images; named decode_CODE
    because 1D barcodes EAN/DataMatrix/PDF417 ride same call); uploads
    parser decodes PASTED images eagerly at parse time — payload rides
    first turn as `<decoded_barcodes>` text part, zero model action.
    zxing-cpp optional install: absent → honest feed errors, nothing
    else changes.  Takeover's input forwarding mirrors model's surface
    (click / wheel / type / key / back / forward / reload plus `drag`
    — user's pointer gesture on mirror maps to same
    down→interpolated-move→up primitive, so slider challenges are
    human-solvable in window too); coordinate mapping reads FRAME's
    own capture dimensions, never constant.  Open lane runs reader's
    public-url gate itself (`file://` never reaches `context.route`).
    Engine self-heals: "closed"-flavored failure drops poisoned
    context, next action relaunches; launch failure with locked profile
    kills stale holder of THIS profile, retries once; atexit hook
    closes browser on clean exits (granian workers skip it — launch
    retry is real net).  Tool packages importing this layer:
    `tools/browse` — ONE browser tool package (spec + session service +
    `read.py`, read SERVICE: knobs, guard, document conversion path
    — READING IS BROWSER-USE (user decision): `read` is session action
    over ACTIVE page (`open`/`tab new` first, then `read`; a multi
    chains `[tab new A, read, tab new B, read]`), DOCUMENT content is
    SEPARATE `fetch` action (pdf/office/data fetched direct, converted
    — browser never opens them — or `fetch download=<name>` converts
    captured download; page url on read errors with fetch recipe — one
    verb, one semantics, split 2026-11).  Old pooled one-shot
    `read(url)` lane (page_jobs, read cache, read_gate injection
    decision, rerank feed trim) REMOVED with it).
  - **llm/** — providers. `sdk/` holds ONE factory per SDK family
    (openai with both chat wire shapes + embeddings, anthropic, gemini,
    ark for volcengine multimodal vectors), centrally registered in
    `sdk.resolve()`; stream queue-bridge (`streaming.LlmStream`),
    canonical finish/usage contract (`usage`), prompt-cache shaping
    (`caching`), tiered structured-output gate (`jsongate`), embedding
    SERVICE (`embed` — config + server-side call; browser proxy is
    thin runtime route; `run_batch` carries thread-safe cache-aside
    LRU, (model, text) → vector, 256 entries, texts ≤1000 chars —
    funnel re-embeds same snippet heads round after round, repeats
    cost dict lookups, fully-cached batch reports `usage: None`),
    rerank SERVICE (`rerank` — `zjsearch.rerank` wires: `openai`
    default over `/rerank` industry convention —
    Cohere/Jina/bigmodel/SiliconFlow; `dashscope` native TextReRank,
    compatible-api's `/reranks` reachable via `path: /reranks`;
    browser's recall proxy is `POST /api/v1/rerank`, HMAC-gated like
    embed one), decision SERVICE (`decision` — named questions in one
    forward pass, `POST /api/v1/decision` browser proxy; client's
    helper is `lib/decision.ts`, helper-only by design until consumer
    lands), HMAC gate (`security`), shared route prologue (`http`).
    Adding provider = one module under `sdk/` with `factory()` + one
    line in `resolve()`.
  - **agent/** — provider-agnostic agent ENGINE. `loop.py` is phase
    machine (RESEARCH tool turns → WRITE turn; ask_user is first-class
    turn outcome) that YIELDS WIRE EVENTS; settle's usage tally lives
    in `tally.py`; `wire.py` is the
    CLOSED event set (open/think/say/calls/call/close/tasks/sources/
    answer/ask/gallery/related/memory/ctx/tags/usage/settle —
    misspelled event raises; `ctx` is storage-only resume checkpoint,
    CONTINUE contract below; `attachment` is storage-only conversion
    receipt landing uploaded file's extracted markdown in knowledge
    base — client ships bytes, only server's converter reads
    PDFs/Office); encode + EVENTS alphabet lives in CORE leaf
    `core/wire_format.py` (agent.wire re-exports — core.ndjson must
    not import agent engine to get validation); `executor.py` is
    tool-executor contract (generator → position-aligned
    `tool_results`); `echo/fences` carry cross-dialect reasoning echo
    payloads and stream fence splitter (openers precompiled — matched
    per streamed delta in hottest loop).  Every delta carries entry id
    and channel — client appends, never reconstructs.
  - **runtime/ + tasks/** — `runtime/` hosts and bounds a run
    (host/journal/profile); `tasks/` are concrete products ON engine.
    AI Search (`tasks/search/`: prompts/gates/tools/executor/route;
    THREE tiers, three products on ONE loop -- Search (speed:
    AI-Overview feel, one round, minimal toolset: search/calculate/
    calendar/ask_user/direct_answer/memory/record_findings/evaluate/
    set_deliverable, inspect_image only when request carries images),
    Deep Search (balanced: plan + ledger machinery, research tools,
    delegation), Deep Research (deep: widest round budget,
    decomposition, delegation) -- findings LEDGER on EVERY tier since
    tags became findings-only (see tag source below) -- tiers differ
    in budget/decomposition/toolset/output-shape; OUTPUT GRAMMAR is
    one (`spine.shape_ladder`: bold-lead opening, sections when facets
    warrant, lists/tables/callouts/diagrams by content, citations on
    load-bearing claims -- grammar names every structure EQUALLY to
    every tier); tier sets only DEPTH/coverage budget
    (COMPACT/MODERATE/THOROUGH -- no word counts anywhere, model sizes
    by content; overview tier IS speed rung, merged --
    `shape_ladder("overview")` normalizes to `"speed"` so both emit
    BYTE-IDENTICAL `<shape>` block); DELIVERABLE FLIP
    (tools/set_deliverable, EVERY tier's surface): model commits run's
    output shape (report/deck) mid-research, write boundary resolves
    winner in priority order -- reader template pick → reader direct
    pick (no later template pending) → tool's minted skeleton → defer
    to single write (`loop.run`'s synthesizer may return None, the one
    defer verdict; raised exception still settles error); FLIP ANNOUNCES
    ITS OUTLINE AT ONCE (2026-12): handler mints skeleton (fail-open:
    no skeleton, no flip, honest feed), emits `outline` event right
    there -- reader sees table of contents while research still runs,
    write boundary never announces it again -- tool result lists minted
    sections back so remaining rounds aim at them.  Request's
    `report` / `deck` flags are HINT to model, never route-minted
    outline (no model call before first turn): `<deliverable_hint>`
    block in researcher's run context asks for commit in first round;
    flagged request still earns table builder.  DIRECT-ANSWER PICK
    runs lane backwards: rail picker's pinned 直接回答 (direct answer)
    row rides same `action=shape` channel with `shape: "direct"` --
    endpoint withdraws pending template and shape, boundary's direct
    intent OUTRANKS model's minted flip (skeleton consumed and
    discarded, run defers to single write, canonical steer notice
    tells researcher; pick is temporal on EVERY run -- template picked
    after it announces own skeleton, flip after it loses to pending
    direct); drained steer's meta reaches back state-side through
    `handle.on_steer` (search route's round-boundary hook) so remaining
    rounds see withdrawal too: CONTINUE's restored outline clears
    (`state.route_outline`), model's set_deliverable lane drops
    dialect-only branch (guarded by `ControlBox.peek_shape` for
    pre-drain window), mints like any outline-less run.  Pick's steer
    carries STRUCTURED half (`meta={"shape": "direct"}` through
    ControlBox queue, spread onto drained steer event); that field
    folds client's `run.mode` BACK to run's birth PLAIN depth
    (`mode0`, captured at creation -- report/deck are formats on deep
    tier, fold strips format, tier stands) -- model's settled
    set_deliverable row folds mode forward, reader's withdrawal folds
    it back, both replay-stable off journaled events, so
    flip-then-revert run's settled record drops structure card like
    any never-shaped run's.  On run already carrying restored outline,
    tool only moves DIALECT (rail's own `set_shape` channel).  Client
    folds settled tool row into `run.mode`, rail structure card's gate
    -- one fold lights picker, TOC, DocumentView; picker's 直接回答
    row is card's birth face and CURRENT SELECTION display (model's
    flip adopts face only while reader picked nothing -- explicit
    direct pick is sticky, failed confirm reverts with 未送达 (not
    delivered) toast); AI Overview itself stays loop's zero-tool
    single-write task (no Searches state, nothing to hang machinery on
    -- its speed rung of shape_ladder untouched); executor splits into
    `registry` ([n]/dedup/gallery whitelist), `coverage` (task card's
    bidirectional-containment tracker), `feed` (writer's compact [n]
    block builder), `rank` (search_web RANKING CASCADE: engine order →
    BM25 via shared ranking core (`searx/zjsearch/ranking.py` —
    tokenizer/RRF classic bm25_reranker plugin uses too) →
    `zjsearch.rerank` endpoint re-scoring head-20 → embedding diversity
    pruning near-duplicate syndications — Bocha's cascade MINUS
    decision stage: per-candidate 4-noul gate removed with
    `sources_gate` feature, ranking stays mechanical, decision model's
    judgments live where model invokes them; every stage fails open,
    rerank rides searx's curl_cffi network layer with
    `zjsearch-rerank` network escape hatch, prompt tokens accumulate
    into settle's `usage.rerank` bucket.  EVERY rerank leg is BOUNDED
    (hung-gateway lesson: openai leg built fresh sync client per call
    with SDK's ~600s default INSIDE settlement drain — one slow rerank
    gateway stalled round's whole stream): both legs run on 4-worker
    dispatch pool under 20s budget, client cached per (base, key);
    OTHER rerank spenders (writer's context ordering, corpus packs)
    fold tokens into same bucket.  POOL IS SETTLEMENT'S SHAPE
    (2026-11): ranking cascade runs INSIDE each search's pool job
    (`gather._rank_job`) — one batch's settlements overlap
    rerank/embed legs instead of paying them serially on driver —
    `mcp_*` calls are pool jobs too (scan loop used to await each
    inline, ≤90s per call); `ModelAccount.record` takes lock (workers
    fold spend concurrently).  LONG-READ SPLIT: source block that
    ALONE exceeds writer's context cap split head-first at line
    boundary (`context._fit_context` — eviction loop's whole-blocks
    rule could never trim it); corpus and client's reading pane keep
    FULL text.  Cascade has CROSS-SEARCH MEMORY: diverse_order's
    embeds ride out of `_ranked` keyed by returned position,
    `build_search_feed`'s dup_gate spends them at mint point — fresh
    url whose vector clears `features.diversity.cosine` (0.92) against
    any ALREADY-FED source (`reg.fed_vectors`, LRU 64) is same story
    syndicated elsewhere: no line, no [n], existing number joins row's
    `dupes` — zero extra embed calls per search, inert without
    embeddings) and Searches facade) and AI OVERVIEW (`runs/overview.py`
    — FIXED QUICK TASK: one write turn over client-assembled context,
    zero separate design), plus `embed_route` and thread page.  Prompt
    layer is `ai/prompts/` — ONE home of product voice: `spine.py`
    (shared fragments + `block()` + `answer_contract` + `shape_ladder` +
    `now_line` — clock-bearing block zero-tool direct lane bakes at
    write time), `researcher.py` (lead's opener, blocks keyed off
    run's registered `toolset` frozenset), `subagent.py` (delegation
    persona), `notes.py` (run-level honesty notes),
    `report.py`/`deck.py`/`extractor.py`; every prompt string authored
    as triple-quoted document — never `("..." "...")` concatenation.
    TWO TOOL-TEXT CHANNELS (MCP instructions pattern for internal
    tools): tool's `description` carries call semantics, rides tools
    array; package's `INSTRUCTIONS` constant carries doctrine (search
    craft, reading rhythm, ledger semantics...);
    `tools.TOOL_INSTRUCTIONS` feeds system prompt's `<tool_notes>`, in
    registration order, byte-stable per toolset — researcher keeps
    only what SPANS tools (persona, method, tier round policy,
    few-shot recipes).  Tool implementations are self-contained
    packages under `ai/tools/` (one package per tool: spec + sanitizer +
    service; `core/`, `prompts/`, `runs/`, `api/` complete layout).
    CLOCK AND CALENDAR (tools/clock.py + tools/calendar.py, EVERY tier +
    overview surface): CLOCK is instant only (no args — date,
    HH:MM:SS, weekday, UTC offset, UTC, unix — split from composite
    calendar 2026-11 so bare "what time is it" stops paying
    lunar/almanac block); CALENDAR is lookup table — `date` accepts
    full `YYYY-MM-DD`, loose `MM-DD` (current year) or bare `DD`
    (current month; the "25号是周几" (what weekday is the 25th) shape),
    `offset_days` covers relative forms ("next Wednesday" = read
    today's weekday, add N); `find_suited` is AUSPICIOUS-DAY SCAN
    (挑吉日 — pick an auspicious day — in one call: next 60 days whose
    宜 (auspicious) lists name activity, hit-capped at 10, row labels
    itself with activity) — per-day probe cannot answer that shape;
    `list_terms` returns almanac's full EMITTED vocabulary (union of
    terms per-day lists actually produce, sampled over two years —
    richer, occasionally different from config's sort-order table),
    discovery surface model reads before scanning; every resolution is
    deterministic `datetime`/`ZoneInfo` ladder anchored to USER'S
    zone; explicit bad tz is fixable error; payload (mode-tagged
    now/date) rides call event for row's value card.  EVERY payload
    also carries LUNAR block (cnlunar, table-driven 1900–2100):
    ganzhi year/month/day + zodiac + leap-aware lunar month/day, day's
    solar term + next one, traditional lunar festivals (fixed (month,
    day) table — CJK audit's functional-data exemption — plus
    statutory feed; 除夕 (Lunar New Year's Eve) computed as eve of
    正月初一 (lunar New Year's Day), never assumed from month length;
    festivals never land in leap month), folk observances, traditional
    almanac (宜/忌 (auspicious/inauspicious), 吉凶神
    (auspicious/inauspicious deities), 建除十二神 (the twelve Jianchu
    officers) + 黄黑道 (yellow/black path days), 二十八宿 (the
    twenty-eight lunar mansions), 纳音 (nayin, the sexagenary sound
    tones), 彭祖百忌 (Pengzu's hundred taboos), 吉神方位 (auspicious
    deity directions), 胎神 (the fetal deity), 月相 (moon phase) — row
    renders almanac as LABELED CHIP ROWS (宜 ok-toned, 忌 danger-toned,
    officer/mansions/nayin as mono chips) beside lunar line, AND model
    quotes it for almanac questions — INSTRUCTIONS forbid researching
    external huangli APIs for fields payload already holds);
    STATUTORY WORKDAY verdict (chinesecalendar:
    `off`/`workday`/`makeup` with package's own holiday name;
    `coverage_until` names data's last announced day).  BOTH calendar
    deps OPTIONAL (absent install → block omitted, never faked);
    STALE-DATA doctrine taught in INSTRUCTIONS: for date past
    `coverage_until` (next year's arrangement not yet
    announced/loaded) model says so, falls back to web search — never
    infers holiday or make-up workday.  DATE/TIME DIVISION OF LABOR:
    `<today>` stays DATE-ONLY on researched tiers — byte-stable across
    same day's runs so prompt-cache prefix survives — CLOCK TOOL is
    freshness channel for instant (call-time answer, market hours,
    mid-run re-checks), CALENDAR TOOL for date facets; ZERO-TOOL
    direct lane bakes hour in instead (`spine.now_line` at write
    time), keeping zero-tool shape.  Weekday tables and zone resolve
    live in ONE place (`core/dates.py`), consumed by `spine` and tool
    alike.
  THE ARCHIVED SEARCH'S REST: `search_more(query, count)` rides every
  tier beside `search_web` -- each search_web archives its FULL ranked
  list (8 most recent, keyed by model's own query text); tool mints
  fresh [n]s for next unfed hits (registry, corpus, coverage, writer
  feed).  Promising-but-thin SERP deepens instead of forcing
  re-search with mutated keywords; unknown queries and exhausted
  lists answer honestly.  Thread LEDGER is SERVER'S:
  reads.thread_ledger mirrors client fold's gather over persisted
  findings events (last snapshot per run, active facts first, open
  gaps, one dedup, the 40/12 caps); run route assembles it where
  researcher prompt needs it -- client's uploaded thread_ledger field
  stays only as legacy fallback; fresh tab or scheduled run sees same
  context submitting tab had.
  DEPLOYMENT-DERIVED SEARCH SURFACE: `search_web`'s `category` enum
  is NOT fixed list — `available_categories()` (tools/search_web.py)
  derives it from `searx.engines` at spec-build time (every category
  ≥1 enabled-and-not-default-disabled engine serves; default-disabled
  engines never ride category fan-out, so category only they declare
  excluded); `parse_call` validates against same set — model sees
  exactly what deployment serves (35 verticals on prod settings, not
  the 8 old static tuple carried).  ENGINES behind verticals are
  `list_engines` tool (tools/list_engines.py): ONE read-only
  inventory call (categories with engine counts + every
  default-disabled engine with bang shortcut; row's expanded body
  renders STRUCTURED `inventory` payload as two directory grids —
  category cells + bang cells, `paid` engines carry accent API-billed
  tag — engine count in metric; plain text stays feed-only).  Exists
  for API-billed engines a deployment holds back
  (bocha/tavily/firecrawl/search1api/openfda ship `disabled` by
  default): bang doctrine in search_web spec and researcher prompt
  deliberately LOOSENED to "bang when user names an engine OR
  inventory shows a fitting held-back one" —
  verified live: model quoted rule, called list_engines first, ran
  entire Tavily-named research through `!tvlyn`/`!tvly` bangs
  discovered from listing.  PAID GATE (bangs cost real money):
  `paid_engines()` (tools/search_web.py) reads settings' per-engine
  `api_key` — universal marker of commercial engines (64 on prod) —
  `_search_plan` HOLDS !bang naming one until user approves: search
  settles as status `approval` (row reads 待用户确认 (awaiting user
  confirmation), minus icon family) with feed teaching ONE ask_user
  confirmation ("bocha 按调用计费,是否允许?" — bocha bills per call;
  allow?), run parks `awaiting` on ask, user's yes returns through
  normal clarify round-trip; model then re-runs with `paid_ok: true`
  (sanctioned search_web argument), setting STICKY `state.paid_ok` —
  one confirmation covers whole run.  Fail direction SAFE:
  process-restart resume rebuilds state, re-asks; children inherit
  lead's flag (they have no ask tool); enabled-by-default paid
  engines ride ordinary category fan-out, NOT gated (only bang is
  explicit paid choice).  Debug stage ships whole loop as 计费引擎确认
  (paid-engine confirmation) scenario (hold → ask → awaiting →
  clarifyTail paid_ok re-run); 长文提问 (long-text question) scenario
  replays full pasted research brief through real fold — QA surface
  for clamped run title.

- Wire protocol v2 (NDJSON, one JSON object per line, NEVER ends
  silently): events are TIMELINE OPERATIONS —
  `{"e":"open","id","kind": research|write,"round"}` opens entry;
  `think`/`say` deltas carry entry's id, ride bridge's 100 ms
  batching window (turn's leading delta relays at once --
  time-to-first-token never pays window; structural event pulled
  mid-window held for next call, never dropped, never reordered);
  `calls` announces entry's batch; `call` settles ONE call
  (`{id, call, status, n/chars/result/text/preview/label/ action/dupes}`
  — web_reader settlement rides it too: `chars` + `text` carry
  reading pane and reader-cache archive; `dupes` rides RE-search
  whose hits all already-numbered (no new `sources` emission): known
  [n]s let row still expand to what it found; reader read NEVER emits
  own event kind, closed set has no `page`, stale producer crashes
  stream by design; search_web settlement additionally carries
  AUTHORITATIVE LANES -- `direct_answers` (plugins' instant answers,
  stock quote's text form) and `infoboxes` (engines' entity
  infoboxes, title/content/url, content stripped to text) -- same
  facts feed block hands model ("Direct answers / Entity infoboxes"
  lead lines), rendered by row's answer box INSIDE fold, leading
  above result strip: what model receives, reader sees too, under
  same fold discipline as every other lane; also carries
  `more_results` — hits PAST feed window
  (title/url/netloc/favicon/content, no [n], never fed, never
  citable): row's result body lists them in ONE auto-fill ivory
  result grid beside fed cells (`ResultCellView`: title `<a>` +
  `Snippet` measured 2-line full-summary expand + host/favicon +
  `[n]` chip on fed cells, never `<a>` wrapping `<button>`); leading
  `direct_answers` render through shared `DirectAnswerCard`
  (`accent-soft` shell + engine chip + `compact` `AnswerSurface` over
  ivory `ANSWER_CELL` cells), also used by rail's `kind:"answer"`
  source card).  SUBAGENT rows address by `turn` (`calls`/`call`
  carry it -- since 2026-12 child's `think` / `say` / `close` too:
  fold keys sub row's text items by turn, delta-free replay rebuilds
  EACH turn's text off own close; before stamp a second turn's close
  read as repeat of first): delegation pump (`_interleave`)
  overwrites child events' ids with sub row's permanent gid — only
  ROUTES them into row — keeps child's per-turn entry id as `turn`,
  offset by handle's pass high-water mark (follow-up's loop restarts
  entry ids at 1); settlement lands on ONE batch (`turn`, in-round
  `call`), never same-position rows of every past round.  Child rows
  speak lead's full row vocabulary (pump routes lead's
  `display_item` builder into every child loop — `_noop_display`'s
  `q:""` stubs are for loops with no display, not for subagents).
  `browse` settlement rides same event: `page` {url,title} (where
  action left session), `img` (action's frame jpeg — screenshot's
  deliberate shot or mirror frame), `shot` (true on screenshot
  settlement: stream consumer keeps shot-marked img in event log —
  ZCode tool-result pattern, row shows image in replays — mirror
  frames stripped), `snapshot`+`n` (fresh outline + element count for
  open/snapshot/click-through navigation), `steps` (multi batch's
  per-step summaries; read step's `text` is wire-only document step
  pane renders and archives), `text`/`chars` for read action (clean
  content, archived under `url`).  `calendar` settlement rides
  `calendar` (mode-tagged now/date payload plus lunar block —
  ganzhi/zodiac, solar terms, festivals, statutory workday verdict
  with `coverage_until`, almanac riding for model — row renders value
  card, weekday localized through theme's `weekday_*` catalog keys,
  ISO dates left bare).  Session's pages JOIN [n] registry (open
  mints identity, read/wait_user register full text — writer cites
  what model drove; coverage + entries ride along; about:blank mints
  nothing).  `browser` mirror event ends wait window with one frame
  WITHOUT `wait_left`: countdown and mobile wait bar retire at
  window's end, not at next model action); `plan` is task card's
  AUTHORITATIVE snapshot; `findings` is FINDINGS LEDGER's
  authoritative snapshot (researcher's own distillation of what
  sources established — same snapshot-replace semantics as `plan`);
  `sources` global [n] registry (each item carries `turn` —
  producing batch's turn entry id, row join's PRIMARY key alongside
  `agent` discriminator, since first-pass child's turn numbers share
  lead's entry-id space — and `agent` ("lead" or delegation's S-key) +
  `round`/`id` back fallback triple for replays predating stamp,
  where absent reads as "lead"); `answer` deltas are writer's OWN
  buffer (narration never mixes in); `ask` is ask_user tool's
  question round-trip (run parks awaiting; one schema on every
  tier); `outline` lands at set_deliverable flip (carries `entry`
  that minted it) or at boundary-claimed pick; `settle` declares
  terminal state (`status: done|awaiting|error` + finish/usage/model/
  halt + halt_reason -- CLOSED machine key naming WHY guard ended
  research early: `stalled | time_budget | round_budget |
  loop_detected`; client's halts.ts renders it through i18n beside
  run footer).  Research run's settle also carries `timing`
  `{startup_ms, research_ms, write_ms}` — driver's phase marks, run's
  latency budget riding settle itself (each entry's `close` likewise
  carries `ms` and, when entry spoke, `first_ms`).  TOK/S PAIR:
  `close` also carries `tok` (entry's turns' canonical usage sum
  `{in, out, cached?, thoughts?}`) and `gen_ms` (summed generation
  windows -- first delta to stream end, per turn; tool rounds sit
  OUTSIDE every window; writer `close` folds usage too,
  `_write_attempt` calls `fold_turn_usage`), so client renders run
  footer's tokens-per-second (and AI Overview footer) off SAME
  canonical payloads Tally absorbs: fold sums lead entries' `tok.out`
  and `gen_ms` into `run.genByEntry` (keyed by entry id,
  replay-idempotent), `tokensPerSecond` divides their sums --
  compaction summary's spend rides settle only, has no entry,
  invisible generation is not speed metric.  DURABLE BOUNDARY
  (2026-12): every `close` also carries entry's WHOLE text — `think`
  / `say` on research entry, `answer` on write entry, each channel
  listed in order it first spoke — text DELTAS are LIVE-ONLY: store's
  `run_events` and run journal log run's STRUCTURE (speed run is
  30-40 rows, balanced run a few hundred; used to be 99 percent
  deltas, journal's 20,000-row cap truncated settle), `close` row is
  text's record, driver death mid-entry makes projection write
  missing `close` with partial text.  Client fold builds text step
  (or takes write entry's answer) from close ONLY when deltas built
  none — no-op on live stream; legacy log still carrying deltas reads
  as before; debug stage's `replay` scenario is delta-free shape.
  Tab still running pre-boundary bundle shows no text for runs stored
  after upgrade until reload: accepted one-reload deploy window, no
  compat bridge.  `decisions` batches run's DECISION RESULTS (model's
  own evaluate tool -- no framework pass judges any more) once per
  round — rail's 决策结果 (decision results) card renders them
  click-through; every decision speaks ONE NAMED-VERDICT-MAP protocol
  (`answers: {name: choice|score|noul}` +
  `record_questions: [{name, instructions}]` — evaluate tool's entry
  included; bare numbers normalize to noul), so client's one generic
  renderer covers every present and future purpose with zero
  per-purpose branches; in-card question line only appears when row's
  label fell back to raw key; `phase` moves 规划→检索→撰写
  (plan→search→write) spine (closed stage set has no `audit` --
  post-write citation audit and pre-write evidence check both
  REMOVED: framework verdict arriving after research can only badge,
  never fix; researcher verifies what it leans on through evaluate
  tool before stopping).  After settle only
  `related`/`memory`/`tags`/`usage` may follow (late set — follow-up
  box unlocks on settle, not on them).  Stream dying before first
  content event answers 502 (route PRIMES stream before responding).
  Route's streaming machinery (Ndjson writer, settle-tail replay
  gate, clarify drain) lives beside it in `search_stream.py`.  Every
  subscription drain emits `{"e":"hb"}` transport frame after 15 s of
  quiet (`RunHandle.heartbeat` -- NOT timeline op: never passes
  closed wire set, journal or projection, replay never sees it;
  client fold ignores unknown kind, its seq watermark skips seq-less
  line while watchdog counts it as liveness), `touch()` rides it --
  attached reader keeps detach grace alive exactly like POST
  keepalive, which stays as proof for tab whose socket died.

- Client mirror is `features/ai/engine/useAiSearch.ts`: dumb renderer
  over timeline ops — steps mirror entries one-to-one (research entry
  = its think segment + intent line + call rows), answer buffer is
  own field, `settle` IS terminal state (old
  answerFrom/pending/thinkOpen reconstruction heuristics died with
  old protocol).  提交即 POST (submit-is-POST): two pre-send store
  reads (attachment inheritance, metadata recall) race
  `RECALL_BUDGET_MS` (1.2s, `withBudget`) — cold store's boot
  degrades to metadata-less POST (every field's absence tolerated)
  instead of holding submit hostage; boot keeps running for run's own
  recording; raced work never cancelled (pgPromise memoizes; next
  submit finds store warm).  Clarify round-trip seeds `clarify` step
  (confirmed direction) at answered run's timeline head; task card is
  STATUS-ONLY (pending dot / active ping / done check / `missed`
  warning — subtask that never gathered a source is NOT flipped to
  done); research box OPEN through research phase, FOLDS moment
  writer takes over (`phase: write` — answer/report becomes focus,
  record one click away; explicit user toggle always wins;
  write-turn spinner lines / report document carry silence).

- AI run's RIGHT RAIL is one uniform surface (five sections plus
  browser session's TRANSIENT card pinned FIRST while it lives,
  OUTPUT STRUCTURE card standing through EVERY run's whole life —
  shape picker during research on all three tiers since deliverable
  flip; every settled record keeps card as run's FORMAT RECORD:
  shaped run wears its identity face (active structure with section
  rows when outline landed, bare identity otherwise), plain run wears
  direct-answer face — section never a hole, one section language —
  icon+title+count header, 13px body rows, cap-and-expand): 浏览器实况
  (browser live — browse mirror: live frames, takeover entry, mobile
  wait bar; unmounts at settle) → 已确认方向 (confirmed directions —
  clarify archive) → 调研计划 (research plan — task card, plan order,
  never capped) → 研究发现 (research findings — findings + 未决缺口
  (open gaps) read as colored DOTS, closed ones as checks; facts
  render inline [n] marks as accent chip BUTTONS; gaps card's 继续调研
  (continue research) chip launches follow-up run on open gaps --
  `composeGapsFollowup` in ledger.ts builds message, both hosts
  thread `onGapsFollowup`, follow-up POST's thread_ledger handoff
  carries questions) → 来源 (source cards) → 决策结果 (decisions,
  diagnostics sink last).  Every list reads NEWEST-FIRST, caps at 4
  rows (`useCapExpand` state owned by run section so citation click
  can force it open).  Aside is FIXED-HEIGHT internal scroller on lg
  (`lg:h-[calc(100vh-3.5rem)] overflow-y-auto`) — NOT max-h: flex
  children never shrink below content, capped box just clips paint,
  bottom sat unreachable under floating composer; composer confined
  to answer column at lg (`lg:me-[22rem] xl:me-[26rem]`) so it never
  covers rail.  Citation-locate chain ([n] chip → expand caps →
  scroll rail's own scrollTop → `data-ai-flash`) runs on
  `setTimeout`, NEVER on requestAnimationFrame — starved/jammed
  compositor (occluded tab, in-app webview, where rAF verifiably
  never fires) must not break jump (same doctrine as Collapse's
  120ms fallback).

- AI Overview client (package `./ai` overview card) consumes SAME
  NDJSON timeline (hook adapts it into card's raw-text rendering
  contract: `<think>` markers + tail meta sentinel synthesized
  client-side from `think`/`answer`/`settle` events).

- Boot skeleton (`zjsearch/skeleton.html` + `.zjs-boot` block in
  `src/styles/boot.css`) is **geometry mirror of the real results page**, not
  invented loading screen — covers only JS-boot window
  (server flush → module executes), must share every layout decision
  with `ResultsPage`: slim header strip rides family page frame
  (`--frame-measure`, package tokens — `.zjs-boot-top` mirrors
  `.zjs-results-header-row`), results shell keeps its 80rem measure;
  BOTH search shapes render it as one 3.5rem row (brand at `text-xl
  sm:text-2xl` for `classic`, `text-lg sm:text-xl` for `ai`, + ghost
  HeaderActions circles).  Classic query pill (`shadow-card`,
  column's full width — answers lane's and result rows' own measure)
  heads results column above tab row — `.is-classic .zjs-boot-q`,
  with real pill's own `mt-2` gap — and `.is-classic .zjs-boot-shell`
  uses results main's `px-4` + column's `pt-4` so ghost pill/tabs
  land on real coordinates; ghost category-tab (first tab
  amber-underlined) + filter + meta + suggestion rows carry real
  ink's one-rem content-line inset (`margin-inline-start: 1rem`);
  ghost action circles sit at real cluster's gaps; ghost TopNav 57px
  tall like real header; card bars in exact `ResultSkeleton` rhythm
  (url / mt-1 title / mt-1.5 snippet ×2 / mt-2 engines pill), right
  rail reserved width-only (20rem at lg, 24rem at xl).  Skeleton is
  SHAPE-KEYED — `boot_shape` (set by each template before include;
  streamed search resolves it from `ai_mode`) selects one geometry
  family per page surface, each mirroring its LOADED page: `classic`
  (results shape above); `ai` (AI takeover — slim strip header, run
  title in real query text, CLAMPED to three lines exactly like
  loaded run section, process row, THREE-segment phase strip, OPEN
  research box holding only planning note, sources rail as ONE column
  of four 188px cells at every width — AiSearchSources-Skeleton's
  exact footprint, starting level with research column at lg like
  real run section's flex row); `thread` (TopNav bar header + same
  run ghost with holding-bar title, in thread's own 48/68/72rem
  measure); `doc` (debug overview's reading column); `hero` (centered
  greeting + ask card — also what four drawer pages' addresses boot
  into: `/knowledge`, `/preferences`, `/stats` and `/info/…` resolve
  to HOME + open drawer, so their templates set `boot_shape = 'hero'`;
  drawer itself slides in when React mounts, its own `PanelSkeleton`
  covers chunk load); `note` (404's nav-less centered notice).  AI
  run starts from BOOT payload (start gate ignores `pending` — server
  skipped classic fan-out), so research begins during boot
  round-trip.  THREAD PAGES ARE KEYED BY THREAD (share page by
  token): thread→thread navigation swaps payload on SAME route --
  without key takeover instance survived, its once-per-page resume
  never re-fired (reader stayed on old thread under new url); remount
  replays resume boot path runs.  Three-way swap static skeleton →
  React pending → real results must never shift layout: change
  `skeleton.html`, `.zjs-boot` CSS and mirroring client pieces
  together in one change, re-verify at mobile / lg / xl widths
  (no-JS preview of streamed early chunk up to `<!--zjs-shell-->`
  with scripts stripped — stylesheet relinked to live instance —
  keeps skeleton on screen).
- SKELETON COVERAGE IS UNIVERSAL: every reachable surface renders its
  OWN real shape while loading — never blank pane, lone spinner, or
  (worst) dishonest empty state.  Mechanics: geometry lives ONLY in
  boot.css's standalone `.zjs-boot*` classes; three renderers
  assemble them — server shell (`skeleton.html`, direct-visit boot),
  `components/BootGhosts.tsx` (TSX building blocks), two client
  assemblers: `PageFallback` in app.tsx (lazy chunks' ghost — results
  / thread / debug — incl. AI takeover via `globals.ai_mode`, plus
  payload-less boot and hero ghost under drawer page whose home page
  is still loading) and drawer's `PanelSkeleton` (shape from panel
  URL while fetch runs, from payload for chunk load).  In-flight
  views join contract: knowledge page's directory/search/memory views
  take `loading` (null store data renders `BootRowsCard` ghosts,
  never final empty state — kind listings and tag graph carry their
  own); run inspector's answer body ghosts while evt log loads; AI
  thread page's async resume rides `ThreadGhost` (BootRunBody).  New
  surface ships with its ghost in same change; load state rendering
  empty message while data still in flight is a bug.

- Data contract lives in `searx/templates/zjsearch/data/macros.html`,
  mirrored by TS types in `client/zjsearch/src/lib/types.ts`. **Keep both in sync.**
- Macros apply server filters during serialization: `image_proxify`,
  `favicon_url`, `get_pretty_url`, query highlighting
  (`title_html`/`content_html` are escaped HTML — render with
  `dangerouslySetInnerHTML`).
- Client-side navigation (`src/lib/router.tsx`) fetches same URLs,
  extracts embedded page-data JSON from HTML response; on network
  failure falls back to full page load.  Search parameter
  encode/decode + shared page fetch live in `src/lib/searchParams.ts`
  (GET URL, POST form body, infinite-scroll pager all derive from one
  entry list).
- Client settings come from base64 `client_settings` attribute on
  module script tag (`get_client_settings()` in webapp.py).  Its
  `theme_static_path` is hardcoded to simple theme; ZJSearch resolves
  own assets from theme root, does not use that field.
- i18n is theme-owned: `client/zjsearch/src/lib/i18n/instance.ts` is
  runtime (context, `useT()`, locale fallback); `src/lib/i18n/`
  composes domain wordbooks from `en/<domain>.ts` (`en<Domain>`) and
  `zh/<domain>.ts` (`zh<Domain>`) via `en.ts` and `zh-CN.ts` —
  `en.ts` is source, defines `StringKey` union; `zh-CN.ts` must
  implement it fully; every other locale falls back to English.  AI
  reply language follows SAME two-language rule server-side
  (`language_directive` in `searx/zjsearch/ai/prompts/spine.py`
  mirrors `themeLocaleTag`): zh* → Simplified Chinese, everything
  else (incl. zh-Hant) → English.  Add new keys to matching
  `en/<domain>.ts` module first (then `zh/<domain>.ts`; create new
  domain pair + barrel spread entry if none fits — not in barrels),
  render via `useT()` / `t("key")` — unknown keys are compile errors.
  `t(key, params)` interpolates `{name}` placeholders (DESIGN.md §10
  family API).  Adding a language = one new catalog file + one entry
  in `CATALOGS` / `themeLocaleTag()`.
- Knowledge/Preferences/Stats/About are DRAWER PAGES — slide-in
  drawer (`src/features/overlay/OverlayProvider.tsx`) is their ONE
  shell; no standalone page design (retired 2026-12: page components
  render panel only — no `embedded` branch, no page headings, no
  page-route branch in `Pages`).  Opened from header: panel fetches
  page-data, URL stays unchanged.  OPENED BY ITS OWN ADDRESS: router
  resolves URL to home + drawer; payload rides `router.panel` (never
  page route), home page fetched under it, address bar keeps drawer
  URL (reload and bookmarks reopen it) until drawer closes —
  `releasePanel` then hands home page `/` address (replaceState, no
  refetch, no remount); back/forward away withdraws panel, drawer
  goes with it.  Which payload opens as which panel injected by
  `app.tsx` (`renderPage`) — overlay module never imports pages
  (keeps lib→page cycles impossible).  Internal links inside panel
  browsed within panel (click-capture in OverlayProvider.tsx).
  Sanctioned cross-cutting surfaces are TWO: overlay context —
  `features/overlay`'s `useOverlay()` may be consumed from
  `components/` (Shell header actions, footer) and other features
  (DebugPanels) — context provider consumed via hooks is accepted
  decoupling (do not thread `openOverlay` callbacks through props) —
  and package `@hezhijie0327/zjdesign/ai` presentation domain (ONE AI
  answer/document surface: overview card, `MarkdownAnswer`,
  `ThinkScroll`, run footer, galleries, attachment lightbox, halt
  labels, deck/report document views), consumed downward by
  `features/results` and `features/knowledge` alike; renderer with
  second implementation is bug it prevents.

## v1 API error contract (and AI stream failures)

Every `/api/v1` failure answers ONE JSON shape
`{"error": "<code_name>", "message": "<caller-facing detail>"}`
(`apikit.api_error` / HTTPException handler; `/api/` 404 handler
preserves abort's `description` in `message`).  AI stream routes
share it too: run dying before loop has spoken answers 502 JSON
`{"error": "upstream_error", "message": "AI upstream error: <reason>"}`
(`ai/api/http.py::upstream_error_response`, `jsongate.reason_of` caps
at 500); missing `q`/`context`, unknown runs, unknown journals abort
with explicit descriptions.

- TWO-PHASE ADMISSION (2026-12): `POST /api/v1/runs` only admits run
  -- request thread parses and authorizes body, mints run key,
  answers `202 {"run_key": ...}` (key rides `X-Zjs-Run-Id` header
  too); nothing slow or model-bound sits behind it (measured 3-5 ms).
  Driver thread builds run (store recall, attachment conversion,
  projection, tool surface, loop), publishes into handle; client's
  stream is ATTACH ENDPOINT's first subscription
  (`POST /api/v1/runs/<run_key>/stream {tk, run_key, after_seq: 0}`),
  primed there -- 502 contract lives on that endpoint.  Every run
  goes through run host, AI Overview included (its handle
  short-lived: `linger=False`, grace as its terminal TTL); no
  request-thread stream any more.  Driver publishes nothing before
  loop has spoken; rebuilds run that carried images ONCE without
  them under same run key when transport rejected it (first research
  entry closing without `first_ms` is signal).  `request_id` in body
  is idempotency key: resend of admission server already accepted
  (202 never arrived) returns SAME live run; admission map is
  process-local.  `Searches` built on request thread (its search
  workers clone that request context); driver fills knowledge
  context through `state.apply_recall`.

- Failure AFTER NDJSON stream opens cannot change HTTP status: rides
  `settle` wire event.  Agent loop preserves provider / transport
  error (e.g. `APIStatusError: {"code":"DataInspectionFailed",...}`)
  in `settle.halt` (`_clean_error` truncates to 600 chars;
  research-turn `died` errors ride `carried_error`) instead of
  replacing it with old generic `the model returned no answer text` /
  `the AI stream was cut before any content`.  v1 route/run-host
  forwards event unchanged; projection records real error in
  `schedule_runs.detail_json`.  `halt_reason` remains closed
  machine-key set for guard halts.  SURFACE FENCES (2026-12 audit):
  run POST's `thread` id must match minted uuid shape
  (`[A-Za-z0-9_-]+` -- anything else degrades to fresh conversation)
  because it joins on-disk attachment paths; inline (no-id)
  attachment entries ride same ~20 MB envelope files/upload route
  enforces; attachment writer re-validates both ids, drops oversized
  bytes; run journal's `run_index` carries owning account
  (lightweight ALTER); thread-addressed replay filters on CALLER's
  identity -- journal was one accountless surface;
  `MAX_CONTENT_LENGTH` (128 MB) bounds every JSON/multipart body;
  shared AI prologue clamps q/context; SSRF gate re-runs PER REDIRECT
  HOP (`core.guard.gated_hops`, 4-hop budget) on three fetched lanes
  (images / decision assets / documents) -- curl's auto-redirect
  would carry public url that 302s to intranet address straight
  through gate; embed backfill drains EVERY account's pending set
  (in-thread contextvar resolution chased shared account forever on
  oidc).
- Client renders every failure through `errorMessage(error, fallback)`
  in `lib/http.ts` (`HttpError` / `WireStreamError` →
  `HTTP <status>: <api message>`; JSON bodies unwrap `message` →
  `error` → text, 500-char cap).  Every displayed error site (AI
  failure boxes, drawer/router loads,
  schedule/template/memory/account/preferences/stats mutations,
  attachment uploads) uses it.  Memory/delete/reset calls return
  Promises, toast success only after API resolves; failures toast
  API message.  Never reintroduce generic `save failed` toasts,
  plain-text API errors, or swallow mutation rejections.

## Scheduled tasks (cron) — `searx/zjsearch/schedule/`

Server-side cron scheduler for unattended AI research runs.  ONE task
kind is AI research prompt; web-page monitoring is prompt scenario
model runs with own browse/read tools (no separate watch job, no
snapshots/diffs).

- Storage: `store/migrations/0007_schedules.sql` — `schedules`
  (`account_id, id, name, kind='ai', enabled, cron, timezone, spec_json`
  with `{q, mode, lang}`, `next_run_at, last_run_at, last_status`),
  `schedule_runs` (`trigger cron|manual, scheduled_for, started_at,
  finished_at, status running|done|awaiting|error|skipped, thread_id,
  run_id, summary, detail_json`).  Both tables in `db.reset` (account
  reset / admin wipe).
- `cron.py`: stdlib 5-field parser (lists/ranges/steps, 0/7 = Sunday,
  Vixie DOM/DOW OR rule) + `zoneinfo` next-run (`next_after`/`next_runs`;
  DST resolves through real wall-time epochs, nonexistent times
  skipped).  `config.py`: optional `zjsearch.schedule` block, defaults
  `enabled: true`, `max_workers: 4`, `max_per_account: 20`,
  `misfire_grace_seconds: 3600`, `run_history_keep: 30`; `available()` =
  store configured + schedule enabled
  + AI search configured/SDK importable.
- `worker.py`: single daemon tick thread started from
  `schedule.install(app)` (idempotent).  `repo.claim_due` advances
  `next_run_at` with conditional UPDATE inside `write_tx` (CAS);
  missed occurrence past grace window records `skipped`; task with
  active `running` run records `skipped` instead of stacking; jobs run
  on daemon threads bounded by `BoundedSemaphore(max_workers)`
  (saturation → skipped) under `auth_service.run_as(account, ...)`;
  `trigger_now` answers 409 while run active; boot marks leftover
  `running` rows `error`; `finish_run` prunes history to keep limit.
- `runner.py`: builds same `POST /api/v1/runs` body a browser sends —
  new `uuid4` thread + `run_no: 1` per trigger (every run is FRESH
  standard AI thread, never reusing previous one), stored composer mode
  mapped to `mode`/`report`/`deck` (`report`/`deck` → `mode: "deep"` +
  flag), `clarify_state: "skipped"`, `live_recall: true`, task
  timezone; prompt passed verbatim (no `{date}` placeholder —
  researcher prompt carries date).  Invokes route in-process via Flask
  test client with account's session cookie (OIDC) +
  `security.issue_token()`; admits run (route's 202), then reads
  NDJSON off attach endpoint to settle; `RunProjection` writes
  threads/runs/run_events, so `/thread/<id>` (live during execution),
  Me→研究 and knowledge base work unchanged; `awaiting` (ask_user /
  paid-engine gate) recorded, linked for manual continuation.
- API (`schedule/api/routes.py`, HMAC token gate): `GET/POST
  /api/v1/schedules`, `PATCH/DELETE /api/v1/schedules/<id>`, `GET/POST
  /api/v1/schedules/<id>/runs` (history / run now), `POST
  /api/v1/schedules/preview` (cron/timezone validation + next 3
  runs).  `capability()` adds `schedule: {tk, modes}` to page-data
  `globals` via `ai/_capabilities` + macros; hidden when unavailable.
- Client: Me → 定时任务 tab (`features/schedules/SchedulesSection.tsx`,
  `ScheduleFormDialog.tsx`, `SchedulePicker.tsx`, `cronPresets.ts`,
  `lib/schedules.ts`).  Row: mode gear + cron/timezone eyebrow, serif
  name (click opens edit), one-line prompt, state chips (status /
  next / history toggle), latest result link, compact timeline
  history; right side = enabled Switch + play/edit/delete icons.
  Create/edit share ONE `FormDialog`: name, prompt, compact
  `Segmented` 3-tier research depth beside schedule frequency,
  interval/time paired with timezone, cron presets or custom cron
  with live next-run preview; timezone is IANA Dropdown; enabled
  switch lives on row (not in form).  Time field uses ZJDesign's
  `TimePicker` (published in `@hezhijie0327/zjdesign` 0.6.0 after
  `DatePicker`); research depth stores composer wire mode
  (`report`/`deck` map to deep tier's output shapes).  Threads
  produced by scheduled run carry 「定时任务」 chip in Me→研究
  (`reads.list_threads` derives `scheduled` from
  `schedule_runs.thread_id`).
- MEMORY SURFACE is persona-scoped, write-disciplined (2026-12
  overhaul).  CONTRACT: facts = ABOUT THE USER (identity, standing
  interests, ongoing projects) or, host-bound, source notes;
  procedures = user preferences or host-bound site recipes; lessons =
  search angles that worked.  `gap` kind RETIRED (open questions live
  in findings ledger + 继续调研 follow-up) -- migration
  `0010_memories_drop_gap.sql` deletes stored rows.  ALL THREE write
  paths teach user-only facts, never world conclusions (answer and
  knowledge base hold those): tool spec/INSTRUCTIONS
  (`ai/tools/memory.py`), extractor prompt (`ai/prompts/extractor.py`
  -- "a persona extractor, not a notebook"), projection (post-settle
  findings-gap → memory loop removed).  Researcher's memory snapshot
  block injects only persona kinds, RANKED BY RELEVANCE (Mem0
  retrieval-first doctrine): route passes
  `memory_cap.rank_memories(user_memories, q)` -- rows whose content
  keyword-matches run's question, capped at 8 (`SNAPSHOT_CAP`);
  irrelevant persona is prompt noise, long tail stays reachable
  through memory tool's search (reads full live pull).  Rows TAGGED
  AT WRITE TIME (Mem0 metadata doctrine): every save event extractor
  mints carries exchange's concept tags (`event["tags"]`); memory
  tool accepts 1-4 `tags` per save; projection persists them --
  persona graph's lens, no consolidation pass needed.  AI Dreaming
  (idle-time store consolidation: worker/executor/整理 button)
  explored and REMOVED -- persona store stays small through
  write-path discipline (per-save near-dup funnel + extractor's
  0-3/0-2 caps + 50-row snapshot cap); GitHub dreaming
  implementations (Letta sleep-time-compute, mnemo-cortex, MemOS) all
  target raw-conversation memory accumulation we do not have; idle
  LLM pass over ≤50-row store is over-engineering.  Do not
  reintroduce it.  Me→记忆 tab is ONE surface, library view's shape
  (2026-12; 时间线/画像 view switch explored and removed):
  ALWAYS-VISIBLE persona graph card above card list -- click filters
  rows in place; tags ride add/edit form, arrive on model saves.
  Time-axis card (day buckets, click-to-filter) and kind-count chip
  row explored and removed as clutter.  TAG-GRAPH LENS IS THE
  PACKAGE'S (`@hezhijie0327/zjdesign` ≥ 0.7.0): `TagGraphCard`
  (resident collapsible card -- canvas force sim, constellation
  layout, sleep gate, selected tag's one-hop neighbor panel) +
  `coTagGraph` (client-side builder over any `{tags}` rows) live in
  design system; all three drawer tabs wear it -- 资料 over server
  aggregation (`graphSnapshot`), 记忆 over memory rows, 研究 over
  thread directory's tags (`listThreadTags`, click filters
  `visibleThreads`); app-local `TagGraphView` deleted with extraction.

## Client code organization (keep it this way)

Four layers, dependencies point strictly downwards; imports use `@/`
alias (`tsconfig.paths` + vite `resolve.alias`), never deep relative
paths:

- `src/lib/` — foundations: `types.ts` (server contract),
  `pageData.ts`, `searchParams.ts`, `router.tsx`, `i18n/`,
  `categories.ts`, `cookies.ts`, `settings.ts`, `theme.ts`,
  `format.ts`, `link.ts`, `motion.ts` (old `weekdays.ts`
  getDay→`weekday_*` table retired 2026-12: last consumers moved on,
  catalogs keep language).  Never imports from `components/` /
  `features/` / `pages/`.
- `src/components/` — UI shared across pages (Shell, Link, SearchBox,
  SearchControls, Dropdown, CopyButton, HelpModal, Brand, CategoryIcon,
  ClampReveal, Collapse, CapList, SettingParts, Tape, …).
- `src/features/<domain>/` — cohesive feature modules with colocated
  views, pure logic, hooks: `overlay/` (drawer, panels injected by
  app.tsx), `ai/render/` (ONE shared AI answer/document surface —
  sanctioned cross-cutting domain noted above), `results/` (layout.ts
  detection, ResultsView, MixedFlow, CardList, ResultRow, cards/,
  answers/, image/, grids, infobox/debug/suggestions; AI Overview
  contract lives in `ai/render/aiOverview.ts`).  Pure logic modules
  belong in `lib/` (`calculator.ts`), not under features/.
  PLACEMENT DOCTRINE (ZJBlog DESIGN.md §12): `components/` is
  cross-page ONLY — component with single page consumer folds into
  that page's file ([classic|AI] switch lives INSIDE AskCard — its
  only renderers are two ask-card hosts); `features/<domain>/` owns
  real domains; lib modules are lowercase topics; named exports only,
  zero `export default`; no barrel files.  Legacy-compat shapes
  deleted with their era, not carried — no old-name mapping survives
  rename (old stored threads degrade to fallback row view).  SPLIT BY
  MODIFIABLE UNIT, never by line count: one file = one responsibility
  a change can touch alone — 400-line file carrying three
  responsibilities splits; 900-line single-purpose renderer stays.
  Multi-component family file (`*Parts.tsx` pattern) legitimate ONLY
  while members always change together.  Page-private pieces sit in
  sibling files next to page (`pages/results/`, `pages/preferences/`),
  not inside page root.  Names precise: file/function/variable names
  its responsibility (`wireNormalizers`, `runStream`, `mirrorParts`),
  never abbreviation or word codebase already uses for something else
  (`cap` meant clamp — capitalise helper is `capitalize`).
- `src/pages/` — thin route composition roots (state + event handlers +
  layout wiring); page-private pieces sit next to page
  (`preferences/` → PreferencesPage + `usePreferencesForm` + `tabs/`).

- Knowledge drawer list tabs (资料, 研究, 记忆, 模板, 定时任务) paginate
  client-side at fixed six rows via `lib/paging.ts`
  (`KNOWLEDGE_PAGE_SIZE`, `usePaged` + package `Pagination` — never
  `CompactPager`, 1-based `page`/`pageCount` mapped from 0-based
  `usePaged` state; page clamps when list shrinks, resets on
  query/filter changes).  Keep any new list tab on same
  constant/pager (`MePage` reading list too).

Naming: components PascalCase (one primary export per file), hooks
`useXxx.ts`, pure logic camelCase `.ts`, locale catalogs named by
BCP-47 tag.  Export only what other modules need.

## Conventions

- **Commit messages follow Conventional Commits** — `feat:`, `fix:`,
  `chore:`, `docs:` (optional scope fine: `feat(zjsearch): …`).
  NEVER copy upstream SearXNG bracket style (`[feat] …`, `[fix] …`)
  dominating this repo's history: upstream convention is not ours;
  agents inferring style from `git log` get it wrong.  Multi-line
  messages go through `git commit -F <file>` (backticks in
  shell-quoted `-m` fire command substitution).  Batch commits, push
  ONCE per unit of work — every push to `zjsearch` rebuilds image.
- Jinja macros need `with context` imports to see render variables;
  macro output is Markup (never escaped); `|tojson` only safe way to
  embed dynamic values — hand-built JSON must place `, ` separators
  **between** items, never before closing brace.
- **Static-root publishing contract**: served bundle URLs live at
  static root (`/static/zjsearch.min.js`) because `webapp.custom_url_for`
  only maps filenames existing in `searx/static/`. `tools/assets.ts`
  closeBundle publishes EVERY root-level `zjsearch*.min.{js,css}`
  artifact plus `assets/` (KaTeX fonts, any other Vite asset) and
  `chunk/` there.  NO worker artifact any more: knowledge store moved
  to server (`searx/zjsearch/knowledge/`, SQLite + zvec), so no
  WASM/FS bundles ship with frontend. `dist/chunk/` stays: junction
  target on Windows local flow.
- Streamed search page fails SAFE: late-chunk serialization error
  (malformed result field reaching a macro) makes
  `searx.zjsearch.stream` emit recovery `page_error` payload whose
  message is SANITIZED (fixed/generic string -- `str(exc)` would
  publish template paths, internal messages to anonymous client;
  client falls back to own generic line when message empty) (leading
  `</script>` closes script failure may have left open; client
  prefers LAST parseable `#page-data`, see `parseEmbeddedPageData`).
  Never let streamed response end silently after shell — client
  would hang pending forever.
- **`#page-data` payloads are SINGLE-USE** — load-bearing for SPA
  searches: `main.tsx` removes document's `#page-data` when boot
  payload consumed directly (not pending); router's pending-consumer
  removes every element it has read.  Why: element lives in ORIGINAL
  document forever during SPA navigation — when new search's pending
  boot payload applies, consumer's "late chunk may already sit in
  the DOM" check would find STALE element, re-apply OLD page over
  fresh navigation.  Symptom (before contract existed) was exactly
  "SPA search looks broken": search from homepage flipped view back
  to homepage for whole engine round (results popped in late with no
  skeleton), re-search from results page kept showing previous
  query's results, back/forward restored mismatched content.  Same
  router path also routes fetched `page_redirect` / `page_error`
  payloads like boot path does (boot path always did; `load()` gained
  it in same fix).
- Theme style light/dark uses `simple_style` cookie; `black` is OLED
  black (html gets both `dark` and `black` classes).  Auto = no cookie +
  system setting.  `dark`/`black` classes rendered SERVER-SIDE into
  `<html>` tag (`base.html` reads preference), so streamed boot
  skeleton paints in user's palette with zero JavaScript — optimizers
  deferring inline scripts (e.g. Cloudflare Rocket Loader) must not
  flash light skeleton; all zjsearch inline scripts carry
  `data-cfasync="false"` for same reason.  Inline head script in
  `base.html` (also exempted) syncs auto mode, live toggles, mirrored
  by `applyThemeStyle()` in `client/zjsearch/src/lib/theme.ts` — keep
  both in sync.
- `POST /preferences` form semantics (upstream `Preferences.parse_form`):
  absent booleans false; absent `category_*` clears category
  selection; **`engine_<name>__<category>` and `plugin_<id>` are REVERSED —
  posted key marks that engine/plugin as *disabled***, every omitted
  key re-enabled (save must always post complete disabled set); other
  absent key/value settings left unchanged.  Preferences UI
  auto-saves (debounced) with these semantics — no save button;
  initial mount must NOT post (would flip engines/plugins).  Saves go
  through `fetchText` (`lib/http.ts`), so failed POST shows red
  "save failed" toast instead of false 「已保存」 (Saved); next change
  re-fires debounced save.
- Results hotkeys (default / vim, see `src/features/hotkeys.ts`) must
  not fire while focus is in text inputs; hash-only changes
  (`#image-viewer`) ignored by router's popstate handler.
- Search box autocomplete follows Google interaction contract
  (SearchBox): ArrowDown/Up walk suggestions PLUS one extra slot —
  typed query itself — so navigating past ends restores what user
  typed; selected suggestion written INTO input with untyped suffix
  selected (continued typing replaces it), Enter submits displayed
  text, Escape restores typed query and closes.  Debounced fetch keys
  on typed baseline, so navigation never re-fetches;
  `event.nativeEvent.isComposing` short-circuits whole handler — IME
  composition (pinyin candidates) owns Enter and arrows.  On NATIVE
  input, suffix selection rides input's own selection range with
  transparent `::selection` background (sits on input UNCONDITIONALLY
  — site's global accent ::selection would otherwise paint fallback
  path with tan block).  On Lexical ask surface, same contract rides
  editor's one-shot `selectTailFrom` import contract (ZJDesign's
  ExternalSync: programmatic import REPLACES root —
  `$convertFromMarkdownString` inserts without a clear — and selects
  tail); combobox keys (arrows/Escape/committing Enter) captured
  BEFORE Lexical sees them; editor's OnChange echo of programmatic
  import must not clear suggestion selection — host's `onChange`
  gates on `value === query`.  Dropdown itself surface-gated:
  homepage hero and results page's pill keep it; AI hero disables it
  (`disableAutocomplete` — ask is not keyword query).  THEME'S OWN
  AUTOCOMPLETE is `GET /zjsearch/suggest?q=…`
  (`searx/zjsearch/suggestions/`): client asks it FIRST, falls back
  to stock `/autocompleter` only when it fails (old python, partial
  deploy), so box never goes silent.  Package splits PROVIDER layer
  (`providers/`: one module per provider family behind row contract
  `{text, title?, subtitle?, img?}` — Google answers rich entities
  from its `client=gws-wiz` payload via `providers/google.py`
  (`zh`/`zi`/`zs` → title/kind/thumbnail), Brave from its `rich=true`
  suggest shape via `providers/brave.py` (`q`/`name`/`desc`/`img`),
  Bing from its `ext` fields via `providers/bing.py`
  (`ext.des`/`ext.t`/`ext.im`, request riding curl_cffi impersonation
  — plain client gets Bing's 204), Wikipedia from its REST search
  (`providers/
  wikipedia.py`: page title + description + thumbnail,
  wiki host picked through stock backend's locale traits — SHADOWS
  stock `wikipedia` backend), Toutiao from its keyword API
  (`providers/toutiao.py`), Sina (`providers/sina.py`), Bilibili
  (`providers/bilibili.py`, plain rows); every other stock
  `searx.autocomplete` backend — sogou, baidu, duckduckgo, … — rides
  `providers/classic.py` unchanged) from LOGIC (`service.py`:
  `zjsearch.suggestions` block, ASYNC fan-out on shared provider pool
  with `timeout` budget — slow provider left behind —,
  case-insensitive dedupe/merge where richer row wins, BM25 + RRF
  ranking through `searx/zjsearch/ranking.py` (not configurable:
  every answer rides same recipe), `top` cap; `route.py` is thin HTTP
  shell).  RESPONSE IS A STREAM (`stream=1`, NDJSON): one `batch` per
  provider the moment it answers (merged rows so far — first paint is
  FASTEST provider, not slowest; batch whose rows all dedupe away
  skipped), then BM25 `ranked` list, then `done`.  Client renders
  batches progressively, HOLDS them back while keyboard walk active
  (row under caret must not change identity; hold flushes on wrap);
  mount with server-provided query spends no fan-out until box opens.
  Plain JSON answer stays for non-stream callers; failed stream falls
  back to stock `/autocompleter` (plain rows).  Thumbnails are SIGNED
  through `image_proxy` by service (raw gstatic host never reaches
  client while preference is on; passes through only when preference
  is off).  Config (deployment settings, the AI blocks' shape)::

      zjsearch:
        suggestions:
          providers: [google, duckduckgo]   # any searx autocomplete backend
          top: 10                           # ranked rows returned
          min: 0                            # chars before the providers fire
          # timeout: 1.2                    # fan-out budget (seconds)

  Without `providers` endpoint, answers follow user's own `autocomplete`
  preference (classic single backend, plain rows).  `min` (default 0 —
  answer from first character) REPLACES stock `autocomplete_min` floor
  for theme: server enforces it; boot script carries value as
  `suggest_min` attribute (Jinja GLOBAL, not context processor —
  streamed shell renders raw Jinja), client never fetches below it.
- ASK CARDS ARE `features/ai/engine/AskCard.tsx` (homepage hero —
  landing ask; results page answers with app bar's query pill,
  Google shape): tape + glass card, `SearchBox variant="bare"` on
  top, bottom row carrying [classic|AI] switch, mode's own control
  (research depth for AI, options toggle for classic), attachment
  picker (AI), send edge: SPLIT SendButton only in AI mode
  (Enter/Shift+Enter picker meaningful only where composer has
  newlines), single accent send pill in classic — single-line
  input has no newline to trade against Enter.  CLASSIC = single-line
  native input (`plain`): no toolbar, no markdown lifting, no line
  breaks — toolbar and realtime MD rendering belong to AI ask only.
  AI = Lexical composer (toolbar + realtime markdown, `maxHeight`
  12rem then internal scroll — pasted multi-KB research brief stays
  readable).  Enter submits; Shift+Enter is NEWLINE on AI surface
  while idle, PREEMPT-steer lane while run streams (plain Enter =
  boundary steer); `isComposing` always short-circuits Enter.
  Results header is ONE slim strip for both modes: brand + actions,
  riding family page frame (`.zjs-results-header-row` →
  `--frame-measure`, package tokens); results column keeps its
  80rem measure (`.zjs-results-main`) — wider text line is not more
  information.  Classic query pill heads RESULTS COLUMN (above
  category tabs, column's full width — answers lane and result rows'
  own measure, so every box shares left AND right edge), scrolls
  away with them; focus language (accent border + soft ring) stays;
  trailing edge carries ONLY clear X (Google's shape —
  no submit circle; Enter submits); [classic|AI] switch RETIRED from
  pill: AI hop is suggestion panel's last row (`{query} - Ask AI` +
  Option/Alt+Enter hint, `onAskAi`), same shortcut on input.
  Ask-card keeps own [classic|AI] switch (composer shape flips).
  Pill's AI row is panel's FIXED footer (dropdown's scroll
  lives on list only), holds panel open on own when query has zero
  suggestions (ask-AI affordance always reachable once box focused
  and typed into).  RESULTS COLUMN HAS ONE CONTENT LINE (Google
  alignment): result rows' `p-4` sets it — pill's text (`ps-4`),
  category tab triggers, filter triggers, meta row (DebugPanels,
  `ps-4`), related-searches row (SuggestionsBox, `ps-4`) all put ink
  on that line; answer cards' accent frame hugs inner surface panel
  (`.zjs-answer-lane`'s `padding-inline: 0` override in
  behaviors.css) so answer text lands there too, not one padding
  deeper.  Boxes keep column edge; only ink shares line —
  new row/panel must carry same 1rem inset.  Results-page
  pill keeps homepage's autocomplete contract (dropdown opens under
  pill, over tabs — Google shape).  From `sm` up strip sticky;
  below `sm` it scrolls away with page (sticky strip eats phone's
  results; AI strip stays sticky at every width).  Ask-AI row (or
  Option/Alt+Enter shortcut) hops query into takeover at balanced
  depth (pill stays single-line).  Takeover's composer lives
  in run column, not strip.  Run TITLE answers same long-prompt
  problem on display side: `AiSearchRunSection` clamps it through
  ClampReveal at `RUN_TITLE_PREVIEW_PX` (113px = three lines of
  text-3xl/leading-tight) behind expand chip, mirrored by boot
  ghost's `line-clamp-3` and skeleton's `.zjs-boot-ai-title`
  `-webkit-line-clamp: 3` so three-way swap never shifts;
  `pageTitle` (router.tsx) caps tab title at first line / 80 chars.
- Bangs: category bangs (`!movies`), engine bangs (`!imdb`, one per
  engine `shortcut`), external DDG bangs (`!!w`, redirect off-site —
  SPA fetch fails cross-origin, falls back to full page load,
  desired behaviour).  Engine bangs run with selected category
  `"none"`, so `detectResultsLayout()` (package `./results`) derives
  presentation category from results' common category (bangCategory)
  — how `!imdb` lands on movies PosterGrid.  Movies =
  tmdb/imdb/moviepilot/rottentomatoes/senscritique; tmdb disabled
  upstream, dev-settings.yml enables it.  Dictionary bangs
  (`!dictionaries` / `!define`) render DictionaryCard word entries;
  wordnik definitions also arrive as translations answer.
- POST method preference (`globals.method === "POST"`): app drops
  SPA navigation entirely, mirrors upstream form flow — searches are
  real hidden-form POST submissions (`router.search()`), other links
  become native `location.assign`, infinite-scroll fetches POST
  params in body (via `fetchSearchPage` in `src/lib/searchParams.ts`).
  Reason: POST results URL is query-less `/search` — no SPA
  popstate could restore search page from it; browser's own
  history + bfcache takes over.  Sidebar Search-URL box (POST only)
  shows shareable URL rebuilt from page payload via `buildSearchUrl`.
- Respect `prefers-reduced-motion`: `styles/behaviors.css` guard
  covers CSS transitions/animations, not JS-initiated scrolling —
  native `behavior: "smooth"` is NOT safe primitive: webviews
  built with smooth scrolling disabled (embedded browsers, some
  in-app engines) SILENTLY DROP every smooth scroll (`scrollTo`,
  `scrollIntoView`, CSS `scroll-behavior` alike no-op —
  scroll never happens; broke citation jumps, hotkeys, BackToTop in
  ZCode in-app browser).  Every programmatic scroll goes through
  `animateScroll` / `scrollIntoViewAnimated` (`the package motion`),
  tweening instant scrolls per frame (works everywhere, one
  easing/duration across browsers, cancels on user wheel/touch/key
  input, instant under reduced motion).  Never call
  `scrollIntoView`/`scrollTo` with `behavior: "smooth"` in theme
  code (module exports `reducedMotion()` for durations).  RTL
  uses Tailwind logical properties (`ps-`, `me-`, `start-`, `end-`)
  against single stylesheet; `translate-x` is NOT logical — pair
  with `rtl:` variant when direction matters (see Switch knob).
- Text/ink tiers are contrast-audited: every ink token must keep
  ≥4.5:1 against every surface it sits on in palette (worst case
  usually `surface-2`); do not lighten `ink-3` or use
  `accent-strong` as text on light surfaces (fill/border accent;
  light-mode text accent is `accent` — `#8c6800`, AA for 12-13px
  chips).  Text on `accent-strong` fill ALWAYS `accent-contrast`,
  including dark media chips' hover states
  (`hover:bg-accent-strong hover:text-accent-contrast`) —
  `hover:text-ink` breaks in dark/black.
- Modal dialogs (overlay drawer, image lightbox, help modal) mount
  via `useDialogFocus` (`the package `hooks/useDialogFocus``):
  focus moves to element marked `data-dialog-close` on open, Tab
  trapped inside, returns to trigger on close.  Always-mounted
  provider's dialog (overlay drawer) must pass open flag
  as hook's `active` argument — ref alone never re-runs
  effect.  Escape stays with each dialog's own handler.
- All HTTP calls go through `lib/http.ts` (`fetchText`/`fetchJson`
  with uniform `HTTP <status>` error); don't hand-roll `resp.ok`
  guards.  Recurring Tailwind mega-strings live as constants in
  `lib/styles.ts` (`SCROLLBAR_NONE`, `META_ROW`, `CHIP`, `ICON_BTN`)
  — import, don't re-type.  One-shot floating feedback (copy/save
  confirmations) goes through package `toast()` (tone:
  accent/ok/danger) — never render such confirmations in flow
  (layout shift); from React use `useCopyToast()`
  (`lib/clipboard.ts`) pairing clipboard write with green 「已复制」
  (Copied) toast.
- Jinja inline-`if` output is AUTOESCAPED: `{{ ' class="centered"' if cond }}`
  emitted `class=&#34;centered&#34;` (broken literal-quote class
  token silently disabling centered alignment).  Conditional HTML
  fragments in templates must use `{% if %}` blocks, never
  inline-`if` string literals.
- Plain-str python functions interpolated inside data macros are
  AUTOESCAPED (macros.html is a .html template) —
  `image_proxify(url)` emitted `&amp;h=` into JSON page-data; nothing
  decodes that back; EVERY proxied image 400'd (`amp;h` is not
  signature param).  Macro calls immune (output is Markup);
  `X|tojson` filters raw value before escaping —
  dangerous shape is bare `{{ plain_str_fn() }}` inside macro.
  Anything URL-shaped or structured entering JSON payload from
  plain-str function needs `|safe` (tojson handles script-tag
  escaping; `noscript.html` / `opensearch_response_rss.xml` are
  genuine HTML/XML contexts, autoescaping stays correct).
- Text result cards (`TextResultCard`) hug natural content height
  (NO `min-h-[14rem]` floor — compact like `资料` knowledge rows,
  short snippets leave no dead gap before footer, `p-3`): meta info
  (plus Product price) rides ONE single-line horizontal swipe row
  (`META_ROW_SWIPE` with `·` separators); secondary chip row (Paper
  PDF/HTML/DOI/tags, package links/tags, metadata `Tag size="xs"`,
  media download, torrent file) renders as OWN FoldedChips row above
  engines row — folds overflow behind `+N` (never clips or scrolls
  sideways).  Card never hides content behind show-more: `查看更多`
  belongs to `Snippet` (2-line clamp) only.  Card thumbnails/previews
  vertically centered (`items-center`).  Result rows separated by
  12px (`space-y-3` / `gap-3`; boot skeleton `.zjs-boot-cards` gap
  0.75rem).  `ResultSkeleton` and server boot skeleton
  (`.zjs-boot-card` natural height, `padding: 0.75rem`, engines pill
  `margin-top: 6px`, `skeleton.html`) mirror same compact rhythm.
  Text cards pass `Snippet` default `clampLines=2` with
  `reserveSpace={false}` — never forced 3–4 line `min-height`, never
  reserved empty toggle slot.  `Snippet` (ClampReveal) renders 2-line
  clamp with ellipsis, gates expand toggle AND its row on ACTUAL
  overflow (`reserveSpace={false}`, measured, re-checked on reflow),
  animates height (max-height pin -> ease -> cap lifted / re-clamped
  at end, ClampReveal mechanics); toggle is ONE in-flow row BELOW
  preview, expand and collapse on SAME left-aligned seat
  (ClampReveal's language — old floating end-of-line seat read as
  different control).  Grid tiles follow same rule at tile scale:
  ONE media aspect per family (images crop to 7:5 — mixed strip's
  10.5rem cell and full image page share ratio), title takes 2-line
  slot, meta row its `min-h-5`, every OPTIONAL content row reserved
  slot (poster synopsis, product price and shipping box, package
  link row, app blurb) so row's cells share one height —
  single-category pages and mixed strips render same collections;
  size rule lives in collection, never in strip.  All text cards
  share margin language `mt-1` (title, meta) / `mt-1.5`
  (snippet, tags) / `mt-2` (engines row); PackageCard follows
  too — version/license live in meta row, no redundant
  package_name, secondary links fold into engines row as muted chips
  (`EnginesLine`'s `leading` slot).
- Empty `searx/templates/<name>/` directory alone registers theme in
  UI — never leave half-created theme dir behind.
- Stacking contexts: entrance animations (`animate-fade-up`,
  fill-mode `both`) leave residual `transform` on wrapper, making
  every animated sibling a stacking context — `z-30` dropdown inside
  one loses against DOM-later siblings (once let category tabs and
  hotkeys hint paint over homepage autocomplete).  Overlay-containing
  wrappers (autocomplete dropdown, menus) need explicit raised level
  such as `relative z-10`.
- Async results must not outlive their query: every fetch outliving
  a render cycle captures `href` at start, bails in
  `.then`/`.catch` when router moved on (infinite-scroll pager once
  pasted query-A page 2 into query B's cleared list).  Map boot-up
  checks `cancelled` flag after every `await` (close during
  `import("ol/…")` leaked undisposed map).
- Lists whose entries swap wholesale between queries (answers,
  infoboxes) key by CONTENT identity (`answerKey` in Answers.tsx,
  `infobox.title`) — index keys let stateful children inherit
  previous query's state (weather card kept expanded-sources state
  across new search).
- Empty/final states share one composition language — icon in
  `accent-soft` disc (`size-14` + `size-7` glyph), heading, one
  muted line, ONE action (`NoResults`, 404 screen).  No bare-text
  bullet lists, no dead instructions (「use the previous-page
  button」 sentence became real pill).  Both sit on FAMILY PAPER
  GROUND (DESIGN.md §7, ZJBlog signature): torn-edge `.paper-note`
  (`styles/paper.css`) pinned by two `Tape` corners — tape is
  SIBLING of clipped note (child would be cut by torn edge);
  micro-tilt rides wrapper, fixed, never random; action is
  `PAPER_STRIP` (`styles.ts` + same paper.css).
- Image lightbox zoom is keyboard-reachable: `+`/`-` step wheel zoom
  (same 0.5×–5× window), `0` resets; percentage readout joins
  top-bar meta row while zoomed.  Top bar hosts image details
  (resolution / type / filesize / source / format links) as
  permanent inline row wrapping on narrow viewports — same data at
  every width, no toggle, no breakpoint; keep that symmetry.
- Stock charts share one projection (`makeScale` in Stock.tsx):
  overlays (prev-close dashed line, crosshair, hover dot, price tag)
  and SVG polylines must agree on vertical mapping — extra values
  (previous close) join domain so reference lines never disagree
  with line they reference.

## Debugging notes (theme QA)

- Page that "stopped updating" in occluded/backgrounded pane may be
  perfectly healthy: browser throttles tab's timers (run's 已调研
  (researched) clock freezes), keepalive WORKER keeps holding server
  run, visibility-attach replays missed tail on return.  Trust DOM
  truth and run host, not frozen paint.  CLIENT-SIDE RECOVERY LADDER
  (2026-10-13, `runStream.ts`'s consumer -- all lanes share one fold
  against hook-level seq watermark): stream WATCHDOG aborts silent
  stream, reattaches — ceiling (170s) sits ABOVE every server-side
  quiet bound (loop 135s/125s, synthesizer 150s) so healthy run
  never trips it; idle clock ARMS AT ATTACH'S RESPONSE-HEADER TIME
  (2026-12: admission answers 202 at once, hands over run key, but
  attach's headers wait for run's first proof -- store recall,
  attachment conversion, model's first token can legally sit minutes
  silent; server's own prime deadline is 300s; aborting before
  headers would kill healthy run, leaving no reattach path at all);
  FRESH keepalive beat is half-open verdict (beat opens NEW
  connection: succeeding while stream sits silent proves only
  stream's TCP path died); watchdog stands down during open
  wait_user window (mirror frame's `wait_left`) UNDER A 10-MINUTE
  CAP (half-open socket inside window can never deliver retiring
  frame — stand-down would last forever; past cap reattach ladder
  proves run); without beat verdicts (worker refused) only 300s
  fallback applies.  REATTACH LADDER covers host's whole detach
  grace (~5min, 404 breaks immediately) — blip recovers IN PLACE
  instead of settling locally while server still writing.  Failed
  box's 继续 (Continue) ATTACH-PROBES FIRST (`client.reattach` fold:
  failure marks revert, stage spine STAYS — no phase events re-fire
  on attach): handle replays buffer, run finishes in place
  (mid-write death completes very report it was writing); only 404
  (server restart, swept TTL) or failed probe falls through to
  ctx-replay restart.  RUN-TO-COMPLETION DEFAULT + JOURNAL
  (2026-10-14): EVERY research run registers host handle as
  `linger` — detach grace NEVER wraps run (closed tab means
  "collect later", not "wrap up"; stall/runaway guards still bound
  it; only explicit stop/收尾 (wrap up) directives end it early).
  EVERY research run also journals: `RunHandle.publish` shadows each
  slimmed replay line into local SQLite table
  (`searx/zjsearch/ai/runtime/journal.py`,
  `%TEMP%/sxng_zjs_run_journal.db`, 72h TTL + newest-512-runs rank
  sweep) — durable answer to "run settled while nobody was
  attached", serving windows in-memory buffers cannot (past 1h
  terminal TTL, across process restarts).  Journal writes through
  WRITER THREAD (2026-12): `append` only queues line, one
  `executemany` transaction per drain, hourly sweep runs on same
  thread, `tail`/`drop` flush first — driver's publish path no
  longer pays commit per wire line.  TEXT DELTAS never reach journal
  (`host.EPHEMERAL`, durable boundary): run's rows are its structure
  through settle, row cap counts rows committed per run (wire `seq`
  no longer row ordinal), `drop` and sweep free run's count with its
  rows.  REBUILD MOVES GENERATION (live-500 lesson, same day):
  schema bump's stale file not merely deleted and reopened at same
  path — SQLiteAppl's connections are THREAD-LOCAL caches keyed by
  db url, so probe that raised version mismatch leaves every touched
  thread a live session on ORPHANED inode; same-path rebuild answers
  through exactly such session (stale properties re-read, `init`'s
  set-before-verify flag poisoned, `no such table: run_index` 500s
  for process's whole life).  `_open_or_rebuild` therefore reopens
  at `.N`-suffixed generation path, forcing every thread to
  reconnect to fresh file (its first connect creates full schema);
  every journal consumer FAILS OPEN — submission route's
  `index_run` only degrades reload matcher, replay route answers
  404 — broken shadow must never 500 run itself.  `POST
  /api/v1/runs/<run_key>/journal {tk, after_seq}` replays stored
  lines as NDJSON (settle rides inside).  RELOAD RECOVERY:
  `resume()` detects unfinished last run; — run key persisted
  out-of-log (kind `runhost`), evt rows now KEEP wire `seq` (dedup
  watermark) — probes live host first (attach), falls through to
  journal on 404, only then accepts interrupted state; pre-2026-10
  rows (seq stripped) and awaiting runs (clarify card never survives
  reload) excluded.  Two jam FEEDERS removed from theme itself
  (2026-10-13): tag graph's force loop now SLEEPS at equilibrium
  (wake on pointer/wheel/resize/visibility; parks on
  document.hidden) instead of stepping + redrawing at ~35fps
  forever; task card's animate-ping runs only while run streams --
  settled page must carry ZERO perpetual animations (occluded
  webviews' compositors starve on them; `document.getAnimations()`
  is audit, held one-shot fill-mode entrance fade fine, looping
  keyframe not).

- After `make themes.zjsearch` browser answers conditional requests
  with cached asset up to 30 s (WhiteNoise), may keep executing
  stale bundle — wait 30 s out or reload twice before concluding
  change "didn't work".  Template edits additionally need instance
  restart (Jinja caches compiled templates).  IMMUTABLE CARVE-OUT:
  content-hashed static assets get `max-age=31536000, immutable`
  from `searx/zjsearch/static_cache.py` — WSGI wrapper around
  WhiteNoise chain installed through theme hook (webapp.py itself
  stays untouched, upstream-conflict-free); rebuild changes their
  URL, so staleness can never apply to them.  30 s rule concerns
  hashless entry bundles (`zjsearch.min.js/css`,
  `chunk/zjs-results.min.js` — its stable name is streamed results
  shell's pre-warm URL, exactly why `chunk/` can never
  blanket-immutable) and unhashed fonts.
- CSS transition FROZEN at start value (computed
  `grid-template-rows: 0px` while inline style says `1fr`,
  `CSSTransition` stuck `playState: "running"`) is JAM, not theme
  bug: occluded/jammed pane never renders transition's first frame.
  Trust DOM truth (`aria-expanded`, inline style, content being
  present) — Collapse's 120 ms timeout fallback has already
  committed end state; only paint missing.  Close and reopen pane,
  re-measure (jammed probe validates this before any "broken
  animation" conclusion).
- In-app-browser screenshots can serve STALE compositor frame: page
  whose DOM says "visible, opacity 1" may still capture blank right
  after load/animation.  Nudge compositor (`scrollBy(0, 1)`), wait
  before capturing; when captures start timing out repeatedly
  backend is jammed — close and reopen tab, don't retry into jam.
- To find phantom "still loading" state, ask page, not eye:
  `document.getAnimations().filter(a => a.playState === "running")`
  names exact spinner still running (caught infinite-scroll sentinel
  spinning while idle).  Conversely, permanently-running CSS
  animation can also stall screenshot pipelines waiting for paint
  idle.
- In-app browser can FREEZE rendering pipeline while page's JS keeps
  running: `requestAnimationFrame` never fires, transitions don't
  run (they snap), timers clamp to ~1s, screenshots serve stale
  frames.  Symptoms look exactly like product bugs — rAF-driven
  animations "missing" (user-reported 「0 结果消息无动画」
  (zero-results message has no animation) was this), Collapse panels
  stuck at 0fr, mid-transition screenshots.  Probe before
  concluding: `await new Promise(r => requestAnimationFrame(r))`
  with 1.5s timeout — if rAF loses, recover with fresh tab,
  re-measure; measurements taken inside jam are void (this audit's
  first transition test "proved" healthy animation broken).
- Search page stuck on static boot skeleton (React never mounted,
  no reload loop) means results chunk's dynamic import never
  settled — check `performance.getEntriesByType("resource")` for 404
  on `zjsearch*.min.css` / chunk asset (see static-root publishing
  contract above) BEFORE touching animation code.  Visible-but-stuck
  toggle/panel after mount is different bug class.
- Rebuild while instance RUNNING can serve new chunk TRUNCATED at
  old file's byte length (static handler caches size at boot —
  byte-verified: served zjs-results.min.js was new build minus
  trailing bytes).  Module parse fails, boot dies with
  `#page-data` unconsumed, NO 404 in resource table.  `curl` chunk,
  `cmp` against disk; if they differ, RESTART instance —
  restart-after-rebuild rule is not Windows-only.
- PRINT-JAM SIGNATURE (2026-10-14, live-diagnosed in ZCode in-app
  browser): `window.print()` is SYNCHRONOUS API — blocks calling
  renderer until dialog dismissed; print contract's flow (paper
  mounts → print() rides right after) is human-centric by design.
  In automation/unattended webview nobody dismisses dialog, so tab
  freezes forever.  Knowledge store no longer lives in browser
  (server-side SQLite + zvec), so old PGlite election-lock cascade
  gone; renderer freeze itself remains.  Recovery: kill orphaned
  renderer — close/reopen whole browser pane (tab.close() cannot
  finish: blocked main thread never runs unload).
  `navigator.locks.request(name, {steal: true})` from live tab only
  flips leadership between workers; orphan's worker re-wins.
  Verify store with `window.__zjsKnowledge.pgQuery` probe (localhost
  only) — `Promise.race` it against timeout to see 「lock-wait」
  without hanging probe channel.  BLAST RADIUS NOW BOUNDED
  (lib/pg.ts's boot budget, same day): REAL boot races 25s ceiling
  (worker lane keeps own 10s race); budget loss — or any boot
  failure — DEGRADES session to in-memory store (`pgIsDegraded()` /
  `__zjsKnowledge.degraded()`, loud console warn, schema included)
  instead of wedging every page forever; failed boot no longer
  memoizes rejection (next store call retries real boot).  Degraded
  session sticky per page — reload after orphan dies to get real
  store back.

- WINDOWS TEST INSTANCE + LIVE AI-ROUTE TESTING (2026-10-16,
  absorption-batch session's environment recipes -- fallback when
  WSL unavailable is NATIVE WINDOWS venv; setup has four
  non-obvious steps).  (1) `python -m venv local/py3-win`
  (git-ignored) + `pip install -i
  https://mirrors.cernet.edu.cn/pypi/web/simple -r requirements.txt`
  -- granian NOT in requirements.txt, add `-r
  requirements-server.txt`.  (2) upstream `searx/valkeydb.py`
  imports `pwd` at module level (unix-only stdlib module), so
  `import searx.webapp` dies on Windows: drop tiny stub `pwd.py`
  into `local/py3-win/Lib/site-packages` (attributes raise if ever
  touched) -- zero repo footprint, rebase-safe; safe because valkey
  path only reached with redis.url unix socket no test deployment
  sets.  (3) granian MUST boot with `--interface wsgi` -- default
  RSGI scope has no `.get`, so `searx/zjsearch/static_cache.py`'s
  WSGI wrapper crashes EVERY request with `AttributeError:
  'RSGIHTTPScope' object has no attribute 'get'`:
  `SEARXNG_SETTINGS_PATH=$PWD/client/zjsearch/
  prod-settings.yml SEARXNG_SECRET=... local/py3-win/Scripts/granian
  --interface wsgi --host 127.0.0.1 --port 8888 searx.webapp:app`.
  (3b) STALE-WORKER TRAP (2026-12, cache-rate debugging session's
  costliest hour): killing granian MAIN process does NOT kill
  worker -- worker is SEPARATE `Python314\python.exe -c "from
  multiprocessing.spawn import spawn_main..."` process that KEEPS
  LISTENING on port, keeps serving code it loaded at own start.
  Every `taskkill` of visible PID, every code change + restart,
  every "fix didn't work" conclusion was OLD worker answering.
  Verify code freshness via process COMMAND LINES
  (`Get-CimInstance Win32_Process -Filter "Name='python.exe'"` --
  kill BOTH `py3-win\Scripts\python.exe` parent AND every
  `spawn_main` child) or netstat's LISTENING PID before trusting
  any before/after measurement.  Bare python script driving `searx
  .webapp` in-process (test_client, waitress) silently exits when
  SEARXNG_SETTINGS_PATH missing -- `webapp.init()` sees default
  settings' `ultrasecretkey`, `sys.exit(1)`s, traceback drowned in
  piped tail.  (4) SILENT 403 RECIPE: POST to AI routes 403ing with
  no app log almost always HMAC token gate seeing NO tk -- `curl
  -d` with inline Chinese from Git Bash sends mojibake,
  `get_json(silent=True)` returns None, `payload.get("tk")` comes
  back empty; test POSTs from python client (urllib) or body file.
  `ERROR:searx.botdetection: X-Forwarded-For nor X-Real-IP...` line
  is just ProxyFix (webapp.py) logging once -- harmless, not
  limiter (prod-settings runs `limiter: false`).  Token rides
  homepage page-data (`"tk": "ts.sig"`), pure timestamp HMAC with
  hour TTL.  To split app-layer from transport-layer in one step:
  POST route through `app.test_client()` in-process -- 200 with
  NDJSON means app fine, look at server layer.  OBSERVING A LIVE
  RUN over wire needs no browser: POST
  `/api/v1/runs {tk, q, lang, mode}`, read NDJSON -- `settle`'s
  `halt_reason`, `ctx` snapshots (grep for `<mcp_servers>`), `call`
  settlements' `n` (zero-result behavior).  WSL VENV TRAP (same
  session, learned hard way): `./manage webapp.run` on `local/py3`
  whose `requirements.sha256` missing WIPES venv, then dies
  (`python3.14-venv`/ensurepip absent, sudo needed); recover
  without sudo via `python3 -m venv --without-pip local/py3` +
  `get-pip.py` (bootstrap.pypa.io, pass `-i` CERNET mirror).  TWO
  TOOLING NOTES from same session: pure lib-module smoke tests need
  NO test infra (no-vitest rule stands) --
  `client/zjsearch/node_modules/.bin/rolldown src/lib/x.ts --format
  esm --file <tmp>/x.mjs` then `node -e "import('<tmp>/x.mjs')"`
  (rolldown ships with vite); GIT BASH HEREDOC GOTCHA corrupted
  generated files twice -- backslash sequences inside heredoc
  bodies get mangled through harness (newline-escape literal
  arrives as real newline), backticks inside double-quoted
  `git commit -m` fire command substitution; write generated files
  with python script, pass multi-line/backtick commit messages via
  `git commit -F file`.

## zjsearch UI design system

Consistent control/typography language enforced across all pages —
reuse these tokens instead of inventing sizes.  String catalog lives
in `client/zjsearch/src/lib/i18n/`; strings looked up by key with
`t("key")`.

Type scale — one size per text role (synced to ZJBlog DESIGN.md §4,
2026-10 sitewide ladder audit):

- 12px `text-xs`: meta/captions — engine chips, pretty URLs, answers
  meta, mono chrome (URL preview, license `<pre>`, document
  overlays), footer.  INFORMATION FLOOR: everything carrying text
  sits ≥12px; only sub-12 exemptions are `aria-hidden` decorations,
  SVG chart labels (see below).
- 13px `text-[13px]`: interactive controls & compact descriptions —
  category tabs, dropdown triggers AND option rows, pills,
  suggestions (autocomplete and results-strip alike), help dialog
  copy, preference section tabs, pagination.  If it clicks, it is
  13px — EXCEPT torn-strip ACTION buttons: `PAPER_STRIP` is
  `text-sm` (§5 family fragment merged button text into text-sm on
  blog side; same name, same semantics).
- 14px `text-sm`: body text (card snippets — capped so widescreen
  list lines stay readable: side-thumbnail cards cap whole text
  block at `max-w-2xl`, pin thumbnail to row end with `ms-auto`; row
  WITHOUT thumbnail drops cap — image slot folds back into text
  block, empty reserved slot reads as layout bug; text-only cards
  cap snippet itself at `max-w-prose`), infobox abstract, settings
  row titles.
- 16px `text-base`: result titles (list/news/product/video grids all
  share `Title`/h3 token), ALL search inputs (hero included).
- **The FLUID long-form reading scale** (DESIGN.md §4 — 中文衬线长文
  (Chinese serif long-form), 2026-10 family revision of blog's
  `.prose` prescription): root classes `.zjs-prose` / `.prose-basic`
  carry `clamp(1rem, 0.97rem + 0.14vw, 1.0625rem)` at leading 1.8 —
  **16px @320 viewport → capped 17px @≥1067** (flat 17px runs heavy
  on phones; continuous scaling replaces breakpoint jumps).  Every
  AI editorial content root rides it — thread answers, report
  document, knowledge inspector's stored answers, info/about pages;
  AI Overview rides `.zjs-prose-overview`, SAME recipe on results
  column's body tier: 17px band scaled by 14/17
  (`clamp(0.8235rem, 0.7988rem + 0.1153vw, 0.875rem)`), so two roots
  keep desktop ratio at every width (tier RELATIONSHIP is invariant,
  not 14px number).  MD element recipe rides em of this root:
  headings follow blog's six-step chain (desktop-cap measured
  34/25.5/21.3/19.1/17/14.9 — h1 2em extrabold, h2 1.5em, h3
  1.25em, h4 1.125em, h5 1em w600, h6 0.875em w600),
  tables/inline code/pre sit at 0.875em — all proportional to root,
  hierarchy never moves.  Absolute px notes do NOT follow
  (postmark's internal mono, chart labels).  Paper pins root at
  desktop cap (print.css — print vw is page box, accidental size).
- 20px `text-xl`: infobox title (serif — family editorial track
  applied to one knowledge heading); 24px `text-2xl`: page headings;
  section headings between are `text-base`/`text-lg`
  `font-semibold`.  Knowledge thread-directory rows take blog's
  LIST-READING prescription (`text-xl sm:text-2xl` serif titles —
  PostList row language at full size); kind/search filtered rows
  stay on archive tier (`text-base`).
- Brand marks: hero `text-6xl/7xl font-black`, header/results
  wordmark `text-xl sm:text-2xl font-semibold` (responsive — mobile
  drops tier for nav-bar density, §4 品牌字标 (brand wordmark)),
  both `font-serif` (registered DESIGN.md §4 variant: result titles
  and UI section headings stay sans for scan density).  Wordmark
  period is geometric gold dot (`bg-accent-strong` fill,
  `size-[0.25em]` so it scales with responsive mark, aria-hidden —
  echoes favicon's brand period, §2.2) — INERT on every surface
  including hero (hover-reveal "Powered by SearXNG" flourish
  removed as noise; About lives in header actions).
- Responsive principle (§4): body and meta sizes CONSTANT across
  breakpoints (never smaller on mobile); display headings up-step
  one tier at `sm:`; wordmark is one REVERSE case (drops tier on
  mobile).
- Thumbnail corner badges / floating overlay chips: 12px
  `font-medium` (`text-xs`, same floor as every meta caption).
  2026-10 size audit folded old 11px badge tier into `text-xs` —
  ~40 meta captions had drifted to 11px across run rail, tiles,
  charts; one 12px floor beats scattered exception tier (badges
  stay distinct via ground/position/weight, not 1px of size).
  Remaining sub-12px text: SVG chart labels (weather/stock,
  10–11px, drawn to chart's scale), report postmark's internal mono
  (10/8px, blog-matched).  "If it clicks, it is 13px" has NO
  sub-12 exceptions left: results meta toggles and `EnginesLine`
  chips keep sanctioned 12px with 24px `min-h-6` box, everything
  else interactive grew to 13px.
- Answer values are tiered: `text-4xl` calculate/stat heroes,
  `text-xl` time/translation heroes, `text-sm font-mono` copyable
  values (hash/ip) — always with `break-all` on unbreakable
  payloads.

Weights: `font-extrabold` brand only, `font-semibold` headings,
`font-medium` emphasis/selected states; body stays regular.

i18n CASING LADDER (judged BY ROLE, never uniformly): interactive
controls (buttons, toggles, segment options) Capitalized in en;
meta/status vocabulary (statuses, relations, counts, gerund running…
states) deliberately lowercase sentence-fragments; body TITLE lines
are sentences.  zh punctuation full-width (，。：；？！), ellipsis is
`…` (never `...`), interpunct separator is `·` everywhere.  Key
parity + placeholder parity between en.ts and zh-CN.ts exact
(scripted sweep is audit — two catalogs carry same key set with zero
mismatches; count deliberately not pinned here, it moves with every
key that lands).

THINK vs CONTENT (AI timeline's one visual rule): machine-produced
material — reasoning streams, web_reader reading panes, MCP
payloads, raw-args debug — sits on boxed machine-voice ground
(`READ_PANE` / `HOVER_CHIP` in `lib/styles.ts`: surface-2/50
rounded, 12px ink-3/ink-2); ANSWER sits on plain ground in family
EDITORIAL voice (§4 fluid long-form scale, ZJBlog prose rhythm —
`MD` in package markdown pipeline is one shared element recipe,
consumed by `MarkdownAnswer`, report `DocumentView`, knowledge
`InspectorMarkdown`; amber quote bars, hairline tables, accent
inline code).  Web_reader row folds to ONE LINE like search row —
reading pane (scroll-capped in `CallContent`) opens on click beside
debug panes; always-open pane shoved whole timeline around
(reversed doctrine: fold came back).  EVERY tool row splits
RENDERED result from DEBUG material: chevron reveals rendered
result (result cards / reading pane / plan items / ask spec /
recorded facts), BUG chip beside it reveals debug panes (raw
arguments + model's receipt — timing lives ON row in fixed-width
column so all rows align); every fold plays through `Collapse`;
rail's cap-and-expand lists reveal older tail inside one too
(展开更多/收起 reveal is height animation, not swap).  In-card
action ghosts are 28px/14px `CHIP_BTN` tier (`ICON_BTN`'s 36px
stays chrome-level); hover-revealed corner chips must ALSO reveal
on `focus-within` (keyboard users tab to invisible controls
otherwise).  Every modal carries full dialog contract
(`useDialogFocus` + `aria-modal` + Escape semantics + fading
scrim) — clarify card blocks run, learned this hard way.

Motion & disclosure:

- JS-toggled collapse/expand goes through `components/Collapse.tsx`
  (grid-template-rows 0fr→1fr transition, smooth both directions,
  reduced-motion handled by global guard).  Folded content is
  `inert` + `aria-hidden`.  Pass `unmountAfterHide` when folded
  children must not stay alive (iframes keep playing, hotkey
  targets poll DOM — media embeds and category blocks unmount;
  cheap meta strips stay mounted).  AUTO-OPENED disclosure
  (zero-results engines panel) passes `animateOnMount` so reveal
  PLAYS — without it initially-open Collapse paints at 1fr, pops in
  fully expanded (user reads this as "no animation").  Apply
  spacing margin CONDITIONALLY on Collapse wrapper
  (`open ? "mt-2" : ""`) — static margin under folded panel reads
  as stray gap.  Triggers keep `aria-expanded` + rotating chevron.
  Open path mounts at 0fr, expands on next frames with 120 ms
  timeout FALLBACK — starved rAF (occluded tab, jammed compositor)
  must never leave panel at 0fr forever.  Native `<details>`
  disclosures get same height animation via `::details-content`
  progressive enhancement in `styles/behaviors.css` (unsupported
  browsers keep chevron rotation alone).
- Every interactive element has complete hover/press transition —
  when adding chip/pill, take shared constants (below) instead of
  hand-rolling, or transition language drifts (this exact drift was
  audited and fixed once across Weather/MapCard/PaperCard).
- Global state flips must not snap: theme color tokens registered
  `@property <color>` custom properties with one transition on
  `<html>` — `.dark`/`.black` flip cross-fades whole palette
  through variables themselves.  Do NOT add per-element /
  universal-selector transitions for global toggles: per-frame
  full-document recalc stutters in patches on heavy pages (tried,
  removed).  During real palette flip `applyThemeStyle` also opens
  ~350ms `html.zjs-palette-anim` stand-down window — elements with
  own `transition-colors` (chips, pills, switches) would otherwise
  chase interpolating tokens on private 150ms timer, visibly lag
  page; so transitions stand down while it runs.  Browsers without
  `@property` snap instantly; reduced-motion guard collapses both.
  Keep new global toggles in this language.
- Content appears with fade, never pops: lazy thumbnails/images
  fade in on load (`TileThumb` / `Thumb` carry opacity toggle
  internally, image masonry does same) while `eager` first-four
  images paint immediately (LCP); list rows beyond first 12
  (infinite-scroll appends) run `animate-fade-in`; preferences tab
  panel fades on every tab switch (`key={tab}` remount).  Dismissals
  play exit animation through `useExitPresence` (`the package
  `hooks/useExitPresence``): surface stays mounted for its `-out`
  animation with `closing` → `inert` + short-circuited handlers
  (lightbox must not take second `history.back()` mid-fade);
  unmount timer is doc-mandated timeout fallback; reduced motion
  unmounts instantly; dialogs pass `active={!closing}` to
  `useDialogFocus` so focus returns at close-initiation, not
  unmount.  Content swaps (tab panels, pagination) covered by enter
  animation.

Shared style & logic tokens (import, never re-type):

- Panel furniture (`Card`, `SectionLabel`, `SettingRow`, `SettingsCard`,
  `Pagination`) from `@hezhijie0327/zjdesign`, shared by every slide-in
  panel (preferences, knowledge, stats); styling tuned in ZJDesign,
  never per page.
- `CapList` (package): CAP-AND-EXPAND LIST — head items + older tail
  inside Collapse (height animation).  `variant="more"` → family
  `CapMoreButton` (展开更多/收起); `variant="count"` → inline `CapChip`
  (+N).  Cap STATE stays caller's where citation click must force list
  open (pass `expanded`+`onToggle`); `reverse` renders newest-first, no
  caller slicing; `renderItem` gets item's ORIGINAL index
  (keyed/open-state identity).
- `@hezhijie0327/zjdesign/ai`'s `calls/bodyParts.tsx`: TOOL-ROW BODY
  furniture (ivory card stock + hairline, result-card standard) --
  REUSE-FIRST: new list-shaped tool body composes these, not re-typed
  grounds.  `BodyRow` (item card on body ground -- items are objects,
  never lines on slab), `CopyValue` (full-precision mono value + copy
  chip -- hash/ip vocabulary), `DirectoryGrid` (name [+ count]
  inventory grid: list_engines' categories, calendar's almanac terms
  -- ONE grid language for every inventory).  Per-mode vocabulary
  rides VIEW (each mode owns verb label/pending/body caption -- see
  §7.9 identity ladder); per-item grounds ride THESE.
- `lib/styles.ts`: `CHIP` (transition-colors baked in), `MONO_CHIP`,
  `CHIP_HOVER` (`hover:text-ink`), `CODE_CHIP` (square code token),
  `SEGMENT` / `SEGMENT_ACTIVE` / `SEGMENT_IDLE` (segmented-control
  rows: preference tabs, info tabs, theme-style picker), plus
  `ICON_BTN`, `META_ROW`, `TILE_BADGE`, `DISABLED`.
- FAMILY PAPER LANGUAGE (DESIGN.md §7, shared with ZJBlog):
  `styles/paper.css` (`.paper-note` torn note ground, `.paper-strip`
  torn button ground, `.marker-strip` keyword marker, `.paper-chapter`
  hand-drawn separator, `.hollow-text` ghost outline text,
  `.paper-postmark` round filing stamp) + `PAPER_STRIP` / `TAPE`
  fragments in `lib/styles.ts`, package `paper/Tape`, package
  `EmptyState` notice-paper empty state (optional `headingTag="h1"`
  for pages whose ONLY heading lives on note).  Consumers: empty
  states + 404 + thread-not-found page (NoResults and `AiThreadPage`
  consume `PaperEmpty`; 404 keeps hand-rolled h1), search-failure
  notice, knowledge empty states, hero greeting hello (marker strip),
  hero's hand-drawn arrow AND ask-card pinned-note dress (top-edge
  tape + arrow on untilted wrapper — card sits STRAIGHT: micro-tilt +
  `focus-within:rotate-0` straighten glitched every focus, removed;
  focus warms border only, card never moves), mixed-search category
  blocks (chapter separators), clarify archive and report TOC slip
  (pinned notes in run), clarify GATE itself (AskCard: blank
  `.paper-note--blank` slip — ruled ground static-list-only, question
  rows scroll — pinned by two tapes, dialog semantics on note,
  confirm action the one gold `PAPER_STRIP`), classic results' two
  content cards (AI Overview card, infobox: one tape corner, cards
  sit STRAIGHT — content surfaces leave micro-tilt to notice papers,
  owner's call 2026-12; clarify archive's confirmed-direction note
  same straight rule; tape `zjs-print-hide` — print keeps box, loses
  tape), report's filing postmark (`.paper-postmark` at DocumentView
  tail on settle: local YYYY-MM-DD + i18n label, real meta so NOT
  aria-hidden, prints with paper; inspector's stored reports stamp
  with row's `updated`), and knowledge rows at large (blog PostList
  row language: serif titles, mono dates — directory row's ghost
  hollow-date watermark RETIRED: top-right corner is action territory
  (pin/rename/delete), whitespace-only physics disqualified
  decoration; blog's PostList carries it only because its rows lack
  corner actions; memory/graph/admin keep own anatomies).  Physics
  are contract: decorations only in whitespace, `aria-hidden` +
  `pointer-events-none`, drop-shadow (never box-shadow — clip-path
  cuts it), tape as SIBLING of clipped element, deterministic
  micro-tilts (never random).  RESTRAINT IS OTHER HALF (ZJBlog papers
  only its collage, pinned cards, notices — nav/footer/TOC stay
  plain): result cards and titles (the §4 registered sans exception),
  dropdowns / autocomplete / toasts / pagination / BackToTop
  (chrome), preferences and stats panel furniture (SettingParts owns
  it) stay on box language; film-number perforated numerals
  considered and rejected (noise at 11px — TOC slip's mono numerals
  suffice).
- Formatting helpers (`round1`, `capitalize`, `formatScore`,
  `formatDate`, `formatClock`, `formatFilesize`, `formatDuration`,
  `formatMs`, `imageAlt`, `setDateFormatLocale`) ship from
  `@hezhijie0327/zjdesign`. `lib/i18n.ts`:
  `languageOptions(locales, t, suffix?)` — one builder for every
  language picker (results filter row + preferences general tab);
  `App` wraps in `LocaleProvider`; `Shell.tsx`'s `LanguageButton`
  maps client `"zh-CN"` → SearXNG's `"zh-Hans-CN"` on
  `POST /preferences`.  Top-right `HeaderActions` stays slim
  (Theme, Language, Knowledge, Preferences + conditional
  `InstallAppButton`); Engine Stats and About live at
  `PreferencesPage` bottom.
- `Meter`, `CopyButton`, `ClickToCopy`, `NotFound` (404 +
  thread-not-found), `Footer`, `BackToTop`, `Wordmark`, `ClampReveal`,
  `Collapse`, `Modal`, `Table`, `LightboxViewer`, `TipTapEditor` ship
  from `@hezhijie0327/zjdesign`; `useCopyToast` (`lib/clipboard.ts`)
  rides `copyText`.
- Capped **vertical** lists everywhere (`DecisionsCard`, `FindingsCard`,
  `GapsCard`, `AiSearchSources`, `CapList` default `variant="more"`,
  tool-body tails) share ONE family disclosure (`CapMoreButton` —
  展开更多 / 收起 outline pill, `aria-expanded` included, below
  `Collapse` tail).  Inline horizontal chip-count rows (`EnginesLine`,
  paper/package tags, weather sources) keep `CapChip` (`+N`) with
  `useCapExpand`.
- Clamp-and-reveal (fixed preview + gradient + full-width expand pill:
  infobox abstract, AI overview) uses package `ClampReveal` — owns
  ResizeObserver measurement (+1 sub-pixel guard), max-height dance
  (expand animates to measured height, then lifts cap so late growth
  never sits under stale one; collapse re-applies cap before easing
  down), gradient scrim, toggle.  Pass `active={false}` while content
  streams.
- Thumbnail load state is package `useImgFallback` (12s grace,
  tileParts.tsx): 12s hung-request grace shared by grid tiles and
  image masonry; first four page cells `eager` + fetchPriority high
  (page-global index via `indexOffset`).
- Tile anatomy extras in package's `./results` tile parts:
  `TileCloseAction` (28px dark close chip over playing media — every
  grid/card uses it, never re-type button), `TileMeta` +
  `TileMetaAuthor/Views/Date` (fixed-height meta footer row).  Compact
  `EnginesLine` in tiles never overflows: lead engine chip truncates,
  cached chip icon-only there.

Controls:

- Circular ghost icon buttons: 36px (`size-9`) with 18px icons
  (`size-4.5` — canonical 18px token; don't use `size-[18px]`) —
  header actions, drawer/help closes, search clear.  Search submit:
  accent-filled circle, also 36px.  BackToTop: one floating exception
  (40px); icon-chip closes over media sit at 28px with 14px icons.
- Tab-style buttons (category tabs, filter triggers, preference
  section tabs): `px-4 py-2 text-[13px]`, leading icon 14px.
- Pills/chips (choices, enable/disable, suggestions): `px-3 py-1.5
  text-[13px]` rounded-full; tiny meta chips use `CHIP` constant
  (`px-2 py-0.5 min-h-6` — 24px floor keeps Lighthouse's target-size
  audit green), mono tokens (IPs, digests, language pairs) `MONO_CHIP`
  variant; category chips carry `CategoryIcon`; selection =
  `border-accent-strong bg-accent-soft font-medium text-accent`.  Two
  sanctioned 12px-interactive exceptions stay: results meta line
  toggles and `EnginesLine` `+N` / `cached` chips — inside 12px meta
  rows, would break row rhythm at 13px (both still carry 24px
  `min-h-6` box).
- Boxed form selects (preferences): `h-9 text-[13px]`.
- Category selection uses tab language (icon + label, selected =
  accent text + amber underline) everywhere — results-page tabs, hero
  grid, preferences default-categories, engine tabs all render
  `TabButton` atom (results rows wrap it in `CategoryTabs`).
  Other choices (options, toggles) keep bordered chip language.
- Icon size tiers: 18px `size-4.5` round-button icons, 14px `size-3.5`
  tab/pill leading icons and disclosure chevrons, 12px `size-3`
  meta-row icons, 20px `size-5` large round buttons; same concept =
  same icon (Search submits, X dismisses, Check confirms copy,
  ExternalLink for outbound links, ChevronDown discloses —
  `<details>` summaries use `group-open:rotate-180` chevron, never
  browser marker).

Instant answers (package `./results` answers, one module per kind)
tiered (split in `Answers.tsx` — `isCarded()`):

- No source url (calculate, time, ip, hash, random, stats, tor):
  uncarded in results column — gray lead-in expression, value at 4xl,
  `border-b` divider (Google-style).  Client-side calculate
  (`CalculatorAnswer`) follows same language.
- Rich widgets keep accent card: weather, translations AND interactive
  unit/currency converter — `UnitConverterAnswer` renders own single
  accent card (never nest inside another), borderless `bg-surface`
  panels, bare (unboxed) unit dropdowns inside.
- Sidebar hosts knowledge (infobox) and diagnostics only — never
  answers.

Category-specific result presentations (single-category intent pages,
see `detectResultsLayout` in package `./results`, rendered by host
`ResultsPage` via `ResultsView`) — each category gets layout fitting
content, all sharing one visual language:

- images → masonry `ImageGrid`; videos → `VideoGrid`; music →
  `MusicGrid`; files (torrents) → `FilesGrid`; science → scholarly
  `PaperCard` list; products → `ProductGrid`.  Bang-limited searches
  route same way via `only_template` (`paper`, `torrent`).
- Media grids share one tile anatomy via shared scaffold in package
  `./results` tile parts — every grid cell renders through `TileCell`
  (hotkey contract: `data-hotkey-index` + `selected` ring), titles
  through `TileTitle`, tile-centered actions (play / magnet /
  download) through `TileCenterAction`, corner badges through
  `TileBadge` (`TILE_BADGE` in `lib/styles.ts`): square/16:9 rounded
  tile, badges bottom (duration / filesize bottom-right, favicon
  bottom-left), title + one compact meta row below, so results hotkeys
  walk grids like lists.  ProductGrid and AppsGrid join this contract.
  Engine attribution unified in EVERY view as `EnginesLine` —
  `[score pill]
  [first engine] [+N]`, expanding inline on demand (score: tabular
  pill, one decimal, page-data `score` field; `TileEngines` in grids
  is thin delegate, pinned to tile bottom via flex-column + mt-auto;
  image lightbox renders same row as dark chips).
- Playable media: centered play button on tile (hover-revealed
  emphasis); while playing, close button sits top-right.  Music tiles
  with raw `audio_src` swap to custom mini player (dimmed cover, big
  play/pause, seek bar), fall back to `iframe_src` embed on stream
  error; videos play embed inside tile.
- FilesGrid has no cover art: tile shows type icon + detected file
  extension, filesize takes badge slot, seed/leech health reads as
  colored ↑↓ counts, magnet link is accent circle button.
- Mixed searches render through package `./results` `MixedFlow` — ONE
  relevance flow in server's merged order; grid-shaped verticals
  (`STRIP_CATEGORIES`: images, videos, music, files, movies, packages,
  apps, products) lift into one-row horizontal strips at first-hit
  position.  Strip header: `CategoryIcon` + localized `cat_<id>`
  label + mono count + family outline `查看更多`/`收起` chip;
  expanding swaps single-scroller strip for category's own full grid
  (never stripped-down preview grid).  Non-grid text results stay
  `ResultCard` rows in payload order (`flex-col gap-3` + strip
  breathing room); classic `CardList` pages
  (`list`/`dictionary`/`science`) use `space-y-3` (12px) between cards
  so cards and dashed cited outlines never touch.  Single-category
  intent pages keep plain relevance-ordered `CardList`.  Infinite
  scroll appends into same flow (`InfiniteScrollSentinel` from package
  `./results`: one always-mounted observer wrapper across states —
  `idle` renders compact manual `加载更多结果` outline pill alongside
  in-view auto-fetch, `loading` labeled `LoaderCircle` row, `error`
  `ALERT_DANGER` retry card, `hasMore={false}` the `已加载全部结果`
  hairline end marker).  `CompactPager` retired from all theme lists
  (inline `+N` chip expansion stays on `CapChip`).  Non-infinite
  classic pages render package `Pagination` (`variant="labeled"`, real
  `<a>` links in GET mode).

Results right rail (desktop): infobox scrolls inside own area
(`min-h-0 flex-1 overflow-y-auto`); rail wrapper renders only when
content possible — always during streamed boot (width reservation
matches static skeleton so swap never shifts), afterwards only with
content (infoboxes present or POST mode): absent rail frees column,
container-query grids widen into it.  Rail-free **card-list** page
(`list`/`dictionary`/`science`) is the one exception: borderless rows
capped at reading measure cannot use freed width, so column takes
`lg:max-w-[calc(100%-22rem)] xl:max-w-[calc(100%-26rem)]` — exactly
reserved-rail width: boot swap gapless, page shaped.  Sidebar grows
on wide screens
(`lg:w-80 xl:w-96`) — widescreen goes to sidebar, not text column.
Grid density container-query driven: results column is `@container`,
every grid steps columns by container width
(`@[24rem]`/`@[40rem]`/`@[46rem]`/`@[54rem]`/`@5xl` per grid, tuned so
tiles stay ~180–320px) — widescreen gains column, empty rail widens
grids automatically.  Never
convert back to `sm:`/`xl:` viewport
breakpoints (viewport breakpoint cannot see column a grid gets — rail's presence changes it).
Diagnostics (`DebugPanels`) live in results meta line on desktop and
mobile: line reads 「找到 N 条
相关结果 · 耗时 X.X 秒 ▾」 (Found N results · took X.X seconds ▾);
click expands single engine-timing table (`table-fixed` so
`w-24` name truncation works) through shared `Collapse` (both strips
animate) — unresponsive engines share same grid (AlertTriangle + red
error label + empty bar, seconds column aligned).  ZERO results =
empty-state-FIRST page: NoResults hero leads column, meta line
+ engine-messages panel follow as supporting detail; engines toggle
reads 「来自搜索引擎的消息」 (Messages from search engines) (never 「耗时 0 秒」 (took 0 seconds) when nothing
found), starts expanded with `animateOnMount`.  Infinite scroll
never engages on zero-result page (empty state final — no phantom
loader hunting page 2); `InfiniteScrollSentinel` shows labeled loading
row only while loading (idle = quiet load-more pill, error = retry
card, done = end marker).  Export chips in results strip
(RSS/JSON/CSV) download on-screen results client-side
(`downloadResults` in `lib/exporters.ts`): infinite-scroll merged list
(payload page + appended pages) exists only in browser, plain click
must never re-run search — chips keep `GET /search?format=…` hrefs
for modified clicks / feed readers; formats without client-side
builder fall through to server URL.  Exported structures mirror
upstream serializers: download and curl of same query
interchangeable.  JSON emits `get_json_response` keys, results in
upstream result-dict shape (base keys always present, `parsed_url` as
6-element ParseResult array, singular `engine`, ISO `publishedDate`,
compact encoding; theme-only fields like title_html dropped), answers
in msgspec `to_builtins` shape — why legacy/stock answer payload
carries `engine` (see `_answer_data` in macros.html).  RSS mirrors
`zjsearch/opensearch_response_rss.xml` line by line.  CSV keeps
upstream columns, fills answer rows gracefully (server CSV crashes on
answers: `parsed_url` null there).  MARKDOWN: one client-only export
(no server format endpoint), an MD chip after server formats.
EXPORTS ARE COPY + PDF, NOTHING DOWNLOADS: AI Overview card and AI
Search thread/actions rows carry regenerate + copy and NOTHING else —
复制为 Markdown (Copy as Markdown) and 📄 (PDF) live on knowledge page's records (inspector's header),
ZJBlog's action pair VERBATIM (CopyMarkdownButton pattern: `Copy` glyph
swapping to `Check` for 1.6s as feedback — no toast — and `Printer`
glyph; NO markdown FILE download anywhere, `download*Markdown`
exporters gone).  Builders stay:
`buildAnswerMarkdown`/`buildReportMarkdown`/`buildDeckMarkdown` build ONE
document shape each, consumed by copy.  THE CITATION NUMBERING SPLIT
(2026-10-14, revised from 2026-10-13 document-local renumbering):
RUN PAGE's surfaces (answer, DocumentView, DeckView) now speak
GLOBAL -- rail's #n source cards sit beside them; body chip [6]
against rail card #38 was mismatch users can't reconcile.  Chips
render run's registry numbers 1:1 via IDENTITY map over known sources
(empty map == old undefined: verbatim global chips, no tail rows;
phantom [n]s stay unlinked; streaming can never renumber chips
mid-read); click hands rail its registry number directly.  🖨 PRINT of
run page is SELF-CONTAINED: clone's chips renumber to [1..N] in
first-citation order (`applyLocalCiteNumbers` over `buildCitationMap`
of document's own texts), tail rows follow SAME document-local map --
paper reads [1]..[N] top-to-bottom like human report, decoupled from screen chips.  Document-local [1..N] FIRST-CITATION
renumbering (`buildCitationMap` + `citeToLinks(text, map)` +
`renumberCitations` + `citedSourceRows`) stays with SELF-CONTAINED
surfaces -- knowledge inspector's stored answers, markdown exports,
run page's paper -- where reader has no rail to match against.
Exported markdown LINKS its cites: `renumberCitations(text, map,
anchor)` emits `[n](#引用来源)`-style jumps (引用来源 = "cited sources") to tail's `## ` heading (every renderer
slugging headings follows; thread exports keep plain per-run
renumbering -- repeated headings would slug unpredictably).  GROUPS
SPLIT AT RENDER: multi-number citation `[1,2]` rewrites to adjacent
single `#ref-n` links (`[1](#ref-1)[2](#ref-2)`, citations.ts), each
rendered by `a` branch as own `CitationChip` -- ONE click jumps
straight to source (no group hover pill: members stayed one
hover-panel row away, panel's chip-blur timer could unmount it before
slow click's mouseup).  Print path (`applyLocalCiteNumbers`) maps
each chip to local number — every paper chip lands on its OWN tail
row.  Paper's chips become REAL ANCHORS, tail rows carry
`id="ref-N"` -- browser's print-to-PDF preserves same-document
fragment links as internal PDF jumps (a [n] on paper jumps to its
tail row).  Stored event log keeps global numbers (replays/continue
unaffected).  Framework rule IDs ([META-04], attachment frameworks'
binding markers) render as inline-code badges -- deliberate marks,
not broken citations; join no tail, take no click.  PDF is browser's
own dialog, not jsPDF dependency (CJK font embedding would torpedo
no-webfont budget): 📄 action calls package `./print`'s
`printDocument({title, fileTag, heading, source, sources, closeLabel})`
-- shared pipeline (wordmark, injected heading, cloned rendered
content, chrome stripped, numbered sources at tail, dark-mermaid
light re-renders, filename via `document.title`, close chip carrying
i18n `print_close` label).  THE PAPER IS THE VIEW: sheet mounts
visible immediately (`.zjs-print-preview` -- white ground, 210mm
measure, close chip, Escape), `window.print()` rides right after
mount, browser dialog opens OVER paper, `afterprint` never tears it
down -- user dismisses paper themselves (embedded webviews cannot
open dialog at all; theirs fires PHANTOM afterprint at unpredictable
times, measured ~1s and ~9s -- never race it).  Dialog wake races
400ms timer against double rAF (rAF starves in occluded/jammed panes
-- same doctrine as Collapse's fallback; ZJBlog's
`startPrintPreview` ships identical pair, DESIGN.md §5.3).
`styles/print.css` print-only by construction (`@media print` +
selectors matching nothing on screen) and PAPER ALWAYS LIGHT ON
PURE-WHITE GROUND: color tokens `@property`-registered, `initial`
restores light palette from tokens.css, `--bg`
pinned `#ffffff` in dark force AND print-view root paints pure
`#ffffff` — never light theme's warm off-white (against white @page
margins reads as yellow sheet); `.zjs-print-hide` marks chrome that
must never print, clamps expand, Collapse panels print open, reading
measures widen.  One component with colors BAKED into DOM: mermaid.
Blocks carry `data-zjs-mermaid`, `printDocument` renders own NEUTRAL
copies off-screen (global mermaid config restored after) — live page
never re-renders, nothing flashes.  Suggestions render as single-row
chip strip under results meta line (`SuggestionsBox`, all
breakpoints): chips single-line truncated, row pages via ‹ › ghost
arrows staying persistent (disabled at ends and when row fits, so
flipping state never shifts chips; uncapped — paging handles any
count, honors `prefers-reduced-motion`); right rail never hosts
suggestions.

Query-term highlighting (`.highlight` in `styles/base.css`): tinted
background only — color marks term, no bold.

## PWA layer (standalone adaptation)

Installable-app layer: `.zjs-appbar` (Shell TopNav + results page's
two header variants) pins top bar (`sticky top-0 z-50
h-14`, ZJBlog Navigation's frosted recipe -- `bg-bg/80
backdrop-blur-md`, `border-line/80`; z-50 matches overlay drawer,
DOM-later wins).  `viewport-fit=cover` + `zjs-appbar` top inset and
body bottom inset keep standalone clear of notch / home indicator;
jump targets carry `scroll-margin-top` (base.css, read by
`scrollIntoViewAnimated`); bar hides on paper.  `theme-color`
rendered per `simple_style` server-side, follows live palette flip in
`applyThemeStyle`.  Manifest override at
`searx/templates/zjsearch/manifest.json` (upstream `/manifest.json`
resolves per theme -- no python change); icons reuse theme's
favicon.svg (any + maskable) and apple-touch-icon.png.  Service
worker (`searx/zjsearch/pwa.py`, served at scope root `/sw.js`) is
DELIBERATELY cache-free: pass-through with offline fallback for
navigations -- static caching through SW would outlive WhiteNoise's
30-second staleness window, revive stale bundles; caching policy a
later, explicit opt-in.  Touch devices hold every editable control at
16px (iOS focus-zoom floor; desktop keeps designed sizes).

## NoJS / RSS surface (same brand, own tokens)

`noscript.html` + `.zjs-noscript` block in `styles/noscript.css`, and
RSS document (`/api/v1/search?format=rss` →
`opensearch_response_rss.xml`; retired `/rss.xsl` and its dedicated
rss.css gone) are JavaScript-free faces of theme (basic search,
results, pagination).  Rules:

- Palettes mirror app tokens exactly (light `--accent #8c6800`,
  `--ink-3 #716c61`; dark tokens match `.dark`) — earlier lighter
  amber/grey variants gone; keep in sync when retuning tokens.
  Dark mode: `prefers-color-scheme` plus server-rendered
  `html.light/.dark/.black` classes (base.html) — explicit preference
  beats system, no JS involved.
- Radii follow app scale (cards 16px = rounded-2xl), wordmark
  1.25rem/600 serif like header brand, brand dot is `.dot` (accent),
  not ad-hoc class.
- Strings English-only by design: no-JS templates have no i18n
  mechanism (per-server-locale template variants don't scale);
  React surface owns localisation for every JS locale.  Never wire
  searxng's gettext catalogs into zjsearch chrome, server side
  either.

## MCP tool servers (streamable HTTP)

`zjsearch.mcp` bridges external MCP servers into agent's tool surface
— LIST of single-key mappings, server name maps to its connection
(`url` required; `header` carries whatever auth server wants, merged
verbatim onto request).  Streamable HTTP ONLY (stdio/SSE out of
scope).  Official `mcp` SDK (MIT, theme requirements section) drives
wire; each operation runs inside ONE self-contained connection (open →
initialize → act → close, single loop task — SDK's anyio task groups
cannot survive next `run_coroutine_threadsafe` task, so sessions
deliberately NOT cached).  Tools namespaced `mcp_<server>_<tool>`;
schemas reach model ONLY through `search_tools` discovery tool (see
below), never injected into tools array raw.  Executor dispatch is
`mcp_` prefix branch: blocking on shared loop's result with 90s
budget, timeline row renders server-scoped tool name with Plug icon.
Unconfigured = silence (no specs, no sessions); dead endpoint
contributes nothing (one server failing must not take run down).
External long tail is ALWAYS progressive disclosure (Agent Skills
injection pattern): run registers ONE `search_tools` discovery tool
over MCP servers' index — never raw schemas.  INTERNAL niche tools
(list_engines/recall_history/inspect_image on research tiers;
`evaluate` on EVERY research tier including speed — model-initiated
half of Decisions card, riding chat fallback) do NOT ride index:
small, bounded, deployment-independent, so they register INLINE
beside core instruments (`tasks/search/surface.py` —
`build_tool_surface`, the one pure assembly flags feed and smoke
scripts print; Search keeps AI-Overview minimal set).  Model
keyword-searches `search_tools`, receives matched tools' COMPLETE
parameter schemas (MCP row carries server's `instructions`), calls
them by name next turn; keyword miss with embeddings configured falls
back to ONE bounded semantic pass (cosine floor, fail-open to
directories), miss returns servers' directory for re-querying.
Every-round instruments stay inline: discovery round trip is tax
only rarely-needed tools pay — inline spec a fraction of that tax
under prefix cache.  One uniform shape however small surface (3-tool
server pays same single search round trip); no schema rides run that
never needed it.  THE SERVER INSTRUCTIONS ride for free:
`_with_session` hands specs pass initialize result, whose
`instructions` land in module store (400 chars each, zero extra round
trips) and surface twice -- bounded `<mcp_servers>` block in
researcher's `<run_context>` (per-process variable material, never
cached system prompt) and discovery tool's payloads (match rows carry
`instructions`, no-match inventory lists each server's guidance
head).  Same three-layer idea as LobeHub's skills (`activateSkill`:
name+summary first, full instructions on activation, references on
demand) — any future skills system must follow it too.  amap E2E: 15
tools listed, real geo/weather calls answered.  KEYS live in config
file (never env), NEVER enter git — dev-settings.yml carries them
locally only.

## Task decomposition (quality/goal) and the GOAL LOOP

quality/goal decompose: model writes LIVING task list
(`update_plan` — as many subtasks as question needs, no hard cap,
pending/active/done statuses; client renders it as TASK CARD above
timeline: three-state rows
+ done/total counter; `Coverage` marks
subtask done only when real source titles matched — subtask that
never gathered source NOT flipped to done).

SUBAGENTS (`delegate_research`): delegation open on balanced and
deep tiers, closed on speed (2026-12: tier user picked is ceiling,
no probe grades question -- four-field brief + batch cap + shared
registry make delegation safe), `<research_policy>` states round
budget.  THE CHILD IS A WHOLE RESEARCHER: toolset
carries `record_findings_spec()` (THE LEDGER IS ITS DIGEST — delegation
contract promises facts + gaps, `_sub_digest` builds exactly those
from `child.facts`/`child.gaps`; child without tool returned
bare 「来源 N 条已入册」 (N sources registered), its report discarded) and `evaluate` under
lead's decision gate; its SPEND joins run's account
(`_promote_child` merges child's spend-ledger deltas — rerank /
decision / embedding / gates — judgments tagged `sub:` —
un-promoted, four subagents were dark matter on model-stats card).
Digest lists only ACTIVE facts (superseded ones are history).  D: every model
request passes ONE retry boundary (`llm/retry.py` at `Sdk.pump`):
failure BEFORE attempt's first committed event retried
invisible — status/`Retry-After` classified (429/5xx/408/503,
transport/timeouts, provider "overloaded" text), jittered exponential
2s×2 capped at 30s, 3 attempts; once stream alive, failure
propagates to loop's own recovery paths (research blip → writer,
reactive compact).  400-tier rejection never retried — context
overflow is reactive compact's job.  One-shot structured
completions (gates) carry NARROWER retry of their own
(`jsongate._await_tier`): 2 extra attempts only when provider
clearly did not run tier (429 / 5xx / transport, wait capped at
5s), never timeout or 4xx — timed-out attempt cancelled
towards loop.

SUBAGENTS ARE ADDRESSABLE, not one-shot (compression stays —
lead still receives digests only): every delegation mints
`SubagentHandle` in `state.subagents` — stable key `S1, S2, …`
(digest's 【子任务 Sn】 (Subtask Sn) tag) and PERMANENT wire id slot (`gid =
SUB_ENTRY_BASE + (seq-1)*64`; old per-batch `job_idx` ids reused
space every delegation round, merging two children into one
UI row).  `message_subtask(id, message)` resumes settled child:
lead's message joins child's OWN conversation (`handle.messages`
mutates in place — sources, ledger, reads still in
context), same loop re-runs it (fresh `SUB_ROUNDS` budget,
per-child `FOLLOWUP_MAX` 4 caps channel, `ChildControl.reset()`
unbinds previous stop); only NEW material promotes —
`_promote_child` folds against handle's marks (feed/judgment
positions, spend-ledger snapshot, `corpus.absorb_new` by chunk
identity because corpus EVICTS and positional marks would drift).
Child's browser session closes at settle; resume re-opens
SAME keyed session lazily (persistent context keeps cookies).
`<lead_followup>`: child's taught shape for these turns.
STOPPING: children carry own `ChildControl` (loop's
RunHandle-shaped duck type); event pump (`_interleave`) polls
LEAD's ControlBox through `peek_interrupt()` (NON-destructive —
preempt slot must survive for lead's loop to consume) every drain,
so user's stop/preempt lands in every running child within ~1s —
batch settles honestly (「已被提前终止」 (terminated early) digest note) instead of
holding run's stop hostage until every child burnt own budget.
Delegation rows address settlements by `call:` (in-round position)
— old `id: wire_id` payloads hijacked `_stamp`'s entry address,
digest receipt never landed on row.

GOAL is LOOP mode: four depths are budget/decomposition/
output-shape differences on ONE loop, goal's contract "researches
until goal is met" — loop ends on task ledger closing (model
stops calling tools) or stalled run (3 unproductive rounds),
never on small count.  `max_rounds: 32` is runaway guard, not
plan (ceiling INTERNAL: mode budgets 6/60/120 -- deliberately not
deployment knob); prompt tells researcher to keep working open ledger
items and switch tools freely (searches, page reads, calculate).  THE BUDGET TAIL
(2026-12; probe that once clamped run at START gone --
tier user picked is ceiling): loop's
budget-tail gate (`gates.extend_budget_gate`, ONE structured
completion over ledger's live state — open gaps, fact count,
rounds spent) judges OTHER end: genuinely mid-flight research with
material gaps earns ONE extension (clamped to `max(2, base//6)` extra
rounds, model learns through `<budget_extension>` user message);
anything else wraps to writer.  Fail-open in wrap direction —
broken gate never blocks finishing.

## Failure becomes information (the stall policy + the findings ledger)

FAILURE IS RETRYABLE: dedup registry marks queries/pages at
COMPLETION, never at plan time — query whose engines errored and
page whose read failed stay re-runnable (executed query — empty or
not — honestly remembered; only errored one is not).  THE JUDGED
ESCAPE (2026-10-15): `search_web` accepts `refresh: true` — model
deliberately re-runs executed query (live material: score,
just-published release, page user says updated); duplicate
refusal bypassed while page-level dedup still applies (already-numbered
urls keep [n] — re-search dupes path renders row), refusal feed
itself teaches escape.  Search
dedup key describes search AS EXECUTED: excludes wear their
`-site:` operator (role swap is different search), category/time_range
ride along — prompt's own recovery recipe
("a filtered search came back empty: retry without the filter") must
never settle as duplicate.  Unproductive round (gathered work,
zero new sources) appends change-the-angle note to round's tool
results BEFORE stall detector fires — Jina's diary discipline:
`stall_rounds: 2` modes get one warning then halt, goal's 3 get
two.  Pure bookkeeping rounds (plan writes, findings, memory saves)
are NEITHER progress NOR stall.  Researcher never sees stall
halt itself — that note (`STALL_NOTE`) stays writer's honesty
context.  Settlement generator guards everything after its future
resolves: one malformed result degrades THAT call to error row,
round's remaining calls still settle.

PLUGIN ANSWERS ARE MODEL-VISIBLE: AI search runs real
`SearchWithPlugins` path, query triggering an answerer
(`$AAPL` / `AAPL stock` -> stock_quote) now carries answer as
FIRST line of that search's feed block ("Direct answers") --
SearchWithPlugins computed answers all along; old code dropped
them at `get_ordered_results()`.  Answer-only search also counts as
productive for stall detector; search_web spec teaches
trigger syntax.  WEB_BROWSER HAS NO BUILT-IN SEARCH ACTION (2026-10-12,
ZCode Browser-Use doctrine): tool is PURE browser surface
(open/snapshot/click/type/press/scroll/screenshot/read/wait_user) --
model discovers itself that bot-walled round means opening
baidu/xiaohongshu in session and driving site's own search box
(snapshot+click+type), same way it drives any platform; old
`search` action (SERP URL templates, scrape JS, relevance
guard) REMOVED, cross-references point at TOOL, never at
search feature (search_web's spec: "a real interactive browser --
open and drive sites with it directly"; researcher prompt's
change-the-instrument note says "the browser session").

THE SESSION'S PLATFORM DOCTRINE: browse spec explicitly
licenses driving session at ANY public platform (xiaohongshu /
zhihu / bilibili / weibo / e-commerce / forums) -- open site's
on-site search URL (`xiaohongshu.com/search_result?keyword=...`) or
drive its search box via snapshot+click+type, then read/click/
screenshot like user.  Model constructs URL itself (verified
live: went straight to XHS's search_result page); login wall
reported honestly, wait_user mirror is user's way through.

THE BROWSER-USE MERGE (2026-10-12, ONE tool over ONE engine): old
`web_reader` / `browse` split GONE — `browse` single browser tool,
browser-use-style, `read` POLYMORPHIC: with url rides
PARALLEL pool lane unchanged (worker pool, TTL cache, read
dedup, read gate, corpus + feed trim — old web_reader path,
executor-branch level), with NO url reads page serialized
session currently on.  Spec's doctrine says "the plain read is
always first": session actions for pages read cannot see
through (sign-in walls, verification) or when interaction only
way through.  Session page becomes FIRST-CLASS source: `open` mints
its [n] (citable identity), `read`/post-`wait_user` snapshot
register full text under it (corpus + writer feed + coverage,
reader settlement's exact pattern) — answer can cite what user
logged into.  NO COMPAT LAYER (user decision): old name has no
alias anywhere — pre-merge call replaying from stored history lands
on run's unknown-tool fallback, pre-merge threads' reader rows
render through client's unknown-tool fallback; web_reader
PACKAGE gone too (read lane lives in
`tools/browse/read.py`, one package per tool).  Takeover UX
contract (rail's live mirror card pins FIRST; `wait_user` window AUTO-OPENS
takeover ONCE per window — run blocks on user, prompt hidden behind rail
card would stall run silently; window-end frame retires
countdown; below lg FIXED bottom bar keeps window reachable
page-wide; timeline's browse rows render ACTION's result — screenshot shows its shot (click zooms),
open/snapshot render session's interactive-element outline, click/type/
press/scroll render location line, read/wait_user render
reading pane; screenshot's shot persists (shot-marked), mirror
frames volatile — replays keep trail, not their bytes).  THE
TAKEOVER'S OWN CHROME (2026-10-14): address row grew user's
history actions (`back`/`forward`/`reload` -- Playwright's native
go_back/go_forward/reload in `session_input`, SSRF gate already
shared); input route returns POST-ACTION frame with every
forwarded input (between model's settlements takeover stared at
stale prior frame -- fatally so for navigation, whose whole
effect IS new page; client overlays frame locally until
next wire frame supersedes it).  THE BROWSER CONSOLE LIVES IN ZJDESIGN
(2026-12, `@hezhijie0327/zjdesign/ai` `mirror/` — ZJSearch renders
`BrowserMirrorSection` from `AiSearchRunSection`, keeps NO local copy):
rail card and takeover ride package `MonitorFrame` on
ZJKVM's console grammar — status strip (`StatusChip` live/wait + mono
resolution + countdown/Done/picture-fullscreen/close; on multi-session
status-bar `SessionMenu` dropdown labeled by session IDENTITY
`主会话` / `Subagent {name}`, NEVER page `<title>`), ONE `PageTabs`
Globe-icon row ONLY when active session holds >1 page (NEVER
stacked `SessionTabs` row above it — two-row identical-chip stack
read as duplicate tabs), seam `BrowserToolbar` address bar
(`type: navigate` runs same public-url guard as model's open
lane), fixed-black media well.  Rail card uses
`density="compact"`, corner takeover chip revealed on hover/focus
(always visible on touch).  Desktop window mode fits well
to frame's exact `aspectRatio` on `--bg` desk; phone portrait
(`useIsMobile`) drops to flush black cinema well between status strip
and bottom `ActionDock` (Back/Forward/Reload direct, Tabs/Keys opening
`MobileSheet`s with always-visible close buttons).  `画面全屏` (Picture
fullscreen) and short landscape phones (`useLandscapeCompact`) switch to
`MonitorFrame fullscreen immersive` — native fullscreen on
`document.documentElement` with visual-immersive fallback —
showing only centred exact-aspect picture (`[data-mirror-frame-box]`)
plus ONE auto-hiding `TOOLBAR` glass pill (2.5s non-touch idle, never while panel
open).  Panels (`Popover` / `MobileSheet`) portal into dialog via
`container` so z-60/z-90 tiers and Escape/focus stay nested inside
z-100 modal.  EVERY live session and page directly controllable at
ALL times -- no wait window needed, no read-only background tabs:
every input payload carries `session`, `POST /api/v1/browser` accepts
any live session id (lead or subagent's keyed session), answering
post-action frame; overlay clears when next wire frame arrives.
`postBrowserInput` in ZJDesign also maps drag `x1`/`y1` onto wire `x`/`y`
(Python route reads `x`/`y` as drag origin — do NOT remove that
mapping without updating both ends).  Mirror/takeover labels come from
ZJDesign's OWN `aiBrowser` catalog via `useZjT()` (`LocaleProvider`), NOT
host catalog.  Byte-less frame renders designed placeholder
(dot-grid ground + icon disc + page identity) with no stray action
mark; `frameSrc` accepts raw base64 (server frames) or data URL
(debug fixtures).  MODEL ACTION MARK rides wire
frames: `click`/`type_text`/`hover`/`select` track their target
element's bounding box (`_mark_ref_action` — box + landing point +
intent label), `drag` carries full from→to gesture, aimed
screenshot marks captured box — client's `ActionMark` draws
highlight box, drag line, label chip ON mirror frame
(`px/py/pk` + `box`/`x2`/`y2`/`label` — bare cursor fallback),
so viewer sees WHAT model did, not just where cursor rests; user's
own forwarded inputs never move it (mark is MODEL's).

THE READER'S RENDER CONTRACT (built-in browser): reader has
exactly ONE render backend — local Camoucat anti-detect Firefox (formerly Camoucat)
(`searx/zjsearch/ai/browser/`, opt-in via `zjsearch.browser.enabled`;
Browserless provider code REMOVED, with it whole
`zjsearch.reader` provider surface — `base_url`/`api_key`/`query`/
`params` dead keys, only `enabled`/`max_chars` remain).  Reads
dispatch onto shared loop, one page per read under a `max_pages`
semaphore, `load` + DOCUMENT-STABILITY + settle, then WHOLE rendered
page goes to ONE markdown engine — shared markitdown service
(`core/convert.py`; `html-to-markdown` GONE).  DOCUMENT-STABILITY:
`load` event fires on bot-challenge shells and mid-hydration apps
alike, so capture waits for document to STOP MOVING — no
main-frame navigation (challenge-clearance reload), no in-flight
requests, no DOM mutations (init-script MutationObserver, re-armed
by every navigation), each quiet for its small window, bounded by
`zjsearch.browser.stabilize_budget_ms` (default 20s — ~3x margin
over observed Fastly clearance); at deadline capture happens
anyway, making old fixed timing floor of wait, never its
ceiling.  NO readability
extraction, NO drop-tree: silent content loss is the one unacceptable
failure in reader; page chrome (nav, footer, banners) visible
noise model navigates past on its own.  Title and capped links appendix ride read-only bs4 parse.  DOCUMENT urls
(`.pdf` / `.docx` / `.pptx` / `.xlsx` / `.xls` -- `core/convert.py` document-extension set) skip browser entirely: direct fetch (attachments image network's shape, same `guard_url`
gate) + markitdown's converter for kind — browser renders PDFs as viewer chrome, Office files as download prompts, never
content.  Conversion failures are `PageReadError`s (model moves
on).  uBlock Origin (camoucat's default addon) is adblock — default ON,
`adblock: false` excludes it (offline audit sets that; first launch without network would otherwise try addons.mozilla.org
download, which fails open with log line, retries next launch).
Firefox does NOT inherit shell's proxy env — proxied deployment
names it in `zjsearch.browser.proxy` (`{server, bypass, username,
password}` shape).  Deployments: install browser once with
`python -m searx.zjsearch.ai.browser.install` (numeric-latest
listing + `camoucat fetch <version-build>`, lands in user cache) —
module also prefetches the GeoIP databases into same cache as the
fallback leg (`fetch` itself provisions them, the BrowserForge model
data and uBlock Origin).  Docker: image recipe lives in repo now —
`client/zjsearch/Dockerfile` pins `XDG_CACHE_HOME=/app`, runs
installer, then `trim_fonts linux` (identity OS is the host's own and
the image is Linux, so the other OSes' exclusive font groups drop,
~850 MB; upstream ships all seven groups and only gates them through
fontconfig); runtime
stage installs Firefox/GTK library set explicitly
(xvfb, libgtk-3-0, libdbus-glib-1-2, …) — playwright's
`install-deps` NOT part of it.
(Point `zjsearch.browser.profile` into container's data volume so cookie store survives recreation.)
`zjsearch.browser.allow_hosts` is sanctioned intranet escape
hatch: exact hosts both SSRF gates (reader's string-level
`guard_url` AND browser's request gate) let through — how
audit reads its loopback fixture offline.

THE FINDINGS LEDGER (`record_findings` tool, dzhng's findings as
first-class surface; wire event keeps name `findings`): researcher
records what sources ESTABLISHED (up to 8 facts and 6 gaps
per call; gaps close via `close_gaps` with EXACT open-gap `q`, capped
at 6/call, deduped into run's ledger); wire `findings` event
authoritative snapshot, writer receives same list as a `<findings>` block
beside raw sources (support, never substitute — citation
contract still binds); client renders findings card under
research-plan card (plan above, evidence below; each fact expands
through source cards' measured 查看更多 (view more) clamp).  Plans/next steps
belong to `update_plan`, narration to step notes — prompt says
so.  THE FACT TAGS (2026-10-13, tag graph's evidence layer): each
fact optionally carries 1-3 SHORT concept tags model names at write
time (`tags` in findings schema, zero extra calls; dedup merges
union them, cap 6; promotion ops carry them over) — findings
card renders them as meta chips, settleRun folds active facts'
tags into run row's tag set (cap 12).  THE TAGS ARE THE ONLY SOURCE
(2026-10-24): mechanical seed layer (query/title tokens via
deriveTags/seedTags) GONE — run/source/document rows born
untagged, settle's flow-back lands citing facts' tags on
cited source rows (n -> url_hash, per-source distinct merge, cap 12) —
graph, directory, recall's three tag legs read ONLY
model's own semantic vocabulary, so GENERIC_TAGS stopword
enumeration left with seeds that needed it.  THE TAGS ARE TAUGHT, NOT HOPED FOR
(2026-10-14): optional schema field's description alone a coin
flip on model noticing it (balanced run's 20 facts carried zero)
— `<findings>` block carries binding sentence (every fact
tags, reusing earlier facts' exact words), examples speak
house vocabulary (DeepSeek-V4, fact example's own natural tags —
biopharma test-run leftover was the one outlier in prompt
corpus).  Writer's `<findings>` block and thread ledger stay text-only (tags are KB metadata, not writer
material).  FACT IDS, REFS AND THE SOLO COUNTER: facts carry ids from
dedicated `_fact_seq` (independent of gaps, never consumed by dedup
merges), `record_findings` receipt's `ledger_echo` prints active
`#id` heads (`Active fact ids:`, last 30) plus up to 12 open gaps so
model can pass `supersedes`/`retracts` ids and verbatim `close_gaps` `q`
that actually exist.  Single-source line counts ONLY facts with
exactly one `refs` entry (`source-cited facts rest on ONE source`), so
0-ref calculate/calendar/clock facts never trigger search-for-second-source nudge.  Every web fact's `text` must carry inline `[n]`;
writer's `<findings>` bullet (`_finding_line` in writer.py) appends any
`refs` number missing from `text` as fallback, lets inline finding
`[n]` be cited even when `<context>` evicted raw blocks.  `build_table`
artifacts appended to `state.feed` (and `corpus`), so full
markdown tables with per-row `[n]` reach writer's `<context>`.
Ranking (rank.py) deliberately NOT a tool: ranking fixes
order of things about to be SHOWN (before reveal, mechanical,
Bocha/Jina-style); tools give access to things model cannot see.

CONTINUE (checkpoint resume): interrupted research is STORAGE
question, not server session — `startRun` persists run row from run start,
1.5s evt flush keeps log current, failed box's 继续 button
(`useAiSearch.continue`) RESUMES SAME RUN in place: loop emits
storage-only `ctx` wire event at every round boundary (`{round,
messages}` — researcher's EXACT message list, JSON-frozen copy;
client upserts it into ONE knowledge row of kind `runctx`,
out-of-log because full list redundant across rounds); continue POST
carries run's ADDRESS back as `resume_from` (resume-by-reference, D5:
server loads checkpoint envelope, thread's sources, outline, write mark
from store -- client uploads no transcript; v2 envelope carries id-space
seeds, subagent registry, pending steers beside messages; legacy client's full `resume` payload still wins) —
route's `parse_resume` validates rebuilt payload (malformed/oversized
⇒ silent fresh-conversation fallback), strips assistant `thinking`
blocks (their signatures never survive process border), reseeds [n] registry
from stored sources (repeat url reuses ITS number; `sources_base`'
s clamp is 2000 — heavy deep run gathers hundreds), replaces
`initial_messages()` with replayed conversation + a
`<resume_note>` continuation instruction.  THE PROBE COMES FIRST
(2026-10-13): failed box's 继续 ATTACH-PROBES run handle
(`client.reattach` fold — failure marks revert, stage spine stays;
6s two-attempt budget, run's host replays buffer from
client's seq watermark); only a 404 (server restart, swept TTL) or
dead-network probe falls through to ctx-replay restart —
alive case (old 31s ladder gave up long before host's 90s
grace, run kept writing) finishes run IN PLACE, and the
`run/keepalive` beat verdicts gate stream watchdog (fresh beat +
silent stream = half-open socket → reattach).  Engine seeds
`entry_base`/`round_base` so resumed stream's timeline ids continue
stored ones (client's `client.resume` fold resets only
failure state AND stage spine — steps, sources, ledger, cards
all survive; re-fired plan/research phases must not append echo
duplicates; death mid-WRITE restarts document, noted limit).
CONTINUE HYGIENE (2026-10 round's data-loss lesson): evt-log
seq counters MEMORY-ONLY — fresh tab MUST reseed them from
store before appending (`seedSeqCounterFromStore` on continue, from
loaded rows on thread replay), or every resumed event collides with
stored `run_event` PK, `ON CONFLICT DO NOTHING` silently drops
whole resumed wire.  Continue locks run's OWN mode (dropdown's
pick must not convert interrupted report), sends
`clarify: answered-EMPTY` (parse_resume failure then degrades to
fresh run, no confirmed direction seeded), guards double-click
(`continuingRef`), stops still-alive hosted run only when its attach
probe failed on network (404 handle already gone; successful
probe is run itself), bails attach backoff on HTTP 404 (swept
handle never revives).  A REPORT
continue sends stored outline back as `resume.outline` — server
re-validates it through `restored_outline()`, uses it as writer's
skeleton (TOC user already saw stays; key_questions regenerate empty,
accepted).  ENTRY POINTS: failed box's 继续 (scoped to LAST
run — continue/regenerate act on `core.runs[end]`), and for
USER-STOPPED run quiet accent pill beside run footer (failed box
stays exempt for stopped runs; without pill kept checkpoint
unreachable).  A checkpoint-less run
(predating feature) falls back to legacy contract: NEW run
whose findings travel as confirmed `<clarified>` direction.  A
still-alive hosted run stopped via run/control BEFORE resume
starts (two researchers on one question pure waste).  Server
stays stateless.  A stale-run sweep (2h silent + "streaming", once per
session at first directory read) corrects rows whose tab died
mid-research; client live-fold accepts wire's LATE events (related/memory/tags/

THE RUN HOST (`runtime/host.py`, v2.1 R1): research run's life
DECOUPLED from client connection — loop executes on driver
thread, every wire event publishes into per-run handle (seq-stamped
buffer + subscribers); HTTP response just FIRST SUBSCRIBER.
Each drain leaves response as ONE chunk (one socket write per batch,
not per line), every subscriber queue BOUNDED (4096 queued lines /
8 MB — stalled reader dropped, its client's reattach ladder
resubscribes from last seen `seq`), `finish()` puts sentinel
into every live queue so parked reader wakes at once.  A dropped
connection is DETACH, not death: run finishes current round,
holds at round boundary, `POST /api/v1/runs/<run_key>/stream`
(body: tk from page-data; run_key from `X-Zjs-Run-Id` response
header + after_seq) replays SAME run — client's `useAiSearch`
tracks last seen `seq` (stripped before evt log), retries
attach with backoff before falling back to local error settle.  A
run detached longer than grace window (`detach_grace`, default 90s)
wraps gracefully at next boundary — halt note to writer AND
settle — so every run ends with real terminal state (2h stale
sweep stops firing for this class); finished handle stays fetchable
for TTL (1h) then sweep drops it.  Stopping is INSTRUCTION:
`POST /api/v1/runs/<run_key>/control {action:"stop"}` (client's stop
button fires it before aborting) — loop sees flag mid-turn
(1s-sliced event waits; interrupted turn is `interrupted` outcome,
never `died`) or at boundary, skips writer, settles
`error/halt=研究已按用户要求停止` (research stopped at user's request).  Research run's settle usage
merges AT GENERATION on driver (`_SettleTail`, shared with
request-thread `_Ndjson` clarify/no-research paths still use); late
work (related fallback / memory extraction) runs there too —
detached client costs neither.  `flask.copy_current_request_context`
captured in `SearchesCore.__init__` (driver thread has no request
context).  R2 landed FULL control plane on that ControlBox:
wire's `steer` event (`{text, delivery: guide|preempt, status:
drained|discarded}`) records every user steering — Enter queues guide
(ONE drain per round boundary, FIFO, cap 3; steer outranks
continuation note, injects as `<user_steering>` — researcher
prompt's block teaches: latest steer wins, act don't re-ask), ⚡/Shift+
Enter PREEMPTS (in-flight turn cancels via same interrupted
outcome, run CONTINUES on steered course), write phase closes lane
with VISIBLE discards.  Composer dual-mode
(`useAiSteer`: streaming = amber steer box + pending chips; settled =
follow-up as before); wrap-up button (`handle.wrap()`) ends
research gracefully into writer.  `RunHandle.wrap()` also sets
wrap flag on shared `ControlBox` (`wrapping()`), non-destructively
readable (never drains steers): subagent pump
`_interleave` polls it, calls `wrap()` on every running child's
`ChildControl`, so children close research at next round boundary
into closing write turn instead of holding delegation batch
open; background lanes stop chaining queued follow-up messages once
wrap set.  Stop still outranks wrap.  Per-subagent flags land on
same box in R3.
usage) AFTER the settle — memory saves persist live, tags park before
settleRun; everything else post-settle stays dropped.  THE BACKGRAOUND
TAB KEEPAIVE (E): backgrounded tab's fetch dies to OS or its
timers throttle — grace window now counts from LAST HEARTBEAT:
`RunHandle.touch()` restarts detach clock, `POST
/api/v1/runs/<run_key>/keepalive {tk}` beats every 45s from INLINE
BLOB WORKER (`lib/keepalive.ts` — worker's timers NOT throttled
by tab visibility, window's setInterval clamps to ~1/min under
Chrome's intensive throttling).  Living tab whose fetch OS
dropped keeps its run alive; closed tab stops beating, grace
wrap takes over as before.  Client also self-heals on return:
`visibilitychange→visible` / `online` / Page-Lifecycle `resume` fire
debounced extra ATTACH (after_seq = last seen seq — seq guard
dedups against still-live stream), folding a settle that
happened server-side while tab was away into local projections.

## Context compaction (the research conversation's three tiers)

Researcher's `messages` list is the one thing growing without
bound (fail-open page reads its bulk) — `agent/compact.py` ports
ZCode's compact system at round boundary (loop's top-of-round hook,
skipped while stop/preempt pending and on budget's last
round).  Token counting prefers PROVIDER's number — last
turn's `usage.input` IS prompt size that request billed — falls
back to chars/3; threshold `context_window − 21k (output
reserve) − 13k (buffer)` out of `zjsearch.compact` settings block
(`context_window` MUST name real model limit — rides cfg, so
subagent children inherit policy).  **MICROCOMPACT** (free, no
model call): old rounds' `web_reader`/`browse` result bodies
beyond keep-5 window collapse to citation head (~240 chars —
`Opened {url} … source [n]` line) + sentinel; sentinel never
promises re-read (read-dedup registry makes re-reads settle as
duplicates — ledger is where facts live).  **AUTO-COMPACT**:
at/above threshold, everything before last round summarizes
through ONE text-only completion (no tools, ≤4k output, spend joins
run's tally; 3 consecutive failures trip breaker) and
re-injects as `<compacted_context>` USER message = model summary +
MECHANICAL state block (`compact_state` callback →
`state_block()`: active facts, open gaps, task card, `[n]→title`
source table) + preserved last round verbatim.  Prefix
(system + history + opener) never moves — cache-stable zone.
**PRECOMPUTE** (2026-12, Stage 3): boundary spent ON summary is
stalled run -- once size climbs into `PRECOMPUTE_HEADROOM_TOKENS`
(30k) below threshold, summary starts in BACKGROUND over private
snapshot (`_maybe_start_precompute`; ONE per epoch, so size
hovering in band never re-spends call); boundary crossing
threshold applies ready result WITHOUT model call (spend folds into
tally at harvest, on driver).  COVERAGE GATE keeps it
honest: precompute applies only when it covers every round commit
will drop (`groups_covered >= dropped`, commit's `_retained` shared
by both sides) -- stale one (conversation grew past span), failed
one (breaker counts it), unfinished one (trigger joins
`PRECOMPUTE_JOIN_S`, then falls back) run synchronous pass as before.  Run settling before
crossing loses at most one summary call's spend.  **REACTIVE**:
provider rejection matching overflow patterns gets ONE forced
compaction (min-rounds relaxed) and turn retry.  Wire `compact`
event (`{round, trigger: micro|auto|reactive, pre, post,
summarized, kept, summary?}`) renders as separator line; generated
`summary` digest (auto/reactive) rides event, line toggles it
open in ThinkScroll pane (micro carries no summary).  Compacted list is
just messages — `ctx` checkpoints, `parse_resume`, every dialect
projection need nothing.  B tier rides same loop: a
`finish=length` turn with text and no calls appends its partial
assistant message + resume-directly note (cap 3); task card
re-minds every 6 rounds through note channel (`_append_note`).

## Subagents: persistence + the background lane

C1: CONTINUE checkpoint's `ctx` payload carries optional
`subagents` section (`snapshot_extra` → `serialize_subagents`: key,
seq, brief, conversation ≤150k chars/child, follow-ups, child's
active ledger; ≤600k total, oldest dropped) — `parse_resume`
re-validates it, `restore_subagents` re-hydrates registry with
FRESH child executors (promotion marks restart at zero against them),
so `message_subtask` reaches across process border.  C2: delegation
batch past `zjsearch.subagents.auto_background_ms` (default
180s) is PROMOTED: still-running delegations settle in place
(「still running in the background」), daemon lane keeps pumping
their timelines into `state.late_events`, loop drains lane
at every round boundary (events) — settled child promotes + queues
its digest, next boundary injects as
`<task_result subagent="Sn">` user message.  `message_subtask` to
busy child QUEUES onto `handle.pending_messages`; settling lane
chains each queued message as full resume.  Write boundary waits
lanes bounded (120s) — their digests already in writer's
feed via promotion.

## The human-in-the-loop doctrine (the first turn / ask_user / direct_answer)

Agent must NOT plow ahead on guess: first-turn teaching block
in researcher's `<examples>`, `ask_user` tool spec license
asking the moment run could miss what user wants — genuinely
ambiguous subject, scope/success criterion only user can state,
ALWAYS on high-stakes deliverables (forecasts,
investment/purchase/health/legal) whose assumptions change answer.

NO FRAMEWORK GATE ASKS OR CLASSIFIES BEFORE FIRST TURN (2026-12):
route's clarify pre-screen, clarify gate, research gate, standalone
follow-up rewrite, depth probe, tier auto-sizing gone;
framework never calls chat or decision model before researcher's
first turn (measured: 1 ms from admission to first entry's
start).  Model makes three decisions itself in first turn,
taught by one toolset-gated block: question needing no gathering
answered outright with `direct_answer` (control tool that
replaced research gate: SOLO, usable call ends research, one write
entry streams submitted text — no writer call; mixed or
empty call reaches executor, settles as error row);
question whose subject or success criterion it would have to guess
settled FIRST with `ask_user`; request naming deliverable
committed with `set_deliverable`; everything else it researches.  Torn
between asking and searching: one quick search settling doubt
beats question, but question beats whole run on guess.
Guardrails stay: one ask per turn, max 3 questions, never for what
quick search settles.  SHAPE EQUALITY is contract: tool spec
advertises exactly what `gates.sanitize_questions` passes (single/multi
+ 2-4 options; client's free-text line covers yes/no and open
answers — type sanitizer would downgrade must not be offered to
model).

## The evaluate tool and the retired referee passes (2026-12)

`evaluate` tool is decision model's ONE in-run caller (browser
proxy `POST /api/v1/decision` the other, outside runs): no
framework pass asks chat or decision model any more.  Retired with
pre-flight gates: `plan_review`, coverage referee, pre-write
evidence and claim checks (`RefereeMixin`, `referee.py`, loop's
`pre_write` hook gone), ledger's conflict scan
(`conflict.finding_conflict` -- fact's `conflict_with` is
STORED-THREAD shape now; `near_duplicate` stays as ledger's dedup
gate).  `FEATURE_DEFAULTS` keeps `diversity` and `memory_dedup` only.
What remains is mechanical: dedup, stall detector, loop guard,
budget-tail extension (`gates.extend_budget_gate`), paid-engine
hold.  Researcher's INSTRUCTIONS teach verification instead --
every load-bearing claim checked before research stops -- and
NO continuation nudge (nudge is framework gate in disguise; add one only on evidence model
skips it).

THE BY-REFERENCE LANE: evaluate call's `sources: [n, ...]` (max 6)
names gathered sources, executor attaches their archived text
(`Corpus.texts_for` -- run's corpus holds every result snippet, read
page, lane answer) to judged state as numbered excerpts, so
model pastes no evidence; `state` optional then, unknown number
skipped, whole state stays within 6000 chars (model's own
words keep at most 1500 when sources ride along).  Settlement
carries `refs` (numbers actually attached), feed tells
model which; fold keeps `call.refs`, row resolves them into
result strip exactly like re-search's `dupes` -- ZJDesign
evaluate view renders judged sources under verdict cards.

## The DECK output shape (the report machinery on a slide contract)

The deck IS deep research's slide-shaped OUTPUT FORMAT, never a depth of
its own: dropdown shows THREE tiers, deep tier carries a
报告|演示文稿 (report|presentation) format pair beside it (`DepthControls` in depth.tsx;
wire stays `mode: "deep"` + `deck: true` — `report` and `deck` are
mutually exclusive, report flag wins ambiguity; legacy
`?mode=deck` URLs still parse).  Everything outline-driven SHARED with
report shape: outline
completion (the `set_deliverable` flip's deck wording -- chapters that
become 1-4 slides), single-write dialects (`REPORT_DOCUMENT_SHAPE` /
`DECK_DOCUMENT_DIALECT` in writer.py), `<document_structure>`
skeleton block, CONTINUE's `resume.outline` restore, rail's
输出结构 template pick (no model call).  THE UNIFIED SINGLE WRITE:
write boundary ALWAYS defers to ONE write turn (`synthesizer` in
`api/routes/search.py` resolves shape/template/outline, returns None)
-- report/deck runs stream `answer` deltas.  The `section` event and
per-section buffers DELETED end-to-end (`core/wire_format.py` EVENTS,
`agent/wire.py` docs, `search_stream.py` `_CONTENT_EVENTS`, store's
projection/`sections_json.texts`+`think`/`section_think` columns' payload
-- `sections_json` now carries only `{"report": ...}` outline metadata --
and `timeline.ts`'s fold/`LATE_KINDS`; old `section` rows in stored logs
hit fold's default no-op).  `lib/documentSections.ts` projects that
single `answer` onto skeleton at render time on BOTH run page
(`AiSearchRunSection.tsx`) and knowledge inspector (`InspectorView.tsx`)
so `DocumentView` / `DeckView` mount on live and stored runs alike: a
report strips leading `# ` H1 (`ReportPaper` renders own H1),
two-pass matches `## ` headings to `outline.sections` (exact normalized
titles forward first, paraphrased titles only into unfilled slots between
matched neighbours, unmatched overflow kept on last section so no
text lost) while deriving live per-section statuses; deck maps
`run.answer` to ONE `__slides__` body partition (DeckView mints cover
itself, compiles `---` pages natively).  Copy-as-markdown rides same
projected sections.
Differences: no executive-summary section (chapters' own closings carry it);
first `outline` snapshot carries `shape: "deck"` — wire has NO new
event, client fold reads field (`run.deck`), swaps
DocumentView for DeckView.

THE SLIDE DIALECT (`prompts/deck.py`): constrained Marpit subset —
`---` page breaks (NEVER horizontal rule; generic
`markdown_surface` teaches `---` as rule, dialect block composed
AFTER it and overrides), `# ` slide titles, 3-6 one-line bullets with
**bold** lead terms and dense [n] citations, compact tables (~5 rows),
callouts, ```mermaid xychart, `<!-- ... -->` speaker notes; FORBIDDEN:
raw HTML, markdown images, front-matter, `<!-- _class -->` style
directives, document-level title (cover client-minted from
outline).  Renderer compiles model content with `html: false`
(package `./deck` / `./markdown` compile path) — injected tag renders as visible escaped
text, which IS prompt-injection trust model; marpit's directive
comments and speaker-note comments still parse under html:false
(verified against real kernel).

CLIENT: Deck compilation (`compileDeck`, `deckCallouts`, `MARP_THEME_CSS`
with `#ref-` citation chips and `var(--shiki-light, var(--ink))` fallback)
ships from `@hezhijie0327/zjdesign/markdown` — single source shared with
ZJBlog (no local `src/lib/deck/` fork).  `DeckView.tsx` calls
`compileDeck(source, { html: false, math: true, stripPageRule: false })`.
`vite.config.ts` aliases `mathjax-full` and `highlight.js` to
`tools/deck-stubs/empty-dep.cjs` (Proxy answering anything; pinned
config — math:"katex" + highlight:()=>"" — never executes those paths;
verified 3.6MB→~0.9MB).  RECHECK THE ALIASES ON KERNEL UPGRADES.
`DeckView.tsx` is DeckViewer twin with three runtime deltas: (a)
per-part compile+cache — one `div.marpit` container per outline section
(theme's `div.marpit > section` scoping holds per container),
settled sections never recompile, streaming tail recompiles at
350 ms, islands track elements so untouched parts never flick;
(b) citation chips via `citeToLinks` + one delegated click on canvas
— no second citation tokenizer; (c) NO in-canvas page numbers (marpit's
pagination counters would restart per part) — control bar's N/total
is pager.  Paged and stacked (连续 — continuous) modes, dual-track fullscreen,
speaker-notes panel, print path are blog viewer's mechanics
verbatim; deck print switches to stacked first, defers
`printDocument` one tick so every page measured before clone.

OVERFLOW AUTO-FIT (`deckFit.ts`, twin of ZJBlog's): compile wraps
every slide body in `.deck-body`; viewer measures WRAPPER's
scrollHeight against section's content box, applies
`transform: scale(s)` + width compensation (`width: 100/s%`) with 0.5
floor.  Two traps load-bearing: `section.scrollHeight` clamps to
`clientHeight`, counts padding-bottom — would mis-fit clean pages
by exactly one padding (measure wrapper); default
`transform-origin: center` drifts scaled page (pin `top left`).
display:none pages can't be measured — pages fit when revealed (page
flips, stacked reveal); mermaid/image late renders re-fit through
debounced MutationObserver (fit writes style/attributes only — no
observer loop).

PERSISTENCE + EXPORT: settle writes report/deck skeleton into
`runs.sections_json.report` (`deck` flag included), per-section slide
markdown into `sections_json.texts` — knowledge inspector re-renders
deck through same DeckView, its 复制为
Markdown emits `buildDeckMarkdown` (gray-matter head + `deck: true`:
drop-in ZJBlog deck post blog re-renders with SAME kernel).

## Knowledge base (server-side: SQLite + zvec)

Research memory is SERVER store (`searx/zjsearch/store/`, opt-in
via `zjsearch.store` settings block): SQLite (`zjsearch.db`, WAL, one
writer lock) owns relational truth — `threads`, `runs`, `run_events`,
`items` (source/document/call/task/clarify/template), `citations`
(run→source), `memories`, `attachments` (metadata; bytes on disk),
`run_resume`, `usage_events`, `meta` — zvec owns two retrieval
indexes (`vectors/items`, `vectors/memories`) with BM25 (jieba) + cosine
vectors.  ONE FOLDER, ONE LIBRARY: `<path>/zjsearch.db`,
`<path>/vectors/`, `<path>/attachments/`; backup, migration or wipe is
directory operation.

Layers: `store/core/` (db/index/text/rows) -> `store/services/` (reads,
writes, settle) -> `store/pipeline/` (run projection, primers, tag
normalization) -> `store/api/routes.py` (HTTP shell).  HTTP ops:
list/search/recall/ingest/delete; `ingest` carries only user's
explicit mutations (`memory_*`, `template_*`, `rename_thread`).

- **The server is the ONLY writer of run-derived data**:
  `store/pipeline/projection.py` consumes wire events run emits —
  start row, `run_events` log (run's STRUCTURE: text deltas
  live-only, `close` row carries text — durable boundary
  in wire protocol section), reader full-text archives, upload
  documents, memory ops, `ctx` checkpoints, terminal settle
  (runs/items/citations/tags), open-gap memories, primer consolidation,
  tag-normalization kick.  Detached browser costs nothing; run
  settles when server finishes.  Client never posts
  start/settle/archive/events/attachment_save/resume_*.
- **Account scoping**: every table keys on `(account_id, id)` (events/citations on composites), both zvec collections
  carry `account_id`; zvec document ids namespaced `account:id`, so
  same url hash or thread id in two accounts never collides.  Source
  identity is unique `(account_id, url_hash)` index.
  `db.current_account()` returns `"anonymous"` today; authentication
  layer replaces that one value, every read/write/delete stays scoped.
- **Retrieval**: `services/reads.py` issues zvec legs (BM25 + vector),
  fuses with existing RRF recipe (`searx/zjsearch/ranking.py`),
  optionally reranks head via `ai/llm/rerank.py`; embeddings from
  `ai/llm/embed.py` on server.  Embedding backfill is single-flight daemon thread.  `recall_history` reads store
  IN-PROCESS (no browser round trip); run's pre-flight context
  (memories/site notes/past sources/uploads/episodes) assembled
  server-side, source cards' cross-session badge is
  server-computed `pastRefs`.  Settled findings flow tags back onto
  cited sources; graph unions item tags AND runs' own tags.
- **Client**: `client/zjsearch/src/lib/kb/*` reads five endpoints
  (HMAC-gated by page-data token); `live.ts` polls every 2s.  Library header icon shows danger dot when `/health` down.  Client
  READ-ONLY for run data: only writes are explicit user
  actions (rename/delete/reset, memory edits, templates).
- **Single-writer deployment**: granian runs ONE worker by default, zvec takes process-wide lock; never set `GRANIAN_WORKERS > 1`
  against local store directory.  WSGI blocking-thread pool
  defaults to 128 (`webapp.py`): every attached AI stream parks thread
  for minutes; parked thread does not hold GIL — old
  cores-derived cap of 16 let a dozen viewers starve every request.
- **Memory**: projection executes wire ops; exact-body dedupe
  plus cosine near-dup gate (> .92 reinforces stored row instead of
  duplicating it), fail-open when embeddings absent.
- **Schema evolution**: schema is ordered SQL series in
  `store/migrations/` (`0001_initial.sql`, `0002_*.sql` ...); boot applies
  every newer file, records number in `meta.schema_version`.  New table or column is ONE new numbered SQL file -- never edit an
  applied file, never application-code change.
- **Reset**: `/delete reset` clears current account's rows, its zvec
  docs, its attachment files; AdminView's 重置数据库 calls it.
- **The browser engine is GONE**: no PGlite/WASM/worker/boot card, no
  browser store; text policy (`segment_keywords` / `url_hash` /
  `body_segments`) lives in `store/core/text.py`.
## User memory (server-side durable facts)

`memories` table in server store holds durable facts about
user — one flat layer of self-contained sentences.  Wire events
unchanged: `memory` tool / post-run extractor emit `memory` ops,
SERVER projection executes them against table (save / update /
reinforce / forget).  Near-duplicate gate and embedding backfill
live server-side (body hash + cosine), so small model rephrasing
same fact still settles duplicate instead of second row.
## vNext batch 1 (2026-10-09): deliverable entities, living plan, markdown v2

- **THE DELIVERABLE-ENTITY HEURISTIC IS RETIRED** (2026-12): Cytiva
  case ("recommend opportunities for Cytiva on RCX's pipelines" request
  that never researched Cytiva itself) was answered by route-time
  entity screen, `<deliverable_entities>` prompt block, entity
  gate on first `update_plan`; with framework gates gone MODEL owns
  blind spot itself (its plan and `evaluate` tool) --
  `entity_gate.py`, `uncovered_entities()`, outline's entity
  paragraph deleted.
- **THE LIVING PLAN**: update_plan is full-snapshot replace (2-8 items
  after harmonization); researcher prompt teaches plan
  as LIVING HYPOTHESIS -- revise (add/split/merge/reword/drop) by
  resending complete list whenever cross-checking proves earlier
  assumption wrong; SURPRISE (unexpected player, contradicting number,
  unconsidered facet) is plan edit, not footnote; old "system marks done
  automatically" coverage lie gone from every prompt (statuses are model's; no referee
  reads them).  Rewrite CARRIES PROVENANCE (`Coverage.carry_provenance`
  moves outgoing items' gathered-sources counts onto
  containment-matching rewrites) -- without it every re-plan flickered
  task card's evidence back to zero.
- **MARKDOWN VOCABULARY IS A MIRROR CONTRACT** (DESIGN.md §5.1): prompts teach exactly what shared remark chain
  (`client/zjsearch/src/lib/markdownParts.ts`: GFM + ==mark== + emoji +
  callouts + deflist, math lazy) renders -- update DESIGN.md §5.1, then
  chain, then `spine.markdown_surface()`, in that order.  Report
  sections get same vocabulary (`SECTION_SYSTEM` composes
  `markdown_surface()`; REPORT_SHAPE carries form doctrine: matrices
  → tables, numeric series → mermaid `xychart`, verdicts/risks →
  `[!IMPORTANT]`/`[!WARNING]` callouts).  Knowledge inspector renders
  SAME chain (InspectorMarkdown).  Mermaid 13's chart diagram
  registered as `xychart` -- old `xychart-beta` name GONE, falls back to code block.  Callout styles + themed `mark` live in
  styles/base.css (token-driven, palette-flip and print safe).  Taught diagram set is FULL mermaid 13 registration (21 types +
  xychart) plus `geojson`/`geojson-nobasemap` map fences -- chain
  renders more (stl, plantuml, marp embeds, legacy sequence/flow),
  those stay deliberately UNtaught: raw HTML renders escaped
  (untrusted model output), markdown images untaught, PlantUML
  calls PUBLIC rendering service (research content would leak), STL
  has no research use case (teaching it invites invented payloads),
  embedded slides belong to deck shape, mermaid modern
  syntax supersedes sequence/flow.
- **SETTLE HALTS ARE MACHINE KEYS**: server emits
  `stopped_by_user` / `wrap_grace_ended` (loop `_STOP_HALT`/`_WRAP_HALT`),
  client's package `ai/render/halts` renders them through i18n
  (unknown halt strings stay verbatim -- legacy stored threads keep
  reading).  GUARD-caused early ends ride `halt_reason` instead
  (closed set `stalled | time_budget | round_budget | loop_detected` --
  `halt` stays writer-facing prose): stall detector's verdict is
  `(note, reason)` pair (progress.py), round-budget tail and
  spent-continuation case record theirs, run footer shows
  reason as amber flag chip so early wrap never silent.  THE
  TOOL-CALL LOOP GUARD (loop.py, beside stall detector -- deer-flow's
  LoopDetectionMiddleware against its blind spot): round whose calls
  are byte-identical to previous round's (sorted name+normalized-args
  fingerprint) makes round progress while learning nothing -- first
  repetition earns ONE `<loop_warning>` user message, second sets
  `_LOOP_NOTE` + `loop_detected`, writer answers from what was
  gathered; content-level duplicate refusals only cover
  search_web/reader keys, browser/MCP actions are what guard catches.  Writer-facing half of wrap halt is English
  `_WRAP_NOTE` (model never sees key).  Report-synthesized text
  follows run language (summary section title, section-gap
  note) -- no hardcoded Chinese reaches en users.

## vNext batch 2/3 (2026-10-09): transparency, templates, fusion

- **WRITE-PHASE VISIBILITY**: writer's reasoning surfaces in
  answer column as AiAnswerCard TOGGLE language (writer's thinks
  = every think step after LAST research calls step, joined --
  reports may reopen entries per section; keyed on write turn's
  OPEN -- `wrappingUp`, not phase event: wire can deliver either
  first, direct/wrap paths skip phase spine): expanded while
  think streams, folded once answer takes over, STAYS
  above answer/document after settle as re-openable 思考过程 (thinking process)
  header -- never folds back into research record (settled
  think readable only inside folded 研究过程 (research process) box read as content
  loss).  Outline shapes surface it at document's top once
  SETTLED only -- while report/deck writes, document itself is
  progress surface; expanded think pane above it would fight
  for column.
- **REPORT/DECK TEMPLATES**: presets live CLIENT-side
  (`aiSearch/reportTemplates.ts` -- REPORT shape: 商业情报 (business intelligence)/尽调 (due diligence)/竞品对比 (competitive comparison)/行业综述 (industry overview); DECK shape (sections = presentation chapters, each chapter's
  1-4 slides the model's): 项目汇报 (project report)/方案介绍 (proposal introduction)/行业分享 (industry sharing)); every template
  carries `shape` (aicontracts `TemplateShape`), locked
  FileText|Presentation icon split in
  `TEMPLATE_SHAPE_ICONS`; server stays STATELESS (`parse_template`
  validates, ignores `shape` key; write boundary builds template's skeleton from own sections --
  structure binding, `optional` section with no title drops,
  writer adapts wording to question).  THE PICK IS RUN-TIME
  ONLY: start request carries no template, hero carries NO picker (old
  `?template=` URL param gone) -- choice lives in run rail's
  输出结构 card after research starts (see vNext finishers
  below); card is SHAPE-AWARE (templatesForShape: run's shape
  filters presets AND user rows; free option reads 智能报告 (smart report) / 智能PPT (smart PPT) per shape).
- **The knowledge store**: `RunSnapshot.outline` settles into `run.meta.report`
  (title/subtitle/section statuses) -- knowledge base knows
  document's shape without replaying event log.
- **OVERVIEW HAS NO REPORT ACTION**: AI Overview card's done-state cluster
  carries NO 生成深度报告 (deep report) button -- it and `host.search`
  upgrade jump removed by owner decision (2026-12-25); `OverviewCard`'s
  `host` prop is `Pick<AiHost, "followupThread">` only.  Overview run
  (`mode: "overview"`, zero-tool single-write branch of `/runs`) emits
  full seeded source list (results + infobox + direct answers + recalled
  pages, with snippets/favicons) as `sources` wire event via `Ndjson`
  `preamble`, so both `run_events` replay (thread page, share lane) and
  store's `items`/`citations` persist exact `[n]` sources model
  cites.  DocumentView's TOC scroll-spies (IntersectionObserver,
  upper-third band).
- **CROSS-SECTION DEDUP**: `corpus.pack(avoid=...)` demotes chunks whose
  vectors clear shared 0.92 repeat floor against already-written
  section heads (one batch embed per section, fail-open).  Citation
  gate samples 3..6 claims by section length.  THE CROSS-SECTION
  WORKSPACE (IterResearch refinement): beyond `<previous_section_tail>`
  (previous section's last 600 chars), every EARLIER written section
  contributes title + first ~200 chars as an
  `<earlier_sections_digest>` row -- later section writes against ALL
  prior positions, not just previous one's ending; purely mechanical
  (zero extra model calls); executive summary's call (no
  prev_tail) digests EVERYTHING.
- **SEARCH QUALITY LOOP**: ranking cascade reports `no_signal` /
  head duplicate ratio; search matched nothing textually or came
  back >60% near-duplicates appends REPHRASE-ADVICE note to own
  feed.  EMPTY result set gets own explicit ZERO verdict (distinct
  from no-signal note, which also fires for results without textual
  signal): "this query returned ZERO results -- rewrite it ... never
  repeat it verbatim -- the duplicate guard will refuse"; model must
  know engine found NOTHING so it rewrites instead of re-reading
  empty page.  `RERANK_HEAD` is 30 (whole engine fan-out rides
  cross-encoder); searx's `result.score` joins BM25 fusion as
  third RRF leg (0.4 -- authority prior, tie-break only, fail-open).

## vNext finishers (2026-10-09): user templates, live structure control, report face

- **USER-DEFINED TEMPLATES** live as server `items` rows of kind `template`
  (lib/kb/templates.ts -- same store as research memory, owner's call over
  localStorage sketch; body JSON is
  `{shape, sections}` -- legacy BARE array reads as "report").
  MANAGEMENT lives in knowledge drawer's 模板 (templates) tab
  (`TemplateManagerPanel` -- a STRUCTURED editor: name +
  报告|演示文稿 shape pair + section rows: title / brief / key-questions /
  optional (deck rows title CHAPTERS), add+remove, 2-10; new, edit and
  delete; list filters by shape chips, searches names AND section
  titles) -- library work stays in library, NOT hero dialog.  User
  template and preset reach identical server adaptation gate via same rail pick.
- **THE RAIL'S 输出结构 CONTROL**: report/deck run's right rail carries
  output-structure card through WHOLE run; structure FIXED
  once writer takes over.  Before write boundary it is
  PICKER (while research streams or run awaits clarify -- THE only
  template
  surface, hero
  has none); list is ONE MERGED LIST (free 智能报告/智能PPT pair
  pinned top, then presets and user templates report and deck side
  by side, locked shape icons only shape signal), everything
  TWO-STEP (click only PREVIEWS, 确认切换 (confirm switch) pill submits).  From
  write boundary on card is READ-ONLY, NEVER hides: outline
  lands → `ActiveStructureCard` (StructureFace identity --
  template's own name or free shape's label + description -- over
  numbered section rows with live per-section status marks,
  persisting into settled record); writer runs WITHOUT
  skeleton (model never committed one), run was
  interrupted pre-outline, or replay → `StructureIdentityCard` (shape
  identity alone -- before this card structure
  vanished after output, user could not tell what had been
  used).  Identity is HONEST data: flip's outline completion and
  synthesizer's template skeleton stamp
  template's name into skeleton, `outline` wire event
  carries it (`template`), client stores it on `run.outline`,
  CONTINUE's `resume.outline` round-trips it (`restored_outline`
  preserves it) -- so resumed report keeps identity face.  Picker card is rail's row language: PICKED template's
  own section list as numbered rows (可选 (optional) markers on droppable sections,
  section count in header; free outline = one muted state line
  `ai_output_structure_free` / deck's `template_deck_hint`).  Picking POSTs `run/control
  {action:"template"}`; ControlBox holds ONE pending template,
  SYNTHESIZER consumes it at write boundary: template skeleton
  built from pick's own sections WITHOUT model call, announced
  there (client TOC follows).
  Research keeps own ledger either way; only document's shape
  changes.  Lane naturally writer-safe: consume one-shot,
  once write phase owns loop nothing reads it (picker's
  gate `stage !== "write"` -- writer's takeover closes it even
  when no outline will ever land).
- **THE KNOWLEDGE BASE'S REPORT FACE**: `thread_head.reports` (idempotent
  ALTER + recompute from `meta->'report'` at both upserts) drives
  directory's 报告 (report) ×N badge, a 报告 filter chip, run inspector's
  reading TOC (settled outline above glued answer).
- **METADATA RECALL** (batch 3.3): client's pre-run recall distills
  to `history_topics` (titles only, ≤8), flip's outline completion
  receives `<prior_research_topics>` block -- build on, refresh, or differentiate
  from adjacent past work; metadata only, researcher-feed red line
  untouched.

## Thread titles (2026-10-09): writer-generated, manually final

- **THE WRITER TITLES THE RESEARCH**: related fence's contract now
  `{"title": ..., "questions": [...]}` -- one short subject noun phrase
  (8-20 chars, answer language) written by same completion that wrote
  answer; report runs' title candidate is outline editor's own
  title.  Fence parse splits `parse_related_title`; `_fence` emits
  new wire event `title` (closed set + LATE set).
- **THE TITLE STANDS AS WRITTEN** (`SettleTail._title_pass`, 2026-12:
  decision noul that judged it gone): candidate is writer's fence title or
  report's outline title; MISSING falls to one small
  generation completion (`gates.generate_title`, outline-title hint,
  fail-open -- two attempts); dead transport leaves client's
  mechanical derive (first question clause, 24 chars) standing.
- **PRIORITY CHAIN** at thread_head projection, behind NEW
  `title_manual` lock (idempotent ALTER): manual rename > writer fence
  title > outline title > mechanical derive.  `renameThread()` sets both;
  knowledge directory's thread rows carry inline rename (pencil,
  Enter saves / Escape cancels); renamed title survives every settle.

## Deck becomes a FORMAT, not a depth (2026-10-11): the three-tier recomposition

- **THE DEPTH DROPDOWN IS THREE TIERS AGAIN** (极速/均衡/深度调研 — speed/balanced/deep research),
  composer carries NOTHING BUT depth: output format decided INSIDE
  run at rail's 输出结构 picker (智能报告 /
  智能PPT free options + deck templates flip shape with
  two-step confirm) -- earlier revision put 报告|演示文稿 chip pair
  beside dropdown in all three composers, REMOVED once
  unified picker owned decision (two places deciding one thing
  read as redundancy).  Picking deep tier keeps current format
  (first entry lands on 报告).  Wire
  union (`AiSearchMode` = speed|balanced|report|deck) and `mode`
  URL param UNCHANGED -- stored threads, continue's mode lock and
  `?mode=deck` links all keep working; change is picker's
  presentation only.  Zero Python: server always was
  `mode: "deep"` + shape flags.
- **THE SHAPE SPLIT IS TYPED**: `TemplateShape` ("report"|"deck") on
  every template -- presets tagged, user rows pick theirs in manager
  editor (报告|演示文稿 pair; legacy bare-array body reads as
  "report").  `templatesForShape()` filters rail's 输出结构 list per
  run shape; free option reads 智能报告 (report) / 智能PPT (deck,
  sub = `template_deck_hint` 大纲定章节，每章 1-4 页由模型撰写 (the outline sets the chapters; the model writes each chapter's 1-4 slides));
  THREE deck presets (项目汇报/方案介绍/行业分享) write presentation-
  cadence chapters.  THE ICON SPLIT IS LOCKED:
  `TEMPLATE_SHAPE_ICONS` (report=FileText, deck=Presentation) is the one
  source -- rail picker's option rows, manager's list rows,
  editor's shape pair all draw from it.

## The AI debug stages — the simulator and its coverage contract

TWO addresses, no query flags (both 404 unless deployment opts
in with `zjsearch.feature.debug.enabled: true` — client-settable
theme preference is second fence, never only one):
`/debug/thread` (literal
`debug` thread id -- route special-cases it before UUID regex,
client diverts on `data.thread === "debug"`) replays wire-event
SCRIPTS (`src/features/ai/engine/debug/` -- ONE module per
scenario; catalog and its COVERAGE MAP live in `debug/scenarios.ts`)
through REAL fold and REAL run
section; `/debug/overview` (SYNTHETIC host -- real
AI Overview card lives on results page, has no route of its own)
replays card's RAW stream chunks through REAL `AiAnswerCard`
(`AI_OVERVIEW_SCENARIOS`: streaming mid-states, citation chips,
fence splitter, trailing run-meta sentinel, failed settle).
Both share transport scrubber (drag / step / replay -- every
intermediate state freezable QA surface) and same gated shell
family.  THE RULE: new tool row, wire event or state ships with
fixture in same change -- if simulator can't show it, UI
can't render it.

THE FIXTURES ARE DEMO MATERIAL, NEVER A REAL CASE (2026-11-24): every
scenario set in one fictional place -- a school paper-plane club --
with invented numbers and `example.com`-style pages, so stage shows
every surface without telling reader what anyone actually researches.
Keep new fixtures inside that universe (or equally fictional one).
`[n]` is order page JOINS registry, so scenario never
hard-codes number: draws pages from `PAGES` through a
`sourceBook()` (`S.join` builds `sources` event, `S.cite` prose's [n]
marks, `S.reserve` numbers pages a call's own arguments
cite before their round gathers them); `clarifyTail` builds own
book inside function.  Calendar payloads (`debug/calendar.ts`)
are FUNCTIONAL data computed by real tools against demo clock --
regenerate them, never hand-edit.

Scenario inventory (22, ONE surface each -- no kitchen-sink;
table in `debug/scenarios.ts` source of truth):
`report` (DEFAULT: attachments · model-committed outline landing
at flip · section streaming with reasoning · unwritten sections at
settle), `direct` (`direct_answer` control tool: no-research
question answered in first turn), `search`
(search_web ok/error/duplicate · list_engines inventory · search_tools
· recall_history · update_plan · findings superseded · gap ·
plan sources · task left pending at settle), `tools` (calculate ·
clock · calendar ×4 · evaluate · build_table ok + error + artifact ·
inspect_image · ask_user recorded · memory ×4 · mcp · decision
card, evaluate alone), `batch-read` (background tabs × multi-index read with FAILED
tab × viewport × open that dies), `browser-ops` (annotated frame ×
tab strip × scroll-to-text × fetch × multi click-through ×
browser-minted sources), `browser` (login collaboration: mirror
frames × wait_user × aimed screenshots, then hover / select / drag /
type / press / history / scroll / snapshot), DECK shape (`deck`:
mode deck: Smart PPT picker + deck presets
pre-outline, `shape: "deck"` flip to DeckView, slide-markdown chapters,
settled chapter structure card), `shape-flip` (reader's deck
pick steering report-born run), `model-flip` (set_deliverable:
balanced → report), `rewrite` (section cut mid-sentence →
post-settle rewrite), panorama (`panorama`: gallery + related/title/
memory/tags + gates usage), steer, subagents (`sub`, `sub-pending`
for interrupted sweep), paid-engine hold → ask_user → approved
re-run (`paid`), awaiting/clarify (`awaiting`; `clarifyTail` replays
continuation), pasted brief (`longtext`), balanced single-write
(`done`), durable-boundary replay (`replay`: no text deltas, every
entry's whole text on close), stopped (title lock), failed (receipt +
continue).
Writer-think coverage: write
turns of report/balanced/deck scenarios carry `think` deltas,
QA-ing 思考过程 toggle (expanded live pre-outline, folded at
answer, settled at document top).

BEFORE COMMITTING fixture change, replay through REAL fold without
browser: bundle tiny entry (imports `DEBUG_SCENARIOS` +
`applyEvent`) with rolldown and `@` alias, fold every scenario
at EVERY prefix way stage scrubs -- must not throw, every
run must settle, DONE run must leave no `interrupted` row (`calls`
batch whose id is not its entry's id never settles), every `[n]`
in prose must resolve to gathered source with numbering
running 1..N.  Fold cannot see component's expectations, so
browser pass over every scenario still last gate.

Coverage notes from 2026-10-11 audit: every wire kind except
storage-only `ctx` has fixture (ctx never renders -- upserts
resume checkpoint); `run.direct` is DEAD flag (declared, gated on in
two places, never assigned by fold) -- speed run renders exactly
like balanced fixture until that changes; keepalive/attach
transport-layer, out of fold's scope.

CONTINUE AFTER WRITER-PHASE DEATH + RUN DELETE (2026-10-11): continue
contract covers WRITER phase now -- continueRun relaxes its
answer guard (report/deck's partial document MAY continue; only
answered single-write terminal); dead run whose stage is write
marks resume `write_direct` -- route swaps in RESUME_NOTE_WRITE
(gathering DONE, no new searches, wrap up from material above; at
most one targeted search on red-line gap), so resumed run goes
STRAIGHT back into writer instead of re-researching.  No-checkpoint
legacy fallback (NEW run seeded with findings as
clarified direction) remains for pre-feature rows only.  RUN DELETE:
run header carries hover trash (two-step inline confirm -- armed
danger pill + cancel, 4s auto-disarm); deleteRunData drops run's evt
rows, head row, runctx, every knowledge row tied to run
(run/source_ref/answer/attachment), then recomputes thread_head
counters (zero-run thread leaves directory);
client.delete_run fold drops section from timeline in memory.
RESEARCH-FEED ROWS CARRY FULL URLs (2026-10-11, real-config finding):
feed line used `[n] netloc: title` -- researcher could see hosts
but never paths, burned rounds guessing reader targets ("search
again with site:... just to get a URL") or detouring through browser
SERPs.  All four line templates now print `url or netloc` -- raw
result URL in place of bare host (~30-60 chars/row, reader aims
directly).  BROWSER BEHIND MITM PROXY / CERT VALIDATION OFF BY
DEFAULT (2026-10-12): engine launches with `ignore_https_errors:
True` -- expired/self-signed certs and TLS-intercepting corporate
proxies (SEC_ERROR_UNKNOWN_ISSUER) are dead reads on long-tail
pages reader exists for, not pages to refuse;
`zjsearch.browser.params: {ignore_https_errors: false}` restores strict
validation (params passthrough reaches playwright's
launch_persistent_context verbatim via launch_options' catch-all
spread).  THE EXTERNAL-TRUST-SOURCE DEAD END (2026-11-24, wired up in
WSL against Linux camoucat (camoucat-era build 159.0-beta.43) — same family as Docker image — with local self-signed HTTPS service as verdict
probe): every programmatic lane to give camoucat external trust
bundle measured DEAD.  (1) CAMOU_CONFIG `certificatePaths` /
`certificates` properties DECLARED in build's properties.json, survive launch chain into `CAMOU_CONFIG_1..n` env
payload, but browser never applies them — self-signed root rides
both keys, strict-validation probe still dies with SSL_ERROR_UNKNOWN.  (2) Firefox enterprise-policies lane
(`<bundledir>/distribution/policies.json` → `Certificates.Install`) is
WORSE: with file present browser's navigation wedges outright
(even `about:policies` times out) — camoucat's patches break
policies engine.  (3) NSS `certutil -A -t "CT,,"` imports into
persistent profile's cert9.db (Ubuntu libnss3-tools extracted without
root, LD_LIBRARY_PATH against bundle's own NSS libs) list roots
correctly, Firefox still rejects probe — AND CONTROL test on
clean playwright Firefox 145 with fresh profile fails same way,
so not camoucat quirk: certutil-on-prepared-profile
recipe itself does not earn trust on current Firefox.  (4) OS-system-store lane — `security.enterprise_roots.enabled: true` plus
root installed via `update-ca-certificates`, then full
p11-kit machinery (p11-kit-trust.so registered into profile's
secmod.db via `modutil -add -libfile`, root as
`/etc/pki/p11-kit/*.p11-kit` anchor visible in `trust list` as
"System Trust" token) — ALSO fails probe: Firefox on Linux does
not honor OS store this way (policies `SecurityDevices`
documented channel only official one, policies wedge
camoucat per (2)).  Until lane
verifies LIVE, engine default stays accept-all; strict validation
remains deployment's explicit `params` call.  One real fix DID
land from this session: `_merge_params` MERGES params `config` dict
over code-built one instead of letting shallow update silently
drop its keys (any future trust-source retry needs that merge).  SAME DAY, TOOL MERGED: web_reader folded into browse
(ONE tool, polymorphic `read` — see THE BROWSER-USE MERGE below),
cross-references name merged tool only (search_web's spec:
"the browse tool's read reads that page in full … the same tool is
a real interactive browser -- open and drive sites with it directly";
researcher prompt's change-the-instrument note says "the browser
session").

THE THREAD SUB-TOPIC CONTRACT (2026-10-11, layered): thread is ONE
main run (root, undeletable) plus sub-topic follow-ups, follow-ups
carry thread's material in THREE layers --
(1) LEDGER (default, every follow-up): client gathers all prior
runs' active findings + open gaps (dedup, cap 40+12) into
`thread_ledger` on request body; route validates/caps,
`initial_messages(thread_ledger=...)` renders `<thread_context>` block
in researcher's run_context (`<established>` facts -- build on them,
never re-research without cause, re-affirm into own ledger --
`<open_gaps>` -- cover ones this question touches); (2) ATTACHMENTS
(thread-scoped): FILE attachments attached earlier in thread
auto-ride every follow-up (dedup by name, cap 6, removable from
run's own picker; images stay run-scoped) -- domain framework pinned
once covers whole thread (researcher's `<attached_file>` block
already renders full text); (3) DEEP CONTINUE (opt-in, machinery
exists): resume last run's exact conversation with new question
-- write-direct/normal continue path.  Raw whole-transcript
concatenation across runs deliberately NOT default (deep run's
transcript six figures of chars -- every follow-up would pay it as
input; ledger distilled cross-run state, compaction's
cross-run twin).

THE UNIFIED PICKER — ONE LIST, EVERYTHING TWO-STEP: rail's
输出结构 card (research phase, pre-outline) has NO shape filter — ONE
merged list leads with two free options (智能报告 / 智能PPT, pinned,
each wearing shape icon), then every preset + user template side
by side (locked FileText|Presentation icons only shape
signal).  EVERY pick TWO-STEP: clicking option only PREVIEWS (trigger + section rows mirror it, nothing sent — users clicking
around to look must never fire control); explicit 确认切换到{name} (confirm switch to {name})
pill (with explicit cancel) submits.  Submitting option whose
shape differs from run's ALSO posts `run/control
{action:"shape", shape, lang}` —
`ControlBox.set_shape()` parks write-boundary shape (synthesizer
rebinds dialect at boundary via `take_deck`: section prompt, claim
gate's sampling window, executive summary added/dropped, snapshot's `shape` field → client swaps DocumentView/DeckView off
SNAPSHOT, `run.mode` stays request-time value), and — only on
REAL flip (`set_shape` returns changed; flip-flops never burn guide
slots) — canonical server-worded steer notice joins guide queue so
RESEARCHER's remaining rounds adapt (slide-ready points vs narrative
evidence; `lang` picks wording).  Best-effort: full guide queue
never blocks flip.  Picking FREE option posts action=template
WITHOUT payload → `ControlBox.clear_template()` withdraws previous
pick (free outline stands) plus shape flip when needed.  Outline
itself NOT re-minted (its section titles work as either
shape's chapters; model's committed skeleton stands); pick
window closes when outline lands (card swaps to active-
structure view).  Fixture: 形状切换 (shape switch) scenario (steer row + flipped outline rendering DeckView on report-mode run).

## OPS RULE: never restart an instance while runs are streaming

Run host decouples runs from CLIENT connections, but run's
driver thread lives ON server process -- restart kills every
in-flight run (client shows 搜索失败 (search failed); stored checkpoint makes it
resumable via 继续, but in-flight work lost).  Before ANY
instance restart: check thread pages for streaming runs (or ask
user); defer restart until they settle.  Discovered live when
real-config deck run at 74 calls died to routine restart.

## Custom plugin behaviour (server side, keep with the theme)

- `unit_converter` / `currency_convert`: value-less queries ("kg to lb",
  "usd to cny") convert **1** by default.  Keyword split takes FIRST
  keyword word, answers that ONE pair, cutting to-side at next
  keyword: "5 usd to eur in gbp" answers usd→eur — never later keyword's
  re-pairing (usd→gbp), never duplicate answers.  Both ship
  sibling-unit table so client converter can re-pair without new
  requests.
- `advanced_search_syntax` is query-operator POST-FILTER engine, not
  pass-through: parses `site:`/`-site:` (subdomain-aware), `filetype:`
  (URL path extension), `before:`/`after:` (vs `publishedDate`),
  `intitle:`/`inurl:`/`intext:`, `+term`/`-term` (each also `/regex/`),
  `"exact phrase"`, remaining-plain-terms OR filter, strips all of them
  — plus bang/language tokens (`!wp`, `:fr`) — from query engines
  receive, then enforces every constraint authoritatively in `on_result`
  regardless of engine support.  Word terms use `\b` boundaries for ASCII
  but SUBSTRING for CJK: word boundaries never fire inside unspaced CJK
  text, so `\b教程\b` ("tutorial") would make `+教程`/`intitle:教程` drop every result
  and `-教程` exclude nothing (see `_word_matcher`).  A domain-shaped bare
  `-word` ("test -wikipedia.org") ALSO promoted into site-exclude
  set — plain -word matcher runs against title+content only, so
  domain would otherwise survive on every result whose text never spells
  it out (number-like words such as `-1.5` match shape too, but
  promoting them excludes a host nobody has; word matcher still runs).
  Query cleaning to nothing (bare `site:host`) sends
  include-domain(s) as engine query instead of literal operator
  string.  Must be active wherever theme ships — help dialog
  documents operators — so enabled in
  `client/zjsearch/dev-settings.yml`; deployment host has to enable it
  in own settings (upstream `searx/settings.yml` left
  untouched by theme).
- `bm25_reranker` (internal, bm25s): post_search BM25 reranking of
  merged results — ranking primitives (CJK-aware tokenization, title
  weight, weighted reciprocal-rank fusion, zero-signal guard) live in
  `searx/zjsearch/ranking.py`, fork's ONE ranking core shared with
  AI feed's cascade and `/zjsearch/suggest` endpoint; plugin
  is classic page's adapter (reads result fields, ranks, rewrites each result's `positions` before container closes).  The
  fusion BM25 1.0 vs engine order 0.25, k=60; when no query term
  matches any result engine order stands.  Depends on `bm25s`
  (requirements.txt).  Toggle via preferences plugin switch;
  per-request A/B with `&disabled_plugins=bm25_reranker`.
- `time_zone`: unknown location is silence (ValueError swallowed), not
  plugin error.  Filler word "in" stripped from search term, so
  "time in tokyo" resolves like "time tokyo" instead of going silent.
- `calculate` (AI tool, `searx/zjsearch/ai/tools/calculate.py`):
  researcher's NON-NEGOTIABLE number rule — every non-trivial figure
  (ratios, growth, averages, financial/forecast math) goes through
  tool, never in-head; `<calculate>` prompt block names earnings and
  forecast material explicitly.  Writer/overview have NO tools, so
  spine's `<figures>` rule does honest second half: derive only
  from cited inputs, keep derivation visible, never present a
  computed number as if source stated it.
- `inspect_image` (AI tool, `searx/zjsearch/ai/tools/inspect_image.py`):
  researcher's eyes — feed source line carrying `img=` mark:
  tool fetches that image, feeds it back as next round's
  user message (user turns accept image parts in every dialect).
  SSRF-gated; image transport follows `zjsearch.llm.images`
  setting (`base64`: server-side fetch inlined, default; `url`:
  public reference passed straight through for endpoint to
  fetch itself).
- `stock_quote`: `$AAPL`, `AAPL stock` render `Stock.tsx` DDG-style
  card: price hero, change with locale's red/green convention (zh-CN:
  red up), range pills (1D/5D/1M/YTD/1Y/5Y/MAX, all series pre-fetched in
  one parallel round), prev-close reference line, last-price tag,
  statistics grid (open/high/low/52W/P-E/market-cap/avg-volume; PE CN/HK
  only).  Data: eastmoney first, automatic fallback to tencent when
  eastmoney fails or does not know listing (tencent's history
  endpoints unreliable for non-CN/HK symbols).  60 s in-process cache;
  any resolve/fetch failure silence.  Answer text doubles as
  no-JS/RSS form of quote.

## DashScope + typesafe decision surface (alibaba families)

SDK registry gained DASHSCOPE family (``zjsearch.llm.sdk:
dashscope``, `llm/sdk/dashscope.py`) and typesafe decision family
(`llm/sdk/typesafe.py`): native qwen Generation API
(thinking via ``reasoning_content``, function calling, mm auto-routing --
parts message carrying image turns call into
MultiModalConversation, ``zjsearch.llm.surface: multimodal`` forces
that surface for every turn) plus TextEmbedding through same bound
surface (``zjsearch.embedding.sdk: dashscope``, width rides
``params.dimension``).  base_url rides VERBATIM (dedicated MaaS
workspace includes own ``/api/v1``).  Wire facts, probed LIVE on
dedicated workspace (2026-10):

- Workspace proxies native text-generation path for its DEPLOYED
  models (qwen-plus / qwen-flash / qwen-turbo / qwen-max) plus
  native embedding + rerank paths; model it does not deploy answers
  native path with 400 ``url error`` (surfaced loudly by
  pump).  Workspace without native chat path still takes
  ``sdk: openai.chat_completions`` with
  ``base_url: {workspace}/compatible-mode/v1``.
- qwen3.8/3.7 **plus/flash models are MULTIMODAL-NATIVE**: even
  text-only turns serve ONLY on multimodal-generation endpoint (text-generation path 400s ``url error`` for them) -- set
  ``surface: multimodal``.  mm surface's native parts are
  ``{"text": ...}`` / ``{"image": <url>}`` (NO ``type`` discriminator --
  openai-style part shape is COMPATIBLE API's); stream
  chunks carry ``content`` as parts list, speaks tools +
  ``response_format`` + thinking natively.
- Stream fragments accumulate on ``choices[0].MESSAGE`` (never
  ``delta``): first fragment carries id+name, later ones
  ``arguments`` increment plus ``index``.  Idle chunks say STRING
  ``finish_reason: "null"``.  Usage: cache hit rides
  ``prompt_tokens_details.cached_tokens``, reasoning model's
  thinking spend ``output_tokens_details.reasoning_tokens`` (canonical
  ``thoughts`` bucket).
- Reasoning echo rides shared ``zjsearch.llm.reasoning_passback``
  flag: qwen3.8's ``preserve_thinking`` defaults true, REQUIRES
  full history ``reasoning_content`` echo (GLM's preserved thinking same;
  ``preserve_thinking`` / ``clear_thinking`` knobs themselves
  ride ``params`` verbatim).
- Embeddings: native TextEmbedding path (``params.dimension`` is
  DashScope's width key -- ``llm/config.dimensions`` reads it per
  family; ``text_type`` / ``output_type`` / ``instruct`` ride params
  passthrough), MultiModal-Embedding path via
  ``zjsearch.embedding.surface: multimodal`` (input items become
  ``{"text": ...}`` parts, results key on ``index`` not ``text_index``,
  dimension kwarg goes out only when params set one -- several
  mm models fix width and reject parameter).  ``instruct`` on
  TextReRank rides ``zjsearch.rerank.extra_body``; both rerank legs
  (openai + dashscope) honor block's ``extra_headers`` /
  ``extra_body``.
- qwen-family models IMITATE transcript-style few-shots: a
  ``User:/You:/Action:`` example block teaches them to WRITE calls
  into text output (ReAct text, zero native calls -- probed).
  Researcher's ``<examples>`` block therefore RECIPES (situation +
  calls as tool semantics) plus explicit "a call written in text
  executes nothing" line; with it qwen-plus/3.8-flash call natively 3/3.

RERANK (`zjsearch.rerank.sdk`): TWO wires -- ``dashscope`` (native
TextReRank leg, living on DashscopeSdk family surface like
Generation / TextEmbedding) and ``openai`` (default: OpenAI
SDK's generic ``client.post(<path>)`` serving ANY HTTP-shape gateway --
``DEFAULT_PATH`` is ``/rerank``, industry convention (Cohere / Jina
/ bigmodel / SiliconFlow); dashscope compatible-api's ``/reranks``
documented outlier, overridden with ``path: /reranks``; cohere
PYTHON SDK itself evaluated and REJECTED: fixed /v1|v2
path convention misses every gateway shape we serve).  Provider
legs live in `llm/rerank.py` (rerank SERVICE: config + wires);
cascade POLICY (BM25 fusion, head selection, splice) stays in
`tasks/search/rank.py`.

The DECISION capability (`zjsearch.decision`,
`llm/decision.py` + `api/routes/decision.py`: ``POST
/api/v1/decision``, HMAC-gated like embed proxy): one forward
pass answers NAMED questions about state -- choice / score / noul,
each with probability distribution -- no text generation.  TWO SDK
families, pre-embedded selection (`zjsearch.decision.sdk`, registry
+ package gate are seam for next): ``typesafe`` (default; that
vendor's own API is their "SystemOne" endpoint, ``/v1/systemone``),
``openai`` (`llm/sdk/openai.py` -- OpenAI's ``/v1/decisions`` endpoint
through typed ``client.decisions.create``, openai >= 3.26).  Family
surfaces follow embedding service's ``embed()`` pattern: method
is ``decide(state, questions, timeout)`` on each family module's
class, `evaluate()` resolves family, returns JSON-safe answers in
SAME canonical shapes whatever family (SDKs' typed models
downgrade through model_dump / openai wire mapping), so no consumer
knows which served: noul -> ``predicate`` (yes probability IS
condition probability), choice criteria -> ``choices``, score criteria
-> ``levels``; back from wire, choice/score answers carry
``probabilities``, score regains ``legend`` from per-level
data, ``refusal`` keeps name as ``{"type": "refusal"}`` (consumers'
fail-open reads it as no-verdict).  base_url per family
convention: typesafe workspace serves
``{workspace}/compatible-mode/v1/systemone`` -- ``base_url`` ends at
``.../compatible-mode`` (SDK appends ``/v1/systemone``); openai
family takes ``.../v1`` root (SDK appends ``/decisions``,
absent rides public endpoint).  Question Decisions wire
cannot express (choice with <2 options, score with <2 levels) drops
on openai family -- answer stays absent, consumers'
fail-open covers it -- because malformed question would 400
WHOLE request.  IMAGES (both families take pictures): ``evaluate(...,
images=[urls])`` resolves each URL (data or public http/https through
``guard.public_url_rejection`` -- model names URLs, server
fetches) into assets state/instructions reference as PLAIN
``image-1..N`` text: typesafe family ships vendor's top-level
``assets`` map + ``TypeSafe-Danger-Zone-Images`` gate header
(reference strings matched verbatim; unreferenced asset 400s),
openai family attaches data-URL ``input_image`` parts in same
order.  Resolver drops unusable pictures instead of failing
call (SSRF-refused, non-image, over 6 MiB, below 256px/78,400px
geometry floor), DOWNSCALES oversized into
1568px/2.4MP window; dropped image leaves ORDINAL GAP so
caller's ``image-2`` mention keeps pointing at same picture;
webp/gif transcode to PNG, in-window PNG/JPEG bytes ride verbatim
(PIL optional -- without it only wire-native formats pass,
unchecked).  Evaluate TOOL gains ``images`` (url strings off
gathered material, cap ``decision.MAX_IMAGES``, parsed as third
tuple element); browser proxy + ``lib/decision.ts``'s ``decide()``
carry same optional list.  USAGE COVERAGE (every model spend lands
in settle's usage): ONE run-scoped ledger --
``llm.accounts.ModelAccount``, owned by Searches state, passed
with call -- carries every model class (run attribution is
explicit: model services are stateless module functions, process
serves concurrent runs, ambient context would have to
survive gather workers, dispatch pools, driver thread --
flask-context lesson).  SERVICES parse own wire usage,
record (family knowledge stays in family -- decision family
surfaces even bind account at factory time, self-record, so no
evaluate call site folds bucket): ``rerank`` / ``decision`` /
``embedding`` from their endpoints, LLM's small structured
completions (``gates``) from ``jsongate.json_completion``'s ONE choke
point (``record`` shape-agnostic -- numeric fields merge per model
class).  MAIN loop tokens stay with engine tally (they carry
research/write phase split).  Settle's merge GENERIC over
account's kinds (new model class = one new kind string, one
service-side record, reaches wire with zero branches);
subagent promote merges deltas against handle's snapshot;
overview folds ordering spend into own settle; browser
proxies return usage to callers unaccounted.

## Volcengine ark embedding family (volcengine ark)

SDK registry gained ARK family (``zjsearch.embedding.sdk: ark``,
`llm/sdk/ark.py`): volcengine MULTIMODAL vectorization wire
(``doubao-embedding-vision-*`` class models -- ``POST
{base}/embeddings/multimodal``, parts list fuses into ONE vector per
call, so text batch is one call per text).  Probed live
(doubao-embedding-vision-251215): 2048 native dims, call ACCEPTS
``dimensions`` 1024/2048 and REJECTS others (InvalidParameter names
param) -- ``params.dimensions`` rides call ONLY when deployment
sets it, width must match store's zvec collections.  ALL wire's
own params ride ``zjsearch.embedding.params`` verbatim
(``encoding_format`` / ``instructions`` / ``multi_embedding``{type,
compression} / ``sparse_embedding`` -- probed live: response's
``data.multi_embedding`` / ``data.sparse_embedding`` extras come back
when enabled, surface takes DENSE vector only, so
knowledge base stays float-dense).  Usage meta folds as
``{"input": prompt_tokens}`` (details split text/image tokens).
CHAT side needs no family: ark OpenAI-compatible there
(``zjsearch.llm.sdk: openai.chat_completions`` + ``base_url:
https://ark.cn-beijing.volces.com/api/v3``), plain ark
TEXT-embedding model rides openai family's ``/embeddings`` same
way.  base_url per SDK convention
(``https://ark.cn-beijing.volces.com/api/v3``); sync SDK rides
thread (never shared loop), client caches per (base, key).

## Python CI (upstream gates for searx/ changes)

Upstream Integration workflow (`.github/workflows/integration.yml`) is
quality gate for every engine/plugin change: `make ci.test` = yamllint,
black, pyright, pylint, unit, robot, rst, shell, shfmt + pybabel.  For python
work relevant checks are **black, pylint, nose2 unit tests** (plus
advisory basedpyright pass).  Two structural facts:

- CI triggers only on push/PR to `master` — `zjsearch` branch never
  CI-checked remotely.  Run checks locally before committing python
  changes; branch once accumulated black + pylint failures (including in
  committed theme files) that went unnoticed for weeks for exactly this
  reason.
- Tool versions pinned in `requirements-dev.txt` (black==26.5.1,
  pylint==4.0.8, basedpyright==1.40.1, nose2==0.16.0).  Match pins: a
  different black flags ~230 upstream files and buries signal; unit tests
  run under **nose2, not pytest**.

`make`/`./manage` do not work on Windows — run tools directly with the
venv, using EXACT options `manage` hardcodes (`BLACK_OPTIONS`/
`BLACK_TARGETS` near top of `manage`; pylint options in
`utils/lib_sxng_test.sh`):

```sh
# black — bare `black` is WRONG (defaults: 88 cols + quote normalization →
# massive false diffs and a corrupted style). manage's options:
local/py3/Scripts/python -m black --check --target-version py311 \
  --line-length 120 --skip-string-normalization \
  --exclude "(searx/static|searx/languages.py)" --include 'searxng.msg|\.pyi?$' \
  searx searxng_extra tests

# pylint — two passes, both must be exit-code 0. .pylintrc has NO
# fail-under override → default 10.0, so ANY warning fails CI. `traits`,
# `logger`, `categories` are engine builtins (first pass only):
local/py3/Scripts/python -m pylint --rcfile .pylintrc \
  --additional-builtins="traits,logger,categories" searx/engines
local/py3/Scripts/python -m pylint --rcfile .pylintrc --ignore-paths=searx/engines \
  searx searx/searxng.msg searxng_extra searxng_extra/docs_prebuild tests

# unit tests (needs the pwd stub below on PYTHONPATH)
local/py3/Scripts/python -m nose2 -s tests/unit

# basedpyright — advisory (CI ignores its exit value); `list[list]`-shaped
# params produce 100+ "partially unknown" warnings that are noise, skim the
# errors only for real runtime hazards
local/py3/Scripts/python -m basedpyright --level warning <changed .py files>
```

Gotchas learned the hard way:

- Piping pylint through `tail` hides exit code (`$?` is tail's); check
  score/exit unpiped when scripting.
- `import searx.webapp` outside app **exits 1** unless `SEARXNG_SECRET`
  set (default secret_key fatal) and `SEARXNG_SETTINGS_PATH` points at
  settings file.
- On Windows unit suite is 339/340:
  `test_webapp.ViewsTestCase.test_search_html` fails with
  `TemplateNotFound: result_templates/default.html` — documented
  Windows path-separator bug, not our code (`webutils.get_result_templates()`
  os.walk-joins backslashes; `webapp.get_result_template` compares forward
  slashes, so themed path never matches, bare fallback can't
  resolve).  Linux CI green.  Prove mechanism in one line:
  normalize `webapp.result_templates` separators, then
  `get_result_template('simple', 'default.html')` returns themed path.

Engine changes additionally get load smoke test through REAL
registration path — `searx.engines.load_engine(engine_data)` takes
settings.yml engine dict, NOT module; resolves imports, required
attributes, traits, categories in one shot.  Rules discovered:

- Engine `name` must NOT contain underscores, or engine **silently
  marked inactive**: module `brave_api` must be registered as
  `name: braveapi` (etc.).  No error surfaces — engine just never runs.
- Engines whose `setup()`/`init()` probe network need credentials at
  load: `marginalia` refuses to load without `api_key`; `brave_api` /
  `google_custom_search` load with dummy keys but need real ones for
  results.
- Data-format rules for engines: video `length` field is a
  `datetime.timedelta` (bare int seconds render as raw numbers in
  simple/RSS — zjsearch's macros tolerate all three shapes); `thumbnail_src`
  valid on typed `Image` result class and `LegacyResult` dict
  path (with `template: images.html`); package results need
  `package_name`/`version` for `packages.html`; `python-dateutil` IS in
  requirements.txt.
- House style: no broad `except Exception` in engines (pylint W0718, no
  upstream precedent for disabling it — narrow types instead);
  unavoidable unused args take trailing
  `# pylint: disable=unused-argument` (see `dummy-offline.py`); >120-char
  def line with both noqa and pylint comments violates `max-line-length`
  (drop noqa — this repo has no flake8).

Helper scripts live outside repo in `C:\Users\zhijie.he\Lab\zjs-stubs\`
(`pwd.py`, `smoke_engines.py` — loads every current engine, prints
LOADED/NOT LOADED).

## zjsearch performance notes

- Every content `<img>` is `loading="lazy" decoding="async"` inside
  aspect-ratio container (no CLS); first four result thumbnails are
  `loading="eager" fetchPriority="high"` (LCP).
- Route-level code splitting: Preferences/Stats/Info AND whole results
  feature tree load through `src/pages/lazyPages.ts` (`React.lazy` +
  `Suspense` skeleton fallbacks in app.tsx and features/overlay/OverlayProvider.tsx);
  results chunk **stable-named** (`chunk/zjs-results.min.js`, see
  `manualChunks` in vite.config), pre-warmed by inline `import()` in
  streamed results shell while engines run — main.tsx additionally
  awaits it before React takes over so three-way boot swap stays
  gapless; hero search box preloads it on focus for SPA searches.
  If you rename chunk, update `results.html` in same change.
  OpenLayers dynamically imported only when map result expands.  Keep
  heavy features out of eager graph.  `pnpm run audit` Lighthouse-gates
  every result presentation AND AI surfaces **fully offline** —
  audit-settings.yml reduces engine list (keep_only) to `zjaudit`
  (searx/engines/zjsearch_fixtures.py), deterministic offline engine
  whose fixture sets keyed by query token; points
  `zjsearch.llm` at MOCK transport (`scripts/ai-mock.mjs`, spawned by
  gate on :8909) — AI counterpart of fixture engine, routing
  fixed completions by request shape (gates via
  `response_format.json_schema.name`, researcher via `tools` presence,
  writer via `<follow_ups>` system marker, everything else
  overview).  Audited AI pages: `?q=zjaudit+general&ai=1` (full
  takeover: reasoning timeline + intent + search_web AND web_reader
  round -- browser engine reads mock's own fixture page
  (`GET /read-fixture`, reachable because audit-settings.yml exempts
  127.0.0.1 via `zjsearch.browser.allow_hosts`), exercising real
  render+extract path, reading-pane, char count, read-in-full badge offline -- plus cited synthesis with
  inline gallery strip) and
  `?q=zjaudit+general&ai_overview=1` (classic page whose answer card
  auto-opens via client's `ai_overview=1` deep link — Lighthouse
  cannot click).  AI pages carry own performance floor
  (80 desktop / 70 mobile): NDJSON stream holds network busy
  through trace, so streamed rendering phase INSIDE the
  measurement window.  Raw LHRs + scores.json archive under
  `.lighthouse-archive/<run>/` (git-ignored);
  `pnpm run audit:diff -- <runA> <runB>` compares two runs.  Desktop
  default profile, `LH_FORM_FACTOR=mobile` for mobile floors; search-page
  SEO exempt — upstream robots.txt disallows `?q=`.  chrome-launcher
  falls back to Microsoft Edge app bundles when no Chrome
  installed.
- No webfonts (system font stack), no third-party scripts; icons from
  `lucide-react` (tree-shaken, imported directly per usage site with
  `aria-hidden`); brand is typeset text — instance_name + accent dot —
  not SVG mark.  Never add icon font.
- Prompt caching designed PER DIALECT in `llm.py`, enabled by one fact:
  system prompts byte-stable per mode+language (stable contract
  blocks first, per-run notes last — see `_writer_messages`).  OpenAI
  dialects ride `prompt_cache_key` in extra_body on EVERY endpoint,
  bucketed per model (`zjsearch-ai/<model>`; official API groups
  cache, OpenAI-compatible servers ignore unknown field); Anthropic
  marks explicit `cache_control` breakpoints — LobeChat's THREE anchors:
  system block + LAST TOOL + last message (tools spec is run's
  biggest byte-stable prefix; 3 of 4 allowed breakpoints, each turn
  prefix-hits at 0.1x and writes only tail) — ON BY DEFAULT for every
  Anthropic-dialect endpoint, `zjsearch.llm.cache_control: false` opt-out
  for gateway that validates strictly; Gemini runs on implicit
  prefix caching (no wire field; explicit `cachedContent` resources are
  managed TTL/billing surface deliberately not adopted).
- Drawer/lightbox overlays render conditionally (zero cost when closed).

## Windows (Git Bash) development notes

`./manage` and `make` assume POSIX host and **do not work on Windows**:
`utils/lib.sh` sources `/etc/os-release`, `manage` needs a `python3` command
and POSIX venv layout (`local/py3/bin/python`), `make` absent from
Git Bash.  To run dev instance on Windows anyway (all outside repo, no
Python edits — repo policy forbids them):

- Create venv manually: `python -m venv local/py3` (Windows layout:
  `local/py3/Scripts/`), then
  `local/py3/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt`.
- `searx/valkeydb.py` imports POSIX-only `pwd` module at top level,
  crashes on import.  Put tiny `pwd` stub outside repo on `PYTHONPATH`
  (working copy: `C:\Users\zhijie.he\Lab\zjs-stubs\pwd.py`).
- App bundle URLs live at static ROOT (`/static/zjsearch.min.js`):
  `webapp.custom_url_for` only maps bare filename when it exists in
  `searx/static/`, so build publishes `zjsearch.min.js`, `zjsearch.min.css`,
  `chunk/` there itself (`tools/assets.ts` closeBundle, `chunk/` rebuilt
  from scratch each build).  Beware STALE root copies: they shadow every
  rebuild (running instance keeps answering with old ETag bytes even
  after restart-proof rebuilds — served bundle lacks new classes
  while file on disk has them).  On Windows root copies additionally
  need POSIX-path workaround below; old manual `os.link` recipe
  OBSOLETE since build publishes by copy.
- Windows path separators break theme asset URLs:
  `webutils.get_static_file_list()` returns `themes\zjsearch\...` while
  `webapp.custom_url_for` compares with forward slashes, so
  `/static/themes/zjsearch/img/...` URLs 404 (works fine on POSIX).
  Bundle files above immune (they live at static root under
  plain names).  If themed asset URL ever 404s on Windows, check
  separator in `get_static_file_list()` first.
- Start app directly, mirroring `manage`'s `webapp.run` env vars:
  `SEARXNG_SETTINGS_PATH=<settings.yml> GRANIAN_INTERFACE=wsgi
  GRANIAN_HOST=127.0.0.1 GRANIAN_PORT=8888 local/py3-win/Scripts/granian
  searx.zjsearch.webapp:app` -- or simply
  `local/py3-win/Scripts/python.exe -m searx.zjsearch.webapp` (module's
  `__main__` reads `server.bind_address`/`port` from
  settings).  Granian needs `granian[pname,reload]` extra for
  `GRANIAN_PROCESS_NAME`/reload vars; they can simply be omitted).
- Granian workers inherit listening socket.  Killing shell wrapper (or
  task manager's "stop") can leave orphan worker bound to :8888;
  second instance can then bind same port too (SO_REUSEADDR) and requests race
  between old and new server — classic symptom is "rebuilt assets
  but page serves stale ones".  Before starting instance, check
  `netstat -ano | grep :8888`, `taskkill //PID <pid> //F` every listener.

## Key Docs

- `AUDIT.md` (repo root) — full-theme audit
  playbook: environment bootstrap, gates, test matrix, browser
  measurement recipes, fix→regress→docs loop.  Run audits FROM that file.
- Family `DESIGN.md` (ZJBlog repository) — design tokens, fragments,
  motion, quality contract theme must conform to.
- `docs/dev/templates.rst` — result field reference (upstream render contract).
- `docs/dev/plugins/` — server plugin registry used by preferences UI.
