// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The real database: PGlite (WASM Postgres) persisted to the browser's
    IndexedDB through PGlite's own `idb://` filesystem, with pgvector (the
    semantic half of the search), pg_textsearch (the BM25 keyword half) and
    pg_trgm (the typo rescue).  The module is dynamically imported by its
    consumers, so the ~3MB WASM stays out of the eager graph -- the first
    knowledge operation pays the load once, the promise is cached for the
    session.  The SCHEMA (tables, indexes, the v4->v5 policy) lives in
    pgSchema.ts; this module owns the boot, the degradation and the query
    helpers. */

import { createSchema, type Pg } from "@/lib/pgliteSchema.ts";

let pgPromise: Promise<Pg> | null = null;
let pgDegradedMemory = false;
let pgBootGeneration = 0;

/** The boot phases the status card renders.  `idle` = nothing asked yet;
    `booting` = the engine (downloading on a cold browser) and initdb;
    `schema` = the DDL pass; `ready` = serving.  `degraded` (the in-memory
    stand-in) and `failed` (no store at all) are the two bad verdicts. */
export type PgBootPhase = "idle" | "booting" | "schema" | "ready" | "degraded" | "failed";

export interface PgBootState {
  phase: PgBootPhase;
  /** epoch ms when the current/last attempt started */
  startedAt: number | null;
  /** epoch ms when the last attempt settled */
  finishedAt: number | null;
  /** 1-based attempt counter; a retry bumps it (the knowledge page's
      live subscriptions key on it to re-attach) */
  attempt: number;
  /** the engine lane the attempt used */
  lane: "worker" | "main" | "memory" | null;
  /** this browser never completed a boot before -- the asset download is
      expected (the "first use" copy and its estimate) */
  cold: boolean;
  /** the live transfer reading (the worker's own fetch stream reports the
      bytes -- see pglite.worker.ts); null before the first chunk */
  download: PgBootDownload | null;
  /** the failure behind degraded/failed (null otherwise) */
  error: string | null;
}

/** The live download reading the status card renders. */
export interface PgBootDownload {
  /** decoded bytes received across the engine assets so far */
  loaded: number;
  /** bytes/s over the last ~2.5s window (0 when the transfer stalls) */
  rate: number;
}

let pgBoot: PgBootState = {
  phase: "idle",
  startedAt: null,
  finishedAt: null,
  attempt: 0,
  lane: null,
  cold: true,
  download: null,
  error: null,
};
const pgBootListeners = new Set<() => void>();

export function getPgBoot(): PgBootState {
  return pgBoot;
}

/** The subscription behind usePgBoot (lib/usePgBoot.ts) -- the store's
    boot is observable so the UI can stop guessing. */
export function subscribePgBoot(listener: () => void): () => void {
  pgBootListeners.add(listener);
  return () => {
    pgBootListeners.delete(listener);
  };
}

function setPgBoot(patch: Partial<PgBootState>): void {
  pgBoot = { ...pgBoot, ...patch };
  for (const listener of pgBootListeners) {
    listener();
  }
}

const PG_WARM_KEY = "zjs-pg-warm";
const PG_BOOT_MS_KEY = "zjs-pg-boot-ms";

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* a webview without localStorage pays the cold copy every time */
  }
}

/** The cold-boot asset set this pglite version ships (pglite.wasm ~9.4 MB,
    pglite.data ~6.3 MB, initdb ~0.4 MB, the worker bundle and the three
    extension tars): ~16.6 MB uncompressed.  The build's .gz/.br siblings
    put the wire at ~4-5 MB; the estimate keeps the uncompressed figure as
    the honest upper bound for a slow transfer.  The live download reading
    divides its decoded bytes by this same figure -- the card's percentage
    is percent of the ENGINE, not of one asset. */
export const PG_COLD_BYTES = 16.6 * 1024 * 1024;

/** The boot-duration estimate the status card prints.  A WARM browser
    answers from the last completed boot's own measurement; a COLD one
    estimates the transfer from the connection hint plus a fixed init
    cost -- coarse on purpose (the card says "estimated", the elapsed
    clock is the truth). */
export function pgBootEtaSeconds(cold: boolean): number {
  if (!cold) {
    const warmMs = Number(readStorage(PG_BOOT_MS_KEY) ?? "");
    if (Number.isFinite(warmMs) && warmMs > 0) {
      return Math.max(1, Math.round(warmMs / 1000));
    }
    return 8;
  }
  const downlink = (navigator as Navigator & { connection?: { downlink?: number } }).connection?.downlink;
  const mbps = typeof downlink === "number" && downlink > 0 ? downlink : 8;
  const downloadSeconds = (PG_COLD_BYTES * 8) / (mbps * 1e6);
  return Math.max(5, Math.round(downloadSeconds + 8));
}

