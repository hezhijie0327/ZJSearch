// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The sign-in dialog (oidc mode, unauthenticated): pops over the app
    shell the moment the page-data says the caller has no credential --
    the DATA stays behind the API's 401s, the shell stays browsable.
    The FAMILY pinned-note dress (DESIGN.md §7): the Wordmark brand, the
    tape pressing the note's top edge, the hand-drawn arrow pointing at
    the SSO pill -- theme tokens, paper ground and i18n come free from
    living inside the app bundle.  The failed state rides the
    `?auth=failed` query the callback leaves behind; the dialog can be
    dismissed for the session (the header's me entry re-opens it). */

import { Wordmark } from "@hezhijie0327/zjdesign/brand";
import { useDialogFocus } from "@hezhijie0327/zjdesign/hooks";
import { Tape } from "@hezhijie0327/zjdesign/paper";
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
    // the header's me entry re-opens the dialog for a dismissed session
    const request = () => setDismissed(false);
    window.addEventListener("zjs:auth-request", request);
    return () => window.removeEventListener("zjs:auth-request", request);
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
      <div className="relative w-full max-w-sm animate-fade-up">
        {/* the family pinned-note dress: the tape is a SIBLING of the
            note, the hand-drawn arrow points into the SSO pill from the
            note's top-right shoulder (the hero's own composition) */}
        <Tape className="absolute -top-3 start-1/2 z-10 w-20 -translate-x-1/2 bg-accent-soft/70" seed="auth-gate" />
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute -top-12 end-4 hidden w-24 -rotate-12 text-accent-strong sm:block"
          fill="none"
          viewBox="0 0 120 40"
        >
          <path d="M4 8C40 34 78 34 112 16" stroke="currentColor" strokeLinecap="round" strokeWidth="2.5" />
          <path
            d="M100 9l14 6-10 12"
            stroke="currentColor"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="2.5"
          />
        </svg>
        <div
          aria-label={t("me_login_title")}
          aria-modal="true"
          className="relative rounded-2xl border border-line bg-surface p-7 text-center shadow-card"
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
          <div className="text-xl font-bold tracking-tight text-ink">
            <Wordmark>ZJSearch</Wordmark>
          </div>
          <h2 className="mt-4 text-[15px] font-semibold text-ink">{t("me_login_title")}</h2>
          <p className="mt-1.5 text-[13px] leading-relaxed text-ink-3">{t("me_login_desc")}</p>
          {failed ? <p className="mt-3 text-xs font-medium text-danger">{t("me_login_failed")}</p> : null}
          <a
            className="mt-5 flex w-full items-center justify-center rounded-xl bg-accent px-4 py-2.5 text-[13px] font-semibold text-accent-contrast shadow-card transition-[filter] hover:brightness-110"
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
    </div>
  );
}
