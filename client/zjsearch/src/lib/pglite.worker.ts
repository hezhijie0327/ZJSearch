// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The PGlite WEB WORKER entry: the database engine (the ~3MB WASM plus
    its data extensions) lives here, off the page's main thread -- a boot
    or a heavy query can no longer eat the render budget (the AI surfaces'
    Lighthouse floors paid for exactly that).  The main thread talks to it
    through the `PGliteWorker` relay (pg.ts) -- same query/transaction/live
    surface, zero call-site changes.

    Only the DATA extensions ride inside the worker (vector / pg_textsearch
    / pg_trgm); the LIVE plugin runs main-side (its polling wraps the
    relayed queries).  The IndexedDB dataDir is worker-accessible (same
    origin), and the worker holds the ONLY connection to it -- the main
    thread never opens a competing handle.

    THE PROGRESS CHANNEL: the engine's own assets (the WASM, the emscripten
    data pack, the extension tarballs) are fetched from INSIDE this worker,
    where the main thread's resource timing cannot see them -- so each
    matching response body is wrapped and its chunks counted.  The status
    card's real percentage and speed come from these reports; a worker's
    bytes are invisible any other way. */

import { PGlite } from "@electric-sql/pglite";
import { pg_trgm } from "@electric-sql/pglite/contrib/pg_trgm";
import { worker } from "@electric-sql/pglite/worker";
import { pg_textsearch } from "@electric-sql/pglite-pg_textsearch";
import { vector } from "@electric-sql/pglite-pgvector";

const PROGRESS_TYPE = "zjs-pglite-progress";
/** The engine asset names the build publishes to the static root
    (pglite.wasm, pglite.data, initdb.wasm, the three extension tarballs);
    everything else the worker fetches passes through untouched. */
const ENGINE_ASSET = /(?:pglite|initdb|vector|pg_trgm|pg_textsearch)[^/]*\.(?:wasm|data|js|tar\.gz)(?:\?|$)/;

const postProgress = (message: unknown) =>
  (self as unknown as { postMessage: (m: unknown) => void }).postMessage(message);

const nativeFetch = globalThis.fetch.bind(globalThis);
globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
  const response = await nativeFetch(input, init);
  const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
  if (!response.body || response.status !== 200 || !ENGINE_ASSET.test(url)) {
    return response;
  }
  const reader = response.body.getReader();
  let loaded = 0;
  let lastReport = 0;
  // throttled: a 64KB-chunk stream would otherwise post a message per
  // chunk; 120ms keeps the card live without flooding the main thread
  const report = (done: boolean) => {
    const now = Date.now();
    if (!done && now - lastReport < 120) {
      return;
    }
    lastReport = now;
    postProgress({ type: PROGRESS_TYPE, url, loaded, done });
  };
  report(true); // the entry's own 0-byte baseline (lets the card name it)
  return new Response(
    new ReadableStream<Uint8Array>({
      async pull(controller) {
        const { done, value } = await reader.read();
        if (done) {
          controller.close();
          report(true);
          return;
        }
        loaded += value.byteLength;
        report(false);
        controller.enqueue(value);
      },
      cancel(reason) {
        return reader.cancel(reason);
      },
    }),
    { headers: response.headers, status: response.status, statusText: response.statusText },
  );
}) as typeof fetch;

worker({
  init: async (options) => {
    const pg = new PGlite(options.dataDir ?? "idb://zjs-ai", {
      ...options,
      extensions: { vector, pg_textsearch, pg_trgm },
    });
    // the extensions register their SQL side here, INSIDE the worker (the
    // main thread never holds a competing connection)
    await pg.query("CREATE EXTENSION IF NOT EXISTS vector");
    await pg.query("CREATE EXTENSION IF NOT EXISTS pg_textsearch");
    await pg.query("CREATE EXTENSION IF NOT EXISTS pg_trgm");
    return pg;
  },
});
