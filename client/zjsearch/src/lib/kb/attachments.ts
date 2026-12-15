// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Run attachments: metadata in SQLite, bytes on the server's disk. */

import type { AiSearchAttachment } from "@/lib/aicontracts.ts";
import { ingestOp, listOp } from "@/lib/kb/api.ts";
import { enqueue } from "@/lib/kb/shared.ts";

export function saveAttachments(threadId: string, runId: string, items: AiSearchAttachment[]): void {
  if (!items.length) {
    return;
  }
  void enqueue(() =>
    ingestOp("attachment_save", {
      threadId,
      runId,
      items: items.map((item) => ({
        kind: item.kind,
        mime: item.mime,
        name: item.name ?? "",
        bytes: item.bytes ?? 0,
        data: item.data ?? "",
      })),
    }),
  );
}

export async function loadThreadAttachments(threadId: string): Promise<Map<string, AiSearchAttachment[]>> {
  const response = await listOp<{ attachments: Record<string, AiSearchAttachment[]> }>("attachments", { threadId });
  return new Map(Object.entries(response.attachments ?? {}));
}
