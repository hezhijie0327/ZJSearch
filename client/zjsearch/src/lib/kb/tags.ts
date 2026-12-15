// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The tag graph: one server aggregation feeds the graph view and the tag
    vocabulary (the recall's tag legs live server-side now). */

import { listOp } from "@/lib/kb/api.ts";

export interface TagGraph {
  nodes: Array<{ tag: string; uses: number }>;
  edges: Array<{ a: string; b: string; w: number }>;
}

export async function tagVocabulary(): Promise<string[]> {
  const graph = await graphSnapshot(200);
  return graph.nodes.map((node) => node.tag);
}

export async function graphSnapshot(limit = 40): Promise<TagGraph> {
  try {
    const response = await listOp<{ graph: TagGraph }>("graph", { limit });
    return response.graph ?? { nodes: [], edges: [] };
  } catch {
    return { nodes: [], edges: [] };
  }
}
