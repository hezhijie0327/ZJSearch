// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { copyText } from "@hezhijie0327/zjdesign/hooks";
import { useT } from "@/lib/i18n.ts";
import { flashToast } from "@/lib/toast.ts";

/** React flavour of the copy idiom: write via ZJDesign's copyText + shared
    green "Copied" toast so copy feedback stays consistent app-wide. */
export function useCopyToast(): (value: string) => void {
  const t = useT();
  return (value: string) => {
    void copyText(value)
      .then(() => {
        flashToast(t("copied"), { tone: "ok" });
      })
      .catch(() => {});
  };
}
