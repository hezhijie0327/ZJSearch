// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The sign-in gate (oidc mode, unauthenticated): an UNDISMISSABLE
    dialog -- configuring oidc means the deployment requires sign-in, so
    there is no "later": no X, no backdrop dismissal, no Escape.  The
    DATA stays behind the API's 401s; the shell behind the dialog is the
    empty home the strict gate bounces to.  The family pinned-note dress
    (the Wordmark brand, the tape, the hand-drawn arrow pointing at the
    SSO pill); the failed state rides the `?auth=failed` query the
    callback leaves behind. */

import { Wordmark } from "@hezhijie0327/zjdesign/brand";
import { useDialogFocus } from "@hezhijie0327/zjdesign/hooks";
import { Tape } from "@hezhijie0327/zjdesign/paper";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth.ts";
import { useT } from "@/lib/i18n/instance.ts";

export function AuthGate() {
  const t = useT();
  // useAuth subscribes this component to the auth store: the gate
  // follows the payload auth state live (a completed sign-in clears it)
  const auth = useAuth();
  const [failed, setFailed] = useState(false);
  const open = auth.mode === "oidc" && !auth.authenticated;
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

  if (!open) {
    return null;
  }
  return (
    <div className="fixed inset-0 z-[70] grid place-items-center bg-black/60 p-4" role="presentation">
      <div className="relative w-full max-w-sm animate-fade-up">
        {/* the family pinned-note dress: the tape is a SIBLING of the
            note, the hand-drawn arrow points into the SSO pill from the
            note's top-right shoulder (the hero's own composition) */}
        <Tape className="absolute -top-3 start-1/2 z-10 w-20 -translate-x-1/2 bg-accent-soft/70" seed="auth-gate" />
        <div
          aria-label={t("me_login_title")}
          aria-modal="true"
          className="relative rounded-2xl border border-line bg-surface p-7 text-center shadow-card"
          data-dialog-close
          ref={ref}
          role="dialog"
        >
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
          <p className="mt-3 text-xs text-ink-3">{t("me_login_required")}</p>
        </div>
      </div>
    </div>
  );
}
