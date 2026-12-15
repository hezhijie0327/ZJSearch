// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The drawer addresses whose payload is an API DOCUMENT.
 *
 *  `/preferences` and `/stats` used to be server-rendered shells that the
 *  drawer scraped its page-data out of; the shells are retired and the
 *  addresses serve the app shell, so the payload comes from the `/api/v1`
 *  twin.  One map: the router (navigation + boot) and the drawer (its own
 *  fetch) both read it.
 */

const PANEL_API: Record<string, string> = {
  "/preferences": "/api/v1/preferences",
  "/stats": "/api/v1/stats",
};

/** The JSON endpoint behind a drawer address, or null when the panel is a
    page the server renders (knowledge, static documents). */
export function panelApiUrl(url: string): string | null {
  let path = url;
  try {
    path = new URL(url, window.location.href).pathname;
  } catch {
    /* a bare path already */
  }
  const normalized = path.length > 1 ? path.replace(/\/+$/, "") : path;
  return PANEL_API[normalized] ?? null;
}
