// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge page's sections: the thread rows (Vane's library list),
    the grouped search results, the memory surface (LobeHub's timeline +
    cards), the inspector reading pane (morphic), the admin drawer (the
    admin drawer) and the shared confirm dialog.
    Page-private to MePage -- nothing here exports beyond it
    EXCEPT the glyph identity map, which the drawer's views wear too. */

import {
  coTagGraph,
  EmptyState,
  Field,
  FormDialog,
  formatDate,
  Input,
  Pagination,
  Segmented,
  TagGraphCard,
  Textarea,
} from "@hezhijie0327/zjdesign";
import { CHIP_BTN, CHIP_OUTLINE, CHIP_OUTLINE_IDLE, cn, EYEBROW } from "@hezhijie0327/zjdesign/styles";
import { Check, MemoryStick, Pencil, Plus, X } from "lucide-react";
import { useMemo, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import {
  KNOWLEDGE_ROW,
  KNOWLEDGE_ROW_DATE,
  KNOWLEDGE_ROW_META,
  META_CHIP,
  RowActions,
} from "@/features/knowledge/rowParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { MemoryKind, MemoryRow } from "@/lib/kb/memory.ts";
import { usePaged } from "@/lib/paging.ts";

/** The ONE glyph identity per knowledge surface: the segment tab, the kind
    directory's empty note and each view's own empty state wear the same
    icon -- one map, so they cannot drift apart again (the Layers-era
    empties once disagreed with every tab they lived under). */

/** The add-form's draft: exactly the fields a memory row carries (the
    content, its kind, its concept tags) -- the form's shape IS the data
    structure. */
export interface MemoryDraft {
  content: string;
  kind: MemoryKind;
  tags: string[];
}

/** The add / edit form's working state: the draft plus the row identity
    (null = adding).  One form for both -- the edit face is the same field
    stack prefilled, never a second inline editor. */
interface MemoryFormState {
  id: string | null;
  content: string;
  kind: MemoryKind;
  tags: string;
}

const KIND_OPTIONS: Array<{
  value: MemoryKind;
  labelKey: "knowledge_mem_fact" | "knowledge_mem_procedure" | "knowledge_mem_lesson";
}> = [
  { value: "fact", labelKey: "knowledge_mem_fact" },
  { value: "procedure", labelKey: "knowledge_mem_procedure" },
  { value: "lesson", labelKey: "knowledge_mem_lesson" },
];

function kindLabelKey(kind: MemoryKind): "knowledge_mem_fact" | "knowledge_mem_procedure" | "knowledge_mem_lesson" {
  return KIND_OPTIONS.find((option) => option.value === kind)?.labelKey ?? "knowledge_mem_fact";
}

export function MemorySection({
  memories,
  loading = false,
  onAdd,
  onForget,
  onSave,
  onConfirm,
  onDismiss,
}: {
  memories: MemoryRow[];
  loading?: boolean;
  onAdd: (draft: MemoryDraft) => void;
  onForget: (id: string) => void;
  onSave: (id: string, draft: MemoryDraft) => void;
  onConfirm: (id: string) => void;
  onDismiss: (id: string) => void;
}) {
  const t = useT();
  const [form, setForm] = useState<MemoryFormState | null>(null);
  const [personaTag, setPersonaTag] = useState<string | null>(null);
  const graph = useMemo(() => coTagGraph(memories), [memories]);
  const rowKey = memories.map((memory) => memory.id).join(",");
  const filteredRows = useMemo(
    () => (personaTag ? memories.filter((memory) => memory.tags.includes(personaTag)) : memories),
    [memories, personaTag],
  );
  const paged = usePaged(filteredRows, `${rowKey}|${personaTag ?? ""}`);
  if (loading) {
    return <BootRowsCard rows={3} />;
  }
  const openAdd = () => {
    setForm({ id: null, content: "", kind: "fact", tags: "" });
  };
  const openEdit = (memory: MemoryRow) => {
    setForm({ id: memory.id, content: memory.content, kind: memory.kind, tags: memory.tags.join(", ") });
  };
  const submit = () => {
    if (!form) {
      return;
    }
    const text = form.content.trim();
    if (!text) {
      return;
    }
    const draft: MemoryDraft = {
      content: text,
      kind: form.kind,
      tags: form.tags
        .split(/[,，]/)
        .map((tag) => tag.trim())
        .filter(Boolean),
    };
    if (form.id) {
      onSave(form.id, draft);
    } else {
      onAdd(draft);
    }
    setForm(null);
  };
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-2 pt-1">
        <p className={cn(EYEBROW, "min-w-0")}>
          {t("knowledge_kind_memory")} · {memories.length}
        </p>
        <div className="flex flex-wrap items-center gap-1.5">
          <button className={cn(CHIP_OUTLINE, CHIP_OUTLINE_IDLE)} onClick={openAdd} type="button">
            <Plus aria-hidden="true" className="size-3.5" />
            {t("knowledge_memory_add")}
          </button>
        </div>
      </div>

      {/* the add / edit form: content + kind + tags -- ONE field per stored field */}
      <FormDialog
        cancelLabel={t("ai_delete_cancel")}
        description={form?.id ? undefined : t("knowledge_memory_desc")}
        onCancel={() => setForm(null)}
        onSubmit={submit}
        open={form !== null}
        submitLabel={t("knowledge_memory_save")}
        title={form?.id ? t("knowledge_memory_edit_title") : t("knowledge_memory_add")}
      >
        <Field htmlFor="mem-content" label={t("knowledge_mem_content")} required>
          <Textarea
            id="mem-content"
            maxLength={300}
            onChange={(event) => setForm((prev) => prev && { ...prev, content: event.target.value })}
            rows={3}
            value={form?.content ?? ""}
          />
        </Field>
        <Field label={t("knowledge_mem_kind")}>
          {/* the type is a direct-pick segmented control — three choices
              fit one row, no dropdown detour (and it wraps cleanly on narrow
              viewports instead of overflowing the dialog) */}
          <Segmented
            className="max-w-full flex-wrap"
            label={t("knowledge_mem_kind")}
            onChange={(value) => setForm((prev) => prev && { ...prev, kind: value as MemoryKind })}
            options={KIND_OPTIONS.map((option) => ({ label: t(option.labelKey), value: option.value }))}
            value={form?.kind ?? "fact"}
          />
        </Field>
        <Field hint={t("knowledge_mem_tags_hint")} htmlFor="mem-tags" label={t("knowledge_mem_tags")}>
          <Input
            id="mem-tags"
            onChange={(event) => setForm((prev) => prev && { ...prev, tags: event.target.value })}
            value={form?.tags ?? ""}
          />
        </Field>
      </FormDialog>
      {memories.length === 0 ? (
        <EmptyState
          className="mt-4"
          icon={<MemoryStick />}
          line={t("knowledge_memory_empty_line")}
          title={t("knowledge_kind_empty")}
        />
      ) : (
        <>
          <TagGraphCard activeTag={personaTag} graph={graph} onSelectTag={setPersonaTag} />
          {filteredRows.length > 0 ? (
            <div className="mt-2 space-y-2">
              {paged.items.map((memory) => (
                <MemoryCard
                  key={memory.id}
                  memory={memory}
                  onConfirm={onConfirm}
                  onDismiss={onDismiss}
                  onEdit={() => openEdit(memory)}
                  onForget={onForget}
                />
              ))}
            </div>
          ) : null}
          {paged.pages > 1 ? (
            <div className="mt-4">
              <Pagination
                label={t("pagination")}
                labels={{ next: t("next_page"), prev: t("previous_page") }}
                onPageChange={(next) => paged.setPage(next - 1)}
                page={paged.page + 1}
                pageCount={paged.pages}
              />
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}

function MemoryCard({
  memory,
  onForget,
  onConfirm,
  onDismiss,
  onEdit,
}: {
  memory: MemoryRow;
  onForget: (id: string) => void;
  onConfirm: (id: string) => void;
  onDismiss: (id: string) => void;
  onEdit: () => void;
}) {
  const t = useT();
  return (
    <div className={KNOWLEDGE_ROW}>
      <div className="min-w-0 flex-1">
        <p className="text-sm leading-relaxed text-ink" dir="auto">
          {memory.content}
        </p>
        <span className={KNOWLEDGE_ROW_META}>
          <span className={KNOWLEDGE_ROW_DATE}>{formatDate(new Date(memory.updated).toISOString())}</span>
          <span className={META_CHIP}>{t(kindLabelKey(memory.kind))}</span>
          {memory.host ? <span className={META_CHIP}>{memory.host}</span> : null}
          {memory.tags.map((tag) => (
            <span className={META_CHIP} key={tag}>
              {tag}
            </span>
          ))}
          {memory.state === "provisional" ? <span className={META_CHIP}>{t("knowledge_mem_pending")}</span> : null}
        </span>
      </div>
      <RowActions onRemove={() => onForget(memory.id)}>
        {memory.state === "provisional" ? (
          <>
            <button
              aria-label={t("knowledge_mem_confirm")}
              className={`${CHIP_BTN} text-accent`}
              onClick={() => onConfirm(memory.id)}
              title={t("knowledge_mem_confirm")}
              type="button"
            >
              <Check aria-hidden="true" className="size-3.5" />
            </button>
            <button
              aria-label={t("knowledge_mem_dismiss")}
              className={CHIP_BTN}
              onClick={() => onDismiss(memory.id)}
              title={t("knowledge_mem_dismiss")}
              type="button"
            >
              <X aria-hidden="true" className="size-3.5" />
            </button>
          </>
        ) : null}
        <button
          aria-label={t("knowledge_memory_edit")}
          className={CHIP_BTN}
          onClick={onEdit}
          title={t("knowledge_memory_edit")}
          type="button"
        >
          <Pencil aria-hidden="true" className="size-3.5" />
        </button>
      </RowActions>
    </div>
  );
}
