// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import {
  ConfirmDialog,
  EmptyState,
  Field,
  FormDialog,
  Input,
  Pagination,
  Segmented,
  toast,
} from "@hezhijie0327/zjdesign";
import {
  CHIP_BTN,
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
  cn,
  EYEBROW,
} from "@hezhijie0327/zjdesign/styles";
import { Check, FileText, Pencil, Plus, Presentation, Search, Trash2, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import {
  type ReportTemplate,
  TEMPLATE_SHAPE_ICONS,
  type TemplateShape,
  validateTemplate,
} from "@/features/ai/engine/reportTemplates.ts";
import {
  KNOWLEDGE_KIND_ICONS,
  KNOWLEDGE_ROW,
  KNOWLEDGE_ROW_META,
  KNOWLEDGE_ROW_TITLE,
  RowActions,
} from "@/features/knowledge/rowParts.tsx";
import { errorMessage } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { deleteTemplate, listTemplates, saveTemplate } from "@/lib/kb/templates.ts";
import { usePaged } from "@/lib/paging.ts";

interface EditingTemplate {
  id: string | null;
  name: string;
  shape: TemplateShape;
  sections: Array<{ title: string; brief: string; questions: string; optional: boolean }>;
}

/** The template MANAGER (the knowledge drawer's template tab): user
    templates live as kind=template rows in the server store (lib/kb/templates.ts) --
    this edits them with a STRUCTURED form (name + shape + section rows),
    not a JSON dump: pick the output shape (report=FileText /
    deck=Presentation, the locked icon split), add a section, retitle,
    mark optional, remove.  The saved shape is exactly what the request
    body carries, so an edited template and a preset reach the server
    through the same adaptation gate.  (The PICK itself is the run rail's
    output-structure card -- management is library work, the pick is a
    run-time decision.)  The list filters by shape and searches names AND
    section titles. */
export function TemplateManagerPanel({ onChanged, search }: { onChanged?: () => void; search?: string }) {
  const t = useT();
  const [templates, setTemplates] = useState<ReportTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [editing, setEditing] = useState<EditingTemplate | null>(null);
  const [deleting, setDeleting] = useState<ReportTemplate | null>(null);
  const [error, setError] = useState<string | null>(null);
  // the shape filter: all / report / deck (the list view only)
  const [shapeFilter, setShapeFilter] = useState<TemplateShape | "all">("all");
  useEffect(() => {
    let cancelled = false;
    void listTemplates()
      .then((rows) => {
        if (!cancelled) {
          setTemplates(rows);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          // a failed read is a REAL error face, never a forever skeleton
          setLoadError(errorMessage(err));
          setLoadFailed(true);
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);
  const refresh = () => {
    void listTemplates().then((rows) => {
      setTemplates(rows);
      onChanged?.();
    });
  };
  const confirmDelete = () => {
    const target = deleting;
    if (!target) {
      return;
    }
    setDeleting(null);
    void deleteTemplate(target.id)
      .then(() => {
        toast(t("knowledge_deleted"), "accent");
        refresh();
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
      });
  };
  const startNew = () => {
    setError(null);
    setEditing({
      id: null,
      name: "",
      shape: "report",
      sections: [{ title: "", brief: "", questions: "", optional: false }],
    });
  };
  const startEdit = (template: ReportTemplate) => {
    setError(null);
    setEditing({
      id: template.id,
      name: template.name,
      shape: template.shape ?? "report",
      sections: template.sections.map((section) => ({
        title: section.title,
        brief: section.brief,
        questions: section.key_questions.join(", "),
        optional: Boolean(section.optional),
      })),
    });
  };
  const save = () => {
    if (!editing) {
      return;
    }
    const sections = editing.sections
      .map((section) => ({
        title: section.title.trim(),
        brief: section.brief.trim(),
        key_questions: section.questions
          .split(/[、,，]/)
          .map((q) => q.trim())
          .filter(Boolean),
        optional: section.optional,
      }))
      .filter((section) => section.title);
    const template = validateTemplate({ sections }, editing.name, editing.shape);
    if (!template) {
      setError(t("template_invalid"));
      return;
    }
    const persisted = editing.id ? { ...template, id: editing.id } : template;
    void saveTemplate(persisted)
      .then(() => {
        setEditing(null);
        refresh();
      })
      .catch((err: unknown) => {
        setError(errorMessage(err));
      });
  };
  const needle = (search ?? "").trim().toLowerCase();
  // the shape filter first, then the needle across the name AND the
  // section titles (a chapter title is often what the user remembers)
  const byShape = templates.filter((template) => shapeFilter === "all" || (template.shape ?? "report") === shapeFilter);
  const shown = needle
    ? byShape.filter(
        (template) =>
          template.name.toLowerCase().includes(needle) ||
          template.sections.some((section) => section.title.toLowerCase().includes(needle)),
      )
    : byShape;
  const paged = usePaged(shown, `${shapeFilter}:${needle}:${shown.map((template) => template.id).join(",")}`);
  const closeEditing = () => {
    setEditing(null);
    setError(null);
  };
  const filters: Array<{ value: TemplateShape | "all"; label: string; icon?: typeof FileText }> = [
    { value: "all", label: t("template_filter_all") },
    { value: "report", label: t("format_report"), icon: FileText },
    { value: "deck", label: t("format_deck"), icon: Presentation },
  ];
  return (
    <div className="animate-fade-in">
      <section aria-label={t("knowledge_tab_templates")}>
        {/* the ONE band language: a "templates · N" eyebrow with the shape
            filter chips + the new action at its right edge -- same anatomy as
            the memory/research bands */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-2 pt-1">
          <p className={cn(EYEBROW, "min-w-0")}>
            {t("knowledge_tab_templates")} · {shown.length}
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            {!loading && templates.length > 0
              ? filters.map((filter) => {
                  const active = shapeFilter === filter.value;
                  return (
                    <button
                      aria-pressed={active}
                      className={`${CHIP_OUTLINE} ${active ? CHIP_OUTLINE_ACTIVE : CHIP_OUTLINE_IDLE}`}
                      key={filter.value}
                      onClick={() => {
                        setShapeFilter(filter.value);
                      }}
                      type="button"
                    >
                      {filter.icon ? <filter.icon aria-hidden="true" className="size-3" /> : null}
                      {filter.label}
                    </button>
                  );
                })
              : null}
            <button className={cn(CHIP_OUTLINE, CHIP_OUTLINE_IDLE)} onClick={startNew} type="button">
              <Plus aria-hidden="true" className="size-3.5" />
              {t("template_new")}
            </button>
          </div>
        </div>
        {loading ? (
          // the drawer's own boot ghost (BootRowsCard), not a lone spinner
          <BootRowsCard rows={3} />
        ) : loadFailed ? (
          // a failed read is a REAL error face, never a forever skeleton
          <EmptyState
            className="py-4"
            icon={<TriangleAlert />}
            line={loadError || t("save_failed")}
            title={t("no_data_available")}
          />
        ) : shown.length === 0 ? (
          templates.length === 0 ? (
            // the ONE empty-state language: the torn note with icon + title
            // + guidance, inside the card's own frame
            <EmptyState
              className="py-4"
              icon={<KNOWLEDGE_KIND_ICONS.templates />}
              line={t("template_none_line")}
              title={t("knowledge_kind_empty")}
            />
          ) : (
            <EmptyState className="py-4" icon={<Search />} line={t("no_results_found")} title={t("no_results_found")} />
          )
        ) : (
          <div className="space-y-2">
            {paged.items.map((template) => {
              const ShapeIcon = TEMPLATE_SHAPE_ICONS[template.shape ?? "report"];
              return (
                <div className={KNOWLEDGE_ROW} key={template.id}>
                  <div className="min-w-0 flex-1">
                    <span className="flex min-w-0 items-center gap-1.5 text-xs text-ink-3">
                      <ShapeIcon aria-hidden="true" className="size-3.5 shrink-0" />
                      <span className="truncate">
                        {template.shape === "deck" ? t("format_deck") : t("format_report")}
                      </span>
                    </span>
                    <button
                      className="mt-1 block w-full min-w-0 text-start"
                      onClick={() => {
                        startEdit(template);
                      }}
                      type="button"
                    >
                      <span className={KNOWLEDGE_ROW_TITLE}>{template.name}</span>
                    </button>
                    <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-ink-3">
                      {template.sections.map((section) => section.title).join(" / ")}
                    </p>
                    <span className={KNOWLEDGE_ROW_META}>
                      <span>
                        {template.sections.length} {t("knowledge_tab_sections")}
                      </span>
                    </span>
                  </div>
                  <RowActions onRemove={() => setDeleting(template)}>
                    <button
                      aria-label={t("template_edit")}
                      className={CHIP_BTN}
                      onClick={() => {
                        startEdit(template);
                      }}
                      title={t("template_edit")}
                      type="button"
                    >
                      <Pencil aria-hidden="true" className="size-3.5" />
                    </button>
                  </RowActions>
                </div>
              );
            })}
          </div>
        )}
        {!loading && !loadFailed && paged.pages > 1 ? (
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
      </section>

      {/* the template editor is the family FORM dialog: one field stack
          (name / output shape / section rows) on the modal shell */}
      <FormDialog
        cancelLabel={t("close")}
        className="max-w-2xl"
        onCancel={closeEditing}
        onSubmit={save}
        open={editing !== null}
        submitLabel={t("template_save")}
        title={editing?.id ? t("template_edit") : t("template_new")}
      >
        {editing ? (
          <>
            <Field htmlFor="tpl-name" label={t("template_name")}>
              <Input
                id="tpl-name"
                onChange={(event) => {
                  setEditing({ ...editing, name: event.target.value });
                }}
                placeholder={t("template_name_ph")}
                value={editing.name}
              />
            </Field>
            <Field label={t("template_shape")}>
              {/* compact segmented pick — a two-option choice owns its pill
                  width, never a full-width bordered row */}
              <Segmented
                label={t("template_shape")}
                onChange={(shape) => {
                  setEditing({ ...editing, shape: shape as TemplateShape });
                }}
                options={[
                  { value: "report", label: t("format_report") },
                  { value: "deck", label: t("format_deck") },
                ]}
                value={editing.shape}
              />
              {editing.shape === "deck" ? <p className="mt-1.5 text-xs text-ink-3">{t("template_deck_hint")}</p> : null}
            </Field>
            <div className="space-y-2.5">
              {editing.sections.map((section, index) => (
                <div className="space-y-2 rounded-xl border border-line p-3" key={index}>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs tabular-nums text-ink-3">{index + 1}</span>
                    <Input
                      className="min-w-0 flex-1"
                      onChange={(event) => {
                        const sections = [...editing.sections];
                        sections[index] = { ...section, title: event.target.value };
                        setEditing({ ...editing, sections });
                      }}
                      placeholder={
                        editing.shape === "deck" ? t("template_chapter_title_ph") : t("template_section_title_ph")
                      }
                      value={section.title}
                    />
                    <button
                      aria-pressed={section.optional}
                      className={`flex min-h-6 shrink-0 items-center gap-1 rounded-full border px-2.5 text-[13px] transition-colors ${
                        section.optional
                          ? "border-accent-strong bg-accent-soft text-accent"
                          : "border-line text-ink-3 hover:text-ink"
                      }`}
                      onClick={() => {
                        const sections = [...editing.sections];
                        sections[index] = { ...section, optional: !section.optional };
                        setEditing({ ...editing, sections });
                      }}
                      type="button"
                    >
                      <Check aria-hidden="true" className="size-3" />
                      {t("template_optional_short")}
                    </button>
                    <button
                      aria-label={t("knowledge_menu_delete")}
                      className="grid size-7 shrink-0 place-items-center rounded-full text-ink-3 transition-colors hover:bg-surface-2 hover:text-danger"
                      onClick={() => {
                        setEditing({ ...editing, sections: editing.sections.filter((_, i) => i !== index) });
                      }}
                      title={t("knowledge_menu_delete")}
                      type="button"
                    >
                      <Trash2 aria-hidden="true" className="size-3.5" />
                    </button>
                  </div>
                  <Input
                    className="w-full"
                    onChange={(event) => {
                      const sections = [...editing.sections];
                      sections[index] = { ...section, brief: event.target.value };
                      setEditing({ ...editing, sections });
                    }}
                    placeholder={t("template_section_brief_ph")}
                    value={section.brief}
                  />
                  <Input
                    className="w-full"
                    onChange={(event) => {
                      const sections = [...editing.sections];
                      sections[index] = { ...section, questions: event.target.value };
                      setEditing({ ...editing, sections });
                    }}
                    placeholder={t("template_questions_ph")}
                    value={section.questions}
                  />
                </div>
              ))}
            </div>
            <button
              className="flex h-9 w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-line text-[13px] text-ink-3 transition-colors hover:border-accent/50 hover:text-ink disabled:opacity-40"
              disabled={editing.sections.length >= 10}
              onClick={() => {
                setEditing({
                  ...editing,
                  sections: [...editing.sections, { title: "", brief: "", questions: "", optional: false }],
                });
              }}
              type="button"
            >
              <Plus aria-hidden="true" className="size-3.5" />
              {t("template_add_section")}
            </button>
            {error ? <p className="text-xs text-danger">{error}</p> : null}
          </>
        ) : null}
      </FormDialog>

      <ConfirmDialog
        cancelLabel={t("ai_delete_cancel")}
        confirmLabel={t("ai_delete_ok")}
        message={t("ai_delete_body", { label: deleting?.name ?? "" })}
        onCancel={() => setDeleting(null)}
        onConfirm={confirmDelete}
        open={deleting !== null}
        title={t("ai_delete_title")}
      />
    </div>
  );
}
