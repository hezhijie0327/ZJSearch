// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { EmptyState, Field, FormDialog, Input, SectionLabel, SettingsCard } from "@hezhijie0327/zjdesign";
import {
  CHIP_OUTLINE,
  CHIP_OUTLINE_ACTIVE,
  CHIP_OUTLINE_IDLE,
  SEGMENT_TOUCH_ACTIVE,
  SEGMENT_TOUCH_IDLE,
  SEGMENT_TOUCH_SM,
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
import { KNOWLEDGE_KIND_ICONS } from "@/features/knowledge/rowParts.tsx";
import { useT } from "@/lib/i18n/instance.ts";
import { deleteTemplate, listTemplates, saveTemplate } from "@/lib/kb/templates.ts";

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
  const [editing, setEditing] = useState<EditingTemplate | null>(null);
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
      .catch(() => {
        if (!cancelled) {
          // a failed read is a REAL error face, never a forever skeleton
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
  const remove = (id: string) => {
    void deleteTemplate(id).then(refresh);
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
    void saveTemplate(persisted).then(() => {
      setEditing(null);
      refresh();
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
    <div className="space-y-6 animate-fade-in">
      <SettingsCard>
        {/* the ONE band language: a "templates · N" label band with the
            action at its right edge -- same anatomy as the memory tab's
            band */}
        <SectionLabel
          actions={
            <button className={`${CHIP_OUTLINE} ${CHIP_OUTLINE_IDLE} ms-auto`} onClick={startNew} type="button">
              <Plus aria-hidden="true" className="size-3.5" />
              {t("template_new")}
            </button>
          }
          label={`${t("knowledge_tab_templates")} · ${shown.length}`}
        />
        {!loading && templates.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5 px-5 pt-4 sm:px-6">
            {filters.map((filter) => {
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
            })}
          </div>
        ) : null}
        {loading ? (
          // the drawer's own boot ghost (BootRowsCard), not a lone spinner
          <BootRowsCard rows={3} />
        ) : loadFailed ? (
          // a failed read is a REAL error face, never a forever skeleton
          <EmptyState
            className="py-4"
            icon={<TriangleAlert />}
            line={t("save_failed")}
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
          shown.map((template) => {
            const ShapeIcon = TEMPLATE_SHAPE_ICONS[template.shape ?? "report"];
            return (
              <div
                className="group flex items-center gap-3 px-5 py-5 transition-colors hover:bg-surface-2/40 sm:px-6"
                key={template.id}
              >
                <button
                  className="min-w-0 flex-1 text-start"
                  onClick={() => {
                    startEdit(template);
                  }}
                  type="button"
                >
                  <span className="flex items-baseline gap-2">
                    <span
                      className="shrink-0 self-center text-ink-3"
                      title={template.shape === "deck" ? t("format_deck") : t("format_report")}
                    >
                      <ShapeIcon aria-hidden="true" className="size-3.5" />
                    </span>
                    <span className="line-clamp-1 font-serif text-base font-semibold leading-snug text-ink">
                      {template.name}
                    </span>
                    <span className="shrink-0 text-xs text-ink-3">
                      {template.sections.length} {t("knowledge_tab_sections")}
                    </span>
                  </span>
                  <span className="mt-1 flex items-center gap-2 text-xs text-ink-3">
                    <span className="min-w-0 flex-1 truncate">
                      {template.sections.map((section) => section.title).join(" / ")}
                    </span>
                  </span>
                </button>
                <div className="flex shrink-0 items-center gap-0.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
                  <button
                    aria-label={t("template_edit")}
                    className="grid size-7 place-items-center rounded-full text-ink-3 transition-colors hover:bg-surface-2 hover:text-ink"
                    onClick={() => {
                      startEdit(template);
                    }}
                    title={t("template_edit")}
                    type="button"
                  >
                    <Pencil aria-hidden="true" className="size-3.5" />
                  </button>
                  <button
                    aria-label={t("knowledge_menu_delete")}
                    className="grid size-7 place-items-center rounded-full text-ink-3 transition-colors hover:bg-surface-2 hover:text-danger"
                    onClick={() => {
                      remove(template.id);
                    }}
                    title={t("knowledge_menu_delete")}
                    type="button"
                  >
                    <Trash2 aria-hidden="true" className="size-3.5" />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </SettingsCard>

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
              <div
                aria-label={t("template_shape")}
                className="flex items-center gap-1 rounded-xl border border-line p-1"
                role="radiogroup"
              >
                {(["report", "deck"] as const).map((shape) => {
                  const active = editing.shape === shape;
                  const Icon = TEMPLATE_SHAPE_ICONS[shape];
                  return (
                    <button
                      aria-checked={active}
                      className={`flex items-center gap-1.5 ${SEGMENT_TOUCH_SM} ${active ? SEGMENT_TOUCH_ACTIVE : SEGMENT_TOUCH_IDLE}`}
                      key={shape}
                      onClick={() => {
                        setEditing({ ...editing, shape });
                      }}
                      role="radio"
                      type="button"
                    >
                      <Icon aria-hidden="true" className="size-3.5" />
                      {shape === "report" ? t("format_report") : t("format_deck")}
                    </button>
                  );
                })}
              </div>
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
    </div>
  );
}
