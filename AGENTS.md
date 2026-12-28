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
Current working branch: `zjsearch`. The purpose of this fork is the custom theme
**ZJSearch** — a from-scratch React + TypeScript UI — alongside the upstream
`simple` theme. The theme follows the family design contract **DESIGN.md**
(ZJBlog repository): palette tokens and shared fragments are family-wide,
so token retunes and new fragments update DESIGN.md first and both
implementations together. Python changes are the exception, not the rule: only make them
when the user explicitly asks (e.g. the structured `data` payloads that
special-query answers carry for the theme — see
`searx/result_types/answer.py` and the hash/self-info/time-zone plugins plus
the random/statistics answerers).

**`searx/settings.yml` is upstream-frozen — NEVER edit it on this branch**
(no zjsearch defaults block, no engine tweaks, not even comments): the
theme ships zero settings defaults — configuration lives in the
deployment's own settings file (`client/zjsearch/dev-settings.yml` for the
dev instance) and code-side fallbacks. After a merge/rebase or a stray
edit, force-restore it:
`git checkout origin/master -- searx/settings.yml`.

Licensing: every theme-authored file — client sources and tools,
`searx/templates/zjsearch/`, and our python additions
(`searx/plugins/stock_quote.py`, the `searx/zjsearch/` package, including all
future additions) — carries
`SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0`, matching
`client/zjsearch/package.json`. Upstream files keep their original licenses;
never copy an upstream SPDX header into a theme-authored file.

Key directories:

- `searx/` — SearXNG core (webapp.py, search, engines). Avoid editing unless
  the user directs it; templates under `searx/templates/zjsearch/` are fair game.
- `searx/templates/zjsearch/` — ZJSearch theme templates ("data shells").
- `searx/templates/zjsearch/data/macros.html` — the server → client data contract.
- `client/zjsearch/` — React 19 + TS + Vite 8 + Tailwind v4 workspace for ZJSearch.
- `client/simple/`, `searx/templates/simple/` — upstream theme, do not refactor.
- `searx/static/themes/simple/` — built assets of the upstream theme (committed
  to git, like upstream). `searx/static/themes/zjsearch/` is **git-ignored**
  (`.gitignore`) — never commit ZJSearch build output.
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
- PyPI access goes through the CERNET mirror in this environment —
  append `-i https://mirrors.cernet.edu.cn/pypi/web/simple` to every
  pip install (direct PyPI stalls/times out); the owner's standing
  instruction, keep it in mind for dependency updates too.
- One-time browser install for the built-in page reader (or a system
  Chrome suffices, no download):
  `./local/py3/bin/python -m searx.zjsearch.ai.browser.install`
- No test infrastructure by design: `client/zjsearch` has no vitest/jest setup
  and must not gain `*.test.*` files or test dependencies (user decision).
  Quality gates are `make themes.zjsearch.lint` (biome + tsc + audit-cjk +
  audit-deps — the import-graph coupling gate, AUDIT.md §8) and a successful
  `make themes.zjsearch` build.
- Theme changes require `make themes.zjsearch`; the browser caches assets for 30 s
  (WhiteNoise), reload twice or wait after rebuilding. On Windows also RESTART the
  dev server after every rebuild: the running instance answers the browser's
  conditional requests with 304 against the pre-rebuild ETag (fresh
  non-conditional requests do return the new bytes), so the page keeps executing
  the stale bundle until the server restarts. Template edits need a restart too:
  Jinja caches compiled templates (`debug: false` in `dev-settings.yml`), so
  `searx/templates/zjsearch/**` changes only show after the instance restarts.
- Deployment to another host: `client/zjsearch/make-patch.sh` (PowerShell twin
  `make-patch.ps1`, keep both in sync) exports the whole theme delta vs master —
  client sources, ZJSearch templates AND every `searx/` python change except
  `searx/static` — as an ignored `zjsearch-theme.patch` for `git apply` + `pnpm run
  build` on the target. Templates and python must ship together: new templates
  reading `answer.data` against old python only log jinja2 Undefined warnings and
  render raw-text answers.  The reader's render engine ships IN the
  Docker image: `client/zjsearch/Dockerfile` bakes the browser bundle
  at build (installer + font trim + the runtime library set).
  EVERY push to `zjsearch` triggers an image build -- batch commits
  and push ONCE per unit of work (a push per commit rebuilds the
  image N times for one change and races the layer cache).

## Architecture

The server renders **no UI**. Every ZJSearch Jinja template is a thin shell that
serializes the render context into `<script id="page-data" type="application/json">`
and boots `zjsearch.min.js`; React renders 100% of the interface.