/** The card's real progress share (0-99): the decoded engine bytes over
    the known asset total (the initdb tail owns the last percent).  Null
    until the worker reports its first chunk -- the estimate timeline owns
    the bar until then. */
export function pgDownloadPercent(download: PgBootDownload | null): number | null {
  if (!download || download.loaded <= 0) {
    return null;
  }
  return Math.min(99, Math.round((download.loaded / PG_COLD_BYTES) * 100));
}

/** The status card's retry: drop a degraded/failed store and boot again.
    The calling page re-attaches its live subscriptions (the knowledge page
    keys them on the state's `attempt`); plain queries heal on their own
    because pg() re-memoises.  A no-op unless the store actually settled
    badly -- a re-run while booting or ready would only open a second
    engine. */
export function retryPgBoot(): void {
  if (pgBoot.phase !== "degraded" && pgBoot.phase !== "failed") {
    return;
  }
  pgBootGeneration++; // invalidate any late continuation of the old attempt
  pgPromise = null;
  pgDegradedMemory = false;
  setPgBoot({ phase: "idle", startedAt: null, finishedAt: null, lane: null, download: null, error: null });
  void pg().catch(() => {});
}

/** True when this session's store is the IN-MEMORY degradation (the real
    store was unwedgeable -- a dead tab holding the election lock, a
    broken worker AND main lane).  Data written there does not survive
    the page; the next full reload retries the real boot. */
export function pgIsDegraded(): boolean {
  return pgDegradedMemory;
}

/** The embedding columns' width -- set once at boot from the embedding
    capability (default 1024).  A LATER change needs the table dropped:
    pgvector columns are dimension-locked at creation.  The width is
    resolved LAZILY at boot from lib/embed's configured capability (the
    same source the embed calls use) so an early-boot payload without
    the capability cannot lock the columns at the default. */
let pgDimensions = 1024;

/** The embedding capability's model name -- the OTHER half of the vector
    space's identity (rows record it per row; the reconcile pass keys on
    the pair).  Set from the same boot payload as the dimensions. */
let pgEmbedModel = "";

export function configurePgDimensions(dims: number): void {
  if (pgPromise === null) {
    pgDimensions = dims;
  }
}

export function configurePgEmbedModel(model: string): void {
  if (pgPromise === null) {
    pgEmbedModel = model;
  }
}

/** The pgvector text literal of an embedding (`'[0.1,0.2,...]'`). */
export function toVectorLiteral(vector: number[]): string {
  return `[${vector.map((value) => value.toFixed(6)).join(",")}]`;
}

/** The session's PGlite database (created on first use).  A FAILED boot
    no longer poisons the session: the memo clears and the next store
    call retries the real boot (a transient election fight heals itself;
    the caller of the failed attempt still sees the error). */
export function pg(): Promise<Pg> {
  pgPromise ??= boot().catch((err: unknown) => {
    pgPromise = null;
    throw err;
  });
  return pgPromise;
}

/** The FULL reset (the knowledge page's nuclear option): drop the tables
    and re-run the schema DDL ON THE SAME LIVE CONNECTION -- the old
    close-and-reopen dance raced PGlite's IndexedDB flush (a re-opened
    database could serve the pre-drop state back, reads as "the reset did
    nothing"), and a closed shared handle wedged every live subscription.
    CASCADE for the pg_textsearch/hnsw internals (the legacy-drop lesson).
    The physical IndexedDB file stays (PGlite owns it); only the schema's
    contents are destroyed. */
export async function resetDatabase(): Promise<void> {
  const db = await pg();
  for (const table of [
    "knowledge",
    "knowledge_vec",
    "run_event",
    "thread_head",
    "run_summary",
    "stats",
    "attachment",
    "memory",
    "store_meta",
  ]) {
    await db.query(`DROP TABLE IF EXISTS ${table} CASCADE`);
  }
  await createSchema(db, pgDimensions, pgEmbedModel);
}

const LEGACY_TABLES = ["run_sources", "runs", "threads", "sources", "reader_cache", "memories", "searches"] as const;

