// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge page's sections: the thread rows (Vane's library list),
    the grouped search results, the memory surface (LobeHub's timeline +
    cards), the inspector reading pane (morphic), the admin drawer (the
    admin drawer) and the shared confirm dialog.
    Page-private to MePage -- nothing here exports beyond it
    EXCEPT the glyph identity map, which the drawer's views wear too. */

import { EmptyState, Field, FormDialog, formatDate, InlineEdit, Input, Select, Textarea } from "@hezhijie0327/zjdesign";
import { NoteSheet } from "@hezhijie0327/zjdesign/paper";
import { CHIP_BTN, CHIP_SOLID_SM, cn } from "@hezhijie0327/zjdesign/styles";
import { Check, MemoryStick, Pencil, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { META_CHIP } from "@/features/knowledge/rowParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import type { MemoryKind, MemoryRow } from "@/lib/kb/memory.ts";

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
  onSave: (id: string, content: string) => void;
  onConfirm: (id: string) => void;
  onDismiss: (id: string) => void;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [content, setContent] = useState("");
  const [kind, setKind] = useState<MemoryKind>("fact");
  const [tags, setTags] = useState("");
  if (loading) {
    return <BootRowsCard rows={3} />;
  }
  const submit = () => {
    const text = content.trim();
    if (!text) {
      return;
    }
    onAdd({
      content: text,
      kind,
      tags: tags
        .split(/[,，]/)
        .map((tag) => tag.trim())
        .filter(Boolean),
    });
    setContent("");
    setTags("");
    setKind("fact");
    setOpen(false);
  };
  return (
    <div>
      <div className="flex items-center justify-end border-b border-line px-2 pb-3 pt-1">
        <button className={cn(CHIP_SOLID_SM, "shrink-0")} onClick={() => setOpen(true)} type="button">
          <Plus aria-hidden="true" className="size-3.5" />
          {t("knowledge_memory_add")}
        </button>
      </div>

      {/* the add form: content + kind + tags -- ONE field per stored field */}
      <FormDialog
        cancelLabel={t("ai_delete_cancel")}
        description={t("knowledge_memory_desc")}
        onCancel={() => setOpen(false)}
        onSubmit={submit}
        open={open}
        submitLabel={t("knowledge_memory_save")}
        title={t("knowledge_memory_add")}
      >
        <Field htmlFor="mem-content" label={t("knowledge_mem_content")} required>
          <Textarea
            id="mem-content"
            maxLength={300}
            onChange={(event) => setContent(event.target.value)}
            rows={3}
            value={content}
          />
        </Field>
        <Field label={t("knowledge_mem_kind")}>
          <Select
            label={t("knowledge_mem_kind")}
            onValueChange={(value) => setKind(value as MemoryKind)}
            options={[
              { label: t("knowledge_mem_fact"), value: "fact" },
              { label: t("knowledge_mem_procedure"), value: "procedure" },
              { label: t("knowledge_mem_lesson"), value: "lesson" },
              { label: t("knowledge_mem_gap"), value: "gap" },
            ]}
            value={kind}
          />
        </Field>
        <Field hint={t("knowledge_mem_tags_hint")} htmlFor="mem-tags" label={t("knowledge_mem_tags")}>
          <Input id="mem-tags" onChange={(event) => setTags(event.target.value)} value={tags} />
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
        // the durable facts as the §7 paper idiom: one taped note sheet the
        // memories pin to (the metaphor is a note, so the ground is paper)
        <NoteSheet className="mt-4" list tape={{ seed: "knowledge-memory-sheet" }}>
          <div className="px-1 py-1">
            {memories.map((memory) => (
              <MemoryCard
                key={memory.id}
                memory={memory}
                onConfirm={onConfirm}
                onDismiss={onDismiss}
                onForget={onForget}
                onSave={onSave}
              />
            ))}
          </div>
        </NoteSheet>
      )}
    </div>
  );
}

function MemoryCard({
  memory,
  onForget,
  onSave,
  onConfirm,
  onDismiss,
}: {
  memory: MemoryRow;
  onForget: (id: string) => void;
  onSave: (id: string, content: string) => void;
  onConfirm: (id: string) => void;
  onDismiss: (id: string) => void;
}) {
  const t = useT();
  const [editing, setEditing] = useState(false);
  if (editing) {
    // the package inline editor: prose-shaped (300-char memories read as
    // text, not a one-line scroll box), the field only turns accent while
    // focused, Ctrl/Cmd+Enter saves
    return (
      <div className="px-2 py-2.5">
        <InlineEdit
          autoGrow
          label={t("knowledge_memory_edit")}
          maxLength={300}
          onCancel={() => {
            setEditing(false);
          }}
          onSave={(next) => {
            onSave(memory.id, next);
            setEditing(false);
          }}
          value={memory.content}
        />
      </div>
    );
  }
  return (
    <div className="group flex items-start rounded-xl px-3 py-2.5 transition-colors hover:bg-surface-2/60">
      <div className="min-w-0 flex-1">
        <p className="text-sm leading-relaxed text-ink" dir="auto">
          {memory.content}
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-ink-3">
          <span className={META_CHIP}>
            {t(
              memory.kind === "procedure"
                ? "knowledge_mem_procedure"
                : memory.kind === "lesson"
                  ? "knowledge_mem_lesson"
                  : memory.kind === "gap"
                    ? "knowledge_mem_gap"
                    : "knowledge_mem_fact",
            )}
          </span>
          {memory.host ? <span className={META_CHIP}>{memory.host}</span> : null}
          {memory.tags.map((tag) => (
            <span className={META_CHIP} key={tag}>
              {tag}
            </span>
          ))}
          {memory.state === "provisional" ? <span className={META_CHIP}>{t("knowledge_mem_pending")}</span> : null}
          <span>{formatDate(new Date(memory.updated).toISOString())}</span>
        </p>
      </div>
      <div className="hidden shrink-0 items-center gap-0.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100 sm:flex">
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
          onClick={() => {
            setEditing(true);
          }}
          title={t("knowledge_memory_edit")}
          type="button"
        >
          <Pencil aria-hidden="true" className="size-3.5" />
        </button>
        <button
          aria-label={t("knowledge_memory_forget")}
          className={`${CHIP_BTN} hover:text-danger`}
          onClick={() => onForget(memory.id)}
          title={t("knowledge_memory_forget")}
          type="button"
        >
          <Trash2 aria-hidden="true" className="size-3.5" />
        </button>
      </div>
    </div>
  );
}

// -------------------------------------------------------------- inspector

/** The morphic inspector as an IN-PANEL view: the knowledge panel
    navigates to the reading pane and back -- it never stacks a second
    drawer.  The thread action is a button (an anchor to the thread page
    would be captured by the panel's click-capture into a fallback). */
