// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The /api/v1 key-management client (the auth surface, NOT the kb
    token gate): identity rides the session cookie, so these calls are
    plain fetchJson -- no tk.  Keys are full-capability credentials
    (a key acts as its owning account's login); the plaintext shows
    exactly once at creation. */

import { apiPath, fetchJson } from "@/lib/http.ts";
import type { KnowledgeStats } from "@/lib/kb/stats.ts";

export type ApiKeyRow = {
  id: string;
  label: string;
  created: number;
  last_used: number | null;
  expires_at: number | null;
  revoked: boolean;
};

export type ApiKeyCreated = ApiKeyRow & { key: string };

export type AuthMe = { account: string; display: string; mode: "anonymous" | "oidc"; admin: boolean };

export type AdminAccountUsage = { account: string } & KnowledgeStats;

export async function readMe(): Promise<AuthMe> {
  return fetchJson<AuthMe>(apiPath("/me"));
}

/** ADMIN: every account's storage footprint. */
export async function readAdminAccounts(): Promise<AdminAccountUsage[]> {
  return (await fetchJson<{ accounts: AdminAccountUsage[] }>(apiPath("/accounts"))).accounts;
}

/** ADMIN: wipe ONE account's rows, index docs and attachment files. */
export async function wipeAccount(account: string): Promise<number> {
  return (await fetchJson<{ files: number }>(apiPath(`/accounts/${encodeURIComponent(account)}`), { method: "DELETE" }))
    .files;
}

export async function listApiKeys(): Promise<ApiKeyRow[]> {
  return (await fetchJson<{ keys: ApiKeyRow[] }>(apiPath("/keys"))).keys;
}

export async function createApiKey(label: string, expiresAt: number | null): Promise<ApiKeyCreated> {
  return (
    await fetchJson<{ key: ApiKeyCreated }>(apiPath("/keys"), {
      body: JSON.stringify({ label, expires_at: expiresAt }),
      headers: { "Content-Type": "application/json" },
      method: "POST",
    })
  ).key;
}

export async function revokeApiKey(id: string): Promise<boolean> {
  return (await fetchJson<{ ok: boolean }>(apiPath(`/keys/${encodeURIComponent(id)}`), { method: "DELETE" })).ok;
}
