// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { useState } from "react";
import { useT } from "@/lib/i18n/instance.ts";

const STORAGE_KEY = "zjs.send-key";

/** Apple keyboards call the key RETURN; every other platform ENTER.  The
 *  UI labels (the AI row's shortcut hint, the SendButton picker) follow
 *  the keyboard's own name. */
export function isMacPlatform(): boolean {
  return /Mac|iPod|iPhone|iPad/.test(
    typeof navigator === "undefined" ? "" : (navigator.platform ?? navigator.userAgent),
  );
}

/** The SendButton picker's two labels, named after the platform's key. */
export function useSendKeyLabels(): { enterSend: string; shiftEnterSend: string } {
  const t = useT();
  const chord = isMacPlatform() ? "Return" : "Enter";
  return {
    enterSend: t("send_key_action", { chord }),
    shiftEnterSend: t("send_key_action", { chord: `Shift+${chord}` }),
  };
}

/** The persisted Enter-behavior choice shared by every ask composer (hero,
 *  results followup, thread followup) — SendButton renders the picker, the
 *  composers' Enter handling reads the same value. */
export function useSendKeyBehavior(): [SendKeyBehavior, (behavior: SendKeyBehavior) => void] {
  const [behavior, setBehavior] = useState<SendKeyBehavior>(() =>
    localStorage.getItem(STORAGE_KEY) === "shift-enter-send" ? "shift-enter-send" : "enter-send",
  );
  const change = (next: SendKeyBehavior) => {
    setBehavior(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* private mode — the choice lives for the session */
    }
  };
  return [behavior, change];
}
