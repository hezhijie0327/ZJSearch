// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The sign-in dialog (oidc mode, unauthenticated): pops over the app
    shell the moment the page-data says the caller has no credential --
    the DATA stays behind the API's 401s, the shell stays browsable.
    ZJDesign language (the drawer's dialog anatomy), theme tokens and
    i18n come free from living inside the app bundle.  The failed state
    rides the `?auth=failed` query the callback leaves behind; the
    dialog can be dismissed for the session. */

import { useDialogFocus } from "@hezhijie0327/zjdesign/hooks";
import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth.ts";
import { useT } from "@/lib/i18n/instance.ts";

const DISMISS_KEY = "zjs-auth-dismissed";

export function AuthGate() {
  const t = useT();
  // useAuth subscribes this component to the auth store: the dialog
  // opens/closes as payloads apply, not just on mount
  const auth = useAuth();
  const [dismissed, setDismissed] = useState(sessionStorage.getItem(DISMISS_KEY) === "1");
  const [failed, setFailed] = useState(false);
  const open = auth.mode === "oidc" && !auth.authenticated && !dismissed;
  const ref = useDialogFocus<HTMLDivElement>(open);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("auth") === "failed") {
      setFailed(true);
      params.delete("auth");
      const rest = params.toString();
      window.history.replaceState(null, "", window.location.pathname + (rest ? `?${rest}` : ""));
    }
  }, []);

  const dismiss = () => {
    sessionStorage.setItem(DISMISS_KEY, "1");
    setDismissed(true);
  };

  if (!open) {
    return null;
  }
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: the backdrop IS the dismissal affordance
    <div
      className="fixed inset-0 z-[70] grid place-items-center bg-black/45 p-4"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          dismiss();
        }
      }}
      role="presentation"
    >
      <div
        aria-label={t("me_login_title")}
        aria-modal="true"
        className="relative w-full max-w-sm rounded-2xl border border-line bg-surface p-6 text-center shadow-2xl animate-fade-in"
        data-dialog-close
        ref={ref}
        role="dialog"
      >
        <button
          aria-label={t("me_login_dismiss")}
          className="absolute end-3 top-3 rounded-lg p-1.5 text-ink-3 transition-colors hover:bg-surface-2 hover:text-ink"
          onClick={dismiss}
          type="button"
        >
          <X aria-hidden="true" className="size-4" />
        </button>
        <p className="text-lg font-bold tracking-tight text-ink">
          ZJ<span className="text-accent">Search</span>
        </p>
        <h2 className="mt-4 text-[15px] font-semibold text-ink">{t("me_login_title")}</h2>
        <p className="mt-1.5 text-[13px] leading-relaxed text-ink-3">{t("me_login_desc")}</p>
        {failed ? <p className="mt-3 text-xs font-medium text-danger">{t("me_login_failed")}</p> : null}
        <a
          className="mt-5 flex w-full items-center justify-center rounded-xl bg-accent px-4 py-2.5 text-[13px] font-semibold text-accent-contrast transition-[filter] hover:brightness-110"
          href="/login/start"
        >
          {t("me_login_sso")}
        </a>
        <button
          className="mt-2 w-full rounded-xl px-4 py-2 text-xs text-ink-3 transition-colors hover:bg-surface-2 hover:text-ink"
          onClick={dismiss}
          type="button"
        >
          {t("me_login_dismiss")}
        </button>
      </div>
    </div>
  );
}
