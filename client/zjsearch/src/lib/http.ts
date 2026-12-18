// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * The one fetch wrapper: every page-data / autocompleter / description
 * request goes through here so the `HTTP <status>` error contract, the
 * abort handling and the error shape stay identical everywhere.
 */

/** The versioned API prefix: every API address is built through
    `apiPath()` so an API version move touches this constant only. */
const API_PREFIX = "/api/v1";

/** One versioned API path: `apiPath("/runs")` -> `/api/v1/runs`. */
export function apiPath(path: string): string {
  return `${API_PREFIX}${path}`;
}

export class HttpError extends Error {
  readonly status: number;
  /** truncated response body of the failed request, when the caller reads
      it (the wire transport reads it — the AI endpoint answers errors with a reason) */
  readonly detail: string;

  constructor(status: number, detail = "") {
    super(detail ? `HTTP ${status}: ${detail}` : `HTTP ${status}`);
    this.name = "HttpError";
    this.status = status;
    this.detail = detail;
  }
}

/** One API failure body as a readable detail line: the JSON `message`
    (then a string `error` code) when present, else the text excerpt. */
function detailFromText(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  if (!flat) {
    return "";
  }
  try {
    const parsed = JSON.parse(flat) as { message?: unknown; error?: unknown };
    if (typeof parsed.message === "string" && parsed.message.trim()) {
      return parsed.message.trim().slice(0, 500);
    }
    if (typeof parsed.error === "string" && parsed.error.trim()) {
      return parsed.error.trim().slice(0, 500);
    }
  } catch {
    // not JSON -- keep the text excerpt
  }
  return flat.slice(0, 500);
}

/** The ONE user-facing error line for any caught failure: our HttpError's
    `HTTP <status>: <api message>`, the wire transport's raw-body form
    (its JSON body normalized the same way), or a plain error message. */
export function errorMessage(error: unknown, fallback = "request failed"): string {
  let raw = error instanceof Error ? error.message : typeof error === "string" ? error : "";
  if (!raw && error != null) {
    raw = String(error);
  }
  raw = raw.trim();
  if (!raw) {
    return fallback;
  }
  const wrapped = /^(HTTP \d+):\s*(\{[\s\S]*\})$/.exec(raw);
  if (wrapped) {
    const detail = detailFromText(wrapped[2] ?? "");
    return detail ? `${wrapped[1]}: ${detail}` : raw;
  }
  return raw;
}

async function request(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new HttpError(response.status, detailFromText(text));
  }
  return response;
}

export async function fetchText(url: string, init?: RequestInit): Promise<string> {
  return (await request(url, init)).text();
}

export async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  return (await request(url, init)).json() as Promise<T>;
}

/** The raw response, for the one streaming GET (the suggestions NDJSON
    lane): the status contract stays here, the caller owns the body
    reader. */
export async function fetchStreamed(url: string, init?: RequestInit): Promise<Response> {
  return request(url, init);
}

/** Streaming POST: JSON body in, plain-text chunks out (the AI overview's
    transport).  HTTP errors keep the `HTTP <status>` contract and carry a
    truncated body excerpt as the error detail (the endpoint answers
    failures with a plain-text upstream reason); body chunks are decoded
    incrementally. */
export async function fetchStream(
  url: string,
  body: unknown,
  onChunk: (text: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(url, {
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
    method: "POST",
    signal,
  });
  if (!response.ok || !response.body) {
    const text = await response.text().catch(() => "");
    throw new HttpError(response.status, detailFromText(text));
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      onChunk(decoder.decode(value, { stream: true }));
    }
  } finally {
    decoder.decode();
  }
}
