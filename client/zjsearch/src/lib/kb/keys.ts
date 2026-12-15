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

export type AuthMe = { account: string; display: string; mode: "anonymous" | "oidc"; admin: boolean };

export type AdminAccountUsage = {
  account: string;
  threads: number;
  runs: number;
  items: number;
  memories: number;
  attachments: number;
  approxBytes: number;
};

export async function readMe(): Promise<AuthMe> {
  return fetchJson<AuthMe>("/api/v1/me");
}

/** ADMIN: every account's storage footprint. */
export async function readAdminAccounts(): Promise<AdminAccountUsage[]> {
  return (await fetchJson<{ accounts: AdminAccountUsage[] }>("/api/v1/admin/accounts")).accounts;
}

/** ADMIN: wipe ONE account's rows, index docs and attachment files. */
export async function wipeAccount(account: string): Promise<number> {
  return (
    await fetchJson<{ files: number }>("/api/v1/admin/wipe", {
      body: JSON.stringify({ account }),
      headers: { "Content-Type": "application/json" },
      method: "POST",
    })
  ).files;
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