async function bootWorker(timeoutMs: number): Promise<Pg> {
  // the engine lives in a WEB WORKER (pg.worker.ts holds the WASM and the
  // data extensions): a boot or a heavy query cannot eat the main thread's
  // render budget -- the AI surfaces' performance floors paid for exactly
  // that.  The relay speaks the full surface (query / transaction / live);
  // only the LIVE plugin passes main-side (its polling wraps the relayed
  // queries), the DATA extensions ride inside the worker.
  const [{ PGliteWorker }, { live }] = await Promise.all([
    import("@electric-sql/pglite/worker"),
    import("@electric-sql/pglite/live"),
  ]);
  const worker = new Worker(new URL("./pglite.worker.ts", import.meta.url), { type: "module" });
  // the engine assets load INSIDE the worker (its own fetch wrapper posts
  // per-chunk byte counts); aggregate the per-url totals into the one live
  // reading the status card renders -- percentage plus the windowed speed
  const assets = new Map<string, number>();
  const samples: Array<{ at: number; loaded: number }> = [];
  const onProgress = (event: MessageEvent) => {
    const data = event.data as { type?: string; url?: string; loaded?: number } | null;
    if (data?.type !== "zjs-pglite-progress" || typeof data.url !== "string") {
      return;
    }
    assets.set(data.url, Math.max(assets.get(data.url) ?? 0, Number(data.loaded) || 0));
    let loaded = 0;
    for (const value of assets.values()) {
      loaded += value;
    }
    const now = Date.now();
    samples.push({ at: now, loaded });
    while (samples.length > 2 && now - (samples[0]?.at ?? now) > 2500) {
      samples.shift();
    }
    const base = samples[0];
    const span = base ? now - base.at : 0;
    const rate = base && span > 250 ? ((loaded - base.loaded) * 1000) / span : 0;
    setPgBoot({ download: { loaded, rate } });
  };
  worker.addEventListener("message", onProgress);
  // a hang is a REAL outcome in restricted webviews (module workers are a
  // compatibility gap in some of them): race the readiness and fall back
  // rather than wedging the whole store.  A FAILED script (404, CSP) fires
  // the Worker's error event immediately -- fall back on it too, never the
  // full timeout (the store's first use would stall every page).
  let failed: ((reason: Error) => void) | null = null;
  const created = PGliteWorker.create(worker, {
    dataDir: "idb://zjs-ai",
    extensions: { live },
  });
  created.catch(() => {}); // the race's loser must not escalate to unhandled
  created.finally(() => worker.removeEventListener("message", onProgress)).catch(() => {});
  const raced = await Promise.race([
    created,
    new Promise<never>((_, reject) => {
      failed = reject;
      worker.addEventListener("error", () => failed?.(new Error("the worker script failed to load")), {
        once: true,
      });
    }),
    new Promise((resolve) => setTimeout(() => resolve("WORKER_TIMEOUT"), timeoutMs)),
  ]).finally(() => {
    failed = null;
  });
  if (raced === "WORKER_TIMEOUT") {
    worker.terminate();
    throw new Error(`the worker engine did not become ready in ${Math.round(timeoutMs / 1000)}s`);
  }
  return raced as unknown as Pg;
}

async function bootMain(): Promise<Pg> {
  const [{ PGlite }, { vector }, { pg_textsearch }, { live }, { pg_trgm }] = await Promise.all([
    import("@electric-sql/pglite"),
    import("@electric-sql/pglite-pgvector"),
    import("@electric-sql/pglite-pg_textsearch"),
    import("@electric-sql/pglite/live"),
    import("@electric-sql/pglite/contrib/pg_trgm"),
  ]);
  const db = new PGlite({
    dataDir: "idb://zjs-ai",
    extensions: { vector, pg_textsearch, live, pg_trgm },
  });
  await db.query("CREATE EXTENSION IF NOT EXISTS vector");
  await db.query("CREATE EXTENSION IF NOT EXISTS pg_textsearch");
  await db.query("CREATE EXTENSION IF NOT EXISTS pg_trgm");
  return db;
}

const BOOT_BUDGET_MS = 25_000;
/** The WARM boot's ceiling -- the worker lane's own race plus the main
    lane and the schema DDL share this budget.  THE PRINT-JAM LESSON
    (2026-10-14): a dead tab's worker holds the pglite election Web Lock
    forever, and an election-wait is UNBOUNDED -- without this ceiling
    every other tab's store wedged for the life of the page. */
/** The COLD first boot also downloads the engine (~16.6 MB) before the
    same initdb work; the warm 25s was a false timeout on slow links --
    the observed "PGlite sometimes never starts": the store degraded to
    memory while the download was still moving.  5 minutes covers roughly
    0.5 Mbps end to end (the wire is ~4-5 MB with the .gz/.br siblings);
    the status card shows the live bytes/speed and the elapsed clock
    meanwhile. */
