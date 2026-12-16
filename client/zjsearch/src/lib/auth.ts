// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The auth state store (the kb/shared.ts pattern): the page-data
    globals carry `{mode, authenticated}` on EVERY render (main boot +
    router payloads), the AuthGate dialog reads it through a tiny
    event-notifying store so any payload application re-evaluates the
    gate. */

export type AuthGlobal = { mode: "anonymous" | "oidc"; authenticated: boolean; admin?: boolean };

let state: AuthGlobal = { mode: "anonymous", authenticated: true };
const EVENT = "zjs:auth";

export function configureAuth(auth: AuthGlobal | undefined): void {
  const next: AuthGlobal = auth ?? { mode: "anonymous", authenticated: true };
  const changed = next.mode !== state.mode || next.authenticated !== state.authenticated;
  state = next;
  if (changed) {
    window.dispatchEvent(new CustomEvent(EVENT));
  }
}

export function authState(): AuthGlobal {
  return state;
}

export function authGateOpen(): boolean {
  return state.mode === "oidc" && !state.authenticated;
}

/** The header's "me" entry calls this when the caller is unauthenticated:
    clears the dismissal and asks the AuthGate to re-open. */
export function requestSignIn(): void {
  sessionStorage.removeItem("zjs-auth-dismissed");
  window.dispatchEvent(new CustomEvent("zjs:auth-request"));
}

import { useEffect, useState } from "react";

/** React binding over the auth store (re-renders on change). */
export function useAuth(): AuthGlobal {
  const [value, setValue] = useState(state);
  useEffect(() => {
    const update = () => setValue(state);
    window.addEventListener(EVENT, update);
    return () => window.removeEventListener(EVENT, update);
  }, []);
  return value;
}
