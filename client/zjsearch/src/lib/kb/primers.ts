// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Primers (the per-cluster consolidated documents) are a derived write;
    the server's archive path owns consolidation now, so this stays a
    no-op kept for the settle call site. */

export function consolidatePrimer(_run: { tags?: string[]; title?: string; answer?: string }): void {}
