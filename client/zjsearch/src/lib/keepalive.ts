// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * The backgrounded tab's keepalive: a run's event stream dies when the
 * browser freezes the page or the OS drops the socket, but a DEDICATED
 * WORKER's timers are NOT throttled by tab visibility (the window's
 * setInterval clamps to ~1/min under Chrome's intensive throttling; the
 * worker keeps its own schedule).  While a run streams, a tiny inline
 * Blob worker POSTs a heartbeat every interval -- the beats double as
 * the STREAM WATCHDOG's network verdict (a succeeded beat over a fresh
 * connection proves a silent stream is half-dead, not merely quiet).
 *
 * The worker itself lives in the package (startKeepaliveWorker); this
 * module only binds it to the run's keepalive endpoint.  The beat's
 * OUTCOME rides back to the page (`onBeat`): every beat opens a FRESH
 * connection, so a succeeded beat while the run stream sits silent is the
 * half-open-socket verdict -- the network is up, only the stream's own
 * TCP path died -- and the page's idle watchdog uses it to reattach
 * immediately instead of waiting out the full silence ceiling.
 */

import { KEEPALIVE_INTERVAL_MS, startKeepaliveWorker } from "@hezhijie0327/zjdesign/hooks";
import { apiPath } from "@/lib/http.ts";

export { KEEPALIVE_INTERVAL_MS };

export interface RunKeepalive {
  stop(): void;
}

export function startRunKeepalive(
  runKey: string,
  body: Record<string, unknown>,
  intervalMs: number = KEEPALIVE_INTERVAL_MS,
  onBeat?: (ok: boolean) => void,
): RunKeepalive {
  if (!runKey || typeof Worker === "undefined" || typeof URL?.createObjectURL !== "function") {
    return { stop: () => {} };
  }
  const worker = startKeepaliveWorker(onBeat);
  worker.post({
    url: apiPath(`/runs/${runKey}/keepalive`),
    body,
    intervalMs,
  });
  return { stop: () => worker.stop() };
}
