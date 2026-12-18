// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The drawer addresses whose payload is an API DOCUMENT.
 *
 *  `/preferences` and `/stats` used to be server-rendered shells that the
 *  drawer scraped its page-data out of; the shells are retired and the
 *  addresses serve the app shell, so the payload comes from the `/api/v1`
 *  twin.  One map: the router (navigation + boot) and the drawer (its own
 *  fetch) both read it.
 */

import { apiPath } from "@/lib/http.ts";

const PANEL_API: Record<string, string> = {
  "/preferences": apiPath("/preferences"),
  "/stats": apiPath("/stats"),
};

/** The JSON endpoint behind a drawer address, or null when the panel is a
    page the server renders (knowledge, static documents).  The address's
    QUERY rides along: the engine-detail view is `/stats?engine=<name>` and
    the stats payload reads `request.args` on the server. */
export function panelApiUrl(url: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(url, window.location.href);
  } catch {
    parsed = new URL(url, window.location.origin);
  }
  const path = parsed.pathname.length > 1 ? parsed.pathname.replace(/\/+$/, "") : parsed.pathname;
  const api = PANEL_API[path];
  if (!api) {
    return null;
  }
  return parsed.search ? `${api}${parsed.search}` : api;
}
