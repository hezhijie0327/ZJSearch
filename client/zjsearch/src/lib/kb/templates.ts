// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The user's report/deck templates: server-persisted `items` of kind
    `template`, shaped exactly like the picker's ReportTemplate contract. */

import type { ReportTemplate } from "@hezhijie0327/zjdesign/ai";
import { ingestOp, listOp } from "@/lib/kb/api.ts";
import { knowledgeTokenValue } from "@/lib/kb/shared.ts";

export type { ReportTemplate };

export async function listTemplates(): Promise<ReportTemplate[]> {
  if (!knowledgeTokenValue()) {
    return [];
  }
  const response = await listOp<{ templates: ReportTemplate[] }>("templates");
  return (response.templates ?? []) as ReportTemplate[];
}

export async function saveTemplate(template: ReportTemplate): Promise<void> {
  await ingestOp("template_save", {
    id: template.id,
    name: template.name,
    sections: template.sections,
    shape: template.shape ?? "report",
  });
}

export async function deleteTemplate(id: string): Promise<void> {
  await ingestOp("template_delete", { id });
}
