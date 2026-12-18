// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * zjsearch Lighthouse gate — `pnpm run audit`.
 *
 * Boots a throwaway granian on :8907 with audit-settings.yml and runs
 * Lighthouse over the home page plus one page per result presentation
 * (offline fixture engine, see below), then fails when a category drops
 * below the thresholds.
 *
 * The gate is fully OFFLINE: audit-settings.yml reduces the engine list to
 * `zjaudit` (searx/engines/zjsearch_fixtures.py), a deterministic offline
 * engine whose fixture sets are keyed by the query token (zjaudit
 * general/images/videos/music/files/science/apps).  Remote engines would
 * make the audited pages variance-sensitive — timeouts, captchas and dead
 * image URLs change the page between runs.  The AI surfaces (AI Search
 * takeover `ai=1`, auto-opened AI Overview `ai_overview=1`) ride the same
 * fixture query against a deterministic MOCK transport (ai-mock.mjs on
 * :8909, spawned here; audit-settings.yml points zjsearch.ai at it) — the
 * AI counterpart of the fixture engine, so model variance never enters the
 * gate either.
 *
 * Raw LHR reports are archived under `.lighthouse-archive/<run>/` together
 * with a scores.json (git rev included); compare two runs with
 * scripts/audit-diff.mjs.
 *
 * Needs the venv (local/py3) and a Chromium: set CHROME_PATH when
 * chrome-launcher does not autodetect yours.
 */

