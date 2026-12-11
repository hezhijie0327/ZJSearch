// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { useState } from "react";

const STORAGE_KEY = "zjs.send-key";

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