const COLD_BOOT_BUDGET_MS = 300_000;
/** The worker readiness race.  A 404/CSP fails through the Worker's own
    error event immediately, so this only bounds a HUNG worker; a cold
    first boot may still be streaming the engine in, hence the same
    5-minute window as the budget -- a shorter worker timeout would fall
    back to the main thread mid-download and pay the transfer twice. */
const WORKER_TIMEOUT_MS = 10_000;
const COLD_WORKER_TIMEOUT_MS = 300_000;

async function bootMemory(): Promise<Pg> {
  // the DEGRADED lane: no dataDir -- an in-memory engine.  Writes land,
  // reads serve, nothing survives the page.  Loud on purpose: a session
  // that looks normal but forgets everything is worse than an error.
  console.warn(
    "zjsearch pg: the real store is unwedgeable -- degrading to the IN-MEMORY store" +
      " (data will not persist; close this origin's other tabs and reload to retry)",
  );
  const [{ PGlite }, { vector }, { pg_textsearch }, { live }, { pg_trgm }] = await Promise.all([
    import("@electric-sql/pglite"),
    import("@electric-sql/pglite-pgvector"),
    import("@electric-sql/pglite-pg_textsearch"),
    import("@electric-sql/pglite/live"),
    import("@electric-sql/pglite/contrib/pg_trgm"),
  ]);
  const db = new PGlite({ extensions: { vector, pg_textsearch, live, pg_trgm } });
  await db.query("CREATE EXTENSION IF NOT EXISTS vector");
  await db.query("CREATE EXTENSION IF NOT EXISTS pg_textsearch");
  await db.query("CREATE EXTENSION IF NOT EXISTS pg_trgm");
  // the degraded store serves the SAME surfaces (the whole app reads the
  // one schema) -- without this its first query answers "no such table"
  await createSchema(db, pgDimensions, pgEmbedModel);
  return db;
}

async function boot(): Promise<Pg> {
  const generation = ++pgBootGeneration;
  const cold = readStorage(PG_WARM_KEY) === null;
  const startedAt = Date.now();
  const attempt = pgBoot.attempt + 1;
  setPgBoot({ phase: "booting", startedAt, finishedAt: null, attempt, lane: null, cold, download: null, error: null });

  let budgetFail: ((err: Error) => void) | null = null;
  const budget = new Promise<never>((_, reject) => {
    budgetFail = reject;
  });
  const budgetMs = cold ? COLD_BOOT_BUDGET_MS : BOOT_BUDGET_MS;
  const timer = setTimeout(
    () => budgetFail?.(new Error(`the store boot exceeded its ${budgetMs / 1000}s budget`)),
    budgetMs,
  );
  try {
    const real = bootReal(cold);
    real.catch(() => {}); // the race's loser must not escalate to unhandled (the bootWorker pattern)
    const opened = await Promise.race([real, budget]);
    if (generation !== pgBootGeneration) {
      throw new Error("the store boot was superseded by a retry");
    }
    setPgBoot({ phase: "schema", lane: opened.lane, download: null });
    const prepared = prepareStore(opened.db);
    prepared.catch(() => {}); // same loser rule (the budget may fire first)
    await Promise.race([prepared, budget]);
    if (generation !== pgBootGeneration) {
      throw new Error("the store boot was superseded by a retry");
    }
    pgDegradedMemory = false;
    writeStorage(PG_WARM_KEY, "1");
    writeStorage(PG_BOOT_MS_KEY, String(Date.now() - startedAt));
    setPgBoot({ phase: "ready", finishedAt: Date.now(), lane: opened.lane, download: null, error: null });
    return opened.db;
  } catch (err) {
    if (generation !== pgBootGeneration) {
      throw err;
    }
    pgDegradedMemory = true;
    setPgBoot({
      phase: "degraded",
      finishedAt: Date.now(),
      lane: "memory",
      download: null,
      error: err instanceof Error ? err.message : String(err),
    });
    try {
      return await bootMemory();
    } catch (memoryErr) {
      setPgBoot({
        phase: "failed",
        finishedAt: Date.now(),
        lane: null,
        download: null,
        error: memoryErr instanceof Error ? memoryErr.message : String(memoryErr),
      });
      throw memoryErr;
    }
  } finally {
    clearTimeout(timer);
  }
}

async function bootReal(cold: boolean): Promise<{ db: Pg; lane: "worker" | "main" }> {
  let db: Pg;
  let lane: "worker" | "main";
  try {
    db = await bootWorker(cold ? COLD_WORKER_TIMEOUT_MS : WORKER_TIMEOUT_MS);
    lane = "worker";
  } catch (err) {
    // a hostile environment for module workers (CSP, ancient webview):
    // fall back to the main-thread engine -- the render-budget win is
    // lost, the DATA survives
    console.warn("zjsearch pg: the worker engine failed -- falling back to the main thread", err);
    db = await bootMain();
    lane = "main";
  }
  return { db, lane };
}

