// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge base's user-action projections (rename / delete / reset).
    Every RUN-derived write -- start, settle, the event log, archives,
    attachments, resume checkpoints, memories, primers -- is the server-side
    projection's; the browser never posts one. */

import { deleteOp, ingestOp } from "@/lib/kb/api.ts";
import { enqueue } from "@/lib/kb/shared.ts";

export async function renameThread(threadId: string, title: string): Promise<void> {
  await enqueue(() => ingestOp("rename_thread", { threadId, title }));
}

export function deleteItem(id: string): void {
  void enqueue(() => deleteOp("item", { id }));
}

export function deleteThread(threadId: string): void {
  void enqueue(() => deleteOp("thread", { id: threadId }));
}

export function deleteSource(url: string): void {
  void enqueue(() => deleteOp("source", { url }));
}

export function resetAll(): void {
  void enqueue(() => deleteOp("reset"));
}