- THE ENTRYPOINT IS OURS (`searx/zjsearch/webapp.py`, the hijack): it
  imports `searx.webapp` for the WHOLE infrastructure bootstrap
  (settings/engines/plugins/limiter/valkey/jinja — zero re-implementation),
  then clears the upstream url_map — the anonymous SearXNG API surface
  simply does not exist — and declares the ZJSearch routes in full.
  `searx/webapp.py` carries NO fork changes (running it directly yields
  the pristine upstream app).  THE SURFACE IS CLOSED: paths are NOUNS and
  the METHOD is the verb; every route below is one we actually serve.
  - pages: `/` · `/search` · `/preferences` · `/stats` · `/knowledge` ·
    `/thread/<id>` · `/debug/{thread,overview,spend}` (opt-in:
    `zjsearch.feature.debug.enabled: true`, default OFF — the QA
    stages) · `/s/<token>` (the PUBLIC share lane, anonymous-accessible
    via the auth public prefix: GET renders the read-only shell, POST
    answers the thread's live replay payload — the token IS the
    credential, robots-disallowed) · `/login/start` · `/login/callback` ·
    `/logout` (POST only)
    (there is NO `/login` page: the sign-in is the client's AuthGate
    dialog)
  - documents: `/robots.txt` · `/manifest.json` · `/opensearch.xml` ·
    `/favicon.ico` · `/sw.js` · `/static/*` (WhiteNoise)
  - `/api/v1`: `search` (the PROGRAMMATIC lane: `format=json|csv|rss`;
    the HTML page is `/search`, the API answers 404 for `format=html`),
    `suggest`, `config`, `engines` (descriptions),
    `me`, `keys` (+ `<id>` DELETE), `preferences` (GET/PATCH/DELETE),
    `accounts` (+ `<account>` DELETE, admin), `stats` (GET, + DELETE =
    admin reset), `favicon` (GET signed bytes / POST mint), `image`,
    `runs` (+ `<key>/{stream,control,keepalive,journal}`; control `state`
    restores the pending steer/template/shape plane), `decision`,
    `embeddings`, `rerank`, `browser` (POST input / state rehydration),
    `files/upload`,
    `kb/{health,query,search,recall,ingest}` (+ `DELETE /kb/items`,
    `DELETE /kb`),
    `shares` (POST create / GET `?threadId=` list / `<id>` DELETE revoke;
    the thread_shares table lives in the store DB — the share package
    `searx/zjsearch/share/` owns the rows and the public `/s/<token>`
    lane; delete_thread + db.reset cascade).
  THE TWO DRAWER ADDRESSES (`/preferences`, `/stats`) SERVE THE APP
  SHELL: their payload is the `/api/v1` twin (`page_payload.payload_of`
  renders the upstream view once and lifts its `#page-data` out, so the
  JSON and the retired HTML share ONE assembly path -- no mirrored
  context to drift), and the client opens the drawer from the pathname
  (`lib/panelApi.ts` maps the address to its endpoint; the router's boot
  effect and `load()` both read it).  The preferences payload also
  carries the account document and the resolved `ui_locale`.
  `POST /api/v1/files/upload` is the attachment lane: every picked
  attachment (images AND documents) uploads AT PICK TIME and comes back
  as an opaque descriptor; the run POST carries only the ids and the
  server builds the model payload from the stored bytes (a data URL for
  an image, the converted markdown for a document).  Images are still
  downscaled client-side before upload; unclaimed uploads are swept
  after 24h, so there is no upload lifecycle for the client to manage.
  RETIRED (do not reintroduce): `/info/*`,
  `/healthz`, `/client<token>.css`, `/rss.xsl`, `/clear_cookies`,
  `/favicon_proxy`, `/image`, `/engine_descriptions.json`,
  `/autocompleter`, `/config`,
  `/metrics`, `/stats/errors`, `/logo/*`, `/zjsearch/*` (the AI package
  owns no routes: ZJSearch installs its transport through
  `configureAiTransport`, see the client section).
  THE PREFS DOCUMENT LIVES IN THE STORE (`searx/zjsearch/prefs.py`):
  the upstream Preferences serializer still runs untouched, but the
  preferences view's `Set-Cookie` output is HARVESTED into the account
  row and STRIPPED from the response (`oidc` mode; the `anonymous`
  deployment keeps cookies — one shared row would leak between
  visitors).  `GET|PATCH|DELETE /api/v1/preferences` is the programmatic
  twin; PATCH accepts the form grammar (`engine_*`/`plugin_*`/
  `category_*`, absent booleans false) AND the cookie grammar.  The UI
  LANGUAGE is NOT a deployment setting: `zjs_ui_locale()` resolves the
  account's `ui_locale`, else the browser's `Accept-Language` — never
  `ui.default_locale`.
  THE ADMIN SURFACE (`searx/zjsearch/admin.py`) owns `GET /api/v1/stats`,
  `DELETE /api/v1/stats` (ADMIN-only: `searx/zjsearch/engine_stats.py`
  swaps upstream's in-memory metric storages for SQLite-backed ones in
  the store DB — migration 0011 — so all users'/workers' requests
  aggregate and survive a restart; the reset wipes the persisted rows and
  re-creates the configured keys), `GET
  /api/v1/accounts` and `DELETE /api/v1/accounts/<account>` (every
  account wipeable, the shared anonymous one included).
  THE ENTRYPOINT SERVES: `python -m searx.zjsearch.webapp` runs the
  upstream dev runner against the hijacked app; the container's CMD is
  granian (`requirements-server.txt`) — a module without a `__main__`
  block starts, prints the banner and EXITS, which is a container
  restart loop.  THE AUTH PACKAGE
  (`searx/zjsearch/auth/`) owns the account contextvar that
  `store/core/db.py::current_account()` resolves — `zjsearch.auth.mode`
  is `anonymous` (one shared public account, today's behaviour) or
  `oidc` (session cookie + `Authorization: Bearer zjsk_…` API keys,
  FULL capability; the OIDC authorization-code flow is discovery-driven
  and unauthenticated requests 302 to `/?auth=required` -- the client
  pops the AuthGate dialog -- or answer 401 on the API).  Background executors (driver thread, projection defer queue,
  tag worker) capture the account at submit time and restore it via
  `auth.service.run_as` — a new out-of-request executor MUST do the
  same or rows land on the shared account.
- Search HTML responses **stream** (`searx/zjsearch/search_page.py`,
  the first-class `search` view of the hijacked entrypoint):
  the head + static boot skeleton (`zjsearch/skeleton.html`,
  inside `#app` via base.html's `app_skeleton` block) flush immediately and
  the app **boots right away** into a pending payload (`#boot-data`,
  `page_boot` macro, `pending: true` — `import()` from a classic inline
  script evaluates before the document finishes parsing), so the header and
  search box are interactive while the engines run. The late chunk emits the
  real payload through `#page-data` (`results.html` reads search data only
  through the lazy `streamed` runner — first property access triggers the
  search) plus a notify script; `RouterProvider` consumes the pushed payload
  (`window.__zjsPageData` / `zjs:page-data` event) and never re-fetches.
  SPA navigations stream too: the router's `load()` consumes the response
  body incrementally — the moment the early chunk's boot-data parses it
  applies the pending payload, pushes history and paints the skeleton
  (`extractBootPageData`; the classic search boots exactly like the AI
  takeover instead of waiting for the engines), then the completed
  `#page-data` settles the real data.
  ResultsPage shows skeletons while `data.pending`.  THE STREAMING
  ANSWER NEVER RENDERS HALF MARKDOWN and NEW TEXT FADES IN: the package's
  `MarkdownAnswer` splits the text into top-level remark blocks (the
  streamdown doctrine -- `@hezhijie0327/zjdesign/markdown`'s
  `splitBlocks`/`holdBackTail`), mounts each under its stable
  startOffset key inside an `animate-fade-up` wrapper (a new block fades
  in once, frozen blocks never re-animate), and holds the open tail back
  while `settled=false` -- the last unpaired ``` fence, the last unpaired
  `$$` math block, a last line ending in an unterminated `[text](url`
  link; `settled` always renders the full string.  The hold lives INSIDE
  MarkdownAnswer (one place): callers pass the RAW stream text through
  `citeToLinks` and never holdBackTail themselves -- never hold inside
  the event fold, the reducer stays replay-deterministic
  (scira's markdownJoinerTransform, in the renderer's own terms). Redirects (external
  bangs, instant-redirect) and mid-stream search errors arrive as late
  payloads (`page_redirect` / `page_error` macros → `globals.page:
  "redirect"` / `"error"`, handled at boot in `main.tsx` or by the pending
  consumer in the router; no-JS gets a `<meta http-equiv="refresh">` / error
  text in the noscript block). Keep the `<!--zjs-shell-->` end marker in
  results.html (end of the early chunk) — the server coalesces the shell
  into one chunk at that marker. RSS/JSON/CSV, other themes, and parse
  errors fall through to the upstream view unchanged. `_render_context` in
  the module mirrors `webapp.render`'s context building — re-sync it if
  upstream changes `render`.
- THE FEATURE GATES: every AI product reads
  `zjsearch.feature.<name>.enabled` (default TRUE) through
  `llm.feature_enabled`, and its page-data capability is None unless the
  flag is on AND `zjsearch.llm` is configured -- the client hides the
  entry point off that None.  `ai_search=false` +
  `ai_overview=false` is the GLOBAL AI OFF: the ask card degrades to the
  classic search box alone, the results page drops the AI Overview card,
  the thread/debug pages 404, and the knowledge-drawer button hides with
  `ai_search` (the store capability hides it independently: no
  `zjsearch.store` means no library entry AND a 404 page -- AI research
  itself keeps running, just without persistence, recall, memory,
  primers or the tag normalization).  Anything else degrades
  fail-open server-side (decision -> chat fallback, rerank/embedding ->
  BM25-only) and carries no UI entry to gate.
- The AI stack (`searx/zjsearch/ai/`) is a layered package layout --
  core / llm / browser / agent / prompts / tools / runtime / tasks / api;
  the dependency direction is strictly downwards (api -> tasks -> runtime
  -> tools -> agent -> llm -> core, with browser beside llm: tools ->
  browser -> core; prompts is material consumed by tasks and tools):

  - **core/** — cross-cutting foundations with zero AI semantics: the
    settings-block readers (`config`), the HMAC token gate (`security`),
    the shared text guards (`text`), the ONE SSRF gate (`guard`), the
    shared calendar primitives (`dates` — the fixed English weekday
    table and the tolerant IANA resolve; `spine`'s `<today>`/`<now>`
    blocks and the `calendar` tool both consume it, so the zone-fallback
    and weekday doctrines never drift), the shared NDJSON stream
    wrapper (`ndjson`) and the ONE document
    converter (`convert` — markitdown behind a single
    `to_markdown(data, extension)` call: the reader's HTML pass,
    `web_reader`'s native PDF reads, and the uploaded attachments
    PDF/Word/PPT/Excel all ride it; RAISE contract, the caller owns the
    degradation).
  - **browser/** — the built-in render engine: ONE Camoucat
(formerly Camoucat -- rebranded upstream; the package, the CLI, the bundled
    executable and the env vars all answer to camoucat/CAMOUCAT now, the
    cache dir keeps the camoucat name)
    (anti-detect Firefox) in a PERSISTENT context (the cookie store
    survives runs — the login stages build on it), behind the reader's
    rendered-HTML seam; `extract.py` is the RENDERED-PAGE EXTRACTION
    (markitdown over the whole markup + the bs4 title/links pass — the
    engine renders AND extracts; `tools.web_reader.extract` re-exports
    it, tools→browser is the legal edge and `browser.session` must
    never reach up into tools for it).  `config` reads the opt-in `zjsearch.browser`
    block (enabled/mode/profile/adblock/proxy/allow_hosts/budgets +
    `params` -- a 1:1 passthrough into camoucat's launch_options whose
    identity/security keys (os/block_webrtc/humanize/persistent_context/
    user_data_dir/headless/proxy/geoip/args/exclude_addons) are
    code-owned and warn-drop) and
    owns the availability gate (`ready()` — enabled AND the `camoucat`
    package importable, warn-once otherwise); `gate` is the
    REQUEST-level SSRF fence (`context.route("**/*")`: string checks
    via the shared `core.guard` + resolve-and-demand-global-address per
    host + the `allow_hosts` exemption both gates honor — Browser-use
    semantics: NOTHING is rejected by resource type, every page loads
    stylesheets/images/fonts/media normally because open renders and
    read extracts and the two never conflict; a browser that starves
    its own resources is itself a bot signal, and captchas need them);
    `engine` lazy-launches
    the persistent context (Camoucat: C++-level fingerprint coherence,
    no CDP — the strongest open position against the login-walled,
    JS-heavy pages the reader exists for; `block_webrtc` closes the one
    un-routable leak; uBlock Origin rides along as a default addon =
    the adblock, `adblock: false` excludes it; cert errors are accepted
    at launch — `ignore_https_errors: True` is the engine default,
    params restores strict validation — external trust sources are a
    measured dead end for now, see the debugging note).  THE CONTEXT IS
    PER ACCOUNT (2026-12, the multi-user cookie-isolation contract): the
    cookie store IS an identity, so every account browses in its own
    profile `<profile>/<sha256(account)[:16]>` and two users' site
    logins can never see each other — the account is resolved on the
    WORKER side and passed in explicitly (a loop task's contextvar is
    the loop thread's, never the caller's).  THE LIVE-CONTEXT CAP:
    `zjsearch.browser.max_contexts` (default 2) closes the
    least-recently-used context WITHOUT live pages before a launch past
    the cap -- one warm camoucat per account that ever browsed cannot
    all stay warm, and the cap bounds memory without killing an active
    browse session (the profile survives, the next action relaunches
    the same store); the idle sweep stays the no-launch fallback.  THE
    DRIVER IS ONE per process (a per-launch `async_playwright().start()`
    LEAKED a node subprocess per relaunch) and the launch raises the
    process's soft fd limit toward 8192 -- the browser child inherits
    it, and two accounts browsing together died with "too many open
    files" on the stock 256-1024 limits.  The identity OS is PINNED
    `windows` in the launch kwargs (camoucat would otherwise randomize
    all three OSes per launch; windows is the mainstream desktop claim
    and a Linux fingerprint is itself a rarity flag) and the Docker
    build leans on that exact pin to trim the font groups windows does
    not read (~850 MB — the ~2GB font library is packed per SPOOF-OS
    group, `fonts/groups.json` readBy; move the pin and the trim
    together) and bridges every call
    onto the shared network loop via `run_coroutine_threadsafe` (the
    mcp tool's pattern); `install` is the build-time browser
    downloader (`python -m searx.zjsearch.ai.browser.install` →
    `camoucat fetch`) which also PREFETCHES the launch-time payloads
    into the same cache — the fingerprint model, the GeoIP databases
    and uBlock Origin — so a first launch needs none of them on the
    network (all fail-open; the GeoIP db still ages on camoucat's own
    re-check schedule).  The engine RENDERS AND EXTRACTS, nothing more:
    a sign-in wall is the model's judgment on the returned content (the
    web_reader spec says so), not an engine heuristic.  Display tiers
    (`zjsearch.browser.mode`): `headless` default everywhere,
    `virtual` (camoucat Xvfb) for display-less Linux servers,
    `headed` (real window) on desktops — the strongest tier and the
    login stage's interaction carrier.  `session` is the ONE interactive
    page the ``browse`` tool drives (a serialized lane, the cookie store
    shared with nothing else since the pooled one-shot read lane
    retired): snapshot refs via injected
    `data-zjs-ref` attributes (interactive elements FIRST, then sizeable
    visible `img` elements — alt/src-basename named — so the aimed
    screenshot has targets; the scan walks CHILD FRAMES too, their refs
    prefixed `f1e5` under a `-- frame f1 host --` header — embedded
    captcha/payment widgets are addressable), click/type/press that
    return the FRESH
    outline automatically when the action navigated (refs die on
    navigation — the re-snapshot doctrine is automatic; a ref dead to a
    plain re-render fails FAST with the recovery recipe), coordinate
    primitives for widget interiors a ref cannot name (`click` with
    x/y, `drag` from→to with mouse.move interpolation — the
    slider-captcha primitive, humanize riding on top), `hover` (menus)
    and `select` (native `<select>` — synthetic clicks never open the
    native picker), native text
    extraction over the live DOM (`read` — the reader's pipeline, the
    reader's `max_chars` cap), and the raw input primitives the user's
    Lightbox takeover forwards.  The session also carries a TAB STRIP
    (`tab` op=new/switch/close/list — refs are PER-PAGE, a switch rides
    the page's own fresh outline; the active page is the mirror's
    frame), a TARGETED SCROLL (`scroll` with `text=` brings the first
    matching region into view, the element's box riding the action
    mark), a VIEWPORT SWITCH (`viewport` with free width/height — the
    session page re-flows to the model-chosen window, e.g. a 440×956
    phone shape, with no reload; sizes clamp to 240–16384 per side
    (the platform itself clamps nothing — probe-verified — the usable
    window is ours) and the ONLY fixed shape left is the 1920×1080
    fallback — the launch default and the no-dimensions reset — the
    fresh outline rides because the re-layout mints and kills
    elements wholesale, later tabs inherit the size, and the pinned
    `windows` identity does NOT move — a hard UA sniffer still sees
    desktop) and the BATCHED
    `multi` (up to 5 action objects executed in
    order under one call, first failure stopping the batch — a latency
    tool for mechanical chains, never for steps that need judgment
    between them; the settlement carries per-step summaries —
    action/status/label/url/title/chars, and a read step carries its
    full document `text` — so the client renders each step like its
    STANDALONE row: a real outbound link for the landing page and a
    click-open reading pane per read step, folded by default per the
    reading-pane doctrine; the read steps also join the client's
    document archive exactly like standalone reads).  The click is GUARDED: a landing-point elementFromPoint
    probe fails fast with the occluder's own description when an overlay
    covers the target (no 15s actionability timeout), and a spawned
    popup (target=_blank) is pulled into the tab set and activated with
    its own outline.  `history` (op=back / forward / reload) mirrors the
    takeover's history lane onto the tool surface.  `upload` attaches a
    CAPTURED DOWNLOAD to the page (a form's file input by ref, or the
    intercepted filechooser a click just opened) -- the ledger is the
    ONLY file source, so the readable-documents gate holds in reverse
    and a model-invented path never resolves (the round trip: page
    offers a pdf → captured → `upload` puts it into the portal's form).
    DOWNLOADS are gated
    by the converter: only readable documents (pdf / office / text /
    data, max 20 MB) are ever saved -- anything else is deleted unread
    and the refusal is SPOKEN into the feed (`REJECTED download ...`) --
    a capture is read back with `read` + `download=<filename>`, and the
    read is once-then-destroyed (the bytes leave the disk the moment
    they are converted); the ledger takes its own lock (the capture
    tasks append from the event loop, the drains advance the cursor
    from workers -- a two-statement drain could silently drop a
    REJECTED line), the wait_user window drains its downloads into the
    post-window feed, and every launch sweeps orphaned `zjs-dl-*` files
    past 6h.  EVERY action that lands a fresh outline
    registers the page into the [n] registry (open, click-through,
    tab new/switch, popup alike) -- an explored page is citable even
    when the model never ran an explicit open on it; a context-level
    popup net (`adopt_page`) catches pages spawned OUTSIDE a click
    (window.open during load, redirect scripts) and registers them the
    same way (`_register_tab` is idempotent -- the net and the click
    path may both reach a popup).  The snapshot + annotation scans
    PIERCE OPEN SHADOW ROOTS (web-component internals get refs;
    Playwright's own CSS engine already pierced them -- only the first
    3 child FRAMES are scanned, which the spec now states).  The
    `screenshot`
    action is AIMED:
    without `ref` it is the whole viewport, with `ref` it captures ONE
    element as a close-up (`locator.screenshot`, auto-scrolls; the
    captcha/canvas/chart use — the crop IS what the model sees next
    turn through the same user-message image injection both shapes
    ride); every injected screenshot spends a per-run budget
    (`_MAX_MODEL_SHOTS` 8, viewport + close-ups together) — past it the
    settlement errors honestly instead of turning the context into an
    image carousel.  THE BARCODE READER (`core/barcodes.py`, the ONE
    zxing-cpp home — vision cannot read code pixels, so a QR's url
    reaches the model only as decoded text) serves THREE channels: the
    `decode` action reads codes on the session page the same three ways
    as screenshot (ref close-up / x-y-w-h region / viewport — no image
    injection, no shot budget); `decode_code` is the payload-only TOOL
    over any public image url (fetches through inspect_image's gated
    fetch, text-only result — registered beside inspect_image on
    research_tier/has_images; named decode_CODE because 1D barcodes
    EAN/DataMatrix/PDF417 ride the same call); the uploads parser
    decodes PASTED images eagerly at parse time — the payload rides the
    first turn as a `<decoded_barcodes>` text part with zero model
    action.  zxing-cpp is an optional install: absent → honest feed
    errors, nothing else changes.
    The takeover's input forwarding mirrors the model's
    surface (click / wheel / type / key / back / forward / reload plus
    `drag` — the user's pointer gesture on the mirror maps to the same
    down→interpolated-move→up primitive, so slider challenges are
    human-solvable in the window too); the coordinate mapping reads the
    FRAME's own capture dimensions, never a constant.  The open lane
    runs the reader's
    public-url gate itself (`file://` never reaches `context.route`).
    The engine self-heals: a "closed"-flavored failure drops the
    poisoned context and the next action relaunches; a launch failure
    with a locked profile kills the stale holder of THIS profile and
    retries once; an atexit hook closes the browser on clean exits
    (granian workers skip it — the launch retry is the real net).
    Tool packages importing this layer: `tools/browse` — the ONE
    browser tool package (spec + session service + `read.py`, the read
    SERVICE: knobs, guard, and the document conversion path — READING
    IS BROWSER-USE (user decision): `read` is a session action over the
    ACTIVE page (`open`/`tab new` first, then `read`; a multi chains
    `[tab new A, read, tab new B, read]`), and DOCUMENT content is the
    SEPARATE `fetch` action (pdf/office/data fetched direct and
    converted — the browser never opens them — or
    `fetch download=<name>` converts a captured download; a page url on
    read errors with the fetch recipe — one verb, one semantics, split
    2026-11).  The old pooled one-shot `read(url)`
    lane (page_jobs, read cache, the read_gate injection decision, the
    rerank feed trim) was REMOVED with it).
  - **llm/** — the providers. `sdk/` holds ONE factory per SDK family
    (openai with both chat wire shapes + embeddings, anthropic,
    gemini, ark for the volcengine multimodal vectors), centrally
    registered in `sdk.resolve()`; the stream
    queue-bridge (`streaming.LlmStream`), the canonical finish/usage
    contract (`usage`), the prompt-cache shaping (`caching`), the
    tiered structured-output gate (`jsongate`), the embedding SERVICE
    (`embed` — config + server-side call; the browser proxy is a thin
    runtime route; `run_batch` carries a thread-safe cache-aside LRU,
    (model, text) → vector, 256 entries, texts ≤1000 chars — the funnel
    re-embeds the same snippet heads round after round and the repeats
    cost dict lookups, a fully-cached batch reporting `usage: None`),
    the rerank SERVICE (`rerank` — the `zjsearch.rerank` wires: `openai`
    default over the `/rerank` industry convention — Cohere/Jina/
    bigmodel/SiliconFlow; `dashscope` native TextReRank, with the
    compatible-api's `/reranks` reachable via `path: /reranks`; the
    browser's recall proxy is `POST /api/v1/rerank`, HMAC-gated
    like the embed one), the decision SERVICE (`decision` — named
    questions in one forward pass, `POST /api/v1/decision`
    the browser proxy; the client's helper is `lib/decision.ts`,
    helper-only by design until a consumer lands), the HMAC gate
    (`security`) and the shared route prologue (`http`).  Adding a
    provider = one module under `sdk/`
    with a `factory()` + one line in `resolve()`.
  - **agent/** — the provider-agnostic agent ENGINE. `loop.py` is
    the phase machine (RESEARCH tool turns → WRITE turn; ask_user is a
    first-class turn outcome) that YIELDS WIRE EVENTS; the settle's
    usage tally lives in `tally.py`; `wire.py` is the
    CLOSED event set (open/think/say/calls/call/close/tasks/sources/
    answer/ask/gallery/related/memory/ctx/tags/usage/settle — a
    misspelled event raises; `ctx` is the storage-only resume
    checkpoint, the CONTINUE contract below, and `attachment` is the
    storage-only conversion receipt that lands an uploaded file's
    extracted markdown in the knowledge base — the client ships bytes,
    only the server's converter reads PDFs/Office); the encode + EVENTS
    alphabet lives in the CORE leaf `core/wire_format.py` (agent.wire
    re-exports — core.ndjson must not import the agent engine to get
    the validation); `executor.py` is the
    tool-executor contract (generator →
    position-aligned `tool_results`); `echo/fences` carry the
    cross-dialect reasoning echo payloads and the
    stream fence splitter (openers precompiled — they matched per
    streamed delta in the hottest loop).  Every delta carries its entry id and
    channel — the client appends, it never reconstructs.
  - **runtime/ + tasks/** — `runtime/` hosts and bounds a run
    (host/journal/profile); `tasks/` are the concrete products ON the
    engine. AI Search (`tasks/search/`:
    prompts/gates/tools/executor/route;
    THREE tiers, three products on ONE loop -- Search (speed: the
    AI-Overview feel, one round, the minimal toolset: search/calculate/
    calendar/ask_user/direct_answer/memory/record_findings/evaluate/
    set_deliverable, inspect_image only when the request
    carries images), Deep Search (balanced: the plan + ledger
    machinery, the research tools, delegation), Deep Research
    (deep: the widest round budget, decomposition, delegation) -- the findings LEDGER is on EVERY tier since the
    tags became findings-only (see the tag source below) -- the tiers differ in budget/decomposition/
    toolset/output-shape; the OUTPUT GRAMMAR is one (`spine.shape_ladder`:
    bold-lead opening, sections when facets warrant, lists/tables/
    callouts/diagrams by content, citations on load-bearing claims -- the
    grammar names every structure EQUALLY to every tier) and the tier
    sets only the DEPTH/coverage budget (COMPACT/MODERATE/THOROUGH --
    no word counts anywhere, the model sizes by content; the overview
    tier IS the speed rung, merged -- `shape_ladder("overview")` normalizes
    to `"speed"` so both emit the BYTE-IDENTICAL `<shape>` block); THE DELIVERABLE FLIP
    (tools/set_deliverable, EVERY tier's surface): the model commits the
    run's output shape (report/deck) mid-research and the write boundary
    resolves the winner in priority order -- reader template pick →
    reader direct pick (no later template pending) → the tool's minted
    skeleton → defer to the single write (`loop.run`'s
    synthesizer may return None, the one defer verdict; a raised
    exception still settles error); THE FLIP ANNOUNCES ITS OUTLINE AT
    ONCE (2026-12): the handler mints the skeleton (fail-open: no
    skeleton, no flip, an honest feed), emits the `outline` event right
    there -- the reader sees the table of contents while the research
    still runs, and the write boundary never announces it again -- and
    the tool result lists the minted sections back to the model so its
    remaining rounds aim at them.  A request's `report` / `deck` flags
    are a HINT to the model, never a route-minted outline (no model call
    before the first turn): a `<deliverable_hint>` block in the
    researcher's run context asks for the commit in the first round, and
    a flagged request still earns the table builder.  THE
    DIRECT-ANSWER PICK runs the lane
    backwards: the rail picker's pinned 直接回答 (direct answer) row rides the same
    `action=shape` channel with `shape: "direct"` -- the endpoint
    withdraws the pending template and shape and the boundary's direct
    intent OUTRANKS the model's minted flip
    (skeleton consumed and discarded, the run defers to the single
    write, a canonical steer notice tells the researcher; the pick is
    temporal on EVERY run -- a template picked after it announces its
    own skeleton, a flip after it loses to the pending direct), and the
    drained steer's meta reaches back state-side through
    `handle.on_steer` (the search route's round-boundary hook) so the
    remaining rounds see the withdrawal too: a CONTINUE's restored
    outline clears (`state.route_outline`) and the model's
    set_deliverable lane drops its dialect-only branch (guarded by
    `ControlBox.peek_shape` for the pre-drain window) and mints like any
    outline-less run.  The pick's steer
    carries the STRUCTURED half (`meta={"shape": "direct"}` through the
    ControlBox queue, spread onto the drained steer event) and that field
    is what folds the client's `run.mode` BACK to the run's birth PLAIN
    depth (`mode0`, captured at creation -- report/deck are formats on
    the deep tier, the fold strips the format and the tier stands) -- the model's settled
    set_deliverable row folds the mode forward, the reader's withdrawal
    folds it back, both replay-stable off journaled events, so a
    flip-then-revert run's settled record drops the structure card like
    any never-shaped run's.  On a run that
    already carries a restored outline the tool only moves the DIALECT
    (the rail's own `set_shape` channel).  The client folds the settled
    tool row into `run.mode`, which is the rail structure card's gate --
    one fold lights the picker, the TOC and the DocumentView; the
    picker's 直接回答 row is the card's birth face and its CURRENT
    SELECTION display (the model's flip adopts the face only while the
    reader picked nothing -- an explicit direct pick is sticky, a failed
    confirm reverts with the 未送达 (not delivered) toast); the AI
    Overview itself stays the loop's zero-tool single-write task (no
    Searches state, nothing to hang the machinery on -- its speed rung
    of shape_ladder is untouched); the executor splits into `registry` ([n]/dedup/gallery
    whitelist), `coverage` (the task card's bidirectional-containment
    tracker), `feed` (the writer's compact [n] block builder), `rank`
    (the search_web RANKING CASCADE: engine order → BM25 via the shared
    ranking core (`searx/zjsearch/ranking.py` — the tokenizer/RRF the
    classic bm25_reranker plugin uses too) → the `zjsearch.rerank` endpoint
    re-scoring the head-20 → embedding diversity pruning the
    near-duplicate syndications — Bocha's cascade MINUS the decision
    stage: the per-candidate 4-noul gate was removed with the
    `sources_gate` feature, ranking stays mechanical and the decision
    model's judgments live where the model invokes them; every stage
    fails open, rerank rides searx's curl_cffi network layer with a
    `zjsearch-rerank` network escape hatch, and its prompt tokens
    accumulate into the settle's `usage.rerank` bucket.  EVERY rerank
    leg is BOUNDED (the hung-gateway lesson: the openai leg built a
    fresh sync client per call with the SDK's ~600s default INSIDE the
    settlement drain — one slow rerank gateway stalled the round's
    whole stream): both legs run on a 4-worker dispatch pool under a
    20s budget, the client is cached per (base, key), and the OTHER
    rerank spenders (the writer's context ordering, the corpus packs)
    fold their tokens into the same bucket.  THE POOL IS THE
    SETTLEMENT'S SHAPE (2026-11): the ranking cascade runs INSIDE each
    search's pool job (`gather._rank_job`) — one batch's settlements
    overlap their rerank/embed legs instead of paying them serially on
    the driver — and the `mcp_*` calls are pool jobs too (the scan loop
    used to await each inline, ≤90s per call); `ModelAccount.record`
    takes a lock (workers fold spend concurrently).  THE LONG-READ
    SPLIT: a source block that ALONE exceeds the writer's context cap
    is split head-first at a line boundary (`context._fit_context` —
    the eviction loop's whole-blocks rule could never trim it); the
    corpus and the client's reading pane keep the FULL text.  The
    cascade has
    a CROSS-SEARCH MEMORY: diverse_order's embeds ride out of `_ranked`
    keyed by returned position and `build_search_feed`'s dup_gate spends
    them at the mint point — a fresh url whose vector clears
    `features.diversity.cosine` (0.92) against any ALREADY-FED source
    (`reg.fed_vectors`, LRU 64) is the same story syndicated elsewhere:
    no line, no [n], the existing number joins the row's `dupes` — zero
    extra embed calls per search, inert without embeddings) and the
    Searches facade) and the AI OVERVIEW (`runs/overview.py` — the
    FIXED QUICK TASK: one write turn over the client-assembled context,
    zero separate design), plus `embed_route` and the thread page.  The
    prompt layer is `ai/prompts/` — the ONE home of the product voice:
    `spine.py` (the shared fragments + `block()` + `answer_contract` +
    `shape_ladder` + `now_line` — the clock-bearing block the zero-tool
    direct lane bakes at write time), `researcher.py` (the lead's opener, blocks keyed off
    the run's registered `toolset` frozenset), `subagent.py` (the
    delegation persona), `notes.py` (the run-level honesty notes),
    `report.py`/`deck.py`/`extractor.py`; every prompt string is authored
    as a triple-quoted document — never `("..." "...")` concatenation.
    THE TWO TOOL-TEXT CHANNELS (the MCP instructions pattern for internal
    tools): a tool's `description` carries the call semantics and rides
    the tools array; its package's `INSTRUCTIONS` constant carries the
    doctrine (search craft, the reading rhythm, the ledger semantics...)
    and `tools.TOOL_INSTRUCTIONS` feeds the system prompt's
    `<tool_notes>`, in registration order, byte-stable per toolset —
    the researcher keeps only what SPANS tools (persona, method, tier
    round policy, few-shot recipes).  The tool implementations are
    self-contained packages under `ai/tools/` (one package per tool:
    spec + sanitizer + service; `core/`, `prompts/`, `runs/`, `api/`
    complete the layout).  THE CLOCK AND THE
    CALENDAR (tools/clock.py + tools/calendar.py, EVERY tier + the
    overview surface): the CLOCK is the instant only (no args — date,
    HH:MM:SS, weekday, UTC offset, UTC, unix — split from the composite
    calendar 2026-11 so a bare "what time is it" stops paying the
    lunar/almanac block) and the CALENDAR is the lookup table — `date`
    accepts the full
    `YYYY-MM-DD`, loose `MM-DD` (current year) or a bare `DD`
    (current month; the "25号是周几" (what weekday is the 25th) shape), `offset_days` covers the
    relative forms ("next Wednesday" = read today's weekday, add N);
    `find_suited` is the AUSPICIOUS-DAY SCAN (挑吉日 — pick an auspicious day — in one call: the
    next 60 days whose 宜 (auspicious) lists name the activity, hit-capped at 10,
    the row labels itself with the activity) — a per-day probe cannot
    answer that shape; `list_terms` returns the almanac's full EMITTED
    vocabulary (the union of the terms the per-day lists actually
    produce, sampled over two years — richer and occasionally different
    from the config's sort-order table), the discovery surface the
    model reads before scanning;
    every resolution is a deterministic `datetime`/`ZoneInfo` ladder
    anchored to the USER'S zone, an explicit bad tz is a fixable
    error, and the payload (mode-tagged now/date) rides the call event
    for the row's value card.  EVERY payload also carries a LUNAR block
    (cnlunar, table-driven 1900–2100): ganzhi year/month/day + zodiac +
    the leap-aware lunar month/day, the day's solar term + the next
    one, the traditional lunar festivals (a fixed (month, day) table —
    the CJK audit's functional-data exemption — plus the statutory
    feed; 除夕 (Lunar New Year's Eve) is computed as the eve of 正月初一 (lunar New Year's Day), never assumed from
    the month length, and festivals never land in a leap month), the
    folk observances, the traditional almanac (宜/忌 (auspicious/inauspicious),
    吉凶神 (auspicious/inauspicious deities), 建除十二神 (the twelve Jianchu
    officers) + 黄黑道 (yellow/black path days), 二十八宿 (the twenty-eight
    lunar mansions), 纳音 (nayin, the sexagenary sound tones), 彭祖百忌
    (Pengzu's hundred taboos), 吉神方位 (auspicious deity directions), 胎神
    (the fetal deity), 月相 (moon phase) — the
    row renders the almanac as LABELED CHIP ROWS (宜 ok-toned, 忌
    danger-toned, the officer/mansions/nayin as mono chips) beside the
    lunar line, AND the model quotes it for almanac questions — the
    INSTRUCTIONS forbid researching external huangli APIs for fields
    the payload already holds) and the STATUTORY WORKDAY verdict
    (chinesecalendar: `off`/`workday`/`makeup` with the package's own
    holiday name; `coverage_until` names the data's last announced
    day).  BOTH calendar deps are OPTIONAL (absent install → the block
    is omitted, never faked), and the STALE-DATA doctrine is taught in
    INSTRUCTIONS: for a date past `coverage_until` (next year's
    arrangement not yet announced/loaded) the model says so and falls
    back to a web search — it never infers a holiday or a make-up
    workday.  THE DATE/TIME DIVISION OF LABOR:
    `<today>` stays DATE-ONLY on the researched tiers — byte-stable
    across a same day's runs so the prompt-cache prefix survives — and
    the CLOCK TOOL is the freshness channel for the instant (call-time
    answer, market hours, mid-run re-checks) and the CALENDAR TOOL for
    the date facets; the ZERO-TOOL direct lane bakes the
    hour in instead (`spine.now_line` at write time), keeping its
    zero-tool shape.  Weekday tables and the zone resolve live in ONE
    place (`core/dates.py`), consumed by `spine` and the tool alike.
  THE ARCHIVED SEARCH'S REST: `search_more(query, count)` rides every
  tier beside `search_web` -- each search_web archives its FULL ranked
  list (8 most recent, keyed by the model's own query text) and the
  tool mints fresh [n]s for the next unfed hits (registry, corpus,
  coverage, the writer feed).  A promising-but-thin SERP deepens
  instead of forcing a re-search with mutated keywords; unknown queries
  and exhausted lists answer honestly.  The thread LEDGER is the
  SERVER'S: reads.thread_ledger mirrors the client fold's gather over
  the persisted findings events (the last snapshot per run, active
  facts first, open gaps, one dedup, the 40/12 caps) and the run route
  assembles it where the researcher prompt needs it -- the client's
  uploaded thread_ledger field stays only as the legacy fallback, and a
  fresh tab or a scheduled run sees the same context the submitting tab
  had.
  DEPLOYMENT-DERIVED SEARCH SURFACE: `search_web`'s `category` enum is
  NOT a fixed list — `available_categories()` (tools/search_web.py)
  derives it from `searx.engines` at spec-build time (every category ≥1
  enabled-and-not-default-disabled engine serves; default-disabled
  engines never ride category fan-out, so a category only they declare
  is excluded), and `parse_call` validates against the same set — the
  model sees exactly what the deployment serves (35 verticals on the
  prod settings, not the 8 the old static tuple carried).  The ENGINES
  behind the verticals are the `list_engines` tool (tools/list_engines.py):
  ONE read-only inventory call (categories with engine counts + every
  default-disabled engine with its bang shortcut; the row's expanded body
  renders the STRUCTURED `inventory` payload as two directory grids —
  category cells + bang cells, `paid` engines carry an accent API-billed
  tag — engine count in the metric; the plain text stays feed-only).
  It exists for the API-billed engines a deployment holds back (bocha/tavily/firecrawl/search1api/openfda ship
  `disabled` by default): the bang doctrine in the search_web spec and
  the researcher prompt is deliberately LOOSENED to "bang when the user
  names an engine OR the inventory shows a fitting held-back one" —
  verified live: the model quoted the rule, called list_engines first,
  and ran an entire Tavily-named research through `!tvlyn`/`!tvly`
  bangs discovered from the listing.  THE PAID GATE (bangs cost real
  money): `paid_engines()` (tools/search_web.py) reads the settings'
  per-engine `api_key` — the universal marker of the commercial engines
  (64 on prod) — and `_search_plan` HOLDS a !bang naming one of them
  until the user approves: the search settles as status `approval`
  (the row reads 待用户确认 (awaiting user confirmation), the minus icon family) with a feed that
  teaches the ONE ask_user confirmation ("bocha 按调用计费,是否允许?
  " — bocha bills per call; allow?), the run parks `awaiting` on the ask, and the user's yes comes
  back through the normal clarify round-trip; the model then re-runs
  with `paid_ok: true` (a sanctioned search_web argument), which sets
  the STICKY `state.paid_ok` — one confirmation covers the whole run.
  Fail direction is SAFE: a process-restart resume rebuilds state and
  re-asks; children inherit the lead's flag (they have no ask tool);
  enabled-by-default paid engines ride ordinary category fan-out and
  are NOT gated (only the bang is an explicit paid choice).  The
  debug stage ships the whole loop as the 计费引擎确认 (paid-engine confirmation) scenario
  (hold → ask → awaiting → clarifyTail paid_ok re-run), and the
  长文提问 (long-text question) scenario replays a full pasted research brief through the
  real fold — the QA surface for the clamped run title.

- The wire protocol v2 (NDJSON, one JSON object per line, NEVER ends
  silently): events are TIMELINE OPERATIONS — `{"e":"open","id","kind":
  research|write,"round"}` opens an entry; `think`/`say` deltas carry
  that entry's id and ride the bridge's 100 ms batching window (the
  turn's leading delta relays at once -- the time-to-first-token never
  pays the window; a structural event pulled mid-window is held for the
  next call, never dropped, never reordered); `calls` announces the
  entry's batch; `call` settles
  ONE call (`{id, call, status, n/chars/result/text/preview/label/
  action/dupes}` — the web_reader settlement rides it too: `chars` +
  `text` carry the reading pane and the reader-cache archive; `dupes`
  rides a RE-search whose hits were all already-numbered (no new
  `sources` emission): the known [n]s let the row still expand to what
  it found; a reader read NEVER emits its own event kind, the closed
  set has no `page` and a stale producer crashes the stream by design;
  a search_web settlement additionally carries the AUTHORITATIVE
  LANES -- `direct_answers` (the plugins' instant answers, the stock
  quote's text form) and `infoboxes` (the engines' entity infoboxes,
  title/content/url, content stripped to text) -- the same facts the
  feed block hands the model ("Direct answers / Entity infoboxes" lead
  lines), rendered by the row's answer box INSIDE the fold, leading
  above the result strip: what the model receives, the reader sees
  too, under the same fold discipline as every other lane; it also
  carries `more_results` — the hits PAST the feed window (title/url/
  netloc/favicon/content, no [n], never fed, never citable): the row's
  result body lists them in ONE auto-fill ivory result grid beside the
  fed cells (`ResultCellView`: title `<a>` + `Snippet` measured 2-line
  full-summary expand + host/favicon + `[n]` chip on fed cells, never an
  `<a>` wrapping a `<button>`); leading `direct_answers` render through
  the shared `DirectAnswerCard` (`accent-soft` shell + engine chip +
  `compact` `AnswerSurface` over ivory `ANSWER_CELL` cells), also used
  by the rail's `kind:"answer"` source card).
  SUBAGENT rows address by `turn` (`calls`/`call` carry it -- and since 2026-12 the child's `think` / `say` / `close` too: the fold keys a sub row's text items by the turn, and a delta-free replay rebuilds EACH turn's text off its own close; before the stamp a second turn's close read as a repeat of the first): the
  delegation pump (`_interleave`) overwrites the child events' ids with
  the sub row's permanent gid — which only ROUTES them into the row —
  and keeps the child's per-turn entry id as `turn`, offset by the
  handle's pass high-water mark (a follow-up's loop restarts its entry
  ids at 1); a settlement lands on ONE batch (`turn`, in-round `call`),
  never the same-position rows of every past round.  Child rows speak
  the lead's full row vocabulary (the pump routes the lead's
  `display_item` builder into every child loop — `_noop_display`'s
  `q:""` stubs are for loops with no display, not for subagents).
  The `browse` settlement rides the same event: `page`
  {url,title} (where the action left the session), `img` (the action's
  frame jpeg — the screenshot's deliberate shot or the mirror frame),
  `shot` (true on the screenshot settlement: the stream consumer keeps
  a shot-marked img in the event log — the ZCode tool-result pattern,
  the row shows the image in replays — while mirror frames are
  stripped), `snapshot`+`n` (the fresh outline + element count
  for open/snapshot/a click-through navigation), `steps` (the multi
  batch's per-step summaries; a read step's `text` is the wire-only
  document the step pane renders and archives) and `text`/`chars`
  for the read action (the clean content, archived under `url`).
  The `calendar` settlement rides `calendar` (the mode-tagged now/date
  payload plus the lunar block — ganzhi/zodiac, solar terms,
  festivals, the statutory workday verdict with its `coverage_until`,
  the almanac riding for the model — the row renders the value card,
  the weekday localized through the theme's `weekday_*` catalog keys,
  the ISO dates left bare).  The
  session's pages JOIN the [n] registry (open mints the identity,
  read/wait_user register the full text — the writer cites what the
  model drove; coverage + entries ride along; about:blank mints
  nothing).  The `browser` mirror event ends the wait window with one
  frame WITHOUT `wait_left`: the countdown and the mobile wait bar
  retire at the window's end, not at the next model action); `plan` is the task card's AUTHORITATIVE snapshot;
  `findings` is the FINDINGS LEDGER's authoritative snapshot (the researcher's
  own distillation of what the sources established — same
  snapshot-replace semantics as `plan`); `sources` the global [n] registry (each
  item carries `turn` — the producing batch's turn entry id, the row
  join's PRIMARY key alongside the `agent` discriminator, since a
  first-pass child's turn numbers share the lead's entry-id space —
  and `agent` ("lead" or the delegation's S-key) + `round`/`id` back
  the fallback triple for replays predating the stamp, where absent
  reads as "lead"); `answer` deltas are the writer's
  OWN buffer (narration never mixes in); `ask` is the ask_user tool's
  question round-trip (the run parks awaiting; one schema on every
  tier); `outline` lands at the set_deliverable flip (it carries the
  `entry` that minted it) or at a boundary-claimed pick; `settle` declares the
  terminal state (`status: done|awaiting|error` + finish/usage/model/
  halt + halt_reason -- the CLOSED machine key naming WHY a guard ended
  the research early: `stalled | time_budget | round_budget |
  loop_detected`; the client's halts.ts renders it through i18n beside
  the run footer).  A research run's settle also carries `timing`
  `{startup_ms, research_ms, write_ms}` — the driver's phase marks, the
  run's latency budget riding the settle itself (each entry's `close`
  likewise carries `ms` and, when the entry spoke, `first_ms`).  THE
  TOK/S PAIR: the `close` also carries `tok` (the entry's turns'
  canonical usage sum `{in, out, cached?, thoughts?}`) and `gen_ms`
  (the summed generation windows -- first delta to stream end, per
  turn; tool rounds sit OUTSIDE every window; writer `close` folds usage
  too, `_write_attempt` calls `fold_turn_usage`), so the client renders
  the run footer's tokens-per-second (and the AI Overview footer) off
  the SAME canonical payloads the Tally absorbs: the fold sums lead
  entries' `tok.out` and `gen_ms` into `run.genByEntry` (keyed by entry
  id, replay-idempotent) and `tokensPerSecond` divides their sums -- the
  compaction summary's spend rides the settle only, it has no entry,
  invisible generation is not a speed metric.
  DURABLE BOUNDARY (2026-12): every `close` also carries the entry's
  WHOLE text — `think` / `say` on a research entry, `answer` on the write
  entry, each channel listed in the order it first spoke — and the text
  DELTAS are LIVE-ONLY: the store's `run_events` and the run journal log
  the run's STRUCTURE (a speed run is 30-40 rows, a balanced run a few
  hundred; they used to be 99 percent deltas, and the journal's
  20,000-row cap truncated the settle), the `close` row is the text's
  record, and a driver death mid-entry makes the projection write the
  missing `close` with the partial text.  The client's fold builds a
  text step (or takes the write entry's answer) from the close ONLY when
  the deltas built none — a no-op on a live stream, and a legacy log that
  still carries deltas reads as before; the debug stage's `replay`
  scenario is the delta-free shape.  A tab still running a pre-boundary
  bundle shows no text for runs stored after the upgrade until it
  reloads: an accepted one-reload deploy window, no compat bridge.
  `decisions` batches the run's DECISION RESULTS (the model's own
  evaluate tool -- no framework pass judges any more) once per round — the rail's 决策结果 (decision results) card
  renders them click-through; every decision speaks the ONE
  NAMED-VERDICT-MAP protocol (`answers: {name: choice|score|noul}` +
  `record_questions: [{name, instructions}]` — the evaluate tool's entry
  included; bare numbers normalize to noul), so the client's one generic
  renderer covers every present and future purpose with zero
  per-purpose branches, and the in-card question line only appears when
  a row's label fell back to its raw key; `phase` moves the
  规划→检索→撰写 (plan→search→write) spine (the closed stage set has no `audit` -- the
  post-write citation audit and the pre-write evidence check were both
  REMOVED: a framework verdict that arrives after the research can only
  badge, never fix, and the researcher verifies what it leans on through
  the evaluate tool before it stops).  After the settle only
  `related`/`memory`/`tags`/`usage` may follow (the late set — the
  follow-up box unlocks on settle, not on them).  A stream that dies
  before its first content event answers 502 (the route PRIMES the
  stream before responding).  The route's streaming machinery (the
  Ndjson writer, the settle-tail replay gate, the clarify drain) lives
  beside it in `search_stream.py`.  Every subscription drain emits a
  `{"e":"hb"}` transport frame after 15 s of quiet (`RunHandle.heartbeat`
  -- NOT a timeline op: it never passes the closed wire set, the journal
  or the projection, and a replay never sees it; the client's fold
  ignores the unknown kind and its seq watermark skips the seq-less
  line while the watchdog counts it as liveness) and `touch()` rides
  it -- an attached reader keeps the detach grace alive exactly like
  the POST keepalive, which stays as the proof for a tab whose socket
  died.

- The client mirror is `features/ai/engine/useAiSearch.ts`: a
  dumb renderer over the timeline ops — steps mirror entries one-to-one
  (a research entry = its think segment + intent line + call rows), the
  answer buffer is its own field, and `settle` IS the terminal state
  (the old answerFrom/pending/thinkOpen reconstruction heuristics died
  with the old protocol).  提交即 POST (submit-is-POST): the two pre-send store reads
  (the attachment inheritance and the metadata recall) race
  `RECALL_BUDGET_MS` (1.2s, `withBudget`) — a cold store's boot degrades
  to a metadata-less POST (every field's absence is tolerated) instead
  of holding the submit hostage, the boot keeps running for the run's
  own recording, and the raced work is never cancelled (pgPromise
  memoizes; the next submit finds the store warm).  The clarify
  round-trip seeds a `clarify`
  step (the confirmed direction) at the answered run's timeline head;
  the task card is STATUS-ONLY (pending dot / active ping / done check
  / `missed` warning — a subtask that never gathered a source is NOT
  flipped to done), and the research box is OPEN through the research
  phase and FOLDS the moment the writer takes over (`phase: write` —
  the answer/report becomes the focus, the record is one click away;
  an explicit user toggle always wins; the write-turn spinner lines /
  the report document carry the silence).

- The AI run's RIGHT RAIL is one uniform surface (five sections plus
  the browser session's TRANSIENT card pinned FIRST while it lives and
  the OUTPUT STRUCTURE card standing through EVERY run's whole life —
  the shape picker during research on all three tiers since the
  deliverable flip; every settled record keeps the card as the run's
  FORMAT RECORD: a shaped run wears its identity face (active structure
  with section rows when an outline landed, the bare identity
  otherwise), a plain run wears the direct-answer face — the section is
  never a hole,
  one section language — icon+title+count header, 13px body rows, cap-
  and-expand): 浏览器实况 (browser live — the browse mirror: live frames, the
  takeover entry, the mobile wait bar; unmounts at the settle) →
  已确认方向 (confirmed directions — the clarify archive) → 调研计划 (research plan — task card,
  plan order, never capped) → 研究发现 (research findings — findings + 未决缺口 (open gaps)
  read as colored DOTS, closed ones as checks; facts render inline [n]
  marks as accent chip BUTTONS; the gaps card's 继续调研 (continue research) chip launches a
  follow-up run on the open gaps -- `composeGapsFollowup` in ledger.ts
  builds the message, both hosts thread `onGapsFollowup`, the follow-up
  POST's thread_ledger handoff carries the questions) → 来源 (source cards) → 决策结果
  (decisions, diagnostics sink last).  Every list reads NEWEST-FIRST and
  caps at 4 rows (`useCapExpand` state owned by the run section so a
  citation click can force it open).  The aside is a FIXED-HEIGHT
  internal scroller on lg (`lg:h-[calc(100vh-3.5rem)] overflow-y-auto`)
  — NOT max-h: flex children never shrink below content, a capped box
  just clips its paint and the bottom sat unreachable under the floating
  composer; the composer itself is confined to the answer column at lg
  (`lg:me-[22rem] xl:me-[26rem]`) so it never covers the rail.  The
  citation-locate chain ([n] chip → expand caps → scroll the rail's own
  scrollTop → `data-ai-flash`) runs on `setTimeout`, NEVER on
  requestAnimationFrame — a starved/jammed compositor (occluded tab, the
  in-app webview, where rAF verifiably never fires) must not break the
  jump (same doctrine as Collapse's 120ms fallback).

- The AI Overview client (the package `./ai` overview card) consumes the
  SAME NDJSON timeline (the hook adapts it into the card's raw-text
  rendering contract: `<think>` markers + the tail meta sentinel are
  synthesized client-side from the `think`/`answer`/`settle` events).

- The boot skeleton (`zjsearch/skeleton.html` + the `.zjs-boot` block in
  `src/styles/boot.css`) is a **geometry mirror of the real results page**, not an
  invented loading screen — it only covers the JS-boot window (server flush →
  module executes) and must share every layout decision with `ResultsPage`:
  the slim header strip rides the family page frame (`--frame-measure`, the
  package tokens — `.zjs-boot-top` mirrors `.zjs-results-header-row`) while
  the results shell keeps its 80rem measure; BOTH search shapes render it
  as one 3.5rem row (brand at `text-xl sm:text-2xl` for `classic`,
  `text-lg sm:text-xl` for `ai`, + ghost HeaderActions circles).  The
  classic query pill (`shadow-card`, the column's full width — the
  answers lane's and the result rows' own measure) heads the results
  column
  above the tab row — `.is-classic .zjs-boot-q`, with the real pill's own
  `mt-2` gap — and `.is-classic .zjs-boot-shell` uses the results main's
  `px-4` + the column's `pt-4` so the ghost pill/tabs land on the real
  coordinates; the ghost category-tab (first tab amber-underlined) +
  filter + meta + suggestion rows carry the real ink's one-rem content-line
  inset (`margin-inline-start: 1rem`), and the ghost action circles sit at
  the real cluster's gaps; the ghost TopNav is 57px tall like the real
  header; card bars in the
  exact `ResultSkeleton` rhythm (url / mt-1 title / mt-1.5 snippet ×2 / mt-2
  engines pill), right rail reserved width-only (20rem at lg, 24rem at xl).
  The skeleton is SHAPE-KEYED — `boot_shape` (set by each template before
  the include; the streamed search resolves it from `ai_mode`) selects one
  geometry family per page surface, each mirroring its LOADED page:
  `classic` (the results shape above), `ai` (the AI takeover — the slim
  strip header, run title in real query text, CLAMPED to three lines
  exactly like the loaded run section, process row, the THREE-segment
  phase strip, the OPEN research box holding only the planning note, and
  the sources rail
  as ONE column of four 188px cells at every width — AiSearchSources-
  Skeleton's exact footprint, starting level with the research column at
  lg like the real run section's flex row), `thread` (TopNav bar header +
  the same run ghost with a holding-bar title, in the thread's own
  48/68/72rem measure), `doc` (the debug overview's reading column),
  `hero` (the centered greeting + ask card — also what the four drawer
  pages' addresses boot into: `/knowledge`, `/preferences`,
  `/stats` and `/info/…` resolve to HOME + the open drawer, so their
  templates set `boot_shape = 'hero'`; the drawer itself slides in when
  React mounts and its own `PanelSkeleton` covers the chunk load) and
  `note` (the 404's nav-less centered notice).  The AI run
  starts from the BOOT payload (the
  start gate ignores `pending` — the server skipped the classic fan-out),
  so the research begins during the boot round-trip.  THREAD PAGES ARE
  KEYED BY THREAD (and the share page by token): a thread→thread
  navigation swaps the payload on the SAME route -- without the key the
  takeover instance survived and its once-per-page resume never
  re-fired (the reader stayed on the old thread under the new url);
  the remount replays the resume the boot path runs.  The three-way swap
  static skeleton → React pending → real results must never shift layout:
  change `skeleton.html`, the `.zjs-boot` CSS and the mirroring client
  pieces together in one change, and re-verify at mobile / lg / xl
  widths (a no-JS preview of the streamed early chunk up to
  `<!--zjs-shell-->` with the scripts stripped — stylesheet relinked to a
  live instance — keeps the skeleton on screen).
- SKELETON COVERAGE IS UNIVERSAL: every surface a user can reach renders
  its OWN real shape while it loads — never a blank pane, a lone spinner,
  or (worst) a dishonest empty state.  The mechanics: the geometry lives
  ONLY in boot.css's standalone `.zjs-boot*` classes, and three renderers
  assemble them — the server shell (`skeleton.html`, the direct-visit
  boot), `components/BootGhosts.tsx` (the TSX building blocks), and the
  two client assemblers: `PageFallback` in app.tsx (the lazy chunks' ghost
  — results / thread / debug — incl. the AI takeover via
  `globals.ai_mode`, plus the payload-less boot and the hero ghost under a
  drawer page whose home page is still loading) and the drawer's
  `PanelSkeleton` (shape from the panel URL
  while the fetch runs, from the payload for the chunk load).  The
  in-flight views join the contract: the knowledge page's
  directory/search/memory views take `loading` (null store data renders
  `BootRowsCard` ghosts, never the final empty state — the kind listings
  and the tag graph carry their own), the run inspector's answer body
  ghosts while the evt log loads, and the AI thread page's async resume
  rides `ThreadGhost` (BootRunBody).  A new surface ships with its ghost
  in the same change; a load state that renders an empty
  message while data is still in flight is a bug.

- The data contract lives in `searx/templates/zjsearch/data/macros.html` and is
  mirrored by TS types in `client/zjsearch/src/lib/types.ts`. **Keep both in sync.**
- Macros apply server filters during serialization: `image_proxify`, `favicon_url`,
  `get_pretty_url`, query highlighting (`title_html`/`content_html` are escaped
  HTML — render with `dangerouslySetInnerHTML`).
- Client-side navigation (`src/lib/router.tsx`) fetches the same URLs and extracts
  the embedded page-data JSON from the HTML response; on network failure it falls
  back to a full page load. Search parameter encode/decode + the shared page
  fetch live in `src/lib/searchParams.ts` (GET URL, POST form body and the
  infinite-scroll pager all derive from one entry list).
- Client settings come from the base64 `client_settings` attribute on the module
  script tag (`get_client_settings()` in webapp.py). Note: its `theme_static_path`
  is hardcoded to the simple theme; ZJSearch resolves its own assets from the
  theme root and does not use that field.
- i18n is theme-owned: `client/zjsearch/src/lib/i18n/instance.ts` is the runtime (context,
  `useT()`, locale fallback) and `src/lib/i18n/` composes domain wordbooks from
  `en/<domain>.ts` (`en<Domain>`) and `zh/<domain>.ts` (`zh<Domain>`) via `en.ts`
  and `zh-CN.ts` — `en.ts` is the source and defines the `StringKey` union, `zh-CN.ts`
  must implement it fully; every other locale falls back to English.  The
  AI reply language follows the SAME two-language rule server-side
  (`language_directive` in `searx/zjsearch/ai/prompts/spine.py` mirrors
  `themeLocaleTag`): zh* → Simplified Chinese, everything else (incl.
  zh-Hant) → English.  Add new
  keys to the matching `en/<domain>.ts` module first (then `zh/<domain>.ts`; create a new
  domain pair + barrel spread entry if none fits — not in the barrels), render via `useT()` /
  `t("key")` — unknown keys are compile errors. `t(key, params)` interpolates
  `{name}` placeholders (the DESIGN.md §10 family API). Adding a language = one new
  catalog file + one entry in `CATALOGS` / `themeLocaleTag()`.
- Knowledge/Preferences/Stats/About are DRAWER PAGES — the slide-in drawer
  (`src/features/overlay/OverlayProvider.tsx`) is their ONE shell; they have
  no standalone page design (retired 2026-12: the page components render the
  panel only — no `embedded` branch, no page headings, no page-route branch
  in `Pages`).  Opened from the header the panel fetches page-data and the
  URL stays unchanged.  OPENED BY ITS OWN ADDRESS the router resolves the
  URL to home + the drawer: the payload rides `router.panel` (never the page
  route), the home page is fetched under it, and the address bar keeps the
  drawer URL (reload and bookmarks reopen it) until the drawer closes —
  `releasePanel` then hands the home page the `/` address (replaceState, no
  refetch, no remount); back/forward away from under it withdraws the panel
  and the drawer goes with it.  Which
  payload opens as which panel is injected by `app.tsx` (`renderPage`) — the
  overlay module never imports pages (keeps lib→page cycles impossible).
  Internal links inside a panel are browsed within the panel (click-capture in
  OverlayProvider.tsx). The sanctioned cross-cutting surfaces are TWO: the
  overlay context — `features/overlay`'s `useOverlay()` may be consumed from
  `components/` (Shell header actions, footer) and other features
  (DebugPanels) — a context provider consumed via hooks is the accepted
  decoupling (do not thread `openOverlay` callbacks through props) — and the
  the package `@hezhijie0327/zjdesign/ai` presentation domain (the ONE AI answer/document
  surface: overview card, `MarkdownAnswer`, `ThinkScroll`, run footer,
  galleries, attachment lightbox, halt labels, the deck/report document
  views), consumed downward by `features/results` and `features/knowledge`
  alike; a renderer with a second implementation is the bug it prevents.

## v1 API error contract (and AI stream failures)

Every `/api/v1` failure answers the ONE JSON shape `{"error": "<code_name>",
"message": "<caller-facing detail>"}` (`apikit.api_error` / the HTTPException
handler; the `/api/` 404 handler preserves an abort's `description` in
`message`).  AI stream routes share it too: a run that dies before the loop
has spoken answers 502 JSON
`{"error": "upstream_error", "message": "AI upstream error: <reason>"}`
(`ai/api/http.py::upstream_error_response`, `jsongate.reason_of` caps at 500);
missing `q`/`context`, unknown runs and unknown journals abort with explicit
descriptions.

- TWO-PHASE ADMISSION (2026-12): `POST /api/v1/runs` only admits the run --
  the request thread parses and authorizes the body, mints the run key and
  answers `202 {"run_key": ...}` (the key rides the `X-Zjs-Run-Id` header
  too); nothing slow or model-bound sits behind it (measured 3-5 ms).  The
  driver thread builds the run (the store recall, the attachment
  conversion, the projection, the tool surface, the loop) and publishes
  into the handle; the client's stream is the ATTACH ENDPOINT's first
  subscription (`POST /api/v1/runs/<run_key>/stream {tk, run_key,
  after_seq: 0}`), primed there -- the 502 contract lives on that
  endpoint.  Every run goes through the run host, the AI Overview
  included (its handle is short-lived: `linger=False`, the grace as its
  terminal TTL); there is no request-thread stream any more.  The driver
  publishes nothing before the loop has spoken and rebuilds a run that
  carried images ONCE without them under the same run key when the
  transport rejected it (the first research entry closing without
  `first_ms` is the signal).  `request_id` in the body is the
  idempotency key: a resend of an admission the server already accepted
  (the 202 never arrived) returns the SAME live run; the admission map
  is process-local.  `Searches` is built on the request thread (its
  search workers clone that request context) and the driver fills the
  knowledge context through `state.apply_recall`.

- A failure AFTER the NDJSON stream opens cannot change the HTTP status: it
  rides the `settle` wire event.  The agent loop preserves the provider /
  transport error (e.g. `APIStatusError: {"code":"DataInspectionFailed",...}`)
  in `settle.halt` (`_clean_error` truncates to 600 chars; research-turn
  `died` errors ride `carried_error`), instead of replacing it with the old
  generic `the model returned no answer text` / `the AI stream was cut before
  any content`.  The v1 route/run-host forwards the event unchanged and the
  projection records the real error in `schedule_runs.detail_json`.
  `halt_reason` remains the closed machine-key set for guard halts.
  THE SURFACE FENCES (2026-12 audit): the run POST's `thread` id must
  match the minted uuid shape (`[A-Za-z0-9_-]+` -- anything else
  degrades to a fresh conversation) because it joins the on-disk
  attachment paths; inline (no-id) attachment entries ride the same
  ~20 MB envelope the files/upload route enforces and the attachment
  writer re-validates both ids and drops oversized bytes; the run
  journal's `run_index` carries the owning account (a lightweight
  ALTER) and the thread-addressed replay filters on the CALLER's
  identity -- the journal was the one accountless surface;
  `MAX_CONTENT_LENGTH` (128 MB) bounds every JSON/multipart body and
  the shared AI prologue clamps q/context; the SSRF gate re-runs PER
  REDIRECT HOP (`core.guard.gated_hops`, 4-hop budget) on the three
  fetched lanes (images / decision assets / documents) -- curl's
  auto-redirect would carry a public url that 302s to an intranet
  address straight through the gate; the embed backfill drains EVERY
  account's pending set (the in-thread contextvar resolution chased
  the shared account forever on oidc).
- The client renders every failure through `errorMessage(error, fallback)` in
  `lib/http.ts` (`HttpError` / `WireStreamError` → `HTTP <status>: <api
  message>`; JSON bodies unwrap `message` → `error` → text, 500-char cap).
  Every displayed error site (AI failure boxes, drawer/router loads,
  schedule/template/memory/account/preferences/stats mutations and attachment
  uploads) uses it.  Memory/delete/reset calls return Promises and toast
  success only after the API resolves; failures toast the API message.  Do not
  reintroduce generic `save failed` toasts, plain-text API errors, or swallow
  mutation rejections.

## Scheduled tasks (cron) — `searx/zjsearch/schedule/`

Server-side cron scheduler for unattended AI research runs.  The ONE task kind
is an AI research prompt; web-page monitoring is a prompt scenario the model
runs with its own browse/read tools (no separate watch job, no snapshots/diffs).

- Storage: `store/migrations/0007_schedules.sql` — `schedules`
  (`account_id, id, name, kind='ai', enabled, cron, timezone, spec_json` with
  `{q, mode, lang}`, `next_run_at, last_run_at, last_status`), `schedule_runs`
  (`trigger cron|manual, scheduled_for, started_at, finished_at, status
  running|done|awaiting|error|skipped, thread_id, run_id, summary,
  detail_json`).  Both tables are in `db.reset` (account reset / admin wipe).
- `cron.py`: stdlib 5-field parser (lists/ranges/steps, 0/7 = Sunday, Vixie
  DOM/DOW OR rule) + `zoneinfo` next-run (`next_after`/`next_runs`; DST
  resolves through real wall-time epochs, nonexistent times skipped).
  `config.py`: optional `zjsearch.schedule` block, defaults `enabled: true`,
  `max_workers: 4`, `max_per_account: 20`, `misfire_grace_seconds: 3600`,
  `run_history_keep: 30`; `available()` = store configured + schedule enabled
  + AI search configured/SDK importable.
- `worker.py`: single daemon tick thread started from `schedule.install(app)`
  (idempotent).  `repo.claim_due` advances `next_run_at` with a conditional
  UPDATE inside `write_tx` (CAS); a missed occurrence past the grace window
  records `skipped`; a task with an active `running` run records `skipped`
  instead of stacking; jobs run on daemon threads bounded by a
  `BoundedSemaphore(max_workers)` (saturation → skipped) under
  `auth_service.run_as(account, ...)`; `trigger_now` answers 409 while a run
  is active; boot marks leftover `running` rows `error`; `finish_run` prunes
  history to the keep limit.
- `runner.py`: builds the same `POST /api/v1/runs` body a browser sends — new
  `uuid4` thread + `run_no: 1` per trigger (every run is a FRESH standard AI
  thread, never reusing the previous one), stored composer mode mapped to
  `mode`/`report`/`deck` (`report`/`deck` → `mode: "deep"` + flag),
  `clarify_state: "skipped"`, `live_recall: true`, task timezone; the prompt is
  passed verbatim (no `{date}` placeholder — the researcher prompt carries the
  date).  It invokes the route in-process via a Flask test client with the
  account's session cookie (OIDC) + `security.issue_token()`; it admits the run (the route's 202),
  then reads the NDJSON off the attach endpoint to settle; `RunProjection` writes threads/runs/run_events, so
  `/thread/<id>` (live during execution), Me→研究 and the knowledge base work
  unchanged; `awaiting` (ask_user / paid-engine gate) is recorded and linked
  for manual continuation.
- API (`schedule/api/routes.py`, HMAC token gate): `GET/POST /api/v1/schedules`,
  `PATCH/DELETE /api/v1/schedules/<id>`, `GET/POST /api/v1/schedules/<id>/runs`
  (history / run now), `POST /api/v1/schedules/preview` (cron/timezone
  validation + next 3 runs).  `capability()` adds
  `schedule: {tk, modes}` to page-data `globals` via `ai/_capabilities` + the
  macros; hidden when unavailable.
- Client: Me → 定时任务 tab (`features/schedules/SchedulesSection.tsx`,
  `ScheduleFormDialog.tsx`, `SchedulePicker.tsx`, `cronPresets.ts`,
  `lib/schedules.ts`).  Row: mode gear + cron/timezone eyebrow, serif name
  (click opens edit), one-line prompt, state chips (status / next / history
  toggle), latest result link, compact timeline history; right side = enabled
  Switch + play/edit/delete icons.  Create/edit share ONE `FormDialog`: name,
  prompt, compact `Segmented` 3-tier research depth beside the schedule
  frequency, interval/time paired with the timezone, cron presets or custom
  cron with live next-run preview; timezone is an IANA Dropdown; the enabled
  switch lives on the row (not in the form).  The time field uses ZJDesign's
  `TimePicker` (published in `@hezhijie0327/zjdesign` 0.6.0 after `DatePicker`);
  research depth stores the composer wire mode (`report`/`deck` map to the deep
  tier's output shapes).  Threads produced by a scheduled run carry a
  「定时任务」 chip in Me→研究 (`reads.list_threads` derives `scheduled` from
  `schedule_runs.thread_id`).
- THE MEMORY SURFACE is persona-scoped and write-disciplined (2026-12
  overhaul).  THE CONTRACT: facts = ABOUT THE USER (identity, standing
  interests, ongoing projects) or, host-bound, source notes; procedures =
  user preferences or host-bound site recipes; lessons = search angles that
  worked.  The `gap` kind is RETIRED (open questions live in the findings
  ledger + the 继续调研 follow-up) -- migration `0010_memories_drop_gap.sql`
  deletes the stored rows.  ALL THREE write paths teach user-only facts and
  never world conclusions (the answer and the knowledge base hold those):
  the tool spec/INSTRUCTIONS (`ai/tools/memory.py`), the extractor prompt
  (`ai/prompts/extractor.py` -- "a persona extractor, not a notebook"), and
  the projection (the post-settle findings-gap → memory loop was removed).
  The researcher's memory snapshot block injects only the persona kinds,
  RANKED BY RELEVANCE (the Mem0 retrieval-first doctrine): the route passes
  `memory_cap.rank_memories(user_memories, q)` -- the rows whose content
  keyword-matches the run's question, capped at 8 (`SNAPSHOT_CAP`); an
  irrelevant persona is prompt noise, the long tail stays reachable through
  the memory tool's search (which reads the full live pull).  Rows are
  TAGGED AT WRITE TIME (the Mem0 metadata doctrine): every save event the
  extractor mints carries the exchange's concept tags (`event["tags"]`),
  the memory tool accepts 1-4 `tags` per save, and the projection persists
  them -- the persona graph's lens, no consolidation pass needed.  AI
  Dreaming (idle-time store consolidation: worker/executor/整理 button)
  was explored and REMOVED -- the persona store stays small through
  write-path discipline (the per-save near-dup funnel + the extractor's
  0-3/0-2 caps + the 50-row snapshot cap), the GitHub dreaming
  implementations (Letta sleep-time-compute, mnemo-cortex, MemOS) all target
  raw-conversation memory accumulation we do not have, and an idle LLM pass
  over a ≤50-row store is over-engineering.  Do not reintroduce it.  The
  Me→记忆 tab is ONE surface, the library view's shape (2026-12; the
  时间线/画像 view switch was explored and removed): the ALWAYS-VISIBLE
  persona graph card above the card list -- a click filters the rows
  in place; tags ride the add/edit form and arrive on model saves.  A
  time-axis card (day buckets, click-to-filter) and a kind-count chip
  row were explored and removed as clutter.  THE TAG-GRAPH LENS IS THE
  PACKAGE'S (`@hezhijie0327/zjdesign` ≥ 0.7.0): `TagGraphCard` (the
  resident collapsible card -- canvas force sim, constellation layout,
  sleep gate, the selected tag's one-hop neighbor panel) + `coTagGraph`
  (the client-side builder over any `{tags}` rows) live in the design
  system, and all three drawer tabs wear it -- 资料 over the server
  aggregation (`graphSnapshot`), 记忆 over the memory rows, 研究 over
  the thread directory's tags (`listThreadTags`, click filters
  `visibleThreads`); the app-local `TagGraphView` was deleted with the
  extraction.

## Client code organization (keep it this way)

Four layers, dependencies point strictly downwards; imports use the `@/`
alias (`tsconfig.paths` + vite `resolve.alias`), never deep relative paths:

- `src/lib/` — foundations: `types.ts` (server contract), `pageData.ts`,
  `searchParams.ts`, `router.tsx`, `i18n/`, `categories.ts`, `cookies.ts`,
  `settings.ts`, `theme.ts`, `format.ts`, `link.ts`, `motion.ts`
  (the old `weekdays.ts` getDay→`weekday_*` table retired 2026-12: its
  last consumers moved on and the catalogs keep the language).
  Never imports from `components/` / `features/` / `pages/`.
- `src/components/` — UI shared across pages (Shell, Link, SearchBox,
  SearchControls, Dropdown, CopyButton, HelpModal, Brand, CategoryIcon,
  ClampReveal, Collapse, CapList, SettingParts, Tape, …).
- `src/features/<domain>/` — cohesive feature modules with colocated views,
  pure logic and hooks: `overlay/` (drawer, panels injected by app.tsx),
  `ai/render/` (the ONE shared AI answer/document surface — the sanctioned
  cross-cutting domain noted above), `results/` (layout.ts detection,
  ResultsView, MixedFlow, CardList, ResultRow, cards/, answers/, image/,
  grids, infobox/debug/suggestions; the AI Overview contract lives in
  `ai/render/aiOverview.ts`).  Pure logic modules belong in
  `lib/` (`calculator.ts`), not under features/.
  PLACEMENT DOCTRINE (ZJBlog DESIGN.md §12): `components/` is cross-page
  ONLY — a component with a single page consumer folds into that page's
  file (the [classic|AI] switch lives INSIDE AskCard — its only renderers
  are the two ask-card hosts); `features/<domain>/` owns
  real domains; lib modules are lowercase topics; named exports only,
  zero `export default`; no barrel files.  Legacy-compat shapes are
  deleted with their era, not carried — no old-name mapping survives a
  rename (old stored threads degrade to the fallback row view).
  SPLIT BY MODIFIABLE UNIT, never by line count: one file = one
  responsibility a change can touch alone — a 400-line file carrying
  three responsibilities splits; a 900-line single-purpose renderer
  stays.  A multi-component family file (the `*Parts.tsx` pattern) is
  legitimate ONLY while its members always change together.  Page-private
  pieces sit in sibling files next to the page (`pages/results/`,
  `pages/preferences/`), not inside the page root.  Names are precise:
  a file/function/variable names its responsibility (`wireNormalizers`,
  `runStream`, `mirrorParts`), never an abbreviation or a word the
  codebase already uses for something else (`cap` meant clamp — the
  capitalise helper is `capitalize`).
- `src/pages/` — thin route composition roots (state + event handlers +
  layout wiring); page-private pieces sit next to the page
  (`preferences/` → PreferencesPage + `usePreferencesForm` + `tabs/`).

- Knowledge drawer list tabs (资料, 研究, 记忆, 模板, 定时任务) paginate
  client-side at a fixed six rows via `lib/paging.ts` (`KNOWLEDGE_PAGE_SIZE`,
  `usePaged` + the package `Pagination` — never `CompactPager`, 1-based
  `page`/`pageCount` mapped from 0-based `usePaged` state; the page clamps
  when the list shrinks and resets on query/filter changes).  Keep any
  new list tab on the same constant/pager (`MePage` reading list too).

Naming: components PascalCase (one primary export per file), hooks
`useXxx.ts`, pure logic camelCase `.ts`, locale catalogs named by their
BCP-47 tag. Export only what other modules need.

## Conventions

- **Commit messages follow Conventional Commits** — `feat:`, `fix:`,
  `chore:`, `docs:` (an optional scope is fine: `feat(zjsearch): …`).
  NEVER copy the upstream SearXNG bracket style (`[feat] …`, `[fix] …`)
  that dominates this repository's history: upstream's convention is not
  ours, and agents inferring the style from `git log` will get it wrong.
  Multi-line messages go through `git commit -F <file>` (backticks in a
  shell-quoted `-m` fire command substitution).  Batch commits and push
  ONCE per unit of work — every push to `zjsearch` rebuilds the image.
- Jinja macros need `with context` imports to see render variables; Jinja macro
  output is Markup (never escaped), and `|tojson` is the only safe way to embed
  dynamic values — hand-built JSON must place `, ` separators **between** items,
  never before a closing brace.
- **Static-root publishing contract**: the served bundle URLs live at the
  static root (`/static/zjsearch.min.js`) because `webapp.custom_url_for`
  only maps filenames that exist in `searx/static/`. `tools/assets.ts`
  closeBundle publishes EVERY root-level `zjsearch*.min.{js,css}` artifact
  plus `assets/` (KaTeX fonts and any other Vite asset) and `chunk/` there.
  There is NO worker artifact any more: the knowledge store moved to the
  server (`searx/zjsearch/knowledge/`, SQLite + zvec), so no WASM/FS
  bundles ship with the frontend. `dist/chunk/` stays: it is a junction
  target on the Windows local flow.
- The streamed search page fails SAFE: a late-chunk serialization error
  (a malformed result field reaching a macro) makes `searx.zjsearch.stream`
  emit a recovery `page_error` payload whose message is SANITIZED (a
  fixed/generic string -- `str(exc)` would publish template paths and
  internal messages to an anonymous client; the client falls back to its
  own generic line when the message is empty) (a leading `</script>` closes a
  script the failure may have left open; the client prefers the LAST
  parseable `#page-data`, see `parseEmbeddedPageData`). Never let a
  streamed response end silently after the shell — the client would hang
  pending forever.
- **`#page-data` payloads are SINGLE-USE** and this is load-bearing for
  SPA searches: `main.tsx` removes the document's `#page-data` when the
  boot payload was consumed directly (not pending), and the router's
  pending-consumer removes every element it has read.  Why: the element
  lives in the ORIGINAL document forever during SPA navigation — when a
  new search's pending boot payload applies, the consumer's "late chunk
  may already sit in the DOM" check would find the STALE element and
  re-apply the OLD page over the fresh navigation.  The symptom (before
  this contract existed) was exactly "SPA search looks broken": a search
  from the homepage flipped the view back to the homepage for the whole
  engine round (results popped in late with no skeleton), a re-search
  from the results page kept showing the previous query's results, and
  back/forward restored mismatched content.  The same router path also
  routes fetched `page_redirect` / `page_error` payloads like the boot
  path does (the boot path always did; `load()` gained it in the same
  fix).
- Theme style light/dark uses the `simple_style` cookie; `black` is OLED black
  (html gets both `dark` and `black` classes). Auto = no cookie + system setting.
  The `dark`/`black` classes are rendered SERVER-SIDE into the `<html>` tag
  (`base.html` reads the preference), so the streamed boot skeleton paints in
  the user's palette with zero JavaScript — optimizers that defer inline
  scripts (e.g. Cloudflare Rocket Loader) must not flash a light skeleton;
  all zjsearch inline scripts carry `data-cfasync="false"` for the same
  reason. The inline head script in `base.html` (also exempted) syncs auto
  mode and live toggles and is mirrored by `applyThemeStyle()` in
  `client/zjsearch/src/lib/theme.ts` — keep both in sync.
- `POST /preferences` form semantics (upstream `Preferences.parse_form`):
  absent booleans are false; absent `category_*` clears the category
  selection; **`engine_<name>__<category>` and `plugin_<id>` are REVERSED —
  a posted key marks that engine/plugin as *disabled***, and every omitted
  key is re-enabled (a save must always post the complete disabled set);
  other absent key/value settings are left unchanged. The preferences UI
  auto-saves (debounced) with these semantics — no save button, and the
  initial mount must NOT post (it would flip engines/plugins).  Saves go
  through `fetchText` (`lib/http.ts`), so a failed POST shows the red
  "save failed" toast instead of a false 「已保存」 (Saved), and the next change
  re-fires the debounced save.
- Results hotkeys (default / vim, see `src/features/hotkeys.ts`) must not fire
  while focus is in text inputs; hash-only changes (`#image-viewer`) are ignored
  by the router's popstate handler.
- The search box autocomplete follows the Google interaction contract
  (SearchBox): ArrowDown/Up walk the suggestions PLUS one extra slot — the
  typed query itself — so navigating past the ends restores what the user
  typed; a selected suggestion is written INTO the input with its untyped
  suffix selected (continued typing replaces it), Enter submits the
  displayed text, Escape restores the typed query and closes. The
  debounced fetch keys on the typed baseline, so navigation never
  re-fetches, and `event.nativeEvent.isComposing` short-circuits the whole
  handler — IME composition (pinyin candidates) owns Enter and the arrows.
  On the NATIVE input the suffix selection rides the input's own
  selection range with a transparent `::selection` background (it sits on
  the input UNCONDITIONALLY — the site's global accent ::selection would
  otherwise paint the fallback path with a tan block).  On the Lexical
  ask surface the same contract rides the editor's one-shot
  `selectTailFrom` import contract (ZJDesign's ExternalSync: the
  programmatic import REPLACES the root — `$convertFromMarkdownString`
  inserts without a clear — and selects the tail), and the combobox keys
  (arrows/Escape/committing Enter) are captured BEFORE Lexical sees them;
  the editor's OnChange echo of the programmatic import must not clear
  the suggestion selection — the host's `onChange` gates on
  `value === query`.  The dropdown itself is surface-gated: the homepage
  hero and the results page's pill keep it, and the AI hero disables it
  (`disableAutocomplete` — an ask is not a keyword query).
  THE THEME'S OWN AUTOCOMPLETE is `GET /zjsearch/suggest?q=…`
  (`searx/zjsearch/suggestions/`): the client asks it FIRST and falls
  back to the stock `/autocompleter` only when it fails (an old python, a
  partial deploy), so the box never goes silent.  The package splits the
  PROVIDER layer (`providers/`: one module per provider family behind the
  row contract `{text, title?, subtitle?, img?}` — Google answers rich
  entities from its `client=gws-wiz` payload via `providers/google.py`
  (`zh`/`zi`/`zs` → title/kind/thumbnail), Brave from its `rich=true`
  suggest shape via `providers/brave.py` (`q`/`name`/`desc`/`img`) and
  Bing from its `ext` fields via `providers/bing.py` (`ext.des`/`ext.t`/
  `ext.im`, the request riding curl_cffi impersonation — a plain client
  gets Bing's 204), Wikipedia from its REST search (`providers/
  wikipedia.py`: page title + description + thumbnail, the wiki host
  picked through the stock backend's locale traits — it SHADOWS the stock
  `wikipedia` backend) and Toutiao from its keyword API
  (`providers/toutiao.py`), Sina (`providers/sina.py`) and Bilibili
  (`providers/bilibili.py`, plain rows); every other stock
  `searx.autocomplete` backend — sogou, baidu, duckduckgo, … — rides
  `providers/classic.py` unchanged) from the
  LOGIC (`service.py`: the `zjsearch.suggestions` block, the ASYNC
  fan-out on a shared provider pool with a `timeout` budget — a slow
  provider is left behind —, the
  case-insensitive dedupe/merge where the richer row wins, the BM25 + RRF
  ranking through `searx/zjsearch/ranking.py` (not configurable: every
  answer rides the same recipe) and the `top` cap; `route.py` is the thin
  HTTP shell).  THE RESPONSE IS A STREAM (`stream=1`, NDJSON): one
  `batch` per provider the moment it answers (the merged rows so far —
  the first paint is the FASTEST provider, not the slowest; a batch whose
  rows all dedupe away is skipped), then the BM25 `ranked` list, then
  `done`.  The client renders the batches progressively and HOLDS them
  back while the keyboard walk is active (the row under the caret must
  not change identity; the hold flushes on the wrap), and a mount with a
  server-provided query spends no fan-out until the box opens.  The plain
  JSON answer stays for non-stream callers; a failed stream falls back to
  the stock `/autocompleter` (plain rows).  The thumbnails are SIGNED
  through `image_proxy` by the service (the raw gstatic host never
  reaches the client while the preference is on; it passes through only
  when the preference is off).
  Config (deployment settings, the AI blocks' shape)::

      zjsearch:
        suggestions:
          providers: [google, duckduckgo]   # any searx autocomplete backend
          top: 10                           # ranked rows returned
          min: 0                            # chars before the providers fire
          # timeout: 1.2                    # fan-out budget (seconds)

  With no `providers` the endpoint answers the user's own `autocomplete`
  preference (the classic single backend, plain rows).  `min` (default 0
  — answer from the first character) REPLACES the stock
  `autocomplete_min` floor for the theme: the server enforces it, and the
  boot script carries the value as the `suggest_min` attribute (a Jinja
  GLOBAL, not a context processor — the streamed shell renders raw
  Jinja), so the client does not fetch below it either.
- THE ASK CARDS ARE `features/ai/engine/AskCard.tsx` (the homepage hero
  — the landing ask; the results page answers with the app bar's query
  pill, the Google shape):
  tape + glass card, `SearchBox variant="bare"` on top, the bottom row
  carrying the [classic|AI] switch, the mode's own control (research
  depth for AI, the options toggle for classic), the attachment picker
  (AI) and the send edge: the SPLIT SendButton only in AI mode (the
  Enter/Shift+Enter picker is meaningful only where the composer has
  newlines), a single accent send pill in classic mode — a single-line
  input has no newline to trade against Enter.  CLASSIC = a single-line native input
  (`plain`): no toolbar, no markdown lifting, no line breaks — the
  toolbar and realtime MD rendering belong to the AI ask only.  AI = the
  Lexical composer (toolbar + realtime markdown, `maxHeight` 12rem
  then internal scroll — a pasted multi-KB research brief stays
  readable).  Enter submits, Shift+Enter is a NEWLINE on the AI surface
  while idle and the PREEMPT-steer lane while a run streams (plain Enter
  = boundary steer), and `isComposing` always short-circuits Enter.  The
  results header is ONE slim strip for both modes: brand + actions,
  riding the family page frame (`.zjs-results-header-row` →
  `--frame-measure`, the package tokens) while the results column keeps
  its 80rem measure (`.zjs-results-main`) — a wider text line is not more
  information.  The classic query pill heads the RESULTS COLUMN (above
  the category tabs, the column's full width — the answers lane and the
  result rows' own measure, so every box shares the left AND right edge)
  and scrolls away with them; the ask-card's focus language (accent border +
  soft ring) stays, the trailing edge carries ONLY the clear X (Google's
  shape — no submit circle; Enter submits), and the [classic|AI] switch
  is RETIRED from the pill:
  the AI hop is the suggestion panel's last row (`{query} - Ask AI` +
  the Option/Alt+Enter hint, `onAskAi`) and the same shortcut on the
  input.  The ask-card keeps its own [classic|AI] switch (the composer
  shape flips with it).
  The pill's AI row is the panel's FIXED footer (the dropdown's scroll
  lives on the list only), and it holds the panel open on its own when a
  query has zero suggestions (the ask-AI affordance is always reachable
  once the box is focused and typed into).
  THE RESULTS COLUMN HAS ONE CONTENT LINE (the Google alignment): the
  result rows' `p-4` sets it — the pill's text (`ps-4`), the category tab
  triggers, the filter triggers, the meta row (DebugPanels, `ps-4`) and
  the related-searches row (SuggestionsBox, `ps-4`) all put their ink on
  that line, and the answer cards' accent frame hugs its inner surface
  panel (`.zjs-answer-lane`'s `padding-inline: 0` override in
  behaviors.css) so the answer text lands on it too instead of one
  padding deeper.  Boxes keep the column edge; only the ink shares the
  line — a new row/panel in the column must carry the same 1rem inset.
  The results-page pill keeps the homepage's autocomplete contract (the
  dropdown opens under the pill, over the tabs — the Google shape).  From `sm` up the strip is sticky; below `sm`
  it scrolls away with the page (a sticky strip eats a phone's results;
  the AI strip stays sticky at every width).  The ask-AI row (or the
  Option/Alt+Enter shortcut) hops the query into the takeover at the
  balanced depth (the pill stays the single-line shape).  The takeover's
  composer lives in its run column, not the strip.
  The run TITLE answers the same
  long-prompt problem on the display side: `AiSearchRunSection` clamps
  it through ClampReveal at `RUN_TITLE_PREVIEW_PX` (113px = three lines
  of text-3xl/leading-tight) behind the expand chip, mirrored by the
  boot ghost's `line-clamp-3` and the skeleton's `.zjs-boot-ai-title`
  `-webkit-line-clamp: 3` so the three-way swap never shifts;
  `pageTitle` (router.tsx) caps the tab title at the first line / 80
  chars.
- Bangs: category bangs (`!movies`), engine bangs (`!imdb`, one per engine
  `shortcut`) and external DDG bangs (`!!w`, redirect off-site — the SPA
  fetch fails cross-origin and falls back to a full page load, which is the
  desired behaviour).  Engine bangs run with selected category `"none"`, so
  `detectResultsLayout()` (the package `./results`) derives the
  presentation category from the results' common category (bangCategory) —
  that is how `!imdb` lands on the movies PosterGrid.  Movies =
  tmdb/imdb/moviepilot/rottentomatoes/senscritique; tmdb is disabled
  upstream, dev-settings.yml enables it.  Dictionary bangs (`!dictionaries`
  / `!define`) render DictionaryCard word entries; wordnik definitions
  additionally arrive as a translations answer.
- POST method preference (`globals.method === "POST"`): the app drops SPA
  navigation entirely and mirrors the upstream form flow — searches are real
  hidden-form POST submissions (`router.search()`), other links become
  native `location.assign`, and infinite-scroll page fetches POST the
  params in the body (via `fetchSearchPage` in `src/lib/searchParams.ts`).
  Reason: the POST results URL is
  a query-less `/search`, so no SPA popstate could ever restore a search
  page from it; the browser's own history + bfcache takes over.  The
  sidebar Search-URL box (POST only) shows the shareable URL rebuilt from
  the page payload via `buildSearchUrl`.
- Respect `prefers-reduced-motion`: the `styles/behaviors.css` guard covers CSS
  transitions/animations, but it cannot reach JS-initiated scrolling — and
  native `behavior: "smooth"` is NOT a safe primitive anyway: webviews built
  with smooth scrolling disabled (embedded browsers, some in-app engines)
  SILENTLY DROP every smooth scroll (`scrollTo`, `scrollIntoView`, CSS
  `scroll-behavior` alike no-op — the scroll never happens at all; this
  broke citation jumps, hotkeys and BackToTop in the ZCode in-app browser).
  Every programmatic scroll goes through `animateScroll` /
  `scrollIntoViewAnimated` (`the package motion`), which tween instant
  scrolls per frame (works everywhere, one easing/duration across browsers,
  cancels on user wheel/touch/key input, instant under reduced motion).
  Never call `scrollIntoView`/`scrollTo` with `behavior: "smooth"` in theme
  code (the module also exports `reducedMotion()` for durations).
  RTL uses Tailwind logical properties (`ps-`, `me-`, `start-`, `end-`)
  against a single stylesheet; `translate-x` is NOT logical — pair it with
  the `rtl:` variant when direction matters (see the Switch knob).
- Text/ink tiers are contrast-audited: every ink token must keep ≥4.5:1
  against every surface it sits on in its palette (worst case is usually
  `surface-2`); do not lighten `ink-3` or use `accent-strong` as text on
  light surfaces (it is a fill/border accent, light-mode text accent is
  `accent` — `#8c6800`, AA for the 12-13px chips it colours). Text on an
  `accent-strong` fill is ALWAYS `accent-contrast`, including the
  hover states of dark media chips (`hover:bg-accent-strong
  hover:text-accent-contrast`) — `hover:text-ink` breaks in dark/black.
- Modal dialogs (overlay drawer, image lightbox, help modal) mount through
  `useDialogFocus` (`the package `hooks/useDialogFocus``): focus moves to the element
  marked `data-dialog-close` on open, Tab is trapped inside, focus returns
  to the trigger on close. A dialog rendered by an always-mounted provider
  (the overlay drawer) must pass its open flag as the hook's `active`
  argument — the ref alone never re-runs the effect. Escape stays with each
  dialog's own handler.
- All HTTP calls go through `lib/http.ts` (`fetchText`/`fetchJson` with the
  uniform `HTTP <status>` error); don't hand-roll `resp.ok` guards.
  Recurring Tailwind mega-strings live as constants in `lib/styles.ts`
  (`SCROLLBAR_NONE`, `META_ROW`, `CHIP`, `ICON_BTN`) — import,
  don't re-type. One-shot floating feedback (copy/save confirmations) goes
  through the package `toast()` (tone: accent/ok/danger) — never
  render such confirmations in flow (layout shift); from React use
  `useCopyToast()` (`lib/clipboard.ts`) which pairs the clipboard write with
  the green 「已复制」 (Copied) toast.
- Jinja inline-`if` output is AUTOESCAPED: `{{ ' class="centered"' if cond }}`
  emitted `class=&#34;centered&#34;` (a broken literal-quote class token that
  silently disabled centered alignment). Conditional HTML fragments in
  templates must use `{% if %}` blocks, never inline-`if` string literals.
- Plain-str python functions interpolated inside the data macros are AUTOESCAPED (macros.html is a .html template) — `image_proxify(url)` emitted `&amp;h=` into the JSON page-data, nothing decodes that back, and EVERY proxied image 400'd (`amp;h` is not the signature param). Macro calls themselves are immune (their output is Markup) and `X|tojson` filters the raw value before any escaping — the dangerous shape is a bare `{{ plain_str_fn() }}` inside a macro. Anything URL-shaped or structured that enters the JSON payload from a plain-str function needs `|safe` (tojson handles the script-tag escaping; `noscript.html` / `opensearch_response_rss.xml` are genuine HTML/XML contexts where autoescaping stays correct).
- Text result cards (`TextResultCard`) hug their natural content height
  (NO `min-h-[14rem]` floor — compact like the `资料` knowledge rows so short
  snippets leave no dead gap before the footer, `p-3`):
  meta info (plus Product price) rides ONE single-line horizontal swipe
  row (`META_ROW_SWIPE` with `·` separators), and the secondary chip row
  (Paper PDF/HTML/DOI/tags, package links/tags, metadata `Tag size="xs"`,
  media download, torrent file) renders as its OWN FoldedChips row above
  the engines row — it folds its overflow behind `+N` (never clips or
  scrolls sideways). The card itself never hides content behind a
  show-more: `查看更多` belongs to `Snippet` (the 2-line clamp) only.
  Card thumbnails/previews are vertically centered (`items-center`).
  Result rows are separated by 12px (`space-y-3` / `gap-3`; boot skeleton
  `.zjs-boot-cards` gap 0.75rem). `ResultSkeleton` and the server boot
  skeleton (`.zjs-boot-card` natural height, `padding: 0.75rem`, engines
  pill `margin-top: 6px`, `skeleton.html`) mirror the same compact
  rhythm. Text cards pass `Snippet` default `clampLines=2` with
  `reserveSpace={false}` — never a forced 3–4 line `min-height` and never
  a reserved empty toggle slot.  `Snippet` (ClampReveal) renders
  the 2-line clamp with the ellipsis, gates the expand toggle AND its row on ACTUAL
  overflow (`reserveSpace={false}`, measured, re-checked on reflow), and animates the height
  (max-height pin -> ease -> cap lifted / re-clamped at the end,
  ClampReveal mechanics); the toggle is ONE in-flow row BELOW the preview,
  expand and collapse on the SAME left-aligned seat (ClampReveal's
  language — the old floating end-of-line seat read as a different
  control from the collapse toggle).  Grid tiles follow the same rule at
  tile scale: ONE media aspect per family (images crop to 7:5 — the mixed
  strip's 10.5rem cell and the full image page share the ratio), the title
  takes its 2-line slot, the meta row its `min-h-5`, and every OPTIONAL
  content row is a reserved slot (poster synopsis, product price and
  shipping box, package link row, app blurb) so a row's cells all share
  one height — single-category pages and the mixed strips render the same
  collections, so a size rule lives in the collection, never in the strip.
  All text cards share the
  margin language `mt-1` (title, meta) / `mt-1.5` (snippet, tags) /
  `mt-2` (engines row); PackageCard follows it too — version/license
  live in the meta row, no redundant package_name, secondary links fold
  into the engines row as muted chips (`EnginesLine`'s `leading` slot).
- The empty `searx/templates/<name>/` directory alone registers a theme in the
  UI — never leave a half-created theme dir behind.
- Stacking contexts: entrance animations (`animate-fade-up`, fill-mode `both`)
  leave a residual `transform` on their wrapper, which makes every animated
  sibling a stacking context — a `z-30` dropdown inside one of them loses
  against DOM-later siblings (this once let the category tabs and the hotkeys
  hint paint over the homepage autocomplete). Wrappers that contain an overlay
  (autocomplete dropdown, menus) need an explicit raised level such as
  `relative z-10`.
- Async results must not outlive their query: every fetch that outlives a
  render cycle captures `href` at start and bails in `.then`/`.catch` when
  the router moved on (the infinite-scroll pager once pasted query-A page 2
  into query B's cleared list). Map boot-up checks a `cancelled` flag after
  every `await` (a close during `import("ol/…")` leaked an undisposed map).
- Lists whose entries swap wholesale between queries (answers, infoboxes)
  key by CONTENT identity (`answerKey` in Answers.tsx, `infobox.title`) —
  index keys let stateful children inherit a previous query's state (a
  weather card kept its expanded-sources state across a new search).
- Empty/final states share one composition language — icon in an
  `accent-soft` disc (`size-14` + `size-7` glyph), heading, one muted
  line, ONE action (`NoResults`, the 404 screen). No bare-text
  bullet lists, no dead instructions (a 「use the previous-page button」
  sentence became a real pill). Both sit on the FAMILY PAPER GROUND
  (DESIGN.md §7, the ZJBlog signature): a torn-edge `.paper-note`
  (`styles/paper.css`) pinned by two `Tape` corners — the tape is a
  SIBLING of the clipped note (a child would be cut by the torn edge),
  the micro-tilt rides the wrapper and is fixed, never random; the
  action is a `PAPER_STRIP` (`styles.ts` + the same paper.css).
- The image lightbox zoom is keyboard-reachable: `+`/`-` step the wheel
  zoom (same 0.5×–5× window), `0` resets; the percentage readout joins the
  top-bar meta row while zoomed. The top bar hosts the image details
  (resolution / type / filesize / source / format links) as a permanent
  inline row that wraps on narrow viewports — same data at every width, no
  toggle, no breakpoint; keep that symmetry.
- Stock charts share one projection (`makeScale` in Stock.tsx): overlays
  (prev-close dashed line, crosshair, hover dot, price tag) and the SVG
  polylines must agree on the vertical mapping — extra values (previous
  close) join the domain so reference lines never disagree with the line
  they reference.

## Debugging notes (theme QA)

- A page that "stopped updating" in an occluded/backgrounded pane may be
  perfectly healthy: the browser throttles the tab's timers (the run's
  已调研 (researched) clock freezes), the keepalive WORKER keeps holding the server
  run, and the visibility-attach replays the missed tail on return.
  Trust the DOM truth and the run host, not the frozen paint.  THE
  CLIENT-SIDE RECOVERY LADDER (2026-10-13, `runStream.ts`'s consumer —
  -- all lanes share one fold against the hook-level seq watermark): the
  stream WATCHDOG aborts a silent stream and reattaches — the ceiling
  (170s) sits ABOVE every server-side quiet bound (loop 135s/125s,
  synthesizer 150s) so a healthy run never trips it, the idle clock ARMS
  AT THE ATTACH'S RESPONSE-HEADER TIME (2026-12: the admission answers
  202 at once and hands over the run key, but the attach's headers wait
  for the run's first proof -- the store recall, the attachment
  conversion and the model's first token can legally sit minutes silent;
  the server's own prime deadline is 300s; aborting before the headers
  would kill a healthy run, leaving no reattach
  path at all), a FRESH keepalive
  beat is the half-open verdict (the beat opens a NEW connection: it
  succeeding while the stream sits silent proves only the stream's TCP
  path died), the watchdog stands down during an open wait_user window
  (the mirror frame's `wait_left`) UNDER A 10-MINUTE CAP (a half-open
  socket inside the window can never deliver the retiring frame — the
  stand-down would last forever; past the cap the reattach ladder
  proves the run), and without beat verdicts (worker
  refused) only the 300s fallback applies.  The REATTACH LADDER covers
  the host's whole detach grace (~5min, 404 breaks immediately) — a
  blip recovers IN PLACE instead of settling locally while the server
  is still writing.  The failed box's 继续 (Continue) ATTACH-PROBES FIRST
  (`client.reattach` fold: failure marks revert, stage spine STAYS —
  no phase events re-fire on an attach): the handle replays its buffer
  and the run finishes in place (a mid-write death completes the very
  report it was writing); only a 404 (server restart, swept TTL) or a
  failed probe falls through to the ctx-replay restart.  THE RUN-TO-
  COMPLETION DEFAULT + THE JOURNAL (2026-10-14): EVERY research run
  registers its host handle as `linger` — the detach grace NEVER wraps
  a run (a closed tab means "collect later", not "wrap up"; the
  stall/runaway guards still bound it, and only the explicit stop/收尾 (wrap up)
  directives end it early).  EVERY research run also journals:
  `RunHandle.publish` shadows each slimmed replay line into a local
  SQLite table (`searx/zjsearch/ai/runtime/journal.py`,
  `%TEMP%/sxng_zjs_run_journal.db`, 72h TTL + a newest-512-runs rank
  sweep) — the durable answer to "the run settled while nobody was
  attached", serving windows the in-memory buffers cannot (past the 1h
  terminal TTL, across process restarts).  The journal writes through a
  WRITER THREAD (2026-12): `append` only queues the line, one
  `executemany` transaction per drain, the hourly sweep runs on the same
  thread and `tail`/`drop` flush first — the driver's publish path no
  longer pays a commit per wire line.  TEXT DELTAS never reach the
  journal (`host.EPHEMERAL`, the durable boundary): a run's rows are its
  structure through the settle, the row cap counts the rows committed
  per run (the wire `seq` is no longer the row ordinal), and `drop` and
  the sweep free a run's count with its rows.  THE REBUILD MOVES GENERATION
  (live-500 lesson, same day): a schema bump's stale file is not merely
  deleted and reopened at the same path — SQLiteAppl's connections are
  THREAD-LOCAL caches keyed by db url, so the probe that raised the
  version mismatch leaves every touched thread a live session on the
  ORPHANED inode, and a same-path rebuild answers through exactly such
  a session (stale properties re-read, `init`'s set-before-verify flag
  poisoned, `no such table: run_index` 500s for the process's whole
  life).  `_open_or_rebuild` therefore reopens at a `.N`-suffixed
  generation path, forcing every thread to reconnect to the fresh file
  (its first connect creates the full schema), and every journal
  consumer FAILS OPEN — the submission route's `index_run` only degrades
  the reload matcher, the replay route answers 404 — a broken shadow
  must never 500 the run itself.  `POST
  /api/v1/runs/<run_key>/journal {tk, after_seq}` replays the stored
  lines as NDJSON (the settle rides inside).  THE RELOAD RECOVERY:
  `resume()` detects an unfinished last run, and — the run key is
  persisted out-of-log (kind `runhost`) and the evt rows now KEEP the
  wire `seq` (the dedup watermark) — probes the live host first
  (attach), falls through to the journal on 404, and only then accepts
  the interrupted state; pre-2026-10 rows (seq stripped) and awaiting
  runs (the clarify card never survives a reload) are excluded.  Two jam
  FEEDERS were removed from the theme itself (2026-10-13): the tag
  graph's force loop now SLEEPS at equilibrium (wake on pointer/wheel/
  resize/visibility; parks on document.hidden) instead of stepping +
  redrawing at ~35fps forever, and the task card's animate-ping runs
  only while the run streams -- a settled page must carry ZERO
  perpetual animations (occluded webviews' compositors starve on them;
  `document.getAnimations()` is the audit, a held one-shot fill-mode
  entrance fade is fine, a looping keyframe is not).

- After `make themes.zjsearch` the browser answers conditional requests
  with a cached asset for up to 30 s (WhiteNoise) and may keep executing
  the stale bundle — wait the 30 s out or reload twice before concluding a
  change "didn't work". Template edits additionally need an instance
  restart (Jinja caches compiled templates).  THE IMMUTABLE CARVE-OUT:
  the content-hashed static assets get `max-age=31536000, immutable` from
  `searx/zjsearch/static_cache.py` — a WSGI wrapper around the WhiteNoise
  chain installed through the theme hook (webapp.py itself stays
  untouched, upstream-conflict-free); a rebuild changes their URL, so
  staleness can never apply to them.  The 30 s rule concerns the hashless
  entry bundles (`zjsearch.min.js/css`, `chunk/zjs-results.min.js` — its
  stable name is the streamed results shell's pre-warm URL, which is
  exactly why `chunk/` can never blanket-immutable) and the unhashed
  fonts.
- A CSS transition FROZEN at its start value (computed
  `grid-template-rows: 0px` while the inline style says `1fr`, a
  `CSSTransition` stuck `playState: "running"`) is the JAM, not a theme
  bug: the occluded/jammed pane never renders the transition's first
  frame.  Trust the DOM truth (`aria-expanded`, the inline style, the
  content being present) — Collapse's 120 ms timeout fallback has
  already committed the end state; only the paint is missing.  Close and
  reopen the pane and re-measure (a jammed probe validates this before
  any "broken animation" conclusion).
- In-app-browser screenshots can serve a STALE compositor frame: a page
  whose DOM says "visible, opacity 1" may still capture blank right after
  load/animation. Nudge the compositor (`scrollBy(0, 1)`) and wait before
  capturing, and when captures start timing out repeatedly the backend is
  jammed — close and reopen the tab, don't retry into the jam.
- To find a phantom "still loading" state, ask the page, not the eye:
  `document.getAnimations().filter(a => a.playState === "running")` names
  the exact spinner still running (this caught the infinite-scroll
  sentinel spinning while idle). Conversely, a permanently-running CSS
  animation can also stall screenshot pipelines that wait for paint idle.
- The in-app browser can FREEZE its rendering pipeline while the page's JS
  keeps running: `requestAnimationFrame` never fires, transitions don't
  run (they snap), timers clamp to ~1s, screenshots serve stale frames.
  Symptoms look exactly like product bugs — rAF-driven animations "missing"
  (the user-reported 「0 结果消息无动画」 (zero-results message has no animation) was this), Collapse panels stuck at
  0fr, mid-transition screenshots. Probe before concluding:
  `await new Promise(r => requestAnimationFrame(r))` with a 1.5s timeout —
  if rAF loses, recover with a fresh tab and re-measure; measurements taken
  inside a jam are void (this audit's first transition test "proved" a
  healthy animation broken).
- A search page stuck on the static boot skeleton (React never mounted,
  no reload loop) means the results chunk's dynamic import never settled —
  check `performance.getEntriesByType("resource")` for a 404 on a
  `zjsearch*.min.css` / chunk asset (see the static-root publishing
  contract above) BEFORE touching animation code. A visible-but-stuck
  toggle/panel after mount is a different bug class.
- A rebuild while an instance is RUNNING can serve the new chunk
  TRUNCATED at the old file's byte length (the static handler caches the
  size at boot — byte-verified: the served zjs-results.min.js was the new
  build minus its trailing bytes). The module parse fails, boot dies with
  `#page-data` unconsumed and NO 404 in the resource table. `curl` the
  chunk and `cmp` it against disk; if they differ, RESTART the instance —
  the restart-after-rebuild rule is not Windows-only.
- THE PRINT-JAM SIGNATURE (2026-10-14, live-diagnosed in the ZCode
  in-app browser): `window.print()` is a SYNCHRONOUS API — it blocks the
  calling renderer until the dialog is dismissed, and the print
  contract's flow (paper mounts → print() rides right after) is
  human-centric by design. In an automation/unattended webview nobody dismisses
  the dialog, so the tab freezes forever.  The knowledge store no
  longer lives in the browser (server-side SQLite + zvec), so the old
  PGlite election-lock cascade is gone; the renderer freeze itself
  remains. Recovery: kill the orphaned renderer — close/reopen the whole
  browser pane (a tab.close() cannot finish: the blocked main thread
  never runs its unload). `navigator.locks.request(name, {steal: true})`
  from a live tab only flips leadership between workers; the orphan's
  worker re-wins. Verify the store with the
  `window.__zjsKnowledge.pgQuery` probe (localhost only) —
  `Promise.race` it against a timeout to see 「lock-wait」 without
  hanging the probe channel.  THE BLAST RADIUS IS NOW BOUNDED
  (lib/pg.ts's boot budget, same day): the REAL boot races a 25s
  ceiling (the worker lane keeps its own 10s race) and a budget loss —
  or any boot failure — DEGRADES the session to an in-memory store
  (`pgIsDegraded()` / `__zjsKnowledge.degraded()`, loud console warn,
  schema included) instead of wedging every page forever; a failed boot
  also no longer memoizes its rejection (the next store call retries
  the real boot).  The degraded session is sticky per page — reload
  after the orphan dies to get the real store back.

- THE WINDOWS TEST INSTANCE + LIVE AI-ROUTE TESTING (2026-10-16, the
  absorption-batch session's environment recipes -- the fallback when
  WSL is unavailable is a NATIVE WINDOWS venv, and the setup has four
  non-obvious steps).  (1) `python -m venv local/py3-win`
  (git-ignored) + `pip install -i
  https://mirrors.cernet.edu.cn/pypi/web/simple -r requirements.txt`
  -- granian is NOT in requirements.txt, add `-r
  requirements-server.txt`.  (2) upstream `searx/valkeydb.py` imports
  `pwd` at module level (a unix-only stdlib module), so
  `import searx.webapp` dies on Windows: drop a tiny stub `pwd.py`
  into `local/py3-win/Lib/site-packages` (attributes raise if ever
  touched) -- zero repo footprint, rebase-safe, and safe because the
  valkey path is only reached with a redis.url unix socket that no
  test deployment sets.  (3) granian MUST boot with `--interface
  wsgi` -- its default RSGI scope has no `.get`, so
  `searx/zjsearch/static_cache.py`'s WSGI wrapper crashes EVERY
  request with `AttributeError: 'RSGIHTTPScope' object has no
  attribute 'get'`: `SEARXNG_SETTINGS_PATH=$PWD/client/zjsearch/
  prod-settings.yml SEARXNG_SECRET=... local/py3-win/Scripts/granian
  --interface wsgi --host 127.0.0.1 --port 8888 searx.webapp:app`.
  (3b) THE STALE-WORKER TRAP (2026-12, the cache-rate debugging
  session's costliest hour): killing the granian MAIN process does NOT
  kill its worker -- the worker is a SEPARATE `Python314\python.exe -c
  "from multiprocessing.spawn import spawn_main..."` process that
  KEEPS LISTENING on the port and keeps serving the code it loaded at
  its own start.  Every `taskkill` of the visible PID, every code
  change + restart, every "the fix didn't work" conclusion was the OLD
  worker answering.  Verify code freshness via process COMMAND LINES
  (`Get-CimInstance Win32_Process -Filter "Name='python.exe'"` -- kill
  BOTH the `py3-win\Scripts\python.exe` parent AND every
  `spawn_main` child), or netstat's LISTENING PID before trusting any
  before/after measurement.  A bare python script driving `searx
  .webapp` in-process (test_client, waitress) silently exits when
  SEARXNG_SETTINGS_PATH is missing -- `webapp.init()` sees the default
  settings' `ultrasecretkey` and `sys.exit(1)`s, the traceback drowned
  in a piped tail.
  (4) THE SILENT 403 RECIPE: a POST to the AI routes that 403s with
  no app log is almost always the HMAC token gate seeing NO tk --
  `curl -d` with inline Chinese from Git Bash sends mojibake,
  `get_json(silent=True)` returns None, `payload.get("tk")` comes
  back empty; test POSTs from a python client (urllib) or a body
  file.  The `ERROR:searx.botdetection: X-Forwarded-For nor
  X-Real-IP...` line is just ProxyFix (webapp.py) logging once --
  harmless, not the limiter (prod-settings runs `limiter: false`).
  The token rides the homepage page-data (`"tk": "ts.sig"`), a pure
  timestamp HMAC with an hour TTL.  To split app-layer from
  transport-layer in one step: POST the route through
  `app.test_client()` in-process -- a 200 with NDJSON means the app
  is fine, look at the server layer.  OBSERVING A LIVE RUN over the
  wire needs no browser: POST
  `/api/v1/runs {tk, q, lang, mode}` and read the NDJSON --
  `settle`'s `halt_reason`, the `ctx` snapshots (grep for
  `<mcp_servers>`), the `call` settlements' `n` (zero-result
  behavior).  THE WSL VENV TRAP (same session, learned the hard
  way): `./manage webapp.run` on a `local/py3` whose
  `requirements.sha256` is missing WIPES the venv and then dies
  (`python3.14-venv`/ensurepip absent, sudo needed); recover without
  sudo via `python3 -m venv --without-pip local/py3` +
  `get-pip.py` (bootstrap.pypa.io, pass `-i` the CERNET mirror).
  TWO TOOLING NOTES from the same session: pure lib-module smoke
  tests need NO test infra (the no-vitest rule stands) --
  `client/zjsearch/node_modules/.bin/rolldown src/lib/x.ts --format
  esm --file <tmp>/x.mjs` then `node -e "import('<tmp>/x.mjs')"`
  (rolldown ships with vite); and the GIT BASH HEREDOC GOTCHA that
  corrupted generated files twice -- backslash sequences inside
  heredoc bodies get mangled through the harness (a newline-escape
  literal arrives as a real newline) and backticks inside a
  double-quoted `git commit -m` fire command substitution, so write
  generated files with a python script and pass multi-line/backtick
  commit messages via `git commit -F file`.

## zjsearch UI design system

A consistent control/typography language is enforced across all pages —
reuse these tokens instead of inventing sizes. The string catalog lives in
`client/zjsearch/src/lib/i18n/`; strings are looked up by key with
`t("key")`.

Type scale — one size per text role (synced to ZJBlog DESIGN.md §4, the
2026-10 sitewide ladder audit):

- 12px `text-xs`: meta/captions — engine chips, pretty URLs, answers meta,
  mono chrome (URL preview, license `<pre>`, document overlays), footer.
  THE INFORMATION FLOOR: everything carrying text sits ≥12px; the only
  sub-12 exemptions are `aria-hidden` decorations and the SVG chart
  labels (see below).
- 13px `text-[13px]`: interactive controls & compact descriptions — category
  tabs, dropdown triggers AND option rows, pills, suggestions (autocomplete
  and results-strip alike), help dialog copy, preference section tabs,
  pagination. If it clicks, it is 13px — EXCEPT the torn-strip ACTION
  buttons: `PAPER_STRIP` is `text-sm` (the §5 family fragment merged
  button text into text-sm on the blog side; same name, same semantics).
- 14px `text-sm`: body text (card snippets — capped so widescreen list lines
  stay readable: side-thumbnail cards cap the whole text block at `max-w-2xl`
  and pin the thumbnail to the row end with `ms-auto`; a row WITHOUT a
  thumbnail drops the cap — the image slot folds back into the text block,
  an empty reserved slot reads as a layout bug; text-only cards cap
  the snippet itself at `max-w-prose`), infobox abstract, settings row
  titles.
- 16px `text-base`: result titles (list/news/product/video grids all share
  the `Title`/h3 token) and ALL search inputs (hero included).
- **The FLUID long-form reading scale** (DESIGN.md §4 — 中文衬线长文 (Chinese serif long-form), the
  2026-10 family revision of the blog's `.prose` prescription): the root
  classes `.zjs-prose` / `.prose-basic` carry
  `clamp(1rem, 0.97rem + 0.14vw, 1.0625rem)` at leading 1.8 — **16px @320
  viewport → capped 17px @≥1067** (a flat 17px runs heavy on phones;
  continuous scaling replaces breakpoint jumps).  Every AI editorial
  content root rides it — thread answers, the report document, the
  knowledge inspector's stored answers, the info/about pages — while the
  AI Overview rides `.zjs-prose-overview`, the SAME recipe on the
  results column's body tier: the 17px band scaled by 14/17
  (`clamp(0.8235rem, 0.7988rem + 0.1153vw, 0.875rem)`), so the two
  roots keep their desktop ratio at every width (the tier RELATIONSHIP
  is the invariant, not the 14px number).
  The MD element recipe rides em of this root: headings follow the blog's
  six-step chain (desktop-cap measured 34/25.5/21.3/19.1/17/14.9 — h1 2em
  extrabold, h2 1.5em, h3 1.25em, h4 1.125em, h5 1em w600, h6 0.875em
  w600), tables/inline code/pre sit at 0.875em — all proportional to the
  root, hierarchy never moves.  Absolute px notes do NOT follow (the
  postmark's internal mono, chart labels).  Paper pins the root at the
  desktop cap (print.css — a print vw is the page box, an accidental
  size).
- 20px `text-xl`: infobox title (serif — the family editorial track applied to
  the one knowledge heading); 24px `text-2xl`: page headings; section
  headings in between are `text-base`/`text-lg` `font-semibold`. The
  knowledge thread-directory rows take the blog's LIST-READING prescription
  (`text-xl sm:text-2xl` serif titles — the PostList row language at full
  size); kind/search filtered rows stay on the archive tier (`text-base`).
- Brand marks: hero `text-6xl/7xl font-black`, header/results wordmark
  `text-xl sm:text-2xl font-semibold` (responsive — mobile drops a tier
  for nav-bar density, §4 品牌字标 (brand wordmark)), both `font-serif` (registered
  DESIGN.md §4 variant: result titles and UI section headings stay sans
  for scan density). The wordmark period is a geometric gold dot
  (`bg-accent-strong` fill, `size-[0.25em]` so it scales with the
  responsive mark, aria-hidden — echoes the favicon's brand period, §2.2)
  — INERT on every surface including the hero (the hover-reveal "Powered
  by SearXNG" flourish was removed as noise; About lives in the header
  actions).
- Responsive principle (§4): body and meta sizes are CONSTANT across
  breakpoints (never smaller on mobile); display headings up-step one tier
  at `sm:`; the wordmark is the one REVERSE case (drops a tier on mobile).
- Thumbnail corner badges / floating overlay chips: 12px `font-medium`
  (`text-xs`, same floor as every meta caption).  The 2026-10 size audit
  folded the old 11px badge tier into `text-xs` — ~40 meta captions had
  drifted to 11px across the run rail, tiles and charts, and one 12px
  floor beats a scattered exception tier (badges stay distinct via
  ground/position/weight, not 1px of size).  The remaining sub-12px text:
  the SVG chart labels (weather/stock, 10–11px, drawn to the chart's
  scale) and the report postmark's internal mono (10/8px, blog-matched).
  "If it clicks, it is 13px" has NO sub-12 exceptions left: the results
  meta toggles and `EnginesLine` chips keep their sanctioned 12px with
  the 24px `min-h-6` box, everything else interactive grew to 13px.
- Answer values are tiered: `text-4xl` calculate/stat heroes, `text-xl`
  time/translation heroes, `text-sm font-mono` copyable values (hash/ip) —
  always with `break-all` on unbreakable payloads.

Weights: `font-extrabold` brand only, `font-semibold` headings,
`font-medium` emphasis/selected states; body stays regular.

i18n CASING LADDER (judged BY ROLE, never uniformly): interactive
controls (buttons, toggles, segment options) are Capitalized in en;
meta/status vocabulary (statuses, relations, counts, gerund running…
states) is deliberately lowercase sentence-fragments; body TITLE lines
are sentences.  zh punctuation is full-width (，。：；？！), ellipsis
is `…` (never `...`), the interpunct separator is `·` everywhere.
Key parity + placeholder parity between en.ts and zh-CN.ts are exact
(a scripted sweep is the audit — the two catalogs carry the same key set
with zero mismatches; the count is deliberately not pinned here, it moves
with every key that lands).

THINK vs CONTENT (the AI timeline's one visual rule): machine-produced
material — reasoning streams, web_reader reading panes, MCP payloads,
raw-args debug — sits on the boxed machine-voice ground (`READ_PANE` /
`HOVER_CHIP` in `lib/styles.ts`: surface-2/50 rounded, 12px ink-3/ink-2);
the ANSWER sits on the plain ground in the family EDITORIAL voice (the
§4 fluid long-form scale, the ZJBlog prose rhythm — `MD` in
the package markdown pipeline is the one
shared element recipe, consumed by `MarkdownAnswer`, the report
`DocumentView` and the knowledge `InspectorMarkdown`; amber quote bars,
hairline tables, accent inline code).  A web_reader row
folds to ONE LINE like a search row — the reading pane (scroll-capped in
`CallContent`) opens on click beside the debug panes; an always-open pane
shoved the whole timeline around (reversed doctrine: the fold came back).
EVERY tool row splits RENDERED result from DEBUG material: the chevron
reveals the rendered result (result cards / reading pane / plan items /
ask spec / recorded facts), the BUG chip beside it reveals the debug
panes (raw arguments + the model's receipt — the timing lives ON the row
in a fixed-width column so all rows align); every fold plays through
`Collapse`, and the rail's cap-and-expand lists reveal their older tail
inside one too (the 展开更多/收起 reveal is a height animation, not a swap).
In-card action ghosts are the 28px/14px `CHIP_BTN` tier (`ICON_BTN`'s
36px stays chrome-level); hover-revealed corner chips must ALSO reveal
on `focus-within` (keyboard users tab to invisible controls otherwise).
Every modal carries the full dialog contract (`useDialogFocus` +
`aria-modal` + Escape semantics + a fading scrim) — the clarify card
blocks the run and learned this the hard way.

Motion & disclosure:

- JS-toggled collapse/expand goes through `components/Collapse.tsx`
  (grid-template-rows 0fr→1fr transition, smooth in both directions,
  reduced-motion handled by the global guard). Folded content is
  `inert` + `aria-hidden`. Pass `unmountAfterHide` when folded children
  must not stay alive (iframes keep playing, hotkey targets poll the DOM —
  media embeds and category blocks unmount; the cheap meta strips stay
  mounted). An AUTO-OPENED disclosure (the zero-results engines panel)
  passes `animateOnMount` so the reveal PLAYS — without it an initially-
  open Collapse paints at 1fr and pops in fully expanded (the user reads
  this as "no animation"). Apply the spacing margin CONDITIONALLY on the
  Collapse wrapper
  (`open ? "mt-2" : ""`) — a static margin under a folded panel reads as a
  stray gap. Triggers keep `aria-expanded` + the rotating chevron. The
  open path mounts at 0fr and expands on the next frames with a 120 ms
  timeout FALLBACK — a starved rAF (occluded tab, jammed compositor)
  must never leave a panel at 0fr forever. Native
  `<details>` disclosures get the same height animation via the
  `::details-content` progressive enhancement in `styles/behaviors.css` (unsupported
  browsers keep the chevron rotation alone).
- Every interactive element has a complete hover/press transition — when
  adding a chip/pill, take the shared constants (below) instead of
  hand-rolling, or the transition language drifts (this exact drift was
  audited and fixed once across Weather/MapCard/PaperCard).
- Global state flips must not snap: the theme color tokens are registered
  `@property <color>` custom properties with one transition on `<html>` —
  a `.dark`/`.black` flip cross-fades the whole palette through the
  variables themselves. Do NOT add per-element / universal-selector
  transitions for global toggles: the per-frame full-document recalc
  stutters in patches on heavy pages (tried, removed). During a real
  palette flip `applyThemeStyle` also opens the ~350ms
  `html.zjs-palette-anim` stand-down window — elements with their own
  `transition-colors` (chips, pills, switches) would otherwise chase the
  interpolating tokens on their private 150ms timer and visibly lag the
  page, so their transitions stand down while it runs. Browsers without
  `@property` snap instantly; the reduced-motion guard collapses both.
  Keep new global toggles in this language.
- Content appears with a fade, never pops: lazy thumbnails/images fade in
  on load (`TileThumb` / `Thumb` carry the opacity toggle internally, the
  image masonry does the same) while `eager` first-four images paint
  immediately (LCP); list rows beyond the first 12 (infinite-scroll
  appends) run `animate-fade-in`, and the preferences tab panel fades on
  every tab switch (`key={tab}` remount). Dismissals play an exit animation
  through `useExitPresence` (`the package `hooks/useExitPresence``): the surface
  stays mounted for its `-out` animation with `closing` → `inert` +
  short-circuited handlers (the lightbox must not take a second
  `history.back()` mid-fade); the unmount timer is the doc-mandated timeout
  fallback; reduced motion unmounts instantly; dialogs pass `active={!closing}`
  to `useDialogFocus` so focus returns at close-initiation, not at unmount.
  Content swaps (tab panels, pagination) are covered by the enter animation.

Shared style & logic tokens (import, never re-type):

- Panel furniture (`Card`, `SectionLabel`, `SettingRow`, `SettingsCard`,
  `Pagination`) ships from `@hezhijie0327/zjdesign` — shared by every
  slide-in panel (preferences, knowledge, stats); tune panel styling in
  ZJDesign, never per page.
- `CapList` (the package) is the CAP-AND-EXPAND LIST: head items + the
  older tail inside a Collapse (height animation).  Default
  `variant="more"` renders the family `CapMoreButton` (展开更多/收起);
  `variant="count"` renders the inline `CapChip` (+N).  The cap STATE
  stays the caller's where a citation click
  must force the list open (pass `expanded`+`onToggle`), `reverse`
  renders newest-first without the caller slicing, and `renderItem`
  receives the item's ORIGINAL index (a keyed/open-state identity).
- `@hezhijie0327/zjdesign/ai`'s `calls/bodyParts.tsx` is the TOOL-ROW BODY
  furniture (ivory card stock + hairline, the result-card standard) --
  REUSE-FIRST: a new list-shaped tool body composes these instead of
  re-typing grounds (six views had hand-rolled the same structures
  before this was extracted).  `BodyRow` (one item card on the body
  ground -- items are objects, never lines on a slab), `CopyValue`
  (full-precision mono value + copy chip -- the hash/ip vocabulary) and
  `DirectoryGrid` (the name [+ count] inventory grid: list_engines'
  categories, the calendar's almanac terms -- ONE grid language for
  every inventory).  Per-mode vocabulary rides the VIEW (each mode its
  own verb label/pending/body caption -- see the §7.9 identity ladder);
  per-item grounds ride THESE.
- `lib/styles.ts`: `CHIP` (transition-colors baked in), `MONO_CHIP`,
  `CHIP_HOVER` (`hover:text-ink`), `CODE_CHIP` (square code token),
  `SEGMENT` / `SEGMENT_ACTIVE` / `SEGMENT_IDLE` (segmented-control rows:
  preference tabs, info tabs, theme-style picker), plus the existing
  `ICON_BTN`, `META_ROW`, `TILE_BADGE`, `DISABLED`.
- The FAMILY PAPER LANGUAGE (DESIGN.md §7, shared with ZJBlog) lives in
  `styles/paper.css` (`.paper-note` torn note ground, `.paper-strip` torn
  button ground, `.marker-strip` keyword marker, `.paper-chapter` hand-drawn
  separator, `.hollow-text` ghost outline text, `.paper-postmark` round
  filing stamp) + the `PAPER_STRIP` / `TAPE`
  fragments in `lib/styles.ts`, the package `paper/Tape` and the
  the package `EmptyState` notice-paper empty state (its optional
  `headingTag="h1"` serves pages whose ONLY heading lives on the note).
  Consumers: the
  empty states + 404 + the thread-not-found page (NoResults and
  `AiThreadPage` consume `PaperEmpty`; the 404 keeps its
  own h1 hand-rolled), the search-failure notice, the knowledge empty
  states, the hero greeting's leading hello (marker strip), the hero's
  hand-drawn arrow AND the ask-card's pinned-note dress (top-edge tape +
  arrow on the untilted wrapper — the card itself sits STRAIGHT: the old
  micro-tilt + `focus-within:rotate-0` straighten read as a glitch on
  every focus and were removed; focus only warms the border, the card
  never moves),
  the mixed-search category blocks
  (chapter separators), the clarify archive and the report TOC slip
  (pinned notes in the run), the clarify GATE itself (AskCard: a blank
  `.paper-note--blank` slip — the ruled ground is static-list-only, the
  question rows scroll — pinned by two tapes, dialog semantics on the
  note, the confirm action the one gold `PAPER_STRIP`), the classic
  results' two content cards (the AI Overview card and the infobox: one
  tape corner, the cards sit STRAIGHT — content surfaces leave the
  micro-tilt to the notice papers, the owner's call 2026-12; the clarify
  archive's confirmed-direction note follows the same straight rule; the
  tape `zjs-print-hide` — print keeps the box, loses the tape), the
  report's filing postmark
  (`.paper-postmark`
  at the DocumentView tail on settle: local YYYY-MM-DD + i18n label, real
  meta so NOT aria-hidden, in flow so it prints with the paper; the
  inspector's stored reports stamp with the row's `updated`), and the
  knowledge rows at large (the blog
  PostList row language: serif titles, mono dates — the directory row's
  ghost hollow-date watermark was RETIRED: the row's top-right corner is
  action territory (pin/rename/delete), the whitespace-only physics
  disqualified the decoration there, and the blog's PostList only carries
  it because its rows have no corner actions; memory/graph/admin keep
  their own anatomies on purpose).  Physics are contract: decorations only
  in whitespace, `aria-hidden` + `pointer-events-none`, drop-shadow (never
  box-shadow — clip-path cuts it), tape as a SIBLING of the clipped
  element, deterministic micro-tilts (never random).
  RESTRAINT IS THE OTHER HALF OF THE CONTRACT (ZJBlog papers only its
  collage, pinned cards and notices — its nav/footer/TOC stay plain):
  result cards and titles (the §4 registered sans exception),
  dropdowns / autocomplete / toasts / pagination / BackToTop (chrome), the
  preferences and stats panel furniture (SettingParts owns it) stay on the
  box language; film-number perforated numerals were considered and
  rejected (noise at 11px — the TOC slip's mono numerals suffice).
- Formatting helpers (`round1`, `capitalize`, `formatScore`, `formatDate`,
  `formatClock`, `formatFilesize`, `formatDuration`, `formatMs`, `imageAlt`,
  `setDateFormatLocale`) ship from `@hezhijie0327/zjdesign`. `lib/i18n.ts`:
  `languageOptions(locales, t, suffix?)` — the one builder for every
  language picker (results filter row + preferences general tab); `App`
  wraps in package `LocaleProvider`, and `Shell.tsx`'s `LanguageButton`
  maps client `"zh-CN"` → SearXNG's `"zh-Hans-CN"` on `POST /preferences`.
  Top-right `HeaderActions` stays slim (Theme, Language, Knowledge,
  Preferences + conditional `InstallAppButton`); Engine Stats and About
  live at the bottom of `PreferencesPage`.
- `Meter`, `CopyButton`, `ClickToCopy`, `NotFound` (404 + thread-not-found),
  `Footer`, `BackToTop`, `Wordmark`, `ClampReveal`, `Collapse`, `Modal`,
  `Table`, `LightboxViewer`, and `TipTapEditor` all ship from
  `@hezhijie0327/zjdesign`; `useCopyToast` (`lib/clipboard.ts`) rides
  package `copyText`.
- Capped **vertical** lists everywhere (`DecisionsCard`, `FindingsCard`,
  `GapsCard`, `AiSearchSources`, `CapList` default `variant="more"`, tool-body
  tails) share ONE family disclosure (`CapMoreButton` — the 展开更多 /
  收起 outline pill, `aria-expanded` included, below a `Collapse` tail).
  Inline horizontal chip-count rows (`EnginesLine`, paper/package tags,
  weather sources) keep `CapChip` (`+N`) with `useCapExpand`.
- Clamp-and-reveal (long content shown as a fixed preview + gradient +
  full-width expand pill: infobox abstract, AI overview) goes through
  the package `ClampReveal` — it owns the ResizeObserver measurement
  (+1 sub-pixel guard), the max-height dance (expand animates to the
  measured height then lifts the cap so late growth never sits under a
  stale one; collapse re-applies the cap before easing down), the gradient
  scrim and the toggle. Pass `active={false}` while content streams.
- Thumbnail load state is the package `useImgFallback` (12s grace, tileParts.tsx): 12s hung-request
  grace, shared by grid tiles and the image masonry; the first four cells
  of a page are `eager` + fetchPriority high (page-global index via
  `indexOffset`).
- Tile anatomy extras live in the package's `./results` tile parts:
  `TileCloseAction` (the 28px dark close chip over playing media — every
  grid/card uses it, never re-type the button), `TileMeta` +
  `TileMetaAuthor/Views/Date` (the fixed-height meta footer row). The
  compact `EnginesLine` in tiles never overflows the tile: the lead engine
  chip truncates, and the cached chip renders icon-only there.

Controls:

- Circular ghost icon buttons: 36px (`size-9`) with 18px icons
  (`size-4.5` — the canonical 18px token; don't use `size-[18px]`) —
  header actions, drawer/help closes, search clear. The search submit is
  the accent-filled circle, also 36px. BackToTop is the one floating
  exception (40px), icon-chip closes over media sit at 28px with 14px
  icons.
- Tab-style buttons (category tabs, filter triggers, preference section
  tabs): `px-4 py-2 text-[13px]`, leading icon 14px.
- Pills/chips (choices, enable/disable, suggestions): `px-3 py-1.5
  text-[13px]` rounded-full; tiny meta chips use the `CHIP` constant
  (`px-2 py-0.5 min-h-6` — the 24px floor keeps Lighthouse's target-size
  audit green), mono tokens (IPs, digests, language pairs) the
  `MONO_CHIP` variant; category chips carry `CategoryIcon`; selection =
  `border-accent-strong bg-accent-soft font-medium text-accent`.  Two
  sanctioned 12px-interactive exceptions stay: the results meta line
  toggles and the `EnginesLine` `+N` / `cached` chips — they live inside
  12px meta rows and would break the row rhythm at 13px (both still carry
  the 24px `min-h-6` box).
- Boxed form selects (preferences): `h-9 text-[13px]`.
- Category selection uses the tab language (icon + label, selected =
  accent text + amber underline) everywhere — results-page tabs, hero
  grid, preferences default-categories and engine tabs all render the
  the package `TabButton` atom (results rows wrap it in `CategoryTabs`).  Other choices (options, toggles) keep the bordered
  chip language.
- Icon size tiers: 18px `size-4.5` round-button icons, 14px `size-3.5`
  tab/pill leading icons and disclosure chevrons, 12px `size-3` meta-row
  icons, 20px `size-5` large round buttons; same concept = same icon
  (Search submits, X dismisses, Check confirms copy, ExternalLink for
  outbound links, ChevronDown discloses — `<details>` summaries use the
  `group-open:rotate-180` chevron, never the browser marker).

Instant answers (the package `./results` answers, one module per kind) are tiered
(the split lives in `Answers.tsx` — `isCarded()`):

- Answers without a source url (calculate, time, ip, hash, random, stats,
  tor) render uncarded in the results column — gray lead-in expression,
  value at 4xl, `border-b` divider (Google-style).  The client-side
  calculate (`CalculatorAnswer`) follows the same language.
- Rich widgets keep the accent card: weather, translations AND the
  interactive unit/currency converter — `UnitConverterAnswer` renders its
  own single accent card (never nest it inside another), with borderless
  `bg-surface` panels and bare (unboxed) unit dropdowns inside.
- The sidebar hosts knowledge (infobox) and diagnostics only — never
  answers.

Category-specific result presentations (single-category intent pages, see
`detectResultsLayout` in the package `./results`, rendered by the host `ResultsPage` through `ResultsView`) — each category gets the layout that fits
its content, all sharing one visual language:

- images → masonry `ImageGrid`; videos → `VideoGrid`; music → `MusicGrid`;
  files (torrents) → `FilesGrid`; science → scholarly `PaperCard` list;
  products → `ProductGrid`. Bang-limited searches route the same way via
  `only_template` (`paper`, `torrent`).
- Media grids share one tile anatomy, enforced by the shared scaffold in
  the package `./results` tile parts — every grid cell renders through `TileCell`
  (hotkey contract: `data-hotkey-index` + `selected` ring), titles through
  `TileTitle`, tile-centered actions (play / magnet / download) through
  `TileCenterAction`, corner badges through `TileBadge` (`TILE_BADGE` in
  `lib/styles.ts`): square/16:9 rounded tile, badges bottom (duration /
  filesize bottom-right, favicon bottom-left), title + one compact meta row
  below, so results hotkeys walk grids like lists.  ProductGrid and
  AppsGrid are part of this contract.  Engine
  attribution is unified in EVERY view as `EnginesLine` — `[score pill]
  [first engine] [+N]`, expanding inline on demand (score: tabular pill,
  one decimal, from the page-data `score` field; `TileEngines` in the
  grids is a thin delegate, pinned to the tile bottom via flex-column +
  mt-auto; the image lightbox renders the same row as dark chips).
- Playable media uses a centered play button on the tile (hover-revealed
  emphasis); while playing, a close button sits top-right. Music tiles with
  a raw `audio_src` swap to a custom mini player (dimmed cover, big
  play/pause, seek bar) and fall back to the `iframe_src` embed on stream
  error; videos play their embed inside the tile.
- FilesGrid has no cover art: the tile shows a type icon + detected file
  extension, the filesize takes the badge slot, seed/leech health reads as
  colored ↑↓ counts, and the magnet link is an accent circle button.
- Mixed searches render through the package `./results` `MixedFlow` — ONE
  relevance flow in the server's merged order, with grid-shaped verticals
  (`STRIP_CATEGORIES`: images, videos, music, files, movies, packages,
  apps, products) lifted into one-row horizontal strips AT the position of
  their first hit.  Each strip has a proper header (`CategoryIcon` +
  localized `cat_<id>` label + mono count + the family outline
  `查看更多`/`收起` chip) and expanding swaps its single-scroller strip
  for the category's own full grid (never a stripped-down preview grid).
  Non-grid text results stay as `ResultCard` rows in payload order
  (`flex-col gap-3` plus extra strip breathing room); classic
  `CardList` pages (`list`/`dictionary`/`science`) use `space-y-3` (12px)
  between cards so cards and dashed cited outlines never touch.  Single-
  category intent pages keep a plain relevance-ordered `CardList`.
  Infinite scroll appends into the same flow (`InfiniteScrollSentinel`
  from the package `./results`: one always-mounted observer wrapper
  across states — `idle` renders a compact manual `加载更多结果` outline
  pill alongside in-view auto-fetch, `loading` a labeled `LoaderCircle`
  row, `error` an `ALERT_DANGER` retry card, `hasMore={false}` the
  `已加载全部结果` hairline end marker).  `CompactPager` is retired from
  all theme lists (inline `+N` chip expansion stays on `CapChip`).
  Non-infinite classic pages render the package `Pagination`
  (`variant="labeled"`, real `<a>` links in GET mode).

Results right rail (desktop): the infobox scrolls inside its own area
(`min-h-0 flex-1 overflow-y-auto`); the rail wrapper renders only while it
can ever get content — always during the streamed boot (width reservation
matches the static skeleton so the swap never shifts) and afterwards only
with content (infoboxes present or POST mode), at which point an absent
rail frees the column and the container-query grids widen into it. A
rail-free **card-list** page (`list`/`dictionary`/`science`) is the one
exception: borderless rows capped at the reading measure cannot use the
freed width, so the column takes
`lg:max-w-[calc(100%-22rem)] xl:max-w-[calc(100%-26rem)]` — exactly the
width the reserved rail would leave, keeping the boot swap gapless and
the page shaped (no formless right void). The
sidebar itself grows on wide screens (`lg:w-80
xl:w-96`) instead of giving everything to the text column. Grid density
is container-query driven: the results column is an `@container` and
every grid steps its columns by container width (`@[24rem]`/`@[40rem]`/
`@[46rem]`/`@[54rem]`/`@5xl` per grid, tuned so tiles stay ~180–320px) —
widescreen gains a column, and an
empty rail automatically widens the grids. Never convert these back to
`sm:`/`xl:` viewport breakpoints (a viewport breakpoint cannot see the
column a grid actually gets — the rail's presence changes it).
Diagnostics (`DebugPanels`) live in the
results meta line on both desktop and mobile: the line reads 「找到 N 条
相关结果 · 耗时 X.X 秒 ▾」 (Found N results · took X.X seconds ▾) and clicking it expands a single engine-timing
table (`table-fixed` so the `w-24` name truncation works) through the
shared `Collapse` (both strips animate) — unresponsive
engines share the same grid (AlertTriangle + red error label + empty
bar, seconds column aligned).  With ZERO results the page is
empty-state-FIRST: the NoResults hero leads the column and the meta line
+ engine-messages panel follow as supporting detail; the engines toggle
reads 「来自搜索引擎的消息」 (Messages from search engines) (never 「耗时 0 秒」 (took 0 seconds) when nothing was
found) and starts expanded with `animateOnMount`.  Infinite scroll never engages on a zero-result page (the
empty state is final — no phantom loader hunting page 2), and the
`InfiniteScrollSentinel` shows its labeled loading row only while
loading (idle = quiet load-more pill, error = retry card, done = end marker).  The export chips in the results strip (RSS/JSON/CSV) download
the results currently on screen client-side (`downloadResults` in
`lib/exporters.ts`): with infinite scroll the merged list (payload page +
appended pages) only exists in the browser, so a plain click must never
re-run the search — the chips keep their `GET /search?format=…` hrefs for
modified clicks / feed readers, and formats without a client-side builder
fall through to the server URL.  The exported structures mirror the upstream
serializers so a download and a curl of the same query are interchangeable:
JSON emits the `get_json_response` keys with results in the upstream
result-dict shape (base keys always present, `parsed_url` as the 6-element
ParseResult array, singular `engine`, ISO `publishedDate`, compact encoding;
theme-only fields like title_html are dropped) and answers in the msgspec
`to_builtins` shape — which is why the legacy/stock answer payload carries
`engine` (see `_answer_data` in macros.html).  RSS mirrors
`zjsearch/opensearch_response_rss.xml` line by line.  CSV keeps the upstream
columns but fills the answer rows gracefully (the server CSV crashes on
answers: `parsed_url` is null there).  MARKDOWN is the one client-only
export (no server format endpoint): an MD chip after the server formats.
EXPORTS ARE COPY + PDF, NOTHING DOWNLOADS: the AI Overview card and the
AI Search thread/actions rows carry regenerate + copy and NOTHING else —
复制为 Markdown (Copy as Markdown) and 📄 (PDF) live on the knowledge page's records (the
inspector's header), ZJBlog's action pair VERBATIM (the CopyMarkdownButton
pattern: `Copy` glyph swapping to `Check` for 1.6s as the feedback — no
toast — and the `Printer` glyph; there is NO markdown FILE download
anywhere, the `download*Markdown` exporters are gone).  The builders stay:
`buildAnswerMarkdown`/`buildReportMarkdown`/`buildDeckMarkdown` build ONE
document shape each, consumed by the copy.  THE CITATION NUMBERING SPLIT
(2026-10-14, revised from the 2026-10-13 document-local renumbering):
the RUN PAGE's surfaces (the answer, DocumentView, DeckView) now speak
GLOBAL -- the rail's #n source cards sit right beside them, and a body
chip that reads [6] against a rail card #38 was the mismatch users
can't reconcile; the chips render the run's registry numbers 1:1 via an
IDENTITY map over the known sources (empty map == the old undefined:
verbatim global chips, no tail rows; phantom [n]s stay unlinked;
streaming can never renumber chips mid-read), the click hands the rail
its registry number directly.  The 🖨 PRINT of a run page is
SELF-CONTAINED: the clone's chips renumber to [1..N] in first-citation
order (`applyLocalCiteNumbers` over `buildCitationMap` of the
document's own texts) and the tail rows follow the SAME document-local
map -- the paper reads [1]..[N] top-to-bottom exactly like a human
report, decoupled from the screen's global chips.  The
document-local [1..N] FIRST-CITATION renumbering (`buildCitationMap` +
`citeToLinks(text, map)` + `renumberCitations` + `citedSourceRows`)
stays with the SELF-CONTAINED surfaces -- the knowledge inspector's
stored answers, the markdown exports, and the run page's paper --
where the reader has no rail to match against.  The exported markdown
LINKS its cites: `renumberCitations(text, map, anchor)` emits
`[n](#引用来源)`-style jumps (引用来源 = "cited sources") to the tail's `## ` heading (every renderer
that slugs headings follows; thread exports keep plain per-run
renumbering -- repeated headings would slug unpredictably).  GROUPS SPLIT
AT RENDER: a multi-number citation `[1,2]` rewrites to adjacent single
`#ref-n` links (`[1](#ref-1)[2](#ref-2)`, citations.ts), each rendered by
the `a` branch as its own `CitationChip` -- ONE click jumps straight to
that source (no group hover pill: members stayed one hover-panel row away
and the panel's chip-blur timer could unmount it before a slow click's
mouseup).  The print path (`applyLocalCiteNumbers`) maps each single chip
to its local number, so every chip on the paper lands on its OWN tail row.  The
paper's chips become REAL ANCHORS and the tail rows carry
`id="ref-N"` -- the browser's print-to-PDF preserves same-document
fragment links as internal PDF jumps (a [n] on the paper jumps to its
tail row).  The stored event log
keeps global numbers (replays/continue unaffected).  Framework rule
IDs ([META-04], the attachment frameworks' binding markers) render as
inline-code badges -- deliberate marks, not broken citations; they join
no tail and take no click.  PDF is
the browser's own dialog, not a jsPDF
dependency (CJK font embedding would torpedo the no-webfont budget): the
📄 action calls the package `./print`'s
`printDocument({title, fileTag, heading, source, sources, closeLabel})` -- the shared
pipeline (wordmark, injected heading, cloned rendered content with chrome
stripped, numbered sources at the tail, dark-mermaid light re-renders,
filename via `document.title`, the close chip carrying the i18n
`print_close` label).  THE PAPER IS THE VIEW: the sheet mounts
visible immediately (`.zjs-print-preview` -- white ground, 210mm measure,
close chip, Escape), `window.print()` rides right after the mount, a real
browser's dialog opens OVER the paper, and `afterprint` never tears it
down -- the user dismisses the paper themselves (embedded webviews cannot
open the dialog at all, and theirs fires a PHANTOM afterprint at
unpredictable times; measured ~1s and ~9s -- never race it).  The dialog
wake itself races a 400ms timer against the double rAF (rAF starves in
occluded/jammed panes -- the same doctrine as Collapse's fallback;
ZJBlog's `startPrintPreview` ships the identical pair, DESIGN.md §5.3).
`styles/print.css` is print-only by
construction (`@media print` + selectors that match nothing on screen) and
PAPER IS ALWAYS LIGHT ON A PURE-WHITE GROUND: the color tokens are
`@property`-registered, so `initial` restores the light palette from
tokens.css (one source of truth), `--bg` is pinned `#ffffff` in the dark
force AND the print-view root paints pure `#ffffff` — never the light
theme's warm off-white (against the white @page margins it reads as a
yellow sheet); `.zjs-print-hide` marks the chrome that must never print,
clamps expand, Collapse panels print open, reading measures widen.  The
one component with colors BAKED into the DOM is mermaid: blocks carry
`data-zjs-mermaid` and `printDocument` renders its own NEUTRAL copies
off-screen (global mermaid config restored after) — the live page never
re-renders, so nothing flashes.  Suggestions render as a single-row
chip strip
under the results meta line (`SuggestionsBox`, all breakpoints): chips
are single-line truncated, the row pages via ‹ › ghost arrows that stay
persistent (disabled at the ends and when the row fits, so flipping state
never shifts the chips; uncapped — paging handles any count, honors
`prefers-reduced-motion`); the right rail never hosts suggestions.

Query-term highlighting (`.highlight` in `styles/base.css`) is a tinted
background only — color marks the term, no bold.

## PWA layer (standalone adaptation)

The installable-app layer: `.zjs-appbar` (Shell TopNav + the results
page's two header variants) pins the top bar (`sticky top-0 z-50
h-14`, the ZJBlog Navigation's frosted recipe -- `bg-bg/80
backdrop-blur-md`, `border-line/80`; z-50 matches the overlay drawer,
DOM-later wins).  `viewport-fit=cover` + the `zjs-appbar` top inset and
the body bottom inset keep standalone clear of the notch / home
indicator; jump targets carry `scroll-margin-top` (base.css, read by
`scrollIntoViewAnimated`); the bar hides on paper.  `theme-color` is
rendered per `simple_style` server-side and follows the live palette
flip in `applyThemeStyle`.  The manifest override lives at
`searx/templates/zjsearch/manifest.json` (upstream `/manifest.json`
resolves per theme -- no python change); icons reuse the theme's
favicon.svg (any + maskable) and apple-touch-icon.png.  The service
worker (`searx/zjsearch/pwa.py`, served at the scope root `/sw.js`) is
DELIBERATELY cache-free: a pass-through with an offline fallback for
navigations -- static caching through a SW would outlive WhiteNoise's
30-second staleness window and revive stale bundles; caching policy is
a later, explicit opt-in.  Touch devices hold every editable control at
16px (the iOS focus-zoom floor; desktop keeps the designed sizes).

## NoJS / RSS surface (same brand, own tokens)

`noscript.html` + the `.zjs-noscript` block in `styles/noscript.css`, and
the RSS document (`/api/v1/search?format=rss` →
`opensearch_response_rss.xml`; the retired `/rss.xsl` and its dedicated
rss.css are gone) are the JavaScript-free faces of the theme (basic
search, results, pagination).  Rules:

- Their palettes mirror the app tokens exactly (light `--accent #8c6800`,
  `--ink-3 #716c61`; dark tokens match `.dark`) — the earlier lighter
  amber/grey variants are gone; keep them in sync when retuning tokens.
  Dark mode there is `prefers-color-scheme` plus the server-rendered
  `html.light/.dark/.black` classes (base.html) — explicit preference beats
  the system, no JS involved.
- Radii follow the app scale (cards 16px = rounded-2xl), the wordmark is
  1.25rem/600 serif like the header brand, and the brand dot is `.dot`
  (accent), not an ad-hoc class.
- Strings are English-only by design: the no-JS templates have no i18n
  mechanism (adding per-server-locale template variants doesn't scale);
  the React surface owns localisation for every JS locale.  Never wire
  searxng's gettext catalogs into zjsearch chrome, on the server side
  either.

## MCP tool servers (streamable HTTP)

`zjsearch.mcp` bridges external MCP servers into the agent's tool surface —
a LIST of single-key mappings, the server name mapping to its connection
(`url` required; `header` carries whatever auth the server wants, merged
verbatim onto the request).  Streamable HTTP ONLY (stdio/SSE are out of
scope).  The official `mcp` SDK (MIT, theme requirements section) drives
the wire; each operation runs inside ONE self-contained connection (open →
initialize → act → close, a single loop task — the SDK's anyio task groups
cannot survive the next `run_coroutine_threadsafe` task, so sessions are
deliberately NOT cached).  Tools are namespaced `mcp_<server>_<tool>`;
their schemas reach the model ONLY through the `search_tools` discovery
tool (see below), never injected into the tools array raw.
Executor dispatch is the `mcp_` prefix branch: blocking on the shared
loop's result with a 90s budget, the timeline row renders the server-scoped
tool name with a Plug icon.  Unconfigured = silence (no specs, no
sessions); a dead endpoint contributes nothing (one server failing must
not take the run down).  The external long tail is ALWAYS progressive
disclosure (the Agent Skills injection pattern): the run registers ONE
`search_tools` discovery tool over the MCP servers' index — never the
raw schemas.  The INTERNAL niche tools (list_engines/recall_history/
inspect_image on the research tiers; `evaluate` on EVERY research tier
including speed — the model-initiated half of the Decisions card, riding
the chat fallback) do NOT ride the
index: the set is small, bounded and deployment-independent, so they
register INLINE beside the core instruments (`tasks/search/surface.py`
— `build_tool_surface`, the one pure assembly the flags feed and the
smoke scripts print; Search keeps its AI-Overview minimal set).  The
model keyword-searches `search_tools`, receives the matched tools'
COMPLETE parameter schemas (an MCP row carries the server's
`instructions`), and calls them by name next turn; a keyword miss with
embeddings configured falls back to ONE bounded semantic pass (cosine
floor, fail-open to the directories), and a miss returns the servers'
directory for re-querying.  The every-round instruments stay inline:
the discovery round trip is a tax only the rarely-needed tools pay —
and an inline spec is a fraction of that tax under the prefix cache.
One uniform shape however small the surface (a 3-tool server pays the
same single search round trip), and no schema rides a run that never
needed it.  THE SERVER
INSTRUCTIONS ride for free: `_with_session` hands the specs pass the
initialize result, whose `instructions` land in the module store (400
chars each, zero extra round trips) and surface twice -- a bounded
`<mcp_servers>` block in the researcher's `<run_context>` (per-process
variable material, never the cached system prompt) and the discovery
tool's payloads (match rows carry `instructions`, the no-match
inventory lists each server's guidance head).  This is the same
three-layer idea as LobeHub's skills (`activateSkill`: name+summary
first, full instructions on activation, references on demand) — any
future skills system must follow it too.  The amap E2E: 15 tools listed, real geo/weather
calls answered.  KEYS live in the config file (never env) and NEVER enter
git — dev-settings.yml carries them locally only.

## Task decomposition (quality/goal) and the GOAL LOOP

quality/goal decompose: the model writes a LIVING task list
(`update_plan` — as many subtasks as the question needs, no hard cap,
with pending/active/done statuses; the
client renders it as the TASK CARD above the timeline: three-state rows
+ a done/total counter; `Coverage` marks a subtask done only when real
source titles matched — a subtask that never gathered a source is NOT
flipped to done).

SUBAGENTS (`delegate_research`): delegation is open on the balanced and
deep tiers and closed on speed (2026-12: the tier the user picked is the
ceiling and no probe grades the question -- the four-field brief + batch
cap + the shared registry make delegation safe), and `<research_policy>`
states the round budget.  THE CHILD IS A WHOLE RESEARCHER: its toolset
carries `record_findings_spec()` (THE LEDGER IS ITS DIGEST — the delegation
contract promises facts + gaps, and `_sub_digest` builds exactly those
from `child.facts`/`child.gaps`; a child without the tool returned a
bare 「来源 N 条已入册」 (N sources registered) and its report was discarded) and `evaluate` under
the lead's decision gate; its SPEND joins the run's account
(`_promote_child` merges the child's spend-ledger deltas — rerank /
decision / embedding / gates — its judgments tagged `sub:` —
un-promoted, four subagents were dark matter on the model-stats card).
The digest lists
only ACTIVE facts (superseded ones are history).  D: every model
request passes ONE retry boundary (`llm/retry.py` at `Sdk.pump`): a
failure BEFORE the attempt's first committed event is retried
invisible — status/`Retry-After` classified (429/5xx/408/503,
transport/timeouts, provider "overloaded" text), jittered exponential
2s×2 capped at 30s, 3 attempts; once the stream was alive the failure
propagates to the loop's own recovery paths (research blip → writer,
reactive compact).  A 400-tier rejection is never retried — a context
overflow is the reactive compact's job.  One-shot structured
completions (the gates) carry a NARROWER retry of their own
(`jsongate._await_tier`): 2 extra attempts only when the provider
clearly did not run the tier (429 / 5xx / transport, the wait capped at
5s), never a timeout or a 4xx — and a timed-out attempt is cancelled
towards the loop.

SUBAGENTS ARE ADDRESSABLE, not one-shot (the compression stays — the
lead still receives digests only): every delegation mints a
`SubagentHandle` in `state.subagents` — stable key `S1, S2, …` (the
digest's 【子任务 Sn】 (Subtask Sn) tag) and a PERMANENT wire id slot (`gid =
SUB_ENTRY_BASE + (seq-1)*64`; the old per-batch `job_idx` ids reused the
space every delegation round, merging two different children into one
UI row).  `message_subtask(id, message)` resumes a settled child: the
lead's message joins the child's OWN conversation (`handle.messages`
mutates in place — sources, ledger and reads are all still in its
context), the same loop re-runs it (fresh `SUB_ROUNDS` budget, the
per-child `FOLLOWUP_MAX` 4 caps the channel, `ChildControl.reset()`
unbinds a previous stop), and only the NEW material promotes —
`_promote_child` folds against the handle's marks (feed/judgment
positions, the spend-ledger snapshot, `corpus.absorb_new` by chunk
identity because the corpus EVICTS and positional marks would drift).  The
child's browser session closes at settle and the resume re-opens the
SAME keyed session lazily (the persistent context keeps cookies).
`<lead_followup>` is the child's taught shape for these turns.
STOPPING: children carry their own `ChildControl` (the loop's
RunHandle-shaped duck type); the event pump (`_interleave`) polls the
LEAD's ControlBox through `peek_interrupt()` (NON-destructive — the
preempt slot must survive for the lead's loop to consume) every drain,
so the user's stop/preempt lands in every running child within ~1s —
the batch settles honestly (「已被提前终止」 (terminated early) digest note) instead of
holding the run's stop hostage until every child burnt its own budget.
Delegation rows address settlements by `call:` (the in-round position)
— the old `id: wire_id` payloads hijacked `_stamp`'s entry address and
the digest receipt never landed on the row.

GOAL is the LOOP mode: the four depths are budget/decomposition/
output-shape differences on ONE loop, and goal's contract is "researches
until the goal is met" — the loop ends on the task ledger closing (the
model stops calling tools) or a stalled run (3 unproductive rounds),
never on a small count.  `max_rounds: 32` is the runaway guard, not the
plan (the ceiling is INTERNAL: mode budgets 6/60/120 -- deliberately not a deployment knob); the prompt
tells the researcher to keep working open ledger items and to switch
tools freely (searches, page reads, the calculate).  THE BUDGET TAIL
(2026-12; the probe that once clamped the run at START is gone -- the
tier the user picked is the ceiling): the loop's
budget-tail gate (`gates.extend_budget_gate`, ONE structured
completion over the ledger's live state — open gaps, fact count,
rounds spent) judges the OTHER end: genuinely mid-flight research with
material gaps earns ONE extension (clamped to `max(2, base//6)` extra
rounds, the model learns through a `<budget_extension>` user message);
anything else wraps to the writer.  Fail-open in the wrap direction —
a broken gate never blocks finishing.

## Failure becomes information (the stall policy + the findings ledger)

FAILURE IS RETRYABLE: the dedup registry marks queries/pages at
COMPLETION, never at plan time — a query whose engines errored and a
page whose read failed stay re-runnable (an executed query — empty or
not — is honestly remembered; only an errored one is not).  THE JUDGED
ESCAPE (2026-10-15): `search_web` accepts `refresh: true` — the model
deliberately re-runs an executed query (live material: a score, a
just-published release, a page the user says updated); the duplicate
refusal is bypassed while page-level dedup still applies (already-
numbered urls keep their [n] — the re-search dupes path renders the
row), and the refusal feed itself teaches the escape.  The search
dedup key describes the search AS EXECUTED: excludes wear their
`-site:` operator (a role swap is a different search) and
category/time_range ride along — the prompt's own recovery recipe
("a filtered search came back empty: retry without the filter") must
never settle as a duplicate.  An unproductive round (gathered work,
zero new sources) appends a change-the-angle note to the round's tool
results BEFORE the stall detector fires — Jina's diary discipline:
`stall_rounds: 2` modes get one warning then the halt, goal's 3 get
two.  Pure bookkeeping rounds (plan writes, findings, memory saves)
are NEITHER progress NOR stall.  The researcher never sees the stall
halt itself — that note (`STALL_NOTE`) stays the writer's honesty
context.  A settlement generator guards everything after its future
resolves: one malformed result degrades THAT call to an error row, the
round's remaining calls still settle.

PLUGIN ANSWERS ARE MODEL-VISIBLE: the AI search runs the real
`SearchWithPlugins` path, and a query that triggers an answerer
(`$AAPL` / `AAPL stock` -> stock_quote) now carries the answer as the
FIRST line of that search's feed block ("Direct answers") --
SearchWithPlugins computed answers all along and the old code dropped
them at `get_ordered_results()`; an answer-only search also counts as
productive for the stall detector, and the search_web spec teaches the
trigger syntax.  WEB_BROWSER HAS NO BUILT-IN SEARCH ACTION (2026-10-12,
the ZCode Browser-Use doctrine): the tool is a PURE browser surface
(open/snapshot/click/type/press/scroll/screenshot/read/wait_user) --
the model discovers on its own that a bot-walled round means opening
baidu/xiaohongshu in the session and driving the site's own search box
(snapshot+click+type), the same way it drives any platform; the old
`search` action (SERP URL templates, the scrape JS, the relevance
guard) is REMOVED, and the cross-references point at the TOOL, never at
a search feature (search_web's spec: "a real interactive browser --
open and drive sites with it directly"; the researcher prompt's
change-the-instrument note says "the browser session").

THE SESSION'S PLATFORM DOCTRINE: the browse spec explicitly
licenses driving the session at ANY public platform (xiaohongshu /
zhihu / bilibili / weibo / e-commerce / forums) -- open the site's
on-site search URL (`xiaohongshu.com/search_result?keyword=...`) or
drive its search box via snapshot+click+type, then read/click/
screenshot like a user.  The model constructs the URL itself (verified
live: it went straight to XHS's search_result page); a login wall is
reported honestly and the wait_user mirror is the user's way through.

THE BROWSER-USE MERGE (2026-10-12, ONE tool over ONE engine): the old
`web_reader` / `browse` split is GONE — `browse` is the single
browser tool, browser-use-style, and `read` is POLYMORPHIC: with a url
it rides the PARALLEL pool lane unchanged (worker pool, TTL cache, read
dedup, the read gate, corpus + feed trim — the old web_reader path,
executor-branch level), with NO url it reads the page the serialized
session is currently on.  The spec's doctrine says "the plain read is
always first": the session actions are for pages a read cannot see
through (sign-in walls, verification) or when interaction is the only
way through.  A session page becomes a FIRST-CLASS source: `open` mints
its [n] (citable identity), `read`/the post-`wait_user` snapshot
register the full text under it (corpus + writer feed + coverage, the
reader settlement's exact pattern) — the answer can cite what the user
logged into.  NO COMPAT LAYER (user decision): the old name has no
alias anywhere — a pre-merge call replaying from stored history lands
on the run's unknown-tool fallback, and pre-merge threads' reader rows
render through the client's unknown-tool fallback; the web_reader
PACKAGE is gone too (the read lane lives in
`tools/browse/read.py`, one package per tool).  The takeover UX
contract (the
rail's live mirror card
pins FIRST; a `wait_user` window AUTO-OPENS the takeover ONCE per
window — the run blocks on the user, a prompt hidden behind a rail
card would stall the run silently; the window-end frame retires the
countdown; below lg a FIXED bottom bar keeps the window reachable from
anywhere on the page; the timeline's browse rows render the
ACTION's result — the screenshot shows its shot (click zooms), open/
snapshot render the session's interactive-element outline, click/type/
press/scroll render the location line, read/wait_user render the
reading pane; the screenshot's shot persists (shot-marked), the mirror
frames are volatile — replays keep the trail, not their bytes).  THE
TAKEOVER'S OWN CHROME (2026-10-14): the address row grew the user's
history actions (`back`/`forward`/`reload` -- Playwright's native
go_back/go_forward/reload in `session_input`, the SSRF gate already
shared) and the input route returns the POST-ACTION frame with every
forwarded input (between the model's settlements the takeover stared at
the stale prior frame -- fatally so for a navigation, whose whole
effect IS the new page; the client overlays the frame locally until the
next wire frame supersedes it).  THE BROWSER CONSOLE LIVES IN ZJDESIGN
(2026-12, `@hezhijie0327/zjdesign/ai` `mirror/` — ZJSearch renders
`BrowserMirrorSection` from `AiSearchRunSection` and keeps NO local copy):
both the rail card and the takeover ride the package `MonitorFrame` on
ZJKVM's console grammar — status strip (`StatusChip` live/wait + mono
resolution + countdown/Done/picture-fullscreen/close; on multi-session
a status-bar `SessionMenu` dropdown labeled by session IDENTITY
`主会话` / `Subagent {name}`, NEVER the page `<title>`), ONE `PageTabs`
Globe-icon row ONLY when the active session holds >1 page (NEVER a
stacked `SessionTabs` row above it — that two-row identical-chip stack
read as duplicate tabs), seam `BrowserToolbar` address bar
(`type: navigate` runs the same public-url guard as the model's open
lane), and a fixed-black media well.  The rail card uses
`density="compact"` and a corner takeover chip revealed on hover/focus
(always visible on touch).  Desktop window mode fits the well
to the frame's exact `aspectRatio` on the `--bg` desk; phone portrait
(`useIsMobile`) drops to a flush black cinema well between status strip
and a bottom `ActionDock` (Back/Forward/Reload direct, Tabs/Keys opening
`MobileSheet`s with always-visible close buttons).  `画面全屏` (Picture
fullscreen) and short landscape phones (`useLandscapeCompact`) switch to
`MonitorFrame fullscreen immersive` — native fullscreen on
`document.documentElement` with a visual-immersive fallback — showing
only a centred exact-aspect picture (`[data-mirror-frame-box]`) plus ONE
auto-hiding `TOOLBAR` glass pill (2.5s non-touch idle, never while a panel
is open).  Panels (`Popover` / `MobileSheet`) portal into the dialog via
`container` so their z-60/z-90 tiers and Escape/focus stay nested inside
the z-100 modal.  EVERY live session and page is directly controllable at
ALL times -- no wait window needed, no read-only background tabs:
every input payload carries `session` and `POST /api/v1/browser` accepts
any live session id (lead or a subagent's keyed session), answering the
post-action frame; the overlay clears when the next wire frame arrives.
`postBrowserInput` in ZJDesign also maps drag `x1`/`y1` onto wire `x`/`y`
(the Python route reads `x`/`y` as the drag origin — do NOT remove that
mapping without updating both ends).  Mirror/takeover labels come from
ZJDesign's OWN `aiBrowser` catalog via `useZjT()` (`LocaleProvider`), NOT
the host catalog.  The byte-less frame renders a designed placeholder
(dot-grid ground + icon disc + page identity) with no stray action mark,
and `frameSrc` accepts raw base64 (server frames) or a data URL (debug
fixtures).  The MODEL ACTION MARK rides the wire
frames: `click`/`type_text`/`hover`/`select` track their target
element's bounding box (`_mark_ref_action` — box + landing point +
intent label), `drag` carries its full from→to gesture, the aimed
screenshot marks the captured box — the client's `ActionMark` draws the
highlight box, the drag line and the label chip ON the mirror frame
(`px/py/pk` + `box`/`x2`/`y2`/`label` — the bare cursor is the
fallback), so the viewer sees WHAT the model did, not just where its
cursor rests; the user's own forwarded inputs never move it (the mark
is the MODEL's).

THE READER'S RENDER CONTRACT (the built-in browser): the reader has
exactly ONE render backend — the local Camoucat anti-detect Firefox (formerly Camoucat)
(`searx/zjsearch/ai/browser/`, opt-in via `zjsearch.browser.enabled`;
the Browserless provider code was REMOVED, and with it the whole
`zjsearch.reader` provider surface — `base_url`/`api_key`/`query`/
`params` are dead keys, only `enabled`/`max_chars` remain).  Reads
dispatch onto the shared loop, one page per read under a `max_pages`
semaphore, `load` + DOCUMENT-STABILITY + settle, then the WHOLE rendered
page goes to ONE markdown engine — the shared markitdown service
(`core/convert.py`; `html-to-markdown` is GONE).  DOCUMENT-STABILITY:
the `load` event fires on bot-challenge shells and mid-hydration apps
alike, so the capture waits for the document to STOP MOVING — no
main-frame navigation (the challenge-clearance reload), no in-flight
requests, no DOM mutations (an init-script MutationObserver, re-armed
by every navigation), each quiet for its small window, bounded by
`zjsearch.browser.stabilize_budget_ms` (default 20s — a ~3x margin
over an observed Fastly clearance); at the deadline the capture happens
anyway, making the old fixed timing the floor of the wait, never its
ceiling.  NO readability
extraction, NO drop-tree: silent content loss is the one unacceptable
failure in the reader, and page chrome (nav, footer, banners) is
visible noise the model navigates past on its own.  Title and the
capped links appendix ride a read-only bs4 parse.  DOCUMENT urls
(`.pdf` / `.docx` / `.pptx` / `.xlsx` / `.xls` -- the
`core/convert.py` document-extension set) skip the browser entirely: a
direct fetch (the attachments image network's shape, same `guard_url`
gate) + markitdown's converter for the kind — the browser renders
PDFs as viewer chrome and Office files as download prompts, never
content.  Conversion failures are `PageReadError`s (the model moves
on).
uBlock Origin (camoucat's default addon) is the adblock — default ON,
`adblock: false` excludes it (the offline audit sets that; a first
launch without network would otherwise try an addons.mozilla.org
download, which fails open with a log line and retries next launch).
Firefox does NOT inherit the shell's proxy env — a proxied deployment
names it in `zjsearch.browser.proxy` (the `{server, bypass, username,
password}` shape).
Deployments: install the browser once with
`python -m searx.zjsearch.ai.browser.install` (= `camoucat fetch`,
lands in the user cache) — the module ALSO prefetches the launch-time
payloads into the same cache (the fingerprint model, the GeoIP
databases, uBlock Origin), so a first launch needs none of them on the
network.  Docker: the image recipe lives in the repo now —
`client/zjsearch/Dockerfile` pins `XDG_CACHE_HOME=/app`, runs the
installer, then `trim_fonts windows` (the launch pins `os: "windows"`,
so the other OSes' exclusive font groups drop, ~850 MB), and the
runtime stage installs the Firefox/GTK library set explicitly
(xvfb, libgtk-3-0, libdbus-glib-1-2, …) — playwright's
`install-deps` is NOT part of it.

(Point `zjsearch.browser.profile` into the
container's data volume so the cookie store survives recreation.)
`zjsearch.browser.allow_hosts` is the sanctioned intranet escape
hatch: exact hosts both SSRF gates (the reader's string-level
`guard_url` AND the browser's request gate) let through — it is how
the audit reads its loopback fixture offline.

THE FINDINGS LEDGER (`record_findings` tool, dzhng's findings as a
first-class surface; the wire event keeps the name `findings`): the
researcher records what the sources ESTABLISHED (up to 8 facts and 6 gaps
per call; gaps close via `close_gaps` with the EXACT open-gap `q`, capped
at 6/call, deduped into the run's ledger); the wire `findings` event is the
authoritative snapshot, the writer receives the same list as a `<findings>` block
beside the raw sources (support, never substitute — the citation
contract still binds), and the client renders a findings card under the
research-plan card (plan above, evidence below; each fact expands
through the source cards' measured 查看更多 (view more) clamp).  Plans/next steps
belong to `update_plan`, narration to the step notes — the prompt says
so.  THE FACT TAGS (2026-10-13, the tag graph's evidence layer): each
fact optionally carries 1-3 SHORT concept tags the model names at write
time (`tags` in the findings schema, zero extra calls; dedup merges
union them, cap 6; the promotion ops carry them over) — the findings
card renders them as meta chips, and settleRun folds the active facts'
tags into the run row's tag set (cap 12).  THE TAGS ARE THE ONLY SOURCE
(2026-10-24): the mechanical seed layer (query/title tokens via
deriveTags/seedTags) is GONE — run/source/document rows are born
untagged and the settle's flow-back lands the citing facts' tags on the
cited source rows (n -> url_hash, per-source distinct merge, cap 12) —
the graph, the directory and the recall's three tag legs read ONLY the
model's own semantic vocabulary, so the GENERIC_TAGS stopword
enumeration left with the seeds that needed it.  THE TAGS ARE TAUGHT, NOT HOPED FOR
(2026-10-14): an optional schema field's description alone is a coin
flip on the model noticing it (a balanced run's 20 facts carried zero)
— the `<findings>` block carries the binding sentence (every fact
tags, reusing earlier facts' exact words), and the examples speak the
house vocabulary (DeepSeek-V4, the fact example's own natural tags —
a biopharma test-run leftover was the one outlier in the prompt
corpus).  The writer's `<findings>` block and the
thread ledger stay text-only (tags are KB metadata, not writer
material).  FACT IDS, REFS AND THE SOLO COUNTER: facts carry ids from a
dedicated `_fact_seq` (independent of gaps and never consumed by dedup
merges), and the `record_findings` receipt's `ledger_echo` prints active
`#id` heads (`Active fact ids:`, last 30) plus up to 12 open gaps so the
model can pass `supersedes`/`retracts` ids and verbatim `close_gaps` `q`
that actually exist.  The single-source line counts ONLY facts with
exactly one `refs` entry (`source-cited facts rest on ONE source`), so
0-ref calculate/calendar/clock facts never trigger a search-for-second-
source nudge.  Every web fact's `text` must carry inline `[n]`; the
writer's `<findings>` bullet (`_finding_line` in writer.py) appends any
`refs` number missing from `text` as a fallback and lets inline finding
`[n]` be cited even when `<context>` evicted raw blocks.  `build_table`
artifacts are appended to `state.feed` (and `corpus`), so their full
markdown tables with per-row `[n]` reach the writer's `<context>`.
Ranking (rank.py) is deliberately NOT a tool: ranking fixes the
order of things about to be SHOWN (before the reveal, mechanical,
Bocha/Jina-style); tools give access to things the model cannot see.

CONTINUE (checkpoint resume): an interrupted research is a STORAGE question, not
a server session — `startRun` persists the run row from run start, the
1.5s evt flush keeps the log current, and the failed box's 继续 button
(`useAiSearch.continue`) RESUMES THE SAME RUN in place: the loop emits a
storage-only `ctx` wire event at every round boundary (`{round,
messages}` — the researcher's EXACT message list, a JSON-frozen copy;
the client upserts it into ONE knowledge row of kind `runctx`,
out-of-log because the full list is redundant across rounds), and the
continue POST carries the run's ADDRESS back as `resume_from`
(resume-by-reference, D5: the server loads the checkpoint envelope, the
thread's sources, the outline and the write mark from the store -- the
client uploads no transcript; the v2 envelope carries the id-space
seeds, the subagent registry and the pending steers beside the
messages; a legacy client's full `resume` payload still wins) — the
route's `parse_resume` validates the rebuilt payload (malformed/oversized
⇒ silent fresh-conversation fallback), strips assistant `thinking`
blocks (their
signatures never survive a process border), reseeds the [n] registry
from the stored sources (a repeat url reuses ITS number; `sources_base`'
s clamp is 2000 — a heavy deep run gathers hundreds), and replaces
`initial_messages()` with the replayed conversation + a
`<resume_note>` continuation instruction.  THE PROBE COMES FIRST
(2026-10-13): the failed box's 继续 ATTACH-PROBES the run handle
(`client.reattach` fold — failure marks revert, the stage spine stays;
a 6s two-attempt budget, the run's host replays its buffer from the
client's seq watermark) and only a 404 (server restart, swept TTL) or
a dead-network probe falls through to the ctx-replay restart — the
alive case (the old 31s ladder gave up long before the host's 90s
grace, the run kept writing) finishes the run IN PLACE, and the
`run/keepalive` beat verdicts gate the stream watchdog (a fresh beat +
silent stream = half-open socket → reattach).  The engine seeds
`entry_base`/`round_base` so the resumed stream's timeline ids continue
the stored ones (the client's `client.resume` fold resets only the
failure state AND the stage spine — steps, sources, ledger and cards
all survive; the re-fired plan/research phases must not append echo
duplicates; a death mid-WRITE restarts the document, noted limit).
CONTINUE HYGIENE (the 2026-10 round's data-loss lesson): the evt-log
seq counters are MEMORY-ONLY — a fresh tab MUST reseed them from the
store before appending (`seedSeqCounterFromStore` on continue, from the
loaded rows on thread replay), or every resumed event collides with the
stored `run_event` PK and `ON CONFLICT DO NOTHING` silently drops the
whole resumed wire.  Continue locks the run's OWN mode (the dropdown's
pick must not convert an interrupted report), sends
`clarify: answered-EMPTY` (a parse_resume failure then degrades to a
fresh run, with no confirmed direction seeded), guards the double-click
(`continuingRef`), stops a still-alive hosted run only when its attach
probe failed on the network (a 404 handle is already gone; a successful
probe is the run itself), and bails the attach backoff on HTTP 404 (a
swept handle never revives).  A REPORT
continue sends the stored outline back as `resume.outline` — the server
re-validates it through `restored_outline()` and uses it as the writer's
skeleton
(the TOC the user already saw stays; key_questions regenerate empty,
accepted).  The ENTRY POINTS: the failed box's 继续 (scoped to the LAST
run — continue/regenerate act on `core.runs[end]`), and for a
USER-STOPPED run the quiet accent pill beside the run footer (the
failed box stays exempt for stopped runs; without the pill the kept
checkpoint was unreachable).  A checkpoint-less run
(predating the feature) falls back to the legacy contract: a NEW run
whose findings travel as the confirmed `<clarified>` direction.  A
still-alive hosted run is stopped via run/control BEFORE the resume
starts (two researchers on one question is pure waste).  The server
stays stateless.  A stale-run sweep (2h silent + "streaming", once per
session at the first directory read) corrects rows whose tab died
mid-research; the client live-fold accepts the wire's LATE events
(related/memory/tags/

THE RUN HOST (`runtime/host.py`, v2.1 R1): a research run's life is
DECOUPLED from its client connection — the loop executes on a driver
thread and every wire event publishes into a per-run handle (seq-stamped
buffer + subscribers); the HTTP response is just the FIRST SUBSCRIBER.
Each drain leaves the response as ONE chunk (one socket write per batch,
not per line), every subscriber queue is BOUNDED (4096 queued lines /
8 MB — a stalled reader is dropped and its client's reattach ladder
resubscribes from its last seen `seq`), and `finish()` puts a sentinel
into every live queue so a parked reader wakes at once.  A dropped
connection is a DETACH, not a death: the run finishes its
current round, holds at the round boundary, and `POST
/api/v1/runs/<run_key>/stream` (body: tk from the page-data; run_key from the `X-Zjs-Run-Id` response
header + after_seq) replays the SAME run — the client's `useAiSearch`
tracks the last seen `seq` (stripped before the evt log) and retries the
attach with backoff before falling back to the local error settle.  A
run detached longer than the grace window (`detach_grace`, default 90s)
wraps gracefully at its next boundary — halt note to the writer AND the
settle — so every run ends with a real terminal state (the 2h stale
sweep stops firing for this class); a finished handle stays fetchable
for a TTL (1h) then the sweep drops it.  Stopping is an INSTRUCTION:
`POST /api/v1/runs/<run_key>/control {action:"stop"}` (the client's stop
button fires it before aborting) — the loop sees the flag mid-turn
(1s-sliced event waits; an interrupted turn is an `interrupted` outcome,
never `died`) or at the boundary, skips the writer, settles
`error/halt=研究已按用户要求停止` (research stopped at the user's request).  The research run's settle usage
merges AT GENERATION on the driver (`_SettleTail`, shared with the
request-thread `_Ndjson` the clarify/no-research paths still use), and
the late work (related fallback / memory extraction) runs there too —
a detached client costs neither.  `flask.copy_current_request_context`
is captured in `SearchesCore.__init__` (the driver thread has no request
context).  R2 landed the FULL control plane on that ControlBox: the
wire's `steer` event (`{text, delivery: guide|preempt, status:
drained|discarded}`) records every user steering — Enter queues a guide
(ONE drain per round boundary, FIFO, cap 3; a steer outranks the
continuation note and injects as `<user_steering>` — the researcher
prompt's block teaches: latest steer wins, act don't re-ask), ⚡/Shift+
Enter PREEMPTS (the in-flight turn cancels via the same interrupted
outcome and the run CONTINUES on the steered course), and the write
phase closes the lane with VISIBLE discards.  The composer is dual-mode
(`useAiSteer`: streaming = amber steer box + pending chips; settled =
follow-up as before); the wrap-up button (`handle.wrap()`) ends the
research gracefully into the writer.  `RunHandle.wrap()` also sets the
wrap flag on the shared `ControlBox` (`wrapping()`), which is
non-destructively readable (never drains steers): the subagent pump
`_interleave` polls it and calls `wrap()` on every running child's
`ChildControl`, so children close research at their next round boundary
into their closing write turn instead of holding the delegation batch
open, and background lanes stop chaining queued follow-up messages once
wrap is set.  Stop still outranks wrap.  Per-subagent flags land on the
same box in R3.
usage) AFTER the settle — memory saves persist live, tags park before
settleRun; everything else post-settle stays dropped.  THE BACKGRAOUND
TAB KEEPAIVE (E): a backgrounded tab's fetch dies to the OS or its
timers throttle — the grace window now counts from the LAST HEARTBEAT:
`RunHandle.touch()` restarts the detach clock and `POST
/api/v1/runs/<run_key>/keepalive {tk}` beats every 45s from an INLINE
BLOB WORKER (`lib/keepalive.ts` — a worker's timers are NOT throttled
by tab visibility, the window's setInterval clamps to ~1/min under
Chrome's intensive throttling).  A living tab whose fetch the OS
dropped keeps its run alive; a closed tab stops beating and the grace
wrap takes over as before.  The client also self-heals on return:
`visibilitychange→visible` / `online` / Page-Lifecycle `resume` fire a
debounced extra ATTACH (after_seq = last seen seq — the seq guard
dedups against a still-live stream), which is what folds a settle that
happened server-side while the tab was away into the local projections.

## Context compaction (the research conversation's three tiers)

The researcher's `messages` list is the one thing that grows without
bound (fail-open page reads are its bulk) — `agent/compact.py` ports
ZCode's compact system at the round boundary (loop's top-of-round hook,
skipped while a stop/preempt is pending and on the budget's last
round).  Token counting prefers the PROVIDER's number — the last
turn's `usage.input` IS the prompt size that request billed — and
falls back to chars/3; the threshold is `context_window − 21k (output
reserve) − 13k (buffer)` out of the `zjsearch.compact` settings block
(`context_window` MUST name the real model limit — it rides cfg, so
subagent children inherit the policy).  **MICROCOMPACT** (free, no
model call): old rounds' `web_reader`/`browse` result bodies
beyond the keep-5 window collapse to their citation head (~240 chars —
the `Opened {url} … source [n]` line) + a sentinel; the sentinel never
promises a re-read (the read-dedup registry makes re-reads settle as
duplicates — the ledger is where the facts live).  **AUTO-COMPACT**:
at/above the threshold, everything before the last round summarizes
through ONE text-only completion (no tools, ≤4k output, spend joins
the run's tally; 3 consecutive failures trip the breaker) and
re-injects as a `<compacted_context>` USER message = model summary +
the MECHANICAL state block (`compact_state` callback →
`state_block()`: active facts, open gaps, task card, the `[n]→title`
source table) + the preserved last round verbatim.  The prefix
(system + history + opener) never moves — it is the cache-stable zone.
**PRECOMPUTE** (2026-12, Stage 3): a boundary spent ON the summary is a
stalled run -- once the size climbs into `PRECOMPUTE_HEADROOM_TOKENS`
(30k) below the threshold the summary starts in the BACKGROUND over a
private snapshot (`_maybe_start_precompute`; ONE per epoch, so a size
hovering in the band never re-spends the call), and the boundary that
crosses the threshold applies the ready result WITHOUT a model call
(the spend folds into the tally at harvest, on the driver).  The
COVERAGE GATE keeps it honest: a precompute applies only when it covers
every round the commit will drop (`groups_covered >= dropped`, with the
commit's `_retained` shared by both sides) -- a stale one (the
conversation grew past its span), a failed one (the breaker counts it)
or an unfinished one (the trigger joins `PRECOMPUTE_JOIN_S`, then falls
back) runs the synchronous pass as before.  A run that settles before
crossing loses at most one summary call's spend.
**REACTIVE**: a provider rejection matching the overflow patterns gets
ONE forced compaction (min-rounds relaxed) and a turn retry.  The wire
`compact` event (`{round, trigger: micro|auto|reactive, pre, post,
summarized, kept, summary?}`) renders as a separator line; the generated
`summary` digest (auto/reactive) rides the event and the line toggles it
open in a ThinkScroll pane (micro carries no summary).  A compacted list is
just messages — `ctx` checkpoints, `parse_resume` and every dialect
projection need nothing.  The B tier rides the same loop: a
`finish=length` turn with text and no calls appends its partial
assistant message + a resume-directly note (cap 3), and the task card
re-minds every 6 rounds through the note channel (`_append_note`).

## Subagents: persistence + the background lane

C1: the CONTINUE checkpoint's `ctx` payload carries an optional
`subagents` section (`snapshot_extra` → `serialize_subagents`: key,
seq, brief, conversation ≤150k chars/child, follow-ups, the child's
active ledger; ≤600k total, oldest dropped) — `parse_resume`
re-validates it and `restore_subagents` re-hydrates the registry with
FRESH child executors (promotion marks restart at zero against them),
so `message_subtask` reaches across a process border.  C2: a
delegation batch past `zjsearch.subagents.auto_background_ms` (default
180s) is PROMOTED: the still-running delegations settle in place
(「still running in the background」), a daemon lane keeps pumping
their timelines into `state.late_events`, and the loop drains the lane
at every round boundary (events) — a settled child promotes + queues
its digest, which the next boundary injects as a
`<task_result subagent="Sn">` user message.  `message_subtask` to a
busy child QUEUES onto `handle.pending_messages`; the settling lane
chains each queued message as a full resume.  The write boundary waits
the lanes bounded (120s) — their digests are already in the writer's
feed via promotion.

## The human-in-the-loop doctrine (the first turn / ask_user / direct_answer)

The agent must NOT plow ahead on a guess: the first-turn teaching block
in the researcher's `<examples>` and the `ask_user` tool spec license
asking the moment the run could miss what the user wants — a genuinely
ambiguous subject, a scope/success criterion only the user can state,
and ALWAYS on high-stakes deliverables (forecasts,
investment/purchase/health/legal) whose assumptions change the answer.

NO FRAMEWORK GATE ASKS OR CLASSIFIES BEFORE THE FIRST TURN (2026-12):
the route's clarify pre-screen, clarify gate, research gate, standalone
follow-up rewrite, depth probe and tier auto-sizing are gone, and the
framework never calls a chat or decision model before the researcher's
first turn (measured: 1 ms from the admission to the first entry's
start).  The model makes three decisions itself in its first turn,
taught by one toolset-gated block: a question that needs no gathering
is answered outright with `direct_answer` (the control tool that
replaced the research gate: a SOLO, usable call ends the research and
one write entry streams the submitted text — no writer call; a mixed or
empty call reaches the executor and settles as an error row), a
question whose subject or success criterion it would have to guess is
settled FIRST with `ask_user`, a request that names a deliverable is
committed with `set_deliverable`; everything else it researches.  Torn
between asking and searching: one quick search that would settle the
doubt beats a question, but a question beats a whole run on a guess.
Guardrails stay: one ask per turn, max 3 questions, never for what a
quick search settles.  SHAPE EQUALITY is a contract: the tool spec
advertises exactly what `gates.sanitize_questions` passes (single/multi
+ 2-4 options; the client's free-text line covers yes/no and open
answers — a type the sanitizer would downgrade must not be offered to
the model).

## The evaluate tool and the retired referee passes (2026-12)

The `evaluate` tool is the decision model's ONE in-run caller (the
browser proxy `POST /api/v1/decision` is the other, outside runs): no
framework pass asks a chat or decision model any more.  Retired with the
pre-flight gates: `plan_review`, the coverage referee, the pre-write
evidence and claim checks (`RefereeMixin`, `referee.py` and the loop's
`pre_write` hook are gone), and the ledger's conflict scan
(`conflict.finding_conflict` -- a fact's `conflict_with` is a
STORED-THREAD shape now; `near_duplicate` stays as the ledger's dedup
gate).  `FEATURE_DEFAULTS` keeps `diversity` and `memory_dedup` only.
What remains is mechanical: dedup, the stall detector, the loop guard,
the budget-tail extension (`gates.extend_budget_gate`), the paid-engine
hold.  The researcher's INSTRUCTIONS teach the verification instead --
every load-bearing claim is checked before the research stops -- and
there is NO continuation nudge (a nudge is a framework gate in
disguise; add one only on evidence that the model skips it).

THE BY-REFERENCE LANE: an evaluate call's `sources: [n, ...]` (max 6)
names gathered sources and the executor attaches their archived text
(`Corpus.texts_for` -- the run's corpus holds every result snippet, read
page and lane answer) to the judged state as numbered excerpts, so the
model pastes no evidence; `state` is optional then, an unknown number is
skipped, and the whole state stays within 6000 chars (the model's own
words keep at most 1500 when sources ride along).  The settlement
carries `refs` (the numbers actually attached) and the feed tells the
model which; the fold keeps `call.refs` and the row resolves them into
its result strip exactly like a re-search's `dupes` -- the ZJDesign
evaluate view renders the judged sources under the verdict cards.

## The DECK output shape (the report machinery on a slide contract)

The deck IS deep research's slide-shaped OUTPUT FORMAT, never a depth of
its own: the dropdown shows THREE tiers and the deep tier carries a
报告|演示文稿 (report|presentation) format pair beside it (`DepthControls` in depth.tsx; the
wire stays `mode: "deep"` + `deck: true` — `report` and `deck` are
mutually exclusive, the report flag wins the ambiguity; legacy
`?mode=deck` URLs still parse).  Everything outline-driven is SHARED with
the report shape: the outline
completion (the `set_deliverable` flip's deck wording -- chapters that
become 1-4 slides), the single-write dialects (`REPORT_DOCUMENT_SHAPE` /
`DECK_DOCUMENT_DIALECT` in writer.py), the `<document_structure>`
skeleton block, CONTINUE's `resume.outline` restore, and the rail's
输出结构 template pick (no model call).  THE UNIFIED SINGLE WRITE: the
write boundary ALWAYS defers to ONE write turn (`synthesizer` in
`api/routes/search.py` resolves shape/template/outline and returns None)
-- report/deck runs stream `answer` deltas.  The `section` event and
per-section buffers are DELETED end-to-end (`core/wire_format.py` EVENTS,
`agent/wire.py` docs, `search_stream.py` `_CONTENT_EVENTS`, the store's
projection/`sections_json.texts`+`think`/`section_think` columns' payload
-- `sections_json` now carries only `{"report": ...}` outline metadata --
and `timeline.ts`'s fold/`LATE_KINDS`; old `section` rows in stored logs
hit the fold's default no-op).  `lib/documentSections.ts` projects that
single `answer` onto the skeleton at render time on BOTH the run page
(`AiSearchRunSection.tsx`) and the knowledge inspector (`InspectorView.tsx`)
so `DocumentView` / `DeckView` mount on live and stored runs alike: a
report strips the leading `# ` H1 (`ReportPaper` renders its own H1) and
two-pass matches `## ` headings to `outline.sections` (exact normalized
titles forward first, paraphrased titles only into unfilled slots between
matched neighbours, unmatched overflow kept on the last section so no
text is lost) while deriving live per-section statuses; a deck maps
`run.answer` to ONE `__slides__` body partition (DeckView mints the cover
itself and compiles `---` pages natively).  Copy-as-markdown rides the same
projected sections.
Differences: no
executive-summary section (the chapters' own closings carry it), and the
first `outline` snapshot carries `shape: "deck"` — the wire has NO new
event, the client fold reads the field (`run.deck`) and swaps
DocumentView for DeckView.

THE SLIDE DIALECT (`prompts/deck.py`): a constrained Marpit subset —
`---` page breaks (NEVER a horizontal rule; the generic
`markdown_surface` teaches `---` as a rule, the dialect block is composed
AFTER it and overrides), `# ` slide titles, 3-6 one-line bullets with
**bold** lead terms and dense [n] citations, compact tables (~5 rows),
callouts, ```mermaid xychart, `<!-- ... -->` speaker notes; FORBIDDEN:
raw HTML, markdown images, front-matter, `<!-- _class -->` style
directives, a document-level title (the cover is client-minted from the
outline).  The renderer compiles model content with `html: false`
(the package `./deck` / `./markdown` compile path) — an injected tag renders as visible escaped
text, which IS the prompt-injection trust model; marpit's directive
comments and speaker-note comments still parse under html:false
(verified against the real kernel).

CLIENT: Deck compilation (`compileDeck`, `deckCallouts`, `MARP_THEME_CSS`
with `#ref-` citation chips and `var(--shiki-light, var(--ink))` fallback)
ships from `@hezhijie0327/zjdesign/markdown` — single source shared with
ZJBlog (no local `src/lib/deck/` fork). `DeckView.tsx` calls
`compileDeck(source, { html: false, math: true, stripPageRule: false })`.
`vite.config.ts` aliases `mathjax-full` and `highlight.js` to
`tools/deck-stubs/empty-dep.cjs` (a Proxy answering anything; the pinned
config — math:"katex" + highlight:()=>"" — never executes those paths;
verified 3.6MB→~0.9MB).  RECHECK THE ALIASES ON KERNEL UPGRADES.
`DeckView.tsx` is the DeckViewer twin with three runtime deltas: (a)
per-part compile+cache — one `div.marpit` container per outline section
(the theme's `div.marpit > section` scoping holds per container),
settled sections never recompile, the streaming tail recompiles at
350 ms, and islands track elements so untouched parts never flick;
(b) citation chips via `citeToLinks` + one delegated click on the canvas
— no second citation tokenizer; (c) NO in-canvas page numbers (marpit's
pagination counters would restart per part) — the control bar's N/total
is the pager.  Paged and stacked (连续 — continuous) modes, dual-track fullscreen,
speaker-notes panel and the print path are the blog viewer's mechanics
verbatim; deck print switches to stacked first and defers
`printDocument` one tick so every page is measured before the clone.

OVERFLOW AUTO-FIT (`deckFit.ts`, twin of ZJBlog's): the compile wraps
every slide body in `.deck-body`; the viewer measures the WRAPPER's
scrollHeight against the section's content box and applies
`transform: scale(s)` + width compensation (`width: 100/s%`) with a 0.5
floor.  Two traps are load-bearing: `section.scrollHeight` clamps to
`clientHeight` and counts padding-bottom — it would mis-fit clean pages
by exactly one padding (measure the wrapper); the default
`transform-origin: center` drifts the scaled page (pin `top left`).
display:none pages can't be measured — pages fit when revealed (page
flips, stacked reveal); mermaid/image late renders re-fit through a
debounced MutationObserver (fit writes style/attributes only — no
observer loop).

PERSISTENCE + EXPORT: the settle writes the report/deck skeleton into
`runs.sections_json.report` (the `deck` flag included) and the
per-section slide markdown into `sections_json.texts` — the knowledge
inspector re-renders the deck through the same DeckView, and its 复制为
Markdown emits `buildDeckMarkdown` (gray-matter head + `deck: true`: a
drop-in ZJBlog deck post the blog re-renders with the SAME kernel).

## Knowledge base (server-side: SQLite + zvec)

The research memory is a SERVER store (`searx/zjsearch/store/`, opt-in
via the `zjsearch.store` settings block): SQLite (`zjsearch.db`, WAL, one
writer lock) owns the relational truth — `threads`, `runs`, `run_events`,
`items` (source/document/call/task/clarify/template), `citations`
(run→source), `memories`, `attachments` (metadata; bytes on disk),
`run_resume`, `usage_events`, `meta` — and zvec owns the two retrieval
indexes (`vectors/items`, `vectors/memories`) with BM25 (jieba) + cosine
vectors.  ONE FOLDER, ONE LIBRARY: `<path>/zjsearch.db`,
`<path>/vectors/`, `<path>/attachments/`; backup, migration or wipe is a
directory operation.

Layers: `store/core/` (db/index/text/rows) -> `store/services/` (reads,
writes, settle) -> `store/pipeline/` (the run projection, primers, tag
normalization) -> `store/api/routes.py` (the HTTP shell).  The HTTP ops
are list/search/recall/ingest/delete; `ingest` carries only the user's
explicit mutations (`memory_*`, `template_*`, `rename_thread`).

- **The server is the ONLY writer of run-derived data**:
  `store/pipeline/projection.py` consumes the wire events the run emits —
  the start row, the `run_events` log (the run's STRUCTURE: text deltas
  are live-only, the `close` row carries the text — the durable boundary
  in the wire protocol section), reader full-text archives, upload
  documents, memory ops, `ctx` checkpoints, the terminal settle
  (runs/items/citations/tags), open-gap memories, primer consolidation and
  the tag-normalization kick.  A detached browser costs nothing; the run
  settles when the server finishes.  The client never posts
  start/settle/archive/events/attachment_save/resume_*.
- **Account scoping**: every table keys on `(account_id, id)` (the
  events/citations on their composite keys) and both zvec collections
  carry `account_id`; zvec document ids are namespaced `account:id`, so
  the same url hash or thread id in two accounts never collides.  The
  source identity is the unique `(account_id, url_hash)` index.
  `db.current_account()` returns `"anonymous"` today; the authentication
  layer replaces that one value and every read/write/delete stays scoped.
- **Retrieval**: `services/reads.py` issues the zvec legs (BM25 + vector),
  fuses them with the existing RRF recipe (`searx/zjsearch/ranking.py`),
  and optionally reranks the head via `ai/llm/rerank.py`; embeddings come
  from `ai/llm/embed.py` on the server.  The embedding backfill is a
  single-flight daemon thread.  `recall_history` reads the store
  IN-PROCESS (no browser round trip), the run's pre-flight context
  (memories/site notes/past sources/uploads/episodes) is assembled
  server-side, and the source cards' cross-session badge is the
  server-computed `pastRefs`.  Settled findings flow their tags back onto
  the cited sources; the graph unions item tags AND the runs' own tags.
- **Client**: `client/zjsearch/src/lib/kb/*` reads the five endpoints
  (HMAC-gated by the page-data token); `live.ts` polls every 2s.  The
  Library header icon shows a danger dot when `/health` is down.  The
  client is READ-ONLY for run data: its only writes are explicit user
  actions (rename/delete/reset, memory edits, templates).
- **Single-writer deployment**: granian runs ONE worker by default and
  zvec takes a process-wide lock; never set `GRANIAN_WORKERS > 1`
  against a local store directory.  The WSGI blocking-thread pool
  defaults to 128 (`webapp.py`): every attached AI stream parks a thread
  for minutes and a parked thread does not hold the GIL — the old
  cores-derived cap of 16 let a dozen viewers starve every request.
- **Memory**: the projection executes the wire ops; exact-body dedupe
  plus a cosine near-dup gate (> .92 reinforces the stored row instead of
  duplicating it), fail-open when embeddings are absent.
- **Schema evolution**: the schema is the ordered SQL series in
  `store/migrations/` (`0001_initial.sql`, `0002_*.sql` ...); boot applies
  every newer file and records the number in `meta.schema_version`.  A
  new table or column is ONE new numbered SQL file -- never an edit to an
  applied file, never an application-code change.
- **Reset**: `/delete reset` clears the current account's rows, its zvec
  docs and its attachment files; the AdminView's 重置数据库 calls it.
- **The browser engine is GONE**: no PGlite/WASM/worker/boot card, no
  browser store; the text policy (`segment_keywords` / `url_hash` /
  `body_segments`) lives in `store/core/text.py`.
## User memory (server-side durable facts)

The `memories` table in the server store holds durable facts about the
user — one flat layer of self-contained sentences.  The wire events are
unchanged: the `memory` tool / post-run extractor emit `memory` ops and
the SERVER projection executes them against the table (save / update /
reinforce / forget).  The near-duplicate gate and the embedding backfill
live server-side (body hash + cosine), so a small model rephrasing the
same fact still settles a duplicate instead of a second row.
## vNext batch 1 (2026-10-09): deliverable entities, living plan, markdown v2

- **THE DELIVERABLE-ENTITY HEURISTIC IS RETIRED** (2026-12): the Cytiva
  case (a "recommend opportunities for Cytiva on RCX's pipelines" request
  that never researched Cytiva itself) was answered by a route-time
  entity screen, an `<deliverable_entities>` prompt block and an entity
  gate on the first `update_plan`; with the framework gates gone the
  MODEL owns the blind spot itself (its plan and the `evaluate` tool) --
  `entity_gate.py`, `uncovered_entities()` and the outline's entity
  paragraph are deleted.
- **THE LIVING PLAN**: update_plan is a full-snapshot replace (2-8 items
  after the harmonization), and the researcher prompt teaches the plan
  as a LIVING HYPOTHESIS -- revise (add/split/merge/reword/drop) by
  resending the complete list whenever cross-checking proves an earlier
  assumption wrong, and a SURPRISE (an unexpected player, a
  contradicting number, an unconsidered facet) is a plan edit, not a
  footnote; the old "system marks done automatically" coverage
  lie is gone from every prompt (statuses are the model's; no referee
  reads them).  A rewrite CARRIES PROVENANCE (`Coverage.carry_provenance`
  moves the outgoing items' gathered-sources counts onto the
  containment-matching rewrites) -- without it every re-plan flickered
  the task card's evidence back to zero.
- **MARKDOWN VOCABULARY IS A MIRROR CONTRACT** (DESIGN.md §5.1): the
  prompts teach exactly what the shared remark chain
  (`client/zjsearch/src/lib/markdownParts.ts`: GFM + ==mark== + emoji +
  callouts + deflist, math lazy) renders -- update DESIGN.md §5.1, then
  the chain, then `spine.markdown_surface()`, in that order.  Report
  sections get the same vocabulary (`SECTION_SYSTEM` composes
  `markdown_surface()`; REPORT_SHAPE carries the form doctrine: matrices
  → tables, numeric series → mermaid `xychart`, verdicts/risks →
  `[!IMPORTANT]`/`[!WARNING]` callouts).  The knowledge inspector renders
  the SAME chain (InspectorMarkdown).  Mermaid 13's chart diagram is
  registered as `xychart` -- the old `xychart-beta` name is GONE and
  falls back to a code block.  Callout styles + themed `mark` live in
  styles/base.css (token-driven, palette-flip and print safe).  The
  taught diagram set is the FULL mermaid 13 registration (21 types +
  xychart) plus the `geojson`/`geojson-nobasemap` map fences -- the
  chain renders more (stl, plantuml, marp embeds, legacy sequence/flow)
  but those stay deliberately UNtaught: raw HTML renders escaped
  (untrusted model output), markdown images are untaught, PlantUML
  calls a PUBLIC rendering service (research content would leak), STL
  has no research use case (teaching it invites invented payloads),
  embedded slides belong to the deck shape, and the mermaid modern
  syntax supersedes sequence/flow.
- **SETTLE HALTS ARE MACHINE KEYS**: the server emits
  `stopped_by_user` / `wrap_grace_ended` (loop `_STOP_HALT`/`_WRAP_HALT`)
  and the client's the package `ai/render/halts` renders them through i18n
  (unknown halt strings stay verbatim -- legacy stored threads keep
  reading).  The GUARD-caused early ends ride `halt_reason` instead
  (closed set `stalled | time_budget | round_budget | loop_detected` --
  `halt` stays the writer-facing prose): the stall detector's verdict is
  a `(note, reason)` pair (progress.py), the round-budget tail and the
  spent-continuation case record theirs, and the run footer shows the
  reason as an amber flag chip so an early wrap is never silent.  THE
  TOOL-CALL LOOP GUARD (loop.py, beside the stall detector -- deer-flow's
  LoopDetectionMiddleware against its blind spot): a round whose calls
  are byte-identical to the previous round's (sorted name+normalized-args
  fingerprint) makes round progress while learning nothing -- the first
  repetition earns ONE `<loop_warning>` user message, the second sets
  `_LOOP_NOTE` + `loop_detected` and the writer answers from what was
  gathered; content-level duplicate refusals only cover
  search_web/reader keys, browser/MCP actions are what the guard catches.  The writer-facing half of the wrap halt is the English
  `_WRAP_NOTE` (the model never sees a key).  Report-synthesized text
  follows the run language (the summary section title, the section-gap
  note) -- no hardcoded Chinese reaches en users.

## vNext batch 2/3 (2026-10-09): transparency, templates, fusion

- **WRITE-PHASE VISIBILITY**: the writer's reasoning surfaces in the
  answer column as the AiAnswerCard TOGGLE language (the writer's thinks
  = every think step after the LAST research calls step, joined --
  reports may reopen entries per section; keyed on the write turn's
  OPEN -- `wrappingUp`, not the phase event: the wire can deliver either
  first and the direct/wrap paths skip the phase spine): expanded while
  the think streams, folded once the answer takes over, and it STAYS
  above the answer/document after the settle as a re-openable 思考过程 (thinking process)
  header -- it never folds back into the research record (a settled
  think readable only inside the folded 研究过程 (research process) box read as content
  loss).  The outline shapes surface it at the document's top once
  SETTLED only -- while a report/deck writes, the document itself is
  the progress surface and an expanded think pane above it would fight
  it for the column.
- **REPORT/DECK TEMPLATES**: presets live CLIENT-side
  (`aiSearch/reportTemplates.ts` -- REPORT shape: 商业情报 (business intelligence)/尽调 (due diligence)/竞品对比 (competitive comparison)/
  行业综述 (industry overview); DECK shape (sections = presentation chapters, each chapter's
  1-4 slides the model's): 项目汇报 (project report)/方案介绍 (proposal introduction)/行业分享 (industry sharing)); every template
  carries `shape` (aicontracts `TemplateShape`), the locked
  FileText|Presentation icon split lives in
  `TEMPLATE_SHAPE_ICONS`; the server stays STATELESS (`parse_template`
  validates (and ignores the `shape` key); the
  write boundary builds the template's skeleton from its own sections --
  the structure is binding, an `optional` section with no title drops,
  the writer adapts the wording to the question).  THE PICK IS RUN-TIME
  ONLY: the start
  request carries no template and the hero carries NO picker (the old
  `?template=` URL param is gone) -- the choice lives in the run rail's
  输出结构 card after the research starts (see the vNext finishers
  below); the card is SHAPE-AWARE (templatesForShape: the run's shape
  filters presets AND user rows; the free option reads 智能报告 (smart report) /
  智能PPT (smart PPT) per shape).
- **The knowledge store**: `RunSnapshot.outline` settles into `run.meta.report`
  (title/subtitle/section statuses) -- the knowledge base knows the
  document's shape without replaying the event log.
- **OVERVIEW HAS NO REPORT ACTION**: the AI Overview card's done-state cluster
  carries NO 生成深度报告 (deep report) button -- it and its `host.search`
  upgrade jump were removed by owner decision (2026-12-25); `OverviewCard`'s
  `host` prop is `Pick<AiHost, "followupThread">` only.  An overview run
  (`mode: "overview"`, the zero-tool single-write branch of `/runs`) emits
  its full seeded source list (results + infobox + direct answers + recalled
  pages, with snippets/favicons) as a `sources` wire event via the `Ndjson`
  `preamble`, so both `run_events` replay (thread page, share lane) and the
  store's `items`/`citations` persist the exact `[n]` sources the model
  cites.  DocumentView's TOC scroll-spies (IntersectionObserver,
  upper-third band).
- **CROSS-SECTION DEDUP**: `corpus.pack(avoid=...)` demotes chunks whose
  vectors clear the shared 0.92 repeat floor against already-written
  section heads (one batch embed per section, fail-open).  The citation
  gate samples 3..6 claims by section length.  THE CROSS-SECTION
  WORKSPACE (the IterResearch refinement): beyond `<previous_section_tail>`
  (the previous section's last 600 chars), every EARLIER written section
  contributes its title + first ~200 chars as an
  `<earlier_sections_digest>` row -- a later section writes against ALL
  prior positions, not just the previous one's ending; purely mechanical
  (zero extra model calls), and the executive summary's call (no
  prev_tail) digests EVERYTHING.
- **SEARCH QUALITY LOOP**: the ranking cascade reports `no_signal` /
  head duplicate ratio; a search that matched nothing textually or came
  back >60% near-duplicates appends a REPHRASE-ADVICE note to its own
  feed.  An EMPTY result set gets its own explicit ZERO verdict (distinct
  from the no-signal note, which also fires for results without textual
  signal): "this query returned ZERO results -- rewrite it ... never
  repeat it verbatim -- the duplicate guard will refuse"; the model must
  know the engine found NOTHING so it rewrites instead of re-reading an
  empty page.  `RERANK_HEAD` is 30 (the whole engine fan-out rides the
  cross-encoder); searx's `result.score` joins the BM25 fusion as a
  third RRF leg (0.4 -- authority prior, tie-break only, fail-open).

## vNext finishers (2026-10-09): user templates, live structure control, report face

- **USER-DEFINED TEMPLATES** live as server `items` rows of kind `template`
  (lib/kb/templates.ts -- the same store as the research memory, the
  owner's call over a localStorage sketch; the body JSON is
  `{shape, sections}` -- a legacy BARE array reads as "report").
  MANAGEMENT lives in the knowledge drawer's 模板 (templates) tab
  (`TemplateManagerPanel` -- a STRUCTURED editor: name + the
  报告|演示文稿 shape pair + section rows: title / brief / key-questions /
  optional (deck rows title CHAPTERS), add+remove, 2-10; new, edit and
  delete; the list filters by shape chips and searches names AND section
  titles) -- library work stays in the library, NOT a hero dialog.  A
  user template and a preset reach the
  identical server adaptation gate through the same rail pick.
- **THE RAIL'S 输出结构 CONTROL**: a report/deck run's right rail carries the
  output-structure card through the WHOLE run, and the structure is FIXED
  once the writer takes over.  Before the write boundary it is the
  PICKER (while the research streams or the run awaits clarify -- THE only
  template
  surface, the hero
  has none); the list is ONE MERGED LIST (the free 智能报告/智能PPT pair
  pinned top, then presets and user templates report and deck side by
  side, the locked shape icons the only shape signal), everything
  TWO-STEP (a click only PREVIEWS, the 确认切换 (confirm switch) pill submits).  From the
  write boundary on the card is READ-ONLY and NEVER hides: the outline
  landed → `ActiveStructureCard` (the StructureFace identity -- the
  template's own name or the free shape's label + description -- over
  the numbered section rows with live per-section status marks,
  persisting into the settled record); the writer runs WITHOUT a
  skeleton (the model never committed one), the run was
  interrupted pre-outline, or a replay → `StructureIdentityCard` (the
  shape identity alone -- before this card the structure simply
  vanished after the output and the user could not tell what had been
  used).  The identity is HONEST data: the flip's outline completion and
  the synthesizer's template skeleton stamp
  the template's name into the skeleton, the `outline` wire event
  carries it (`template`), the client stores it on `run.outline` and the
  CONTINUE's `resume.outline` round-trips it (`restored_outline`
  preserves it) -- so a resumed report keeps its identity face.  The
  picker card is the rail's row language: the PICKED template's
  own section list as numbered rows (可选 (optional) markers on droppable sections,
  the section count in the header; free outline = one muted state line
  `ai_output_structure_free` / the deck's `template_deck_hint`).  Picking POSTs `run/control
  {action:"template"}`; ControlBox holds ONE pending template and the
  SYNTHESIZER consumes it at the write boundary: the template skeleton is
  built from the pick's own sections WITHOUT a model call and announced
  there (the client TOC follows).
  Research keeps its own ledger either way; only the document's shape
  changes.  The lane is naturally writer-safe: the consume is one-shot,
  and once the write phase owns the loop nothing reads it (the picker's
  gate is `stage !== "write"` -- the writer's takeover closes it even
  when no outline will ever land).
- **THE KNOWLEDGE BASE'S REPORT FACE**: `thread_head.reports` (idempotent
  ALTER + recompute from `meta->'report'` at both upserts) drives the
  directory's 报告 (report) ×N badge, a 报告 filter chip, and the run inspector's
  reading TOC (the settled outline above the glued answer).
- **METADATA RECALL** (batch 3.3): the client's pre-run recall distills
  to `history_topics` (titles only, ≤8) and the flip's outline completion
  receives a
  `<prior_research_topics>` block -- build on, refresh, or differentiate
  from adjacent past work; metadata only, the researcher-feed red line
  untouched.

## Thread titles (2026-10-09): writer-generated, manually final

- **THE WRITER TITLES THE RESEARCH**: the related fence's contract is now
  `{"title": ..., "questions": [...]}` -- one short subject noun phrase
  (8-20 chars, answer language) written by the same completion that wrote
  the answer; report runs' title candidate is the outline editor's own
  title.  The fence parse splits `parse_related_title`; `_fence` emits a
  new wire event `title` (closed set + LATE set).
- **THE TITLE STANDS AS WRITTEN** (`SettleTail._title_pass`, 2026-12: the
  decision noul that judged it is gone): the candidate is the writer's
  fence title or the report's outline title; MISSING falls to one small
  generation completion (`gates.generate_title`, outline-title hint,
  fail-open -- two attempts); a dead transport leaves the client's
  mechanical derive (first question clause, 24 chars) standing.
- **PRIORITY CHAIN** at the thread_head projection, behind the NEW
  `title_manual` lock (idempotent ALTER): manual rename > writer fence
  title > outline title > mechanical derive.  `renameThread()` sets both;
  the knowledge directory's thread rows carry an inline rename (pencil,
  Enter saves / Escape cancels) and a renamed title survives every settle.

## Deck becomes a FORMAT, not a depth (2026-10-11): the three-tier recomposition

- **THE DEPTH DROPDOWN IS THREE TIERS AGAIN** (极速/均衡/深度调研 — speed/balanced/deep research),
  and the composer carries NOTHING BUT depth: the output format is
  decided INSIDE the run at the rail's 输出结构 picker (智能报告 /
  智能PPT free options + deck templates flip the shape with the
  two-step confirm) -- an earlier revision put a 报告|演示文稿 chip pair
  beside the dropdown in all three composers, and it was REMOVED once
  the unified picker owned the decision (two places deciding one thing
  read as redundancy).  Picking the deep tier keeps the current format
  (a first entry lands on 报告).  The wire
  union (`AiSearchMode` = speed|balanced|report|deck) and the `mode`
  URL param are UNCHANGED -- stored threads, continue's mode lock and
  `?mode=deck` links all keep working; the change is the picker's
  presentation only.  Zero Python: the server always was
  `mode: "deep"` + shape flags.
- **THE SHAPE SPLIT IS TYPED**: `TemplateShape` ("report"|"deck") on
  every template -- presets tagged, user rows pick theirs in the manager
  editor (报告|演示文稿 pair; a legacy bare-array body reads as
  "report").  `templatesForShape()` filters the rail's 输出结构 list per
  run shape; the free option reads 智能报告 (report) / 智能PPT (deck,
  sub = `template_deck_hint` 大纲定章节，每章 1-4 页由模型撰写 (the outline sets the chapters; the model writes each chapter's 1-4 slides)); the
  THREE deck presets (项目汇报/方案介绍/行业分享) write presentation-
  cadence chapters.  THE ICON SPLIT IS LOCKED:
  `TEMPLATE_SHAPE_ICONS` (report=FileText, deck=Presentation) is the one
  source -- the rail picker's option rows, the manager's list rows and
  the editor's shape pair all draw from it.

## The AI debug stages — the simulator and its coverage contract

TWO addresses, no query flags (both 404 unless the deployment opts
in with `zjsearch.feature.debug.enabled: true` — the client-settable
theme preference is a second fence, never the only one):
`/debug/thread` (the literal
`debug` thread id -- the route special-cases it before the UUID regex
and the client diverts on `data.thread === "debug"`) replays wire-event
SCRIPTS (`src/features/ai/engine/debug/` -- ONE module per
scenario; the catalog and its COVERAGE MAP live in `debug/scenarios.ts`)
through the REAL fold and the REAL run
section, and `/debug/overview` (a SYNTHETIC host -- the real
AI Overview card lives on the results page and has no route of its own)
replays the card's RAW stream chunks through the REAL `AiAnswerCard`
(`AI_OVERVIEW_SCENARIOS`: streaming mid-states, citation chips, the
fence splitter, the trailing run-meta sentinel, the failed settle).
Both share the transport scrubber (drag / step / replay -- every
intermediate state is a freezable QA surface) and the same gated shell
family.  THE RULE: a new tool row, wire event or state ships with a
fixture in the same change -- if the simulator can't show it, the UI
can't render it.

THE FIXTURES ARE DEMO MATERIAL, NEVER A REAL CASE (2026-11-24): every
scenario is set in one fictional place -- a school paper-plane club --
with invented numbers and `example.com`-style pages, so the stage shows
every surface without telling a reader what anyone actually researches.
Keep new fixtures inside that universe (or an equally fictional one).
`[n]` is the order a page JOINS the registry, so a scenario never
hard-codes a number: it draws its pages from `PAGES` through a
`sourceBook()` (`S.join` builds the `sources` event, `S.cite` the
prose's [n] marks, `S.reserve` numbers the pages a call's own arguments
cite before their round gathers them); a `clarifyTail` builds its own
book inside the function.  The calendar payloads (`debug/calendar.ts`)
are FUNCTIONAL data computed by the real tools against the demo clock --
regenerate them, never hand-edit.

Scenario inventory (22, ONE surface each -- there is no kitchen-sink;
the table in `debug/scenarios.ts` is the source of truth):
`report` (the DEFAULT: attachments · the model-committed outline landing
at the flip · section streaming with reasoning · unwritten sections at
the settle), `direct` (the `direct_answer` control tool: a no-research
question answered in the first turn), `search`
(search_web ok/error/duplicate · list_engines inventory · search_tools
· recall_history · update_plan · findings superseded · a gap ·
plan sources · a task left pending at the settle), `tools` (calculate ·
clock · calendar ×4 · evaluate · build_table ok + error + artifact ·
inspect_image · ask_user recorded · memory ×4 · mcp · the decision
card, evaluate alone), `batch-read` (background tabs × multi-index read with a FAILED
tab × viewport × an open that dies), `browser-ops` (annotated frame ×
tab strip × scroll-to-text × fetch × multi click-through ×
browser-minted sources), `browser` (the login collaboration: mirror
frames × wait_user × aimed screenshots, then hover / select / drag /
type / press / history / scroll / snapshot), the DECK shape (`deck`:
mode deck: Smart PPT picker + deck presets
pre-outline, `shape: "deck"` flip to DeckView, slide-markdown chapters,
the settled chapter structure card), `shape-flip` (the reader's deck
pick steering a report-born run), `model-flip` (set_deliverable:
balanced → report), `rewrite` (a section cut mid-sentence → the
post-settle rewrite), panorama (`panorama`: gallery + related/title/
memory/tags + gates usage), steer, subagents (`sub`, and `sub-pending`
for the interrupted sweep), the paid-engine hold → ask_user → approved
re-run (`paid`), awaiting/clarify (`awaiting`; `clarifyTail` replays the
continuation), the pasted brief (`longtext`), balanced single-write
(`done`), the durable-boundary replay (`replay`: no text deltas, every
entry's whole text on its close), stopped (title lock), failed (receipt +
continue).
Writer-think coverage: the
write turns of the report/balanced/deck scenarios carry `think` deltas,
QA-ing the 思考过程 toggle (expanded live pre-outline, folded at the
answer, settled at the document top).

BEFORE COMMITTING a fixture change, replay through the REAL fold without
a browser: bundle a tiny entry (imports `DEBUG_SCENARIOS` +
`applyEvent`) with rolldown and the `@` alias, then fold every scenario
at EVERY prefix the way the stage scrubs -- it must not throw, every
run must settle, a DONE run must leave no `interrupted` row (a `calls`
batch whose id is not its entry's id never settles), and every `[n]`
in the prose must resolve to a gathered source with the numbering
running 1..N.  The fold cannot see a component's expectations, so a
browser pass over every scenario is still the last gate.

Coverage notes from the 2026-10-11 audit: every wire kind except the
storage-only `ctx` has a fixture (ctx never renders -- it upserts the
resume checkpoint); `run.direct` is a DEAD flag (declared, gated on in
two places, never assigned by the fold) -- a speed run renders exactly
like the balanced fixture until that changes; keepalive/attach are
transport-layer and out of the fold's scope.

CONTINUE AFTER A WRITER-PHASE DEATH + RUN DELETE (2026-10-11): the
continue contract covers the WRITER phase now -- continueRun relaxes its
answer guard (a report/deck's partial document MAY continue; only an
answered single-write is terminal) and a dead run whose stage is write
marks the resume `write_direct` -- the route swaps in RESUME_NOTE_WRITE
(gathering DONE, no new searches, wrap up from the material above; at
most one targeted search on a red-line gap), so the resumed run goes
STRAIGHT back into the writer instead of re-researching.  The
no-checkpoint legacy fallback (a NEW run seeded with the findings as the
clarified direction) remains for pre-feature rows only.  RUN DELETE:
the run header carries a hover trash (two-step inline confirm -- armed
danger pill + cancel, 4s auto-disarm); deleteRunData drops the run's evt
rows, head row, runctx and every knowledge row tied to the run
(run/source_ref/answer/attachment), then recomputes the thread_head
counters (a zero-run thread leaves the directory); the
client.delete_run fold drops the section from the timeline in memory.
RESEARCH-FEED ROWS CARRY FULL URLs (2026-10-11, real-config finding):
the feed line used `[n] netloc: title` -- the researcher could see hosts
but never paths, and burned rounds guessing reader targets ("search
again with site:... just to get a URL") or detouring through browser
SERPs.  All four line templates now print `url or netloc` -- the raw
result URL in place of the bare host (~30-60 chars/row, the reader aims
directly).  BROWSER BEHIND A MITM PROXY / CERT VALIDATION OFF BY
DEFAULT (2026-10-12): the engine launches with `ignore_https_errors:
True` -- expired/self-signed certs and TLS-intercepting corporate
proxies (SEC_ERROR_UNKNOWN_ISSUER) are dead reads on the long-tail
pages the reader exists for, not pages to refuse;
`zjsearch.browser.params: {ignore_https_errors: false}` restores strict
validation (the params passthrough reaches playwright's
launch_persistent_context verbatim via launch_options' catch-all
spread).  THE EXTERNAL-TRUST-SOURCE DEAD END (2026-11-24, wired up in
WSL against Linux camoucat (the camoucat-era build 159.0-beta.43) — the same family as the
Docker image — with a local self-signed HTTPS service as the verdict
probe): every programmatic lane to give camoucat an external trust
bundle measured DEAD.  (1) The CAMOU_CONFIG `certificatePaths` /
`certificates` properties are DECLARED in the build's properties.json
and survive the whole launch chain into the `CAMOU_CONFIG_1..n` env
payload, but the browser never applies them — a self-signed root rides
both keys and the strict-validation probe still dies with
SSL_ERROR_UNKNOWN.  (2) The Firefox enterprise-policies lane
(`<bundledir>/distribution/policies.json` → `Certificates.Install`) is
WORSE: with the file present the browser's navigation wedges outright
(even `about:policies` times out) — camoucat's patches break the
policies engine.  (3) NSS `certutil -A -t "CT,,"` imports into the
persistent profile's cert9.db (Ubuntu libnss3-tools extracted without
root, LD_LIBRARY_PATH against the bundle's own NSS libs) list the roots
correctly but Firefox still rejects the probe — AND a CONTROL test on
clean playwright Firefox 145 with a fresh profile fails the same way,
so it is not a camoucat quirk: the certutil-on-a-prepared-profile
recipe itself does not earn trust on current Firefox.  (4) The
OS-system-store lane — `security.enterprise_roots.enabled: true` plus
the root installed via `update-ca-certificates`, then the full
p11-kit machinery (p11-kit-trust.so registered into the profile's
secmod.db via `modutil -add -libfile`, the root as a
`/etc/pki/p11-kit/*.p11-kit` anchor visible in `trust list` as the
"System Trust" token) — ALSO fails the probe: Firefox on Linux does
not honor the OS store this way (the policies `SecurityDevices`
documented channel is the only official one, and policies wedge
camoucat per (2)).  Until a lane
verifies LIVE, the engine default stays accept-all; strict validation
remains the deployment's explicit `params` call.  One real fix DID
land from this session: `_merge_params` MERGES a params `config` dict
over the code-built one instead of letting the shallow update silently
drop its keys (any future trust-source retry needs that merge).  SAME DAY, THE TOOL MERGED: web_reader folded into browse
(ONE tool, polymorphic `read` — see THE BROWSER-USE MERGE below), and
the cross-references name the merged tool only (search_web's spec:
"the browse tool's read reads that page in full … the same tool is
a real interactive browser -- open and drive sites with it directly";
the researcher prompt's change-the-instrument note says "the browser
session").

THE THREAD SUB-TOPIC CONTRACT (2026-10-11, layered): a thread is ONE
main run (root, undeletable) plus sub-topic follow-ups, and the
follow-ups carry the thread's material in THREE layers --
(1) LEDGER (default, every follow-up): the client gathers all prior
runs' active findings + open gaps (dedup, cap 40+12) into
`thread_ledger` on the request body; the route validates/caps and
`initial_messages(thread_ledger=...)` renders a `<thread_context>` block
in the researcher's run_context (`<established>` facts -- build on them,
never re-research without cause, re-affirm into your own ledger --
`<open_gaps>` -- cover the ones this question touches); (2) ATTACHMENTS
(thread-scoped): FILE attachments attached earlier in the thread
auto-ride every follow-up (dedup by name, cap 6, removable from the
run's own picker; images stay run-scoped) -- a domain framework pinned
once covers the whole thread (the researcher's `<attached_file>` block
already renders their full text); (3) DEEP CONTINUE (opt-in, machinery
exists): resume the last run's exact conversation with the new question
-- the write-direct/normal continue path.  Raw whole-transcript
concatenation across runs is deliberately NOT the default (a deep run's
transcript is six figures of chars -- every follow-up would pay it as
input; the ledger is the distilled cross-run state, compaction's
cross-run twin).

THE UNIFIED PICKER — ONE LIST, EVERYTHING TWO-STEP: the rail's
输出结构 card (research phase, pre-outline) has NO shape filter — ONE
merged list leads with the two free options (智能报告 / 智能PPT, pinned,
each wearing its shape icon) and then every preset + user template side
by side (the locked FileText|Presentation icons are the only shape
signal).  EVERY pick is TWO-STEP: clicking an option only PREVIEWS (the
trigger + section rows mirror it, nothing is sent — users clicking
around to look must never fire a control); the explicit 确认切换到{name} (confirm switch to {name})
pill (with an explicit cancel) submits.  Submitting an option whose
shape differs from the run's ALSO posts `run/control
{action:"shape", shape, lang}` —
`ControlBox.set_shape()` parks the write-boundary shape (the synthesizer
rebinds its dialect at the boundary via `take_deck`: section prompt, the
claim gate's sampling window, executive summary added/dropped, the
snapshot's `shape` field → the client swaps DocumentView/DeckView off
the SNAPSHOT, `run.mode` stays the request-time value), and — only on a
REAL flip (`set_shape` returns changed; flip-flops never burn guide
slots) — a canonical server-worded steer notice joins the guide queue so
the RESEARCHER's remaining rounds adapt (slide-ready points vs narrative
evidence; `lang` picks the wording).  Best-effort: a full guide queue
never blocks the flip.  Picking a FREE option posts action=template
WITHOUT a payload → `ControlBox.clear_template()` withdraws a previous
pick (the free outline stands) plus the shape flip when needed.  The
outline itself is NOT re-minted (its section titles work as either
shape's chapters; the model's committed skeleton stands); the pick
window closes when the outline lands (the card swaps to the active-
structure view).  Fixture: the 形状切换 (shape switch) scenario (steer row + the
flipped outline rendering DeckView on a report-mode run).

## OPS RULE: never restart an instance while runs are streaming

The run host decouples runs from CLIENT connections, but the run's
driver thread lives ON the server process -- a restart kills every
in-flight run (the client shows 搜索失败 (search failed); the stored checkpoint makes it
resumable via 继续, but the in-flight work is lost).  Before ANY
instance restart: check the thread pages for streaming runs (or ask the
user); defer the restart until they settle.  Discovered live when a
real-config deck run at 74 calls died to a routine restart.

## Custom plugin behaviour (server side, keep with the theme)

- `unit_converter` / `currency_convert`: value-less queries ("kg to lb",
  "usd to cny") convert **1** by default.  The keyword split takes the FIRST
  keyword word and answers that ONE pair, cutting the to-side at the next
  keyword: "5 usd to eur in gbp" answers usd→eur — never a later keyword's
  re-pairing (usd→gbp), and never duplicate answers.  Both ship the
  sibling-unit table so the client converter can re-pair without new
  requests.
- `advanced_search_syntax` is a query-operator POST-FILTER engine, not a
  pass-through: it parses `site:`/`-site:` (subdomain-aware), `filetype:`
  (URL path extension), `before:`/`after:` (vs `publishedDate`),
  `intitle:`/`inurl:`/`intext:`, `+term`/`-term` (each also as `/regex/`),
  `"exact phrase"` and a remaining-plain-terms OR filter, strips all of them
  — plus bang/language tokens (`!wp`, `:fr`) — from the query the engines
  receive, then enforces every constraint authoritatively in `on_result`
  regardless of engine support.  Word terms use `\b` boundaries for ASCII
  but SUBSTRING for CJK: word boundaries never fire inside unspaced CJK
  text, so `\b教程\b` ("tutorial") would make `+教程`/`intitle:教程` drop every result
  and `-教程` exclude nothing (see `_word_matcher`).  A domain-shaped bare
  `-word` ("test -wikipedia.org") is ALSO promoted into the site-exclude
  set — the plain -word matcher runs against title+content only, so the
  domain would otherwise survive on every result whose text never spells
  it out (number-like words such as `-1.5` match the shape too, but
  promoting them excludes a host nobody has; the word matcher still runs).
  A query that cleans to nothing (a bare `site:host`) sends the
  include-domain(s) as the engine query instead of the literal operator
  string.  It must be active wherever the theme ships — the help dialog
  documents the operators — so it is enabled in
  `client/zjsearch/dev-settings.yml`; a deployment host has to enable it
  in its own settings (the upstream `searx/settings.yml` is left
  untouched by the theme).
- `bm25_reranker` (internal, bm25s): post_search BM25 reranking of the
  merged results — the ranking primitives (CJK-aware tokenization, title
  weight, weighted reciprocal-rank fusion, the zero-signal guard) live in
  `searx/zjsearch/ranking.py`, the fork's ONE ranking core shared with
  the AI feed's cascade and the `/zjsearch/suggest` endpoint; this plugin
  is the classic page's adapter (it reads the result fields, ranks, and
  rewrites each result's `positions` before the container closes).  The
  fusion is BM25 1.0 vs engine order 0.25, k=60; when no query term
  matches any result the engine order stands.  Depends on `bm25s`
  (requirements.txt).  Toggle via the preferences plugin switch;
  per-request A/B with `&disabled_plugins=bm25_reranker`.
- `time_zone`: an unknown location is silence (ValueError swallowed), not a
  plugin error.  The filler word "in" is stripped from the search term, so
  "time in tokyo" resolves like "time tokyo" instead of going silent.
- `calculate` (AI tool, `searx/zjsearch/ai/tools/calculate.py`):
  the researcher's NON-NEGOTIABLE number rule — every non-trivial figure
  (ratios, growth, averages, financial/forecast math) goes through the
  tool, never in-head; the `<calculate>` prompt block names earnings and
  forecast material explicitly.  The writer/overview have NO tools, so
  the spine's `<figures>` rule does the honest second half: derive only
  from cited inputs, keep the derivation visible, never present a
  computed number as if a source stated it.
- `inspect_image` (AI tool, `searx/zjsearch/ai/tools/inspect_image.py`):
  the researcher's eyes — a feed source line carrying an `img=` mark:
  the tool fetches that image and feeds it back as the next round's
  user message (user turns accept image parts in every dialect).
  SSRF-gated; image transport follows the `zjsearch.llm.images`
  setting (`base64`: server-side fetch inlined, the default; `url`:
  the public reference passed straight through for the endpoint to
  fetch itself).
- `stock_quote`: `$AAPL`, `AAPL stock` render the `Stock.tsx` DDG-style
  card: price hero, change with the locale's red/green convention (zh-CN:
  red up), range pills (1D/5D/1M/YTD/1Y/5Y/MAX, all series pre-fetched in
  one parallel round), prev-close reference line, last-price tag and a
  statistics grid (open/high/low/52W/P-E/market-cap/avg-volume; PE is CN/HK
  only).  Data: eastmoney first, with automatic fallback to tencent when
  eastmoney fails or does not know the listing (tencent's history
  endpoints are unreliable for non-CN/HK symbols).  60 s in-process cache;
  any resolve/fetch failure is silence.  The answer text doubles as the
  no-JS/RSS form of the quote.

## DashScope + typesafe decision surface (alibaba families)

The SDK registry gained the DASHSCOPE family (``zjsearch.llm.sdk:
dashscope``, `llm/sdk/dashscope.py`) and the typesafe decision family
(`llm/sdk/typesafe.py`): the native qwen Generation API
(thinking via ``reasoning_content``, function calling, mm auto-routing --
a parts message carrying an image turns the call into
MultiModalConversation, and ``zjsearch.llm.surface: multimodal`` forces
that surface for every turn) plus TextEmbedding through the same bound
surface (``zjsearch.embedding.sdk: dashscope``, the width rides
``params.dimension``).  base_url rides VERBATIM (a dedicated MaaS
workspace includes its own ``/api/v1``).  Wire facts, probed LIVE on a
dedicated workspace (2026-10):

- The workspace proxies the native text-generation path for its DEPLOYED
  models (qwen-plus / qwen-flash / qwen-turbo / qwen-max) plus the
  native embedding + rerank paths; a model it does not deploy answers
  the native path with a 400 ``url error`` (surfaced loudly by the
  pump).  A workspace without the native chat path still takes
  ``sdk: openai.chat_completions`` with
  ``base_url: {workspace}/compatible-mode/v1``.
- The qwen3.8/3.7 **plus/flash models are MULTIMODAL-NATIVE**: even
  text-only turns serve ONLY on the multimodal-generation endpoint (the
  text-generation path 400s ``url error`` for them) -- set
  ``surface: multimodal``.  The mm surface's native parts are
  ``{"text": ...}`` / ``{"image": <url>}`` (NO ``type`` discriminator --
  the openai-style part shape is the COMPATIBLE API's), its stream
  chunks carry ``content`` as a parts list, and it speaks tools +
  ``response_format`` + thinking natively.
- Stream fragments accumulate on ``choices[0].MESSAGE`` (never a
  ``delta``): first fragment carries id+name, later ones the
  ``arguments`` increment plus ``index``.  Idle chunks say the STRING
  ``finish_reason: "null"``.  Usage: the cache hit rides
  ``prompt_tokens_details.cached_tokens`` and a reasoning model's
  thinking spend ``output_tokens_details.reasoning_tokens`` (the
  canonical ``thoughts`` bucket).
- The reasoning echo rides the shared ``zjsearch.llm.reasoning_passback``
  flag: qwen3.8's ``preserve_thinking`` defaults true and REQUIRES the
  full history ``reasoning_content`` echo (GLM's preserved thinking the
  same; the ``preserve_thinking`` / ``clear_thinking`` knobs themselves
  ride ``params`` verbatim).
- Embeddings: the native TextEmbedding path (``params.dimension`` is
  DashScope's width key -- ``llm/config.dimensions`` reads it per
  family; ``text_type`` / ``output_type`` / ``instruct`` ride the params
  passthrough) and the MultiModal-Embedding path via
  ``zjsearch.embedding.surface: multimodal`` (input items become
  ``{"text": ...}`` parts, results key on ``index`` not ``text_index``,
  the dimension kwarg goes out only when the params set one -- several
  mm models fix their width and reject the parameter).  ``instruct`` on
  TextReRank rides ``zjsearch.rerank.extra_body``; both rerank legs
  (openai + dashscope) honor the block's ``extra_headers`` /
  ``extra_body``.
- qwen-family models IMITATE transcript-style few-shots: a
  ``User:/You:/Action:`` example block teaches them to WRITE the calls
  into their text output (ReAct text, zero native calls -- probed).
  The researcher's ``<examples>`` block is therefore RECIPES (situation +
  calls as tool semantics) plus an explicit "a call written in text
  executes nothing" line; with it qwen-plus/3.8-flash call natively 3/3.

RERANK (`zjsearch.rerank.sdk`): TWO wires -- ``dashscope`` (native
TextReRank leg, living on the DashscopeSdk family surface like
Generation / TextEmbedding) and ``openai`` (the default: the OpenAI
SDK's generic ``client.post(<path>)`` serving ANY HTTP-shape gateway --
``DEFAULT_PATH`` is ``/rerank``, the industry convention (Cohere / Jina
/ bigmodel / SiliconFlow); the dashscope compatible-api's ``/reranks``
is the documented outlier, overridden with ``path: /reranks``; the
cohere PYTHON SDK itself was evaluated and REJECTED: its fixed /v1|v2
path convention misses every gateway shape we serve).  The provider
legs live in `llm/rerank.py` (the rerank SERVICE: config + wires); the
cascade POLICY (BM25 fusion, head selection, splice) stays in
`tasks/search/rank.py`.

The DECISION capability (`zjsearch.decision`,
`llm/decision.py` + `api/routes/decision.py`: ``POST
/api/v1/decision``, HMAC-gated like the embed proxy): one forward
pass answers NAMED questions about a state -- choice / score / noul,
each with its probability distribution -- no text generation.  TWO SDK
families, pre-embedded selection (`zjsearch.decision.sdk`, the registry
+ package gate are the seam for the next): ``typesafe`` (default; that
vendor's own API is their "SystemOne" endpoint, ``/v1/systemone``) and
``openai`` (`llm/sdk/openai.py` -- OpenAI's ``/v1/decisions`` endpoint
through the typed ``client.decisions.create``, openai >= 3.26).  The
family surfaces follow the embedding service's ``embed()`` pattern: the
method is ``decide(state, questions, timeout)`` on each family module's
class, `evaluate()` resolves the family and returns JSON-safe answers in
the SAME canonical shapes whatever the family (the SDKs' typed models
downgrade through model_dump / the openai wire mapping), so no consumer
knows which served: noul -> ``predicate`` (the yes probability IS the
condition probability), choice criteria -> ``choices``, score criteria
-> ``levels``; back from the wire, choice/score answers carry
``probabilities`` and score regains its ``legend`` from the per-level
data, a ``refusal`` keeps its name as ``{"type": "refusal"}`` (the
consumers' fail-open reads it as no-verdict).  base_url per family
convention: the typesafe workspace serves
``{workspace}/compatible-mode/v1/systemone`` -- ``base_url`` ends at
``.../compatible-mode`` (the SDK appends ``/v1/systemone``); the openai
family takes the ``.../v1`` root (the SDK appends ``/decisions``,
absent rides the public endpoint).  A question the Decisions wire
cannot express (a choice with <2 options, a score with <2 levels) drops
on the openai family -- its answer stays absent, the consumers'
fail-open covers it -- because a malformed question would 400 the
WHOLE request.  IMAGES (both families take pictures): ``evaluate(...,
images=[urls])`` resolves each URL (data or public http/https through
``guard.public_url_rejection`` -- the model names URLs, the server
fetches) into assets the state/instructions reference as PLAIN
``image-1..N`` text: the typesafe family ships the vendor's top-level
``assets`` map + the ``TypeSafe-Danger-Zone-Images`` gate header
(reference strings matched verbatim; an unreferenced asset 400s), the
openai family attaches data-URL ``input_image`` parts in the same
order.  The resolver drops unusable pictures instead of failing the
call (SSRF-refused, non-image, over 6 MiB, below the 256px/78,400px
geometry floor) and DOWNSCALES the oversized into the
1568px/2.4MP window; a dropped image leaves an ORDINAL GAP so the
caller's ``image-2`` mention keeps pointing at the same picture;
webp/gif transcode to PNG and in-window PNG/JPEG bytes ride verbatim
(PIL optional -- without it only the wire-native formats pass,
unchecked).  The evaluate TOOL gains ``images`` (url strings off the
gathered material, cap ``decision.MAX_IMAGES``, parsed as a third
tuple element); the browser proxy + ``lib/decision.ts``'s ``decide()``
carry the same optional list.  USAGE COVERAGE (every model spend lands
in the settle's usage): ONE run-scoped ledger --
``llm.accounts.ModelAccount``, owned by the Searches state and passed
with the call -- carries every model class (run attribution is
explicit: the model services are stateless module functions and a
process serves concurrent runs, while an ambient context would have to
survive the gather workers, the dispatch pools and the driver thread --
the flask-context lesson).  The SERVICES parse their own wire usage and
record (family knowledge stays in the family -- the decision family
surfaces even bind the account at factory time and self-record, so no
evaluate call site folds a bucket): ``rerank`` / ``decision`` /
``embedding`` from their endpoints, and the LLM's small structured
completions (``gates``) from ``jsongate.json_completion``'s ONE choke
point (``record`` is shape-agnostic -- numeric fields merge per model
class).  The MAIN loop tokens stay with the engine tally (they carry
the research/write phase split).  The settle's merge is GENERIC over
the account's kinds (a new model class is one new kind string, one
service-side record, and it reaches the wire with zero branches); the
subagent promote merges deltas against the handle's snapshot; the
overview folds its ordering spend into its own settle; the browser
proxies return usage to their callers unaccounted.

## Volcengine ark embedding family (volcengine ark)

The SDK registry gained the ARK family (``zjsearch.embedding.sdk: ark``,
`llm/sdk/ark.py`): the volcengine MULTIMODAL vectorization wire
(``doubao-embedding-vision-*`` class models -- ``POST
{base}/embeddings/multimodal``, a parts list fuses into ONE vector per
call, so a text batch is one call per text).  Probed live
(doubao-embedding-vision-251215): 2048 native dims, the call ACCEPTS
``dimensions`` 1024/2048 and REJECTS others (InvalidParameter names the
param) -- ``params.dimensions`` rides the call ONLY when the deployment
sets it, and the width must match the store's zvec collections.  ALL the wire's
own params ride ``zjsearch.embedding.params`` verbatim
(``encoding_format`` / ``instructions`` / ``multi_embedding``{type,
compression} / ``sparse_embedding`` -- probed live: the response's
``data.multi_embedding`` / ``data.sparse_embedding`` extras come back
when enabled and the surface takes the DENSE vector only, so the
knowledge base stays float-dense).  The usage meta folds as
``{"input": prompt_tokens}`` (the details split text/image tokens).
The CHAT side needs no family: ark is OpenAI-compatible there
(``zjsearch.llm.sdk: openai.chat_completions`` + ``base_url:
https://ark.cn-beijing.volces.com/api/v3``), and a plain ark
TEXT-embedding model rides the openai family's ``/embeddings`` the same
way.  base_url per the SDK convention
(``https://ark.cn-beijing.volces.com/api/v3``); the sync SDK rides a
thread (never the shared loop) and the client caches per (base, key).

## Python CI (upstream gates for searx/ changes)

The upstream Integration workflow (`.github/workflows/integration.yml`) is the
quality gate for every engine/plugin change: `make ci.test` = yamllint,
black, pyright, pylint, unit, robot, rst, shell, shfmt + pybabel. For python
work the relevant checks are **black, pylint, nose2 unit tests** (plus an
advisory basedpyright pass). Two structural facts:

- CI triggers only on push/PR to `master` — the `zjsearch` branch is never
  CI-checked remotely. Run the checks locally before committing python
  changes; the branch once accumulated black + pylint failures (including in
  committed theme files) that went unnoticed for weeks for exactly this
  reason.
- Tool versions are pinned in `requirements-dev.txt` (black==26.5.1,
  pylint==4.0.8, basedpyright==1.40.1, nose2==0.16.0). Match the pins: a
  different black flags ~230 upstream files and buries the signal; unit tests
  run under **nose2, not pytest**.

`make`/`./manage` do not work on Windows — run the tools directly with the
venv, using the EXACT options `manage` hardcodes (`BLACK_OPTIONS`/
`BLACK_TARGETS` near the top of `manage`; pylint options in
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

- Piping pylint through `tail` hides its exit code (`$?` is tail's); check
  the score/exit unpiped when scripting.
- `import searx.webapp` outside the app **exits 1** unless `SEARXNG_SECRET`
  is set (default secret_key is fatal) and `SEARXNG_SETTINGS_PATH` points at
  a settings file.
- On Windows the unit suite is 339/340:
  `test_webapp.ViewsTestCase.test_search_html` fails with
  `TemplateNotFound: result_templates/default.html` — the documented
  Windows path-separator bug, not our code (`webutils.get_result_templates()`
  os.walk-joins backslashes; `webapp.get_result_template` compares forward
  slashes, so the themed path never matches and the bare fallback can't
  resolve). Linux CI is green. Prove the mechanism in one line:
  normalize `webapp.result_templates` separators, then
  `get_result_template('simple', 'default.html')` returns the themed path.

Engine changes additionally get a load smoke test through the REAL
registration path — `searx.engines.load_engine(engine_data)` takes the
settings.yml engine dict, NOT a module; it resolves imports, required
attributes, traits and categories in one shot. Rules discovered:

- Engine `name` must NOT contain underscores, or the engine is **silently
  marked inactive**: module `brave_api` must be registered as
  `name: braveapi` (etc.). No error surfaces — the engine just never runs.
- Engines whose `setup()`/`init()` probe the network need credentials at
  load: `marginalia` refuses to load without `api_key`; `brave_api` /
  `google_custom_search` load with dummy keys but need real ones for
  results.
- Data-format rules for engines: the video `length` field is a
  `datetime.timedelta` (bare int seconds render as raw numbers in
  simple/RSS — zjsearch's macros tolerate all three shapes); `thumbnail_src`
  is valid on the typed `Image` result class and on the `LegacyResult` dict
  path (with `template: images.html`); package results need
  `package_name`/`version` for `packages.html`; `python-dateutil` IS in
  requirements.txt.
- House style: no broad `except Exception` in engines (pylint W0718, no
  upstream precedent for disabling it — narrow the types instead);
  unavoidable unused args take a trailing
  `# pylint: disable=unused-argument` (see `dummy-offline.py`); a >120-char
  def line with both noqa and pylint comments violates `max-line-length`
  (drop the noqa — this repo has no flake8).

Helper scripts live outside the repo in `C:\Users\zhijie.he\Lab\zjs-stubs\`
(`pwd.py`, `smoke_engines.py` — loads every current engine and prints
LOADED/NOT LOADED).

## zjsearch performance notes

- Every content `<img>` is `loading="lazy" decoding="async"` inside an
  aspect-ratio container (no CLS); the first four result thumbnails are
  `loading="eager" fetchPriority="high"` (LCP).
- Route-level code splitting: Preferences/Stats/Info AND the whole results
  feature tree load through `src/pages/lazyPages.ts` (`React.lazy` +
  `Suspense` skeleton fallbacks in app.tsx and features/overlay/OverlayProvider.tsx);
  the results chunk is **stable-named** (`chunk/zjs-results.min.js`, see
  `manualChunks` in vite.config) and pre-warmed by an inline `import()` in
  the streamed results shell while the engines run — main.tsx additionally
  awaits it before React takes over so the three-way boot swap stays
  gapless, and the hero search box preloads it on focus for SPA searches.
  If you rename the chunk, update `results.html` in the same change.
  OpenLayers is dynamically imported only when a map result expands. Keep
  heavy features out of the eager graph. `pnpm run audit` Lighthouse-gates
  every result presentation AND the AI surfaces **fully offline** —
  audit-settings.yml reduces the engine list (keep_only) to `zjaudit`
  (searx/engines/zjsearch_fixtures.py), a deterministic offline engine
  whose fixture sets are keyed by the query token, and points
  `zjsearch.llm` at the MOCK transport (`scripts/ai-mock.mjs`, spawned by
  the gate on :8909) — the AI counterpart of the fixture engine, routing
  fixed completions by request shape (gates via
  `response_format.json_schema.name`, the researcher via `tools` presence,
  the writer via the `<follow_ups>` system marker, everything else the
  overview).  The audited AI pages: `?q=zjaudit+general&ai=1` (the full
  takeover: reasoning timeline + intent + a search_web AND a web_reader
  round -- the browser engine reads the mock's own fixture page
  (`GET /read-fixture`, reachable because audit-settings.yml exempts
  127.0.0.1 via `zjsearch.browser.allow_hosts`), exercising the real
  render+extract path, the reading-pane, the char count
  and the read-in-full badge offline -- plus the cited synthesis with an
  inline gallery strip) and
  `?q=zjaudit+general&ai_overview=1` (the classic page whose answer card
  auto-opens via the client's `ai_overview=1` deep link — Lighthouse
  cannot click).  The AI pages carry their own performance floor
  (80 desktop / 70 mobile): the NDJSON stream holds the network busy
  through the trace, so the streamed rendering phase is INSIDE the
  measurement window.  Raw LHRs + scores.json archive under
  `.lighthouse-archive/<run>/` (git-ignored) and
  `pnpm run audit:diff -- <runA> <runB>` compares two runs.  Desktop is the
  default profile, `LH_FORM_FACTOR=mobile` for mobile floors; search-page
  SEO is exempt — upstream robots.txt disallows `?q=`.  chrome-launcher
  falls back to the Microsoft Edge app bundles when no Chrome is
  installed.
- No webfonts (system font stack) and no third-party scripts; icons come
  from `lucide-react` (tree-shaken, imported directly per usage site with
  `aria-hidden`); the brand is typeset text — instance_name + accent dot —
  not an SVG mark. Never add an icon font.
- Prompt caching is designed PER DIALECT in `llm.py`, enabled by one fact:
  the system prompts are byte-stable per mode+language (stable contract
  blocks first, per-run notes last — see `_writer_messages`).  OpenAI
  dialects ride `prompt_cache_key` in extra_body on EVERY endpoint,
  bucketed per model (`zjsearch-ai/<model>`; official API groups the
  cache, OpenAI-compatible servers ignore the unknown field); Anthropic
  marks explicit `cache_control` breakpoints — LobeChat's THREE anchors:
  system block + LAST TOOL + last message (the tools spec is the run's
  biggest byte-stable prefix; 3 of the 4 allowed breakpoints, each turn
  prefix-hits at 0.1x and writes only the tail) — ON BY DEFAULT for every
  Anthropic-dialect endpoint, `zjsearch.llm.cache_control: false` is the
  opt-out for a gateway that validates strictly; Gemini runs on implicit
  prefix caching (no wire field; explicit `cachedContent` resources are a
  managed TTL/billing surface deliberately not adopted).
- Drawer/lightbox overlays render conditionally (zero cost when closed).

## Windows (Git Bash) development notes

`./manage` and `make` assume a POSIX host and **do not work on Windows**:
`utils/lib.sh` sources `/etc/os-release`, `manage` needs a `python3` command
and a POSIX venv layout (`local/py3/bin/python`), and `make` is absent from
Git Bash. To run the dev instance on Windows anyway (all outside the repo, no
Python edits — the repo policy forbids them):

- Create the venv manually: `python -m venv local/py3` (Windows layout:
  `local/py3/Scripts/`), then
  `local/py3/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt`.
- `searx/valkeydb.py` imports the POSIX-only `pwd` module at top level and
  crashes on import. Put a tiny `pwd` stub outside the repo on `PYTHONPATH`
  (working copy: `C:\Users\zhijie.he\Lab\zjs-stubs\pwd.py`).
- The app bundle URLs live at the static ROOT (`/static/zjsearch.min.js`):
  `webapp.custom_url_for` only maps a bare filename when it exists in
  `searx/static/`, so the build publishes `zjsearch.min.js`, `zjsearch.min.css`
  and `chunk/` there itself (`tools/assets.ts` closeBundle, `chunk/` rebuilt
  from scratch each build). Beware STALE root copies: they shadow every
  rebuild (a running instance keeps answering with the old ETag bytes even
  after restart-proof rebuilds — the served bundle lacks your new classes
  while the file on disk has them). On Windows the root copies additionally
  need the POSIX-path workaround below; the old manual `os.link` recipe is
  OBSOLETE since the build publishes by copy.
- Windows path separators break theme asset URLs:
  `webutils.get_static_file_list()` returns `themes\zjsearch\...` while
  `webapp.custom_url_for` compares with forward slashes, so
  `/static/themes/zjsearch/img/...` URLs 404 (works fine on POSIX).
  The bundle files above are immune (they live at the static root under
  plain names). If a themed asset URL ever 404s on Windows, check the
  separator in `get_static_file_list()` first.
- Start the app directly, mirroring `manage`'s `webapp.run` env vars:
  `SEARXNG_SETTINGS_PATH=<settings.yml> GRANIAN_INTERFACE=wsgi
  GRANIAN_HOST=127.0.0.1 GRANIAN_PORT=8888 local/py3-win/Scripts/granian
  searx.zjsearch.webapp:app` -- or simply
  `local/py3-win/Scripts/python.exe -m searx.zjsearch.webapp` (the
  module's `__main__` reads `server.bind_address`/`port` from the
  settings). Granian needs the `granian[pname,reload]` extra for the
  `GRANIAN_PROCESS_NAME`/reload vars; they can simply be omitted).
- Granian workers inherit the listening socket. Killing the shell wrapper (or
  a task manager's "stop") can leave an orphan worker bound to :8888; a second
  instance can then bind the same port too (SO_REUSEADDR) and requests race
  between an old and a new server — the classic symptom is "rebuilt assets
  but the page serves stale ones". Before starting an instance, check
  `netstat -ano | grep :8888` and `taskkill //PID <pid> //F` every listener.

## Key Docs

- `AUDIT.md` (repo root) — the full-theme audit playbook: environment
  bootstrap, gates, test matrix, browser measurement recipes and the
  fix→regress→docs loop. Run audits FROM that file.
- The family `DESIGN.md` (ZJBlog repository) — design tokens, fragments,
  motion and quality contract the theme must conform to.
- `docs/dev/templates.rst` — result field reference (the upstream render contract).
- `docs/dev/plugins/` — server plugin registry used by the preferences UI.
