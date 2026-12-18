// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge base's user-action projections (delete / reset).
    Every RUN-derived write -- start, settle, the event log, archives,
    attachments, resume checkpoints, memories, primers -- is the server-side
    projection's; the browser never posts one. */

import { deleteOp, resetOp } from "@/lib/kb/api.ts";
import { enqueue } from "@/lib/kb/shared.ts";

export function deleteItem(id: string): Promise<void> {
  return enqueue(() => deleteOp("item", { id }));
}

export function deleteThread(threadId: string): Promise<void> {
  return enqueue(() => deleteOp("thread", { id: threadId }));
}

export function deleteSource(url: string): Promise<void> {
  return enqueue(() => deleteOp("source", { url }));
}

export function resetAll(): Promise<void> {
  return enqueue(resetOp);
}
