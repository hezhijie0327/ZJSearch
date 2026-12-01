// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Custom dropdown menu (no native <select>): Kagi-style panel with a check
 * mark on the active option, full keyboard navigation and outside-click
 * dismissal.
 */

import { useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { Check, ChevronDown } from "lucide-react";
import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { SCROLLBAR_NONE } from "@/lib/styles.ts";

export interface DropdownOption {
  value: string;
  label: string;
  /** optional icon rendered before the label in the menu */
  icon?: ReactNode;
  /** optional muted second line under the label in the menu (the tier
      identity under the tier name) -- rows with a hint grow taller */
  hint?: string;
}

export function Dropdown({
  value,
  options,
  onChange,
  ariaLabel,
  align = "start",
  variant = "bare",
  icon,
  triggerLabel,
  triggerClassName,
  multiple = false,
  isSelected,
  underline = false,
}: {
  value: string;
  options: DropdownOption[];
  onChange: (value: string) => void;
  ariaLabel?: string;
  /** which edge of the trigger the menu aligns to */
  align?: "start" | "end";
  /** bare: light text trigger (search filters); boxed: bordered control
      (preferences); chip: the 13px pill chip (chip-row toolbars) */
  variant?: "bare" | "boxed" | "chip";
  /** show this text on the trigger instead of the selected option label */
  triggerLabel?: string;
  /** extra classes for the trigger (active state styling etc.) */
  triggerClassName?: string;
  /** multi-select menu: picking toggles the option and keeps the menu open;
      option checks come from `isSelected` instead of `value` */
  multiple?: boolean;
  /** bare trigger only: render the tab-style active underline */
  underline?: boolean;
  isSelected?: (value: string) => boolean;
  /** optional icon shown before the label in the trigger; defaults to the
      selected option's icon */
  icon?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const rootRef = useRef<HTMLDivElement>(null);
  const current = options.find((option) => option.value === value);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLUListElement>(null);
  const [menuStyle, setMenuStyle] = useState<CSSProperties | null>(null);
  // the menu stays mounted through its fade-out window after a dismissal
  const { render: renderMenu, closing: menuClosing } = useExitPresence(open);

  // close on outside clicks (the portaled menu counts as inside)
  useEffect(() => {
    if (!open) {
      return;
    }
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!rootRef.current?.contains(target) && !menuRef.current?.contains(target)) {
        setOpen(false);
      }
    };
    // a fixed-position menu cannot follow its trigger — close on scroll/resize,
    // but let the menu itself scroll (touch users browsing long menus)
    const onMove = (event: Event) => {
      if (menuRef.current?.contains(event.target as Node)) {
        return;
      }
      setOpen(false);
    };
    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("scroll", onMove, true);
    window.addEventListener("resize", onMove);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("scroll", onMove, true);
      window.removeEventListener("resize", onMove);
    };
  }, [open]);

  const openMenu = () => {
    setActive(options.findIndex((option) => option.value === value));
    // the menu renders in a portal (fixed positioning) so overflow-x-auto
    // ancestors — the tab and filter rows — cannot clip it.  The position
    // is clamped so the menu never overflows the viewport (triggers near
    // the right edge would otherwise push it off-screen) — and it OPENS
    // UPWARD when there is no room below: a bottom-pinned trigger (the AI
    // follow-up pill) would otherwise push every option off-screen.
    const rect = triggerRef.current?.getBoundingClientRect();
    if (rect) {
      const margin = 8;
      const minWidth = Math.max(rect.width, 176);
      const maxLeft = window.innerWidth - minWidth - margin;
      const left = Math.max(margin, Math.min(rect.left, maxLeft));
      // ~36px per plain option row (py-2 + 13px text), ~54px when the
      // option carries a hint's second line, + py-1.5 padding, capped
      // by the panel's own max-h-80
      const menuHeight = Math.min(options.reduce((height, option) => height + (option.hint ? 54 : 36), 0) + 12, 320);
      const roomBelow = window.innerHeight - margin - rect.bottom;
      const openUp = roomBelow < menuHeight + 6;
      const style: CSSProperties = {
        position: "fixed",
        minWidth,
        maxWidth: window.innerWidth - margin * 2,
      };
      if (openUp) {
        style.bottom = window.innerHeight - rect.top + 6;
        style.maxHeight = Math.max(120, Math.min(320, rect.top - margin - 6));
      } else {
        style.top = rect.bottom + 6;
        style.maxHeight = Math.max(120, Math.min(320, roomBelow - 6));
      }
      if (align === "end") {
        style.right = Math.max(margin, window.innerWidth - rect.right);
      } else {
        style.left = left;
      }
      setMenuStyle(style);
    }
    setOpen(true);
  };

  // the highlighted row must stay inside a capped (scrolling) menu: arrow-key
  // navigation past the visible window would otherwise highlight rows the
  // user cannot see.  Instant nearest-block scroll — motion doctrine bans
  // smooth scrolling in theme code.
  useEffect(() => {
    const menu = menuRef.current;
    if (!open || !menu || active < 0) {
      return;
    }
    (menu.children[active] as HTMLElement | undefined)?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const pick = (index: number) => {
    const option = options[index];
    if (option) {
      onChange(option.value);
    }
    if (!multiple) {
      setOpen(false);
    }
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (!open) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openMenu();
      }
      return;
    }
    switch (event.key) {
      case "Escape": {
        setOpen(false);
        break;
      }
      case "ArrowDown": {
        event.preventDefault();
        setActive((prev) => (prev + 1) % options.length);
        break;
      }
      case "ArrowUp": {
        event.preventDefault();
        setActive((prev) => (prev <= 0 ? options.length - 1 : prev - 1));
        break;
      }
      case "Enter": {
        event.preventDefault();
        if (active >= 0) {
          pick(active);
        }
        break;
      }
    }
  };

  // the chip-row toolbar trigger: the 13px pill chip (the design contract's
  // chip language) -- shape stays put while open, only the colors raise
  const chipTrigger =
    "relative flex items-center gap-1 rounded-full border border-line px-3 py-1.5 text-[13px] text-ink-3 transition-colors " +
    (open ? "bg-surface-2 text-ink" : (triggerClassName ?? "hover:bg-surface-2 hover:text-ink"));

  return (
    <div className="relative" ref={rootRef}>
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={ariaLabel}
        className={
          variant === "chip"
            ? chipTrigger
            : variant === "bare"
              ? `relative flex items-center gap-1.5 rounded-lg px-4 py-2 text-[13px] transition-colors ${
                  open
                    ? "bg-surface-2 text-ink"
                    : (triggerClassName ?? "text-ink-2 hover:bg-surface-2/70 hover:text-ink")
                }`
              : `flex h-9 w-full cursor-pointer items-center justify-between gap-2 rounded-xl border px-3 text-[13px] transition-colors ${
                  open ? "border-ink-3" : "border-line hover:border-ink-3"
                } bg-surface text-ink ${triggerClassName ?? ""}`
        }
        onClick={() => {
          if (open) {
            setOpen(false);
          } else {
            openMenu();
          }
        }}
        onKeyDown={onKeyDown}
        ref={triggerRef}
        type="button"
      >
        {icon ?? (current?.icon ? <span className="shrink-0 text-ink-3">{current.icon}</span> : null)}
        <span className="truncate">{triggerLabel ?? current?.label ?? value}</span>
        {underline ? (
          <span aria-hidden="true" className="absolute inset-x-4 -bottom-0.5 h-0.5 rounded-full bg-accent-strong" />
        ) : null}
        <ChevronDown
          aria-hidden="true"
          className={`size-3.5 shrink-0 opacity-70 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>

      {renderMenu && menuStyle
        ? createPortal(
            <ul
              aria-label={ariaLabel}
              className={`fixed z-50 max-h-80 ${SCROLLBAR_NONE} overflow-auto rounded-2xl border border-line bg-surface py-1.5 shadow-pop ${
                menuClosing ? "pointer-events-none animate-fade-out" : "animate-fade-in"
              }`}
              inert={menuClosing || undefined}
              ref={menuRef}
              role="listbox"
              style={menuStyle}
            >
              {options.map((option, index) => {
                const selected = multiple ? (isSelected?.(option.value) ?? false) : option.value === value;
                return (
                  <li key={option.value}>
                    {/* the option role sits on the button itself: role=option
                        must not nest interactive descendants */}
                    <button
                      aria-selected={selected}
                      className={`flex w-full items-center justify-between gap-4 px-4 py-2 text-left text-[13px] ${
                        index === active ? "bg-surface-2" : ""
                      }`}
                      onClick={() => {
                        pick(index);
                      }}
                      onMouseEnter={() => {
                        setActive(index);
                      }}
                      role="option"
                      type="button"
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        {option.icon ? <span className="shrink-0 text-ink-3">{option.icon}</span> : null}
                        <span className="min-w-0">
                          <span className={`block truncate ${selected ? "font-medium text-ink" : "text-ink-2"}`}>
                            {option.label}
                          </span>
                          {option.hint ? (
                            <span className="block truncate text-xs text-ink-3">{option.hint}</span>
                          ) : null}
                        </span>
                      </span>
                      {selected ? <Check className="size-4 shrink-0 text-accent" /> : null}
                    </button>
                  </li>
                );
              })}
            </ul>,
            document.body,
          )
        : null}
    </div>
  );
}
