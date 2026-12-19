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

export type AuthMe = {
  account: string;
  /** the RESOLVED display: custom first, the provider's data second, the raw account last */
  display: string;
  /** the user's own display-name edit ('' none -- PATCH /me writes it) */
  custom: string;
  /** the login provider's data (the revert target when custom clears) */
  source: string;
  /** the RESOLVED avatar src: the custom upload's versioned url, else the provider's picture, else '' */
  avatar: string;
  /** the login provider's picture url ('' when it ships none) */
  picture: string;
  /** whether a custom upload exists (DELETE /me/avatar reverts to `picture`) */
  avatar_custom: boolean;
  mode: "anonymous" | "oidc";
  admin: boolean;
};

export type AdminAccountUsage = { account: string } & KnowledgeStats;

export async function readMe(): Promise<AuthMe> {
  return fetchJson<AuthMe>(apiPath("/me"));
}

/** Set (or clear -- empty string) the account's own display name; the
    server answers the updated identity document. */
export async function patchDisplay(display: string): Promise<AuthMe> {
  return fetchJson<AuthMe>(apiPath("/me"), {
    body: JSON.stringify({ display }),
    headers: { "Content-Type": "application/json" },
    method: "PATCH",
  });
}

/** Upload the account's custom avatar: the CALLER hands the CROPPED
    square (the profile dialog's crop view canvas -- 256px, the size cap
    honored by construction); the server answers the updated identity
    document. */
export async function uploadAvatar(blob: Blob, name = "avatar"): Promise<AuthMe> {
  const form = new FormData();
  form.append("file", blob, name);
  return fetchJson<AuthMe>(apiPath("/me/avatar"), { body: form, method: "POST" });
}

/** Drop the custom avatar -- the resolved one reverts to the provider's
    picture (or the letter round); answers the updated document. */
export async function clearAvatar(): Promise<AuthMe> {
  return fetchJson<AuthMe>(apiPath("/me/avatar"), { method: "DELETE" });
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