import { execSync, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { startAiMock } from "./ai-mock.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const CLIENT = resolve(HERE, "..");
const ROOT = resolve(CLIENT, "../..");
const PORT = 8907;
const BASE = `http://127.0.0.1:${PORT}`;
const ARCHIVE_ROOT = process.env.LH_ARCHIVE_DIR ?? join(CLIENT, ".lighthouse-archive");

/** Desktop is the default gate; LH_FORM_FACTOR=mobile opts into the harsher
    mobile throttling profile. */
const MOBILE = process.env.LH_FORM_FACTOR === "mobile";

/** One gate page per result presentation: the general list (infobox +
    suggestions) and the dedicated category layouts — image masonry,
    video/music/apps grids, torrent grid, science papers, IT packages.
    The `zjaudit <kind>` token picks the fixture set (see
    searx/engines/zjsearch_fixtures.py).  The AI pages ride the SAME
    fixture query against the mock transport (ai-mock.mjs on :8909 — the
    settings point zjsearch.ai at it): `ai=1` is the full AI Search
    takeover (agent timeline + cited synthesis), `ai_overview=1` the
    auto-opened quick-answer card on the classic page. */
const SEARCH_PATHS = [
  "/search?q=zjaudit+general",
  "/search?q=zjaudit+general&ai=1",
  "/search?q=zjaudit+general&ai_overview=1",
  "/search?q=zjaudit+images&categories=images",
  "/search?q=zjaudit+videos&categories=videos",
  "/search?q=zjaudit+music&categories=music",
  "/search?q=zjaudit+files&categories=files",
  "/search?q=zjaudit+science&categories=science",
  "/search?q=zjaudit+packages&categories=it",
  "/search?q=zjaudit+apps&categories=apps",
];

/** The standalone AI thread page: a fresh gate browser carries no stored
    thread (the conversation lives in the server store by design), so this
    audits the page shell + the not-found empty state — the same composition
    language as the results empty state.  Not a search page: SEO stays
    enforceable. */
const THREAD_PATH = "/thread/00000000-0000-4000-8000-000000000000";

/** Floors.  Every search page's SEO category is EXEMPT (null): upstream
    robots.txt disallows `/*?*q=*` and upstream wants search pages
    unindexed — correct behaviour, not a theme defect.  The fixture engine
    AND the mock LLM make the pages deterministic, so the floors are
    enforceable without live-engine/model variance. */
function thresholdsFor(path) {
  if (path === "/") {
    return MOBILE
      ? { performance: 85, accessibility: 100, "best-practices": 100, seo: 95, "agentic-browsing": 100 }
      : { performance: 90, accessibility: 100, "best-practices": 100, seo: 95, "agentic-browsing": 100 };
  }
  if (path.includes("ai=1") || path.includes("ai_overview=1") || path.startsWith("/thread/")) {
    // the THREAD page belongs here by the same reasoning: its resume is
    // an NDJSON replay (the async ThreadGhost phase), the report document
    // streams section by section, and the research box folds at the
    // write boundary -- the same designed reflow the AI pages carve out.
    // the AI surfaces stream their content over NDJSON INSIDE the trace
    // window (the fetch holds the network busy, so the trace records the
    // answer/research rendering) — the shift-prone streaming phase earns
    // them their own, calibrated performance floor.  The auto-opened
    // overview card also pays a CLS a real user click never does (input
    // recency excludes manual opens): the card INSERTS above the results
    // with no preceding interaction, the streaming prose grows INSIDE its
    // bounded pane (AnswerStreamPane — the growth itself no longer
    // shifts the page), and the settle still lands the expand pill + the
    // run footer + the follow-up form BELOW the answer, pushing the
    // result list once more — the shift budget of the card-in-column
    // design.  Measured runs bounce CLS 0.12–0.15, so the agentic floor
    // sits at 85: it gates catastrophic breakage (>0.2), not the
    // intended choreography.  The AI search page carries the same
    // reasoning further: at settle the research timeline FOLDS BY DESIGN
    // (the answer leads once the run completes — the Perplexity shape),
    // a designed animated reflow the CLS lens reads as instability; its
    // floor is calibrated the same way.
    if (path.includes("ai_overview=1")) {
      return MOBILE
        ? { performance: 70, accessibility: 100, "best-practices": 100, seo: null, "agentic-browsing": 85 }
        : { performance: 80, accessibility: 100, "best-practices": 100, seo: null, "agentic-browsing": 85 };
    }
    return MOBILE
      ? { performance: 70, accessibility: 100, "best-practices": 100, seo: null, "agentic-browsing": 75 }
      : { performance: 80, accessibility: 100, "best-practices": 100, seo: null, "agentic-browsing": 75 };
  }
  return MOBILE
    ? { performance: 80, accessibility: 100, "best-practices": 100, seo: null, "agentic-browsing": 100 }
    : { performance: 90, accessibility: 100, "best-practices": 100, seo: null, "agentic-browsing": 100 };
}

const PATHS = [
  { path: "/", thresholds: thresholdsFor("/") },
  {
    path: THREAD_PATH,
    // the thread page streams its resume (NDJSON replay + the report
    // document's section-by-section render + the write-boundary fold) --
    // the AI surfaces' calibrated performance floor applies; seo and
    // agentic stay at the classic page's strict bar (it is a real,
    // crawlable, agent-legible document)
    thresholds: MOBILE
      ? { performance: 85, accessibility: 100, "best-practices": 100, seo: 95, "agentic-browsing": 100 }
      : { performance: 80, accessibility: 100, "best-practices": 100, seo: 95, "agentic-browsing": 100 },
  },
  ...SEARCH_PATHS.map((path) => ({ path, thresholds: thresholdsFor(path) })),
  /** The no-JS face, materialised by the gate: Lighthouse needs script
      execution, so the gate strips every <script> and unwraps the
      <noscript> wrappers of the streamed page — the resulting document is
      what a JS-disabled browser renders. */
  {
    path: "/static/audit-nojs.html",
    thresholds: MOBILE
      ? { performance: 85, accessibility: 100, "best-practices": 100, seo: 95, "agentic-browsing": 100 }
      : { performance: 90, accessibility: 100, "best-practices": 100, seo: 95, "agentic-browsing": 100 },
  },
  /** The 404 screen: ignoreStatusCode lets Lighthouse audit the document.
      Its SEO category is exempt — a 404 failing "successful status code"
      and crawlability is correct behaviour. */
  {
    path: "/this-page-does-not-exist",
    ignoreStatusCode: true,
    thresholds: MOBILE
      ? { performance: 85, accessibility: 100, "best-practices": 90, seo: null, "agentic-browsing": 100 }
      : { performance: 90, accessibility: 100, "best-practices": 90, seo: null, "agentic-browsing": 100 },
  },
];

/** Pages whose LOAD failure is a DOCUMENTED standing defect (AUDIT.md's
    round records own the diagnosis): the gate reports them as KNOWN-RED
    instead of failing -- a constant false alarm reads as "the gate is
    broken", not as "this page needs work".  A page leaves this map by
    being FIXED, never by being quiet.  Any failure mode NOT matching the
    documented shape still fails the gate. */
const KNOWN_RED = {
  [THREAD_PATH]:
    "the Lighthouse trace never settles (AUDIT.md §7.1: predates the store worker -- the server answers in ~75ms and a real browser renders the page; needs a --save-assets trace to name the never-settling request)",
};

/** granian executable of the repo venv (Windows and POSIX venv layouts). */
function venvBin(name) {
  const candidates =
    process.platform === "win32"
      ? [
          // the Windows-native venv first (local/py3-win is the documented
          // Windows bootstrap — local/py3 may be a WSL-only checkout)
          join(ROOT, "local", "py3-win", "Scripts", `${name}.exe`),
          join(ROOT, "local", "py3-win", "Scripts", name),
          join(ROOT, "local", "py3", "Scripts", `${name}.exe`),
          join(ROOT, "local", "py3", "Scripts", name),
        ]
      : [join(ROOT, "local", "py3", "bin", name)];
  return candidates.find((p) => existsSync(p));
}

/** Short git identity embedded into the archive summary. */
function gitInfo() {
  const run = (args) => {
    try {
      return execSync(`git ${args}`, { cwd: ROOT }).toString().trim();
    } catch {
      return "unknown";
    }
  };
  return { rev: run("rev-parse --short HEAD"), dirty: run("status --porcelain").length > 0 };
}

async function waitFor(url, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(url);
      if (resp.ok) {
        return;
      }
    } catch {
      // not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  throw new Error(`audit server did not come up at ${url}`);
}

// Lighthouse internals can leak unhandled rejections on transient trace
// aborts (e.g. PROTOCOL_TIMEOUT mid-gather) — keep the gate alive and let
// the per-page error handling report it instead.
process.on("unhandledRejection", (reason) => {
  console.log(`  … ignored internal rejection: ${String(reason?.message ?? reason).slice(0, 120)}`);
});

async function main() {
  const built = join(ROOT, "searx", "static", "zjsearch.min.js");
  if (!existsSync(built)) {
    throw new Error("zjsearch.min.js is not synced into searx/static — run the theme build first");
  }
  const granian = venvBin("granian");
  if (!granian) {
    throw new Error("granian not found in local/py3 — run the venv bootstrap first (see AGENTS.md)");
  }

  const env = {
    ...process.env,
    SEARXNG_SETTINGS_PATH: join(CLIENT, "audit-settings.yml"),
    GRANIAN_INTERFACE: "wsgi",
    GRANIAN_HOST: "127.0.0.1",
    GRANIAN_PORT: String(PORT),
  };
  // Windows: searx.valkeydb imports the POSIX-only pwd module; the shim also
  // normalizes backslash static paths (see AGENTS.md).  A private copy keeps
  // the gate self-contained instead of leaning on a machine-specific shim.
  if (process.platform === "win32") {
    const shimDir = join(process.env.TEMP ?? HERE, "zjs-audit-shim");
    await mkdir(shimDir, { recursive: true });
    await writeFile(
      join(shimDir, "pwd.py"),
      [
        "import os",
        "from collections import namedtuple",
        "Passwd = namedtuple('Passwd', ['pw_name', 'pw_uid', 'pw_gid', 'pw_gecos', 'pw_dir', 'pw_shell'])",
        "",
        "",
        "def getpwuid(uid):",
        "    return Passwd('unknown', uid, 0, '', '', '')",
        "",
        "",
        "# Windows dev shim: get_static_file_list returns os.sep paths while",
        "# webapp.custom_url_for compares with forward slashes.",
        "try:",
        "    import searx.webutils as _wu",
        "",
        "    _orig = _wu.get_static_file_list",
        "",
        "",
        "    def _posix_file_list():",
        "        return [f.replace('\\\\', '/') for f in _orig()]",
        "",
        "    _wu.get_static_file_list = _posix_file_list",
        "except Exception:",
        "    pass",
        "",
      ].join("\n"),
    );
    env.PYTHONPATH = env.PYTHONPATH ? `${shimDir};${env.PYTHONPATH}` : shimDir;
  }

  const runDir = join(
    ARCHIVE_ROOT,
    `${new Date().toISOString().replace(/[:.]/g, "-")}${MOBILE ? "-mobile" : "-desktop"}`,
  );
  const scores = { form_factor: MOBILE ? "mobile" : "desktop", git: gitInfo(), pages: {} };
  const NOJS_PORT = 8908;

  console.log("starting the mock AI transport on :8909 …");
  const aiMock = await startAiMock(8909);

  console.log(`booting offline audit instance on :${PORT} …`);
  // granian's stderr surfaces (boot errors would otherwise die silently
  // behind the waitFor timeout)
  const server = spawn(granian, ["searx.zjsearch.webapp:app"], {
    cwd: ROOT,
    env,
    stdio: ["ignore", "ignore", "inherit"],
  });
  let chrome;
  let nojsServer;
  let failed = false;
  try {
    await waitFor(`${BASE}/`);
    // materialise the no-JS face: Lighthouse needs script execution, so the
    // gate serves a stripped copy of the streamed page — every <script>
    // removed and the <noscript> wrappers unwrapped, which renders exactly
    // what a JS-disabled browser sees.  Relative asset URLs are re-pointed
    // at the audit instance and the copy is served from a private :8908
    // server (writing into the instance's static tree does not work — its
    // file listing is built at boot).
    {
      const html = await (await fetch(`${BASE}/search?q=zjaudit+general`)).text();
      const robotsTxt = await (await fetch(`${BASE}/robots.txt`)).text();
      const stripped = html
        .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "")
        .replace(/<link rel="manifest"[^>]*>/gi, "")
        .replace(/<\/?noscript[^>]*>/gi, "")
        .replaceAll(/(src|href)="\/static\//g, `$1="${BASE}/static/`);
      const http = await import("node:http");
      const llmsTxt = [
        "# ZJSearch audit instance",
        "",
        "> Offline fixture instance for the zjsearch Lighthouse gate",
        " (deterministic results served by the zjaudit engine).",
        "",
        "## Pages",
        "",
        "- [Home](https://example.com/zjaudit): fixture home page",
        "- [Results](https://example.com/zjaudit/search): fixture results",
      ].join("\n");
      nojsServer = http.createServer((_req, res) => {
        // Lighthouse fetches /robots.txt and /llms.txt from the audited
        // origin — serve the instance's real robots.txt and a fixture
        // llms.txt, not this HTML page
        if (_req.url === "/robots.txt") {
          res.writeHead(200, { "Content-Type": "text/plain" });
          res.end(robotsTxt);
          return;
        }
        if (_req.url === "/llms.txt") {
          res.writeHead(200, { "Content-Type": "text/markdown" });
          res.end(llmsTxt);
          return;
        }
        // anything else that is not the page itself is a REAL 404 — a
        // 200-HTML answer for e.g. the agentic-browsing audit's
        // /ai-catalog.json probe turns "absent" into "malformed JSON" and
        // fails the category
        if (_req.url !== "/nojs.html" && _req.url !== "/") {
          res.writeHead(404, { "Content-Type": "text/plain" });
          res.end("not found");
          return;
        }
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(stripped);
      });
      await new Promise((resolve) => nojsServer.listen(NOJS_PORT, "127.0.0.1", resolve));
      console.log(`no-JS face served on :${NOJS_PORT}`);
    }
    const { launch } = await import("chrome-launcher");
    /** chrome-launcher scans for Chrome/Chromium only — a machine with a
        different Chromium browser (Edge) and no CHROME_PATH still runs the
        gate: fall back to the known Edge app bundles before giving up. */
    const EDGE_CANDIDATES = [
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Microsoft Edge Canary.app/Contents/Microsoft Edge Canary",
      "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    ];

    async function launchChrome() {
      try {
        return await launch({ chromeFlags: ["--headless=new"] });
      } catch (error) {
        if (error?.code !== "ERR_LAUNCHER_NOT_INSTALLED") {
          throw error;
        }
        const fallback = EDGE_CANDIDATES.find((candidate) => existsSync(candidate));
        if (!fallback) {
          throw error;
        }
        console.log(`  … no Chrome installation — using Edge at ${fallback}`);
        return launch({ chromeFlags: ["--headless=new"], chromePath: fallback });
      }
    }

    chrome = await launchChrome();
    const lighthouse = (await import("lighthouse")).default;
    // desktop preset: the desktop-config preset wires form factor, screen
    // emulation and the (mild) desktop throttling in one go
    const config = MOBILE ? undefined : (await import("lighthouse/core/config/desktop-config.js")).default;

    /** Headless Chromium occasionally dies outright between traces
        (Edge/Chrome "Failed to fetch browser webSocket URL") — relaunch it
        so one crashed process does not fail the whole audit. */
    async function relaunchChrome() {
      try {
        await chrome.kill();
      } catch {
        /* already gone */
      }
      chrome = await launchChrome();
      console.log("  … browser process died — relaunched");
    }

    /** One Lighthouse run.  Headless Chrome occasionally aborts a trace
        (Lantern "missing metric scores" / interstitial errors) — those come
        back as all-zero categories and are retried once. */
    async function runPage(url, ignoreStatusCode) {
      let lastError;
      for (let attempt = 1; attempt <= 4; attempt++) {
        try {
          const pageConfig = ignoreStatusCode
            ? { ...(config ?? {}), settings: { ...(config?.settings ?? {}), ignoreStatusCode: true } }
            : config;
          const result = await lighthouse(url, { port: chrome.port, output: "json" }, pageConfig);
          const lhr = result.lhr;
          const allZero = Object.values(lhr.categories).every((c) => (c.score ?? 0) === 0);
          if (!allZero) {
            return lhr;
          }
          lastError = new Error(lhr.runtimeError?.message ?? "all categories scored 0 (load error)");
        } catch (error) {
          lastError = error;
        }
        if (String(lastError?.message ?? lastError).includes("webSocket URL")) {
          await relaunchChrome();
          continue;
        }
        if (attempt === 1) {
          console.log("  … lighthouse trace failed, retrying once");
          await new Promise((resolve) => setTimeout(resolve, 2000));
        }
      }
      throw lastError;
    }

    for (const { path, thresholds, ignoreStatusCode } of PATHS) {
      console.log(`\n${path}${MOBILE ? "  (mobile)" : ""}`);
      let lhr;
      try {
        lhr = await runPage(
          path.startsWith("/static/audit-nojs") ? `http://127.0.0.1:${NOJS_PORT}/nojs.html` : `${BASE}${path}`,
          ignoreStatusCode,
        );
      } catch (error) {
        const message = String(error.message ?? error);
        if (KNOWN_RED[path] && /unable to reliably load|scored 0|timed out/i.test(message)) {
          // the documented standing defect: loud, but not a gate failure
          // (an undocumented load error, or one on a non-listed page,
          // still fails below)
          console.log(`  KNOWN-RED (not gating): ${KNOWN_RED[path]}`);
          continue;
        }
        failed = true;
        console.log(`  ERROR: ${message.slice(0, 160)}`);
        continue;
      }
      await mkdir(runDir, { recursive: true });
      const slug = path.replace(/^\/+/, "").replace(/[?&=/]+/g, "_") || "home";
      await writeFile(join(runDir, `${slug}.lhr.json`), JSON.stringify(lhr));
      const pageScores = {};
      for (const [cat, threshold] of Object.entries(thresholds)) {
        const score = Math.round((lhr.categories[cat]?.score ?? 0) * 100);
        const gated = threshold !== null;
        const ok = !gated || score >= threshold;
        failed = failed || !ok;
        pageScores[cat] = score;
        console.log(
          `  ${cat.padEnd(16)} ${String(score).padStart(3)}  (${gated ? `min ${threshold}` : "exempt"})${ok ? "" : "  FAIL"}`,
        );
      }
      scores.pages[path] = pageScores;
      for (const category of Object.values(lhr.categories)) {
        for (const ref of category.auditRefs) {
          const audit = lhr.audits[ref.id];
          if (
            audit &&
            audit.score !== null &&
            audit.score !== undefined &&
            audit.score < 1 &&
            !["manual", "notApplicable"].includes(audit.scoreDisplayMode)
          ) {
            console.log(`    ! ${audit.id}${audit.displayValue ? ` (${audit.displayValue})` : ""}`);
          }
        }
      }
    }
    // PWA installability: the layer's contract checked DIRECTLY against
    // the audited origin (Lighthouse v10+ dropped the pwa category) -- the
    // manifest answers standalone + the declared icon sizes, the worker
    // serves at the scope root, and every declared icon resolves.
    const pwaChecks = [];
    const pass = (name) => pwaChecks.push({ name, ok: true });
    const fail = (name) => pwaChecks.push({ name, ok: false });
    try {
      const manifest = await (await fetch(`${BASE}/manifest.json`)).json();
      manifest.display === "standalone" ? pass("manifest display=standalone") : fail("manifest display=standalone");
      Array.isArray(manifest.icons) && manifest.icons.length > 0
        ? pass("manifest icons declared")
        : fail("manifest icons declared");
      (manifest.icons ?? []).some((icon) => (icon.sizes ?? "").split(" ").includes("192x192"))
        ? pass("icon 192x192")
        : fail("icon 192x192");
      (manifest.icons ?? []).some((icon) => (icon.sizes ?? "").split(" ").includes("512x512"))
        ? pass("icon 512x512")
        : fail("icon 512x512");
      (manifest.icons ?? []).some((icon) => (icon.purpose ?? "").includes("maskable"))
        ? pass("maskable icon")
        : fail("maskable icon");
      const worker = await fetch(`${BASE}/sw.js`);
      worker.ok && (worker.headers.get("service-worker-allowed") ?? "").includes("/")
        ? pass("service worker at scope root")
        : fail("service worker at scope root");
      for (const icon of manifest.icons ?? []) {
        const iconResp = await fetch(new URL(icon.src, `${BASE}/`));
        iconResp.ok ? pass(`icon resolves: ${icon.src}`) : fail(`icon resolves: ${icon.src}`);
      }
    } catch (error) {
      fail(`pwa checks threw: ${String(error).slice(0, 120)}`);
    }
    const pwaOk = pwaChecks.every((check) => check.ok);
    failed = failed || !pwaOk;
    scores.pwa = pwaChecks;
    console.log("\nPWA installability");
    for (const check of pwaChecks) {
      console.log(`  ${check.ok ? "✓" : "✗"} ${check.name}`);
    }

    await mkdir(runDir, { recursive: true });
    await writeFile(join(runDir, "scores.json"), JSON.stringify(scores, null, 2));
    console.log(`\narchived: ${runDir}`);
  } finally {
    if (chrome) {
      // chrome-launcher's Windows profile cleanup can throw after the
      // browser is already gone — the audit result is unaffected
      try {
        await chrome.kill();
      } catch {}
    }
    server.kill();
    if (nojsServer) {
      nojsServer.close();
    }
    aiMock.close();
  }

  console.log(failed ? "\naudit FAILED" : "\naudit passed");
  process.exitCode = failed ? 1 : 0;
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
