// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The sign-in gate (oidc mode, unauthenticated): the family's
    SignInDialog -- an UNDISMISSABLE dialog, because configuring oidc
    means the deployment requires sign-in, so there is no "later": no X,
    no backdrop dismissal, no Escape.  The DATA stays behind the API's
    401s; the shell behind the dialog is the empty home the strict gate
    bounces to.  The failed state rides the `?auth=failed` query the
    callback leaves behind. */

import { SignInDialog } from "@hezhijie0327/zjdesign";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth.ts";
import { useT } from "@/lib/i18n/instance.ts";

export function AuthGate({ brand = "ZJSearch" }: { brand?: string }) {
  const t = useT();
  // useAuth subscribes this component to the auth store: the gate
  // follows the payload auth state live (a completed sign-in clears it)
  const auth = useAuth();
  const [failed, setFailed] = useState(false);
  const open = auth.mode === "oidc" && !auth.authenticated;

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("auth") === "failed") {
      setFailed(true);
      params.delete("auth");
      const rest = params.toString();
      window.history.replaceState(null, "", window.location.pathname + (rest ? `?${rest}` : ""));
    }
  }, []);

  return (
    <SignInDialog
      brand={brand}
      ctaHref="/login/start"
      ctaLabel={t("me_login_sso")}
      description={t("me_login_desc")}
      failedLabel={failed ? t("me_login_failed") : undefined}
      open={open}
      requiredLabel={t("me_login_required")}
      title={t("me_login_title")}
    />
  );
}
