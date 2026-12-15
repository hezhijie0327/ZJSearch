// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The /api/v1 key-management client (the auth surface, NOT the kb
    token gate): identity rides the session cookie, so these calls are
    plain fetchJson -- no tk.  Keys are full-capability credentials
    (a key acts as its owning account's login); the plaintext shows
    exactly once at creation. */

import { fetchJson } from "@/lib/http.ts";

export type ApiKeyRow = {
  id: string;
  label: string;
  created: number;
  last_used: number | null;
  revoked: boolean;
};

export type ApiKeyCreated = ApiKeyRow & { key: string };

export type AuthMe = { account: string; mode: "anonymous" | "oidc" };

export async function readMe(): Promise<AuthMe> {
  return fetchJson<AuthMe>("/api/v1/me");
}

export async function listApiKeys(): Promise<ApiKeyRow[]> {
  return (await fetchJson<{ keys: ApiKeyRow[] }>("/api/v1/keys")).keys;
}

export async function createApiKey(label: string): Promise<ApiKeyCreated> {
  return (
    await fetchJson<{ key: ApiKeyCreated }>("/api/v1/keys", {
      body: JSON.stringify({ label }),
      headers: { "Content-Type": "application/json" },
      method: "POST",
    })
  ).key;
}

export async function revokeApiKey(id: string): Promise<boolean> {
  return (
    await fetchJson<{ ok: boolean }>("/api/v1/keys", {
      body: JSON.stringify({ id }),
      headers: { "Content-Type": "application/json" },
      method: "DELETE",
    })
  ).ok;
}
