// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { cn, SEGMENT_TOUCH, SEGMENT_TOUCH_ACTIVE, SEGMENT_TOUCH_IDLE } from "@hezhijie0327/zjdesign/styles";
import { createElement, type KeyboardEvent, type ReactNode, useRef } from "react";
import { TABLIST } from "@/lib/styles.ts";

export interface TabStripItem<Id extends string> {
  id: Id;
  /** React key when ids repeat across sections (the info pages' locale
      duplicates); defaults to the id. */
  key?: string;
  label: ReactNode;
  icon?: ReactNode;
  /** The panel this tab controls (aria-controls). */
  controls: string;
}

/** The family segmented tab strip (the TABLIST + SEGMENT_TOUCH language):
    selection follows focus, with the ARIA tabs keyboard pattern — the
    active tab is the only tab stop, Arrow keys walk the strip and
    Home/End jump to the ends.  `idPrefix` names the tab buttons
    (`${idPrefix}-${id}`), matching the panel ids the pages assign. */
export function TabStrip<Id extends string>({
  active,
  ariaLabel,
  as = "div",
  className,
  idPrefix,
  items,
  onSelect,
}: {
  active: Id;
  ariaLabel?: string;
  as?: "div" | "nav";
  className?: string;
  idPrefix: string;
  items: readonly TabStripItem<Id>[];
  onSelect: (id: Id) => void;
}) {
  const refs = useRef(new Map<number, HTMLButtonElement>());

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const count = items.length;
    if (count === 0) {
      return;
    }
    let next: number;
    switch (event.key) {
      case "ArrowRight":
      case "ArrowDown":
        next = (index + 1) % count;
        break;
      case "ArrowLeft":
      case "ArrowUp":
        next = (index - 1 + count) % count;
        break;
      case "Home":
        next = 0;
        break;
      case "End":
        next = count - 1;
        break;
      default:
        return;
    }
    event.preventDefault();
    const target = items[next];
    if (!target) {
      return;
    }
    onSelect(target.id);
    refs.current.get(next)?.focus();
  };

  const buttons = items.map((item, index) => {
    const selected = item.id === active;
    return (
      <button
        aria-controls={item.controls}
        aria-selected={selected}
        className={`${SEGMENT_TOUCH} flex-1 whitespace-nowrap ${selected ? SEGMENT_TOUCH_ACTIVE : SEGMENT_TOUCH_IDLE}`}
        id={`${idPrefix}-${item.id}`}
        key={item.key ?? item.id}
        onClick={() => onSelect(item.id)}
        onKeyDown={(event) => onKeyDown(event, index)}
        ref={(node) => {
          if (node) {
            refs.current.set(index, node);
          } else {
            refs.current.delete(index);
          }
        }}
        role="tab"
        tabIndex={selected ? 0 : -1}
        type="button"
      >
        {item.icon}
        <span>{item.label}</span>
      </button>
    );
  });

  return createElement(as, { "aria-label": ariaLabel, className: cn(TABLIST, className), role: "tablist" }, buttons);
}
