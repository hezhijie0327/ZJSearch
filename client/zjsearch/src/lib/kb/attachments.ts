// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Run attachments: metadata and bytes are the server's (the run request
    carries the uploads; the projection persists them).  The client only
    reads them back for the thread's inheritance and replay. */

import type { AiSearchAttachment } from "@/lib/aicontracts.ts";
import { listOp } from "@/lib/kb/api.ts";

export async function loadThreadAttachments(threadId: string): Promise<Map<string, AiSearchAttachment[]>> {
  const response = await listOp<{ attachments: Record<string, AiSearchAttachment[]> }>("attachments", { threadId });
  return new Map(Object.entries(response.attachments ?? {}));
}
