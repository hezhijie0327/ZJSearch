// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Local-instance debugging handle for the server knowledge store: the
    console probe answers "is it up / what does a list return" without the
    UI.  Runtime hostname check: public deployments never carry it. */

import { apiPath, fetchJson } from "@/lib/http.ts";
import { listOp } from "@/lib/kb/api.ts";
import { knowledgeTokenValue } from "@/lib/kb/shared.ts";

if (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost") {
  (window as unknown as Record<string, unknown>).__zjsKnowledge = {
    health: () => fetchJson(apiPath("/kb/health"), { headers: { "X-ZJ-Token": knowledgeTokenValue() ?? "" } }),
    list: listOp,
  };
}
