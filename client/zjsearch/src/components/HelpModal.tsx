// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Keyboard shortcuts help dialog (opened with "?"). */

import { Kbd } from "@hezhijie0327/zjdesign";
import { useDialogFocus } from "@hezhijie0327/zjdesign/hooks";
import { Lightbulb, X } from "lucide-react";
import { useEffect } from "react";
import { type Translate, useT } from "@/lib/i18n.ts";
import { ICON_BTN } from "@/lib/styles.ts";
import { useHotkeyHint } from "@/lib/useHotkeyHint.ts";

// the fullwidth question mark a CJK IME emits (hotkeys.ts accepts both
// forms; escaped here — display text outside i18n stays out of the
// audit-cjk source rule)
const QUESTION = "? / \uFF1F";

interface HelpColumn {
  title: string;
  rows: Array<[string, string]>;
}

function shortcutRows(layout: "default" | "vim", t: Translate): Array<[string, string]> {
  if (layout === "vim") {
    return [
      ["?", t("help_show_hide")],
      ["j", t("help_focus_next")],
      ["k", t("help_focus_prev")],
      ["n", t("help_page_next")],
      ["p", t("help_page_prev")],
      ["o ⏎", t("help_open")],
      ["v", t("help_open_new_tab")],
      ["y", t("help_yank")],
      ["i", t("help_focus_search")],
      ["Esc", t("help_esc")],
    ];
  }
  return [
    [QUESTION, t("help_show_hide")],
    ["↓", t("help_focus_next")],
    ["↑", t("help_focus_prev")],
    ["→", t("help_page_next")],
    ["←", t("help_page_prev")],
    ["o ⏎", t("help_open")],
    ["t", t("help_open_new_tab")],
    ["y", t("help_yank")],
    ["i /", t("help_focus_search")],
    ["Esc", t("help_esc")],
  ];
}

/** The AI surfaces' column (hero ask card, AI takeover, thread page): no
    results to walk, so the result keys give way to the ask box's own
    grammar — focus, and the composer's steer interrupt. */
function aiShortcutRows(layout: "default" | "vim", t: Translate): Array<[string, string]> {
  if (layout === "vim") {
    return [
      ["?", t("help_show_hide")],
      ["i", t("help_focus_ask")],
      ["Shift+Enter", t("help_ai_steer")],
      ["Esc", t("help_esc")],
    ];
  }
  return [
    [QUESTION, t("help_show_hide")],
    ["i /", t("help_focus_ask")],
    ["Shift+Enter", t("help_ai_steer")],
    ["Esc", t("help_esc")],
  ];
}

function operatorRows(t: Translate): Array<[string, string]> {
  return [
    ["site:", t("op_site")],
    ["filetype:", t("op_filetype")],
    ["before:/after:", t("op_dates")],
    ['"words"', t("op_exact")],
    ["+term", t("op_include")],
    ["-term", t("op_exclude")],
    ["intitle:", t("op_intitle")],
    ["inurl:", t("op_inurl")],
    ["intext:", t("op_intext")],
  ];
}

function bangRows(t: Translate): Array<[string, string]> {
  return [
    ["!bang", t("bang_all")],
    ["!wp", t("bang_engine")],
    [":fr", t("bang_lang")],
    ["!!bang", t("bang_external")],
    ["!!", t("bang_lucky")],
  ];
}

function widgetRows(t: Translate): Array<[string, string]> {
  return [
    ["uuid", t("widget_random")],
    ["avg 1 2 3", t("widget_stats")],
    ["1+2", t("widget_calc")],
    ["5m to cm", t("widget_unit")],
    ["5 usd to cny", t("widget_currency")],
    ["$AAPL", t("widget_stock")],
    ["time Berlin", t("widget_time")],
    ["ip", t("widget_ip")],
    ["user-agent", t("widget_ua")],
    ["md5 hello", t("widget_hash")],
    ["tor-check", t("widget_tor")],
  ];
}

export function HelpModal({
  ai = false,
  layout,
  closing = false,
  onClose,
}: {
  /** AI surface (hero ask card in AI mode / AI takeover / thread page):
      the shortcuts column swaps to the AI key set */
  ai?: boolean;
  layout: "default" | "vim";
  /** exit phase: the dialog is fading out and must stop interacting */
  closing?: boolean;
  onClose: () => void;
}) {
  const t = useT();
  // the dismissed homepage hint's re-show path lives here: the hint itself
  // teaches "?", so the recovery sits at the same door — the row shows only
  // while the hint is hidden and flips off the moment it restores
  const [hintHidden, setHintHidden] = useHotkeyHint();
  // active=false the moment closing starts: focus returns to the trigger
  // immediately instead of after the exit animation unmounts the dialog
  const dialogRef = useDialogFocus<HTMLDivElement>(!closing);

  useEffect(() => {
    if (closing) {
      return;
    }
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose, closing]);

  const columns: HelpColumn[] = [
    { title: t("help_shortcuts"), rows: ai ? aiShortcutRows(layout, t) : shortcutRows(layout, t) },
    { title: t("help_operators"), rows: operatorRows(t) },
    { title: t("help_bangs"), rows: bangRows(t) },
    { title: t("help_widgets"), rows: widgetRows(t) },
  ];

  return (
    <div
      aria-label={t("help_title")}
      aria-modal="true"
      className={`fixed inset-0 z-50 ${closing ? "animate-fade-out" : "animate-fade-in"}`}
      inert={closing || undefined}
      ref={dialogRef}
      role="dialog"
      tabIndex={-1}
    >
      <button
        aria-label={t("close")}
        className="absolute inset-0 cursor-default bg-[var(--scrim)]"
        onClick={onClose}
        type="button"
      />
      <div className="pointer-events-none absolute inset-0 grid place-items-center p-4">
        <div
          className={`pointer-events-auto max-h-[86dvh] w-full max-w-5xl overflow-auto rounded-2xl border border-line bg-surface p-6 shadow-pop lg:max-w-6xl ${
            closing ? "animate-fade-out" : "animate-fade-up"
          }`}
        >
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">{t("hotkeys")}</h2>
            <button aria-label={t("close")} className={ICON_BTN} data-dialog-close="" onClick={onClose} type="button">
              <X className="size-4.5" />
            </button>
          </div>
          <div className="grid gap-8 md:grid-cols-2 lg:grid-cols-4">
            {columns.map((column) => (
              <section key={column.title}>
                <h3 className="mb-2 border-b border-line pb-2 text-base font-semibold text-ink">{column.title}</h3>
                <dl className="space-y-2">
                  {column.rows.map(([keys, description]) => (
                    <div
                      className="grid grid-cols-[6rem_1fr] items-baseline gap-3 sm:grid-cols-[7.5rem_1fr]"
                      key={keys}
                    >
                      <dt className="text-right font-mono text-xs font-semibold text-accent">
                        <Kbd>{keys}</Kbd>
                      </dt>
                      <dd className="text-[13px] leading-relaxed text-ink-2">{description}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))}
          </div>
          {hintHidden ? (
            <div className="mt-6 flex justify-end border-t border-line pt-3">
              <button
                className="inline-flex items-center gap-1.5 text-[13px] text-accent transition-colors hover:text-ink"
                onClick={() => {
                  setHintHidden(false);
                }}
                type="button"
              >
                <Lightbulb aria-hidden="true" className="size-3.5" />
                {t("help_show_hint_again")}
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
