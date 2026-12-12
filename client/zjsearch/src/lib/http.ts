// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * The one fetch wrapper: every page-data / autocompleter / description
 * request goes through here so the `HTTP <status>` error contract, the
 * abort handling and the error shape stay identical everywhere.
 */

export class HttpError extends Error {
  readonly status: number;
  /** truncated response body of the failed request, when the caller reads
      it (fetchStream does — the AI endpoint answers errors with a reason) */
  readonly detail: string;

  constructor(status: number, detail = "") {
    super(detail ? `HTTP ${status}: ${detail}` : `HTTP ${status}`);
    this.name = "HttpError";
    this.status = status;
    this.detail = detail;
  }
}

async function request(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw new HttpError(response.status);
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

/** Streaming POST: JSON body in, plain-text chunks out (the AI summary
    endpoint).  HTTP errors keep the `HTTP <status>` contract and carry a
    truncated body excerpt as the error detail (the endpoint answers
    failures with a plain-text upstream reason); body chunks are decoded
    incrementally and flushed at the end of the stream. */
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
    const detail = await response
      .text()
      .then((text) => text.replace(/\s+/g, " ").trim().slice(0, 240))
      .catch(() => "");
    throw new HttpError(response.status, detail);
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

/** Streaming POST with NDJSON events: one JSON object per line (the AI
    search endpoint).  Same error contract as fetchStream (HTTP status +
    truncated body excerpt); each complete line is parsed and handed to
    onEvent as soon as it arrives, a trailing line without a newline
    included.  `onResponse` (optional) sees the Response as soon as the
    headers land -- the run host's X-Zjs-Run-Id reattach handle is read
    there, before any event streams. */