/** The schema half of the real boot: the legacy-table sweep, the DDL and
    the throttled vacuum.  Split from the engine open so the status card
    can say which half is running (the DDL pass is the one that pauses a
    visible beat on a fresh store). */
async function prepareStore(db: Pg): Promise<void> {
  // the v2-and-older databases die wholesale (the v1 drop was the
  // precedent): detect ANY legacy table before the new schema exists.
  // CASCADE because the old live-query views / bm25 internals can hold
  // dependencies a plain drop trips over, and one stubborn table must
  // never wedge the whole store boot (observed: "cannot drop table
  // searches because other objects depend on it" -> every store call
  // failed silently for the session).
  const legacy = await db.query<{ table_name: string }>(
    `SELECT table_name FROM information_schema.tables
     WHERE table_name = ANY($1::text[])`,
    [[...LEGACY_TABLES]],
  );
  for (const name of new Set((legacy.rows ?? []).map((row) => row.table_name))) {
    try {
      await db.query(`DROP TABLE IF EXISTS ${String(name)} CASCADE`);
    } catch (err) {
      console.warn(`zjsearch pg: legacy table ${String(name)} could not be dropped`, err);
    }
  }
  await createSchema(db, pgDimensions, pgEmbedModel);
  scheduleVacuum(db);
}

/** A throttled `VACUUM ANALYZE` (one shot per 24h, 30s after boot so it
    never competes with the first queries): the visibility map an index-only
    scan needs is only built by VACUUM, and a database that never gets one
    degrades every `GROUP BY`/count onto full heap scans -- the stats page's
    old sluggishness had this as a cofactor.  Fire-and-forget: a failure
    (or a webview without localStorage) costs nothing. */
function scheduleVacuum(db: Pg): void {
  setTimeout(() => {
    void (async () => {
      try {
        const at = Number(localStorage.getItem("zjs-pg-vacuum-at") ?? 0);
        if (Date.now() - at < 24 * 3600 * 1000) {
          return;
        }
        localStorage.setItem("zjs-pg-vacuum-at", String(Date.now()));
        await db.query("VACUUM ANALYZE knowledge");
        await db.query("VACUUM ANALYZE run_event");
        await db.query("VACUUM ANALYZE run_summary");
        await db.query("VACUUM ANALYZE thread_head");
      } catch (err) {
        console.warn("zjsearch pg: vacuum pass failed (harmless)", err);
      }
    })();
  }, 30_000);
}

/** The schema DDL (idempotent): boot runs it once, the full reset re-runs
    it on the spot.  v5's marker is the ``run_summary`` table: a database
    WITHOUT it is a v4 store -- compatibility is explicitly waived, so it
    dies WHOLESALE (the v2 precedent) and the fresh schema rises in its
    place.  The relational furniture:

    - ``knowledge.bytes`` / ``knowledge.head`` -- computed ONCE per write by
      a BEFORE trigger (``octet_length`` forces a TOAST detoast; doing it at
      read time was the stats page's ``sum(octet_length(body))`` full-scan
      tax).  ``head`` is the listing excerpt: directory queries select
      ``head AS body`` and never touch the full text.
    - ``stats`` -- per-kind row counts + bytes, maintained by an AFTER
      trigger (inserts/upserts/deletes all land correctly, deletes included
      -- no write-site bookkeeping to forget, no drift).
    - ``run_summary`` -- one row per settled run (full answer text, usage,
      phases): the directory/inspector/stats reads that used to reassemble
      from the event log become one-row (or one-small-table) reads. */
/** The one member a statement needs of a database handle -- the live
    connection OR a transaction's tx both satisfy it. */
export type QueryClient = Pick<Pg, "query">;

/** One typed query helper (single statement -- PGlite's query is a
    prepared statement and rejects multi-command strings).  An explicit
    ``client`` (a transaction's tx) routes the statement onto it. */
export async function pgQuery<T>(sql: string, params: unknown[] = [], client?: QueryClient): Promise<T[]> {
  const db = client ?? (await pg());
  const result = await db.query(sql, params);
  return (result.rows ?? []) as T[];
}

/** One transaction: the body's statements commit together or not at all.
    PGlite is a single connection, so this buys ATOMICITY for a
    multi-statement write like settleRun -- never concurrency (the store's
    ordered queue serializes everything anyway). */
export async function pgTransaction<T>(body: (client: QueryClient) => Promise<T>): Promise<T> {
  const db = await pg();
  return db.transaction((tx) => body(tx));
}
