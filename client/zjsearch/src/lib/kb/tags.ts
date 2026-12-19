// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The tag graph: one server aggregation feeds the graph view and the tag
    vocabulary (the recall's tag legs live server-side now). */

import type { TagGraph } from "@hezhijie0327/zjdesign";
import { listOp } from "@/lib/kb/api.ts";

export type { TagGraph } from "@hezhijie0327/zjdesign";

export async function graphSnapshot(limit = 40): Promise<TagGraph> {
  try {
    const response = await listOp<{ graph: TagGraph }>("graph", { limit });
    return response.graph ?? { nodes: [], edges: [] };
  } catch {
    return { nodes: [], edges: [] };
  }
}
