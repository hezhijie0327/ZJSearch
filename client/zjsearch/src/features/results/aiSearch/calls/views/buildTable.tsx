// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Table as DataTable } from "@hezhijie0327/zjdesign";
import { Table } from "lucide-react";
import type { ToolView } from "@/features/results/aiSearch/calls/types.ts";

/** The build_table view (the report mode's structured-evidence
    channel): the table's caption is the row, the recorded matrix folds
    open as a real table with per-row citation refs.  The refs column
    only mounts when at least one row carries refs, and then renders
    for EVERY row (a headed column, no ragged borders); each ref wears
    the house [n] chip vocabulary. */
export const buildTableView: ToolView = {
  Icon: Table,
  label: ({ call }) => call.q || String(call.args?.title ?? ""),
  metric: ({ call, t }) =>
    call.status === "pending"
      ? t("ai_extract_running")
      : call.status === "ok"
        ? t("ai_extract_done", { n: String(call.n ?? (Array.isArray(call.args?.rows) ? call.args.rows.length : 0)) })
        : null,
  Content: ({ call, t }) => {
    const columns = (Array.isArray(call.args?.columns) ? call.args.columns : []) as string[];
    const rows = (Array.isArray(call.args?.rows) ? call.args.rows : []) as Array<{
      cells?: unknown[];
      refs?: unknown[];
    }>;
    if (!columns.length || !rows.length) {
      return null;
    }
    const withRefs = rows.some((row) => (row.refs ?? []).length > 0);
    const tableRows = rows.map((row, ri) => ({ id: String(ri), ...row }));
    const tableColumns = [
      ...columns.map((col, ci) => ({
        key: String(ci),
        label: String(col),
        render: (row: (typeof tableRows)[number]) => <span dir="auto">{String(row.cells?.[ci] ?? "")}</span>,
      })),
      ...(withRefs
        ? [
            {
              key: "refs",
              label: t("ai_search_sources"),
              render: (row: (typeof tableRows)[number]) => (
                <span className="flex flex-wrap items-center gap-1">
                  {(row.refs ?? []).map(String).map((ref) => (
                    <span
                      className="inline-flex h-4 min-w-4 items-center justify-center rounded bg-accent-soft px-1 text-xs font-medium leading-4 text-accent"
                      key={ref}
                    >
                      [{ref}]
                    </span>
                  ))}
                </span>
              ),
            },
          ]
        : []),
    ];
    return (
      <div className="mt-1 overflow-x-auto rounded-lg bg-surface-2/50 p-2">
        <DataTable
          caption={String(columns.join(" · "))}
          className="bg-transparent text-xs shadow-none"
          columns={tableColumns}
          rowKey={(row) => row.id}
          rows={tableRows}
        />
        {typeof call.args?.note === "string" && call.args.note ? (
          <p className="mt-1 px-2 text-xs text-ink-3" dir="auto">
            {call.args.note}
          </p>
        ) : null}
      </div>
    );
  },
  expandable: ({ call }) =>
    Array.isArray(call.args?.rows) && call.args.rows.length > 0 && Array.isArray(call.args?.columns),
};
