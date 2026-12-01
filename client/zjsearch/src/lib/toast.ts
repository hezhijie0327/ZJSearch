// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The imperative feedback pill rides the packaged toast bus now — this
 *  shim keeps the flashToast call sites (and their tone vocabulary)
 *  untouched; the Toaster mounts once near the app root. */

import { toast } from "@hezhijie0327/zjdesign";

export type ToastTone = "accent" | "ok" | "danger";

export function flashToast(label: string, { tone = "accent" }: { tone?: ToastTone; timeoutMs?: number } = {}): void {
  toast(label, tone);
}
