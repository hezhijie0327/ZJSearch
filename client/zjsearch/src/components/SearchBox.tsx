// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { LexicalEditor } from "@hezhijie0327/zjdesign/editor";
import { useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { cn, DISABLED, ICON_BTN, MENU, MENU_ROW } from "@hezhijie0327/zjdesign/styles";
import { LoaderCircle, Search, SendHorizontal, X } from "lucide-react";
// SubmitEvent is React's own (the DOM global of the same name is shadowed):
// FormEvent is the deprecated React-19 placeholder
import {
  type KeyboardEvent,
  type KeyboardEventHandler,
  type ReactNode,
  type SubmitEvent,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { fetchJson } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useRouter } from "@/lib/router.tsx";
import { useSettings } from "@/lib/settings.ts";

interface Suggestion {
  text: string;
}

/** The accent-filled circular submit (36px, the search glyph; the AI
    ask variant swaps in the paper plane at 40px — distinct from
    the results page's back-to-top chip's ArrowUp) — one definition so the disabled treatment and
    hover stay identical everywhere. */
export function SubmitCircle({
  label,
  loading = false,
  send = false,
  large = false,
  disabled = false,
  onClick,
}: {
  label: string;
  loading?: boolean;
  /** paper plane (the AI "ask/submit" affordance) instead of the glass */
  send?: boolean;
  /** 40px hero size (the ask-card) — the default is the 36px control tier */
  large?: boolean;
  disabled?: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      aria-label={label}
      className={`grid shrink-0 place-items-center rounded-full bg-accent-strong text-accent-contrast transition-colors hover:bg-accent-strong-hover ${DISABLED} ${
        large ? "size-10" : "size-9"
      }`}
      disabled={disabled || loading}
      onClick={onClick}
      type={onClick ? "button" : "submit"}
    >
      {loading ? (
        <LoaderCircle aria-hidden="true" className="size-4.5 animate-spin-slow" />
      ) : send ? (
        <SendHorizontal aria-hidden="true" className="size-4.5" />
      ) : (
        <Search aria-hidden="true" className="size-4.5" />
      )}
    </button>
  );
}

async function fetchSuggestions(q: string, signal: AbortSignal): Promise<string[]> {
  // silent failure by design: suggestions are best-effort
  try {
    // absolute path: the box also renders on nested routes (info pages),
    // where a relative URL would resolve against the current directory
    const payload = await fetchJson<unknown>(`/autocompleter?q=${encodeURIComponent(q)}`, { signal });
    // server answers with [prefix, [suggestions], [], [], relevances] or a plain array
    if (Array.isArray(payload) && Array.isArray(payload[1])) {
      return (payload[1] as unknown[]).filter((item): item is string => typeof item === "string");
    }
    if (Array.isArray(payload)) {
      return payload.filter((item): item is string => typeof item === "string");
    }
  } catch {
    /* aborted or failed - keep previous suggestions */
  }
  return [];
}

export function SearchBox({
  initialQuery,
  query: controlledQuery,
  onQueryChange,
  variant = "compact",
  onSubmitQuery,
  placeholder,
  disableAutocomplete = false,
  sendKey = "enter-send",
  plain = false,
  compact = false,
  trailing = null,
}: {
  initialQuery: string;
  /** Optional controlled mode (used on the index page). */
  query?: string;
  onQueryChange?: (q: string) => void;
  /** bare: no pill chrome and no submit circle -- for compositions that
      wrap the box in their own card and submit externally (morphic card) */
  variant?: "compact" | "bare";
  onSubmitQuery: (q: string) => void;
  /** override the input's placeholder (the AI hero asks instead of searches) */
  placeholder?: string;
  /** disable the suggestion dropdown entirely (the AI hero asks questions,
      not keyword queries -- suggestions do not apply there) */
  disableAutocomplete?: boolean;
  /** which key commits (Enter sends by default; shift-enter-send mirrors) —
      the plain-keyboard path follows the SendButton picker's choice */
  sendKey?: SendKeyBehavior;
  /** the classic search shape (bare variant): a single-line native input —
      no toolbar, no markdown lifting, no line breaks. The AI ask keeps the
      Lexical composer (toolbar + realtime markdown). */
  plain?: boolean;
  /** the results-column tier: a one-line input row. The hero's plain input
      matches the editor's line height instead, so the [classic|AI] flip
      moves only the toolbar, not the whole card. */
  compact?: boolean;
  /** a host control replacing the pill's submit circle (the results app
      bar puts its [classic|AI] mode button here — Enter submits).  The
      default is the accent search circle. */
  trailing?: ReactNode;
}) {
  const t = useT();
  const { loading } = useRouter();
  const settings = useSettings();
  const listboxId = useId();
  const [innerQuery, setInnerQuery] = useState(initialQuery);
  const query = controlledQuery ?? innerQuery;
  /** the text the user actually typed — the autocomplete baseline and the
      restore point when arrow-key navigation wraps back past the list */
  const [typed, setTyped] = useState(initialQuery);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  // the Lexical ask surface's one-shot suffix selection: characters from
  // this offset to the end are selected after the editor re-imports the
  // navigated suggestion (the Google contract — continued typing replaces
  // the suggestion tail). Consumed by the import (onImported clears it).
  const [tailSelect, setTailSelect] = useState<number | null>(null);
  // the bare ask pane renders a textarea or the Lexical surface, the
  // compact header keeps the single-line input — one ref type for
  // blur/selection on any of them, wired through a callback ref (a union
  // RefObject fits none of the element types)
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement | HTMLDivElement | null>(null);
  const setInputRef = (el: HTMLInputElement | HTMLTextAreaElement | HTMLDivElement | null) => {
    inputRef.current = el;
  };
  const boxRef = useRef<HTMLDivElement>(null);

  const setQuery = (value: string) => {
    setInnerQuery(value);
    onQueryChange?.(value);
  };

  // keep the input in sync with server-provided queries (back/forward)
  useEffect(() => {
    setInnerQuery(initialQuery);
    setTyped(initialQuery);
  }, [initialQuery]);

  // debounced autocompleter — keyed on the TYPED text: arrow-key navigation
  // rewrites the input with suggestion texts and must not re-fetch
  useEffect(() => {
    if (!settings.autocomplete || disableAutocomplete) {
      // the gate flipping mid-typing (the hero's [classic|AI] switch) must
      // not leave a stale dropdown hanging under the input
      setSuggestions([]);
      setOpen(false);
      return;
    }
    const trimmed = typed.trim();
    if (trimmed.length < (settings.autocomplete_min || 2)) {
      setSuggestions([]);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void fetchSuggestions(trimmed, controller.signal)
        .then((items) => {
          setSuggestions(items.map((text) => ({ text })));
          setActive(-1);
        })
        .catch(() => {
          /* aborted or failed - keep previous suggestions */
        });
    }, 300);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [typed, settings.autocomplete, settings.autocomplete_min, disableAutocomplete]);

  // close the dropdown on outside clicks
  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      if (!boxRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, []);

  const submit = (value: string) => {
    const trimmed = value.trim();
    setOpen(false);
    inputRef.current?.blur();
    if (trimmed) {
      onSubmitQuery(trimmed);
    }
  };

  const onSubmit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    submit(query);
  };

  /** select the completion part of a navigated-to suggestion (Google
      behaviour): the typed prefix stays free, continued typing replaces the
      selected suffix; restoring the typed text puts the caret at the end */
  const selectCompletion = (text: string) => {
    requestAnimationFrame(() => {
      const el = inputRef.current;
      // the Lexical ask surface paints its own selection — no range to set
      const area = el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement ? el : null;
      if (area && document.activeElement === area) {
        area.setSelectionRange(typed.length, text.length);
      }
    });
  };

  /** ArrowDown/Up walk suggestions.length + 1 slots: the +1 slot is the
      typed query itself, so navigating past the ends lands back on what
      the user typed (Google behaviour). */
  const navigateSelection = (delta: 1 | -1) => {
    const count = suggestions.length + 1;
    if (count <= 1) {
      return;
    }
    const slot = (((active + delta) % count) + count) % count;
    if (slot === suggestions.length) {
      setActive(-1);
      setQuery(typed);
      setTailSelect(null);
      selectCompletion(typed);
      return;
    }
    const suggestion = suggestions[slot];
    if (!suggestion) {
      return;
    }
    setActive(slot);
    setQuery(suggestion.text);
    setTailSelect(Math.max(0, suggestion.text.length - typed.length));
    selectCompletion(suggestion.text);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    // IME composition (e.g. pinyin candidates) owns Enter and the arrows —
    // handling them here would submit mid-composition or break candidate
    // navigation
    if (event.nativeEvent.isComposing) {
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      navigateSelection(1);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      navigateSelection(-1);
      return;
    }
    if (!open || suggestions.length === 0) {
      return;
    }
    if (event.key === "Escape") {
      // restore the typed query first (a selection rewrites the input)
      if (active >= 0) {
        setActive(-1);
        setQuery(typed);
      }
      setOpen(false);
      return;
    }
  };

  const showDropdown = open && suggestions.length > 0;
  /** the navigated suggestion for the aria activedescendant + Enter adoption;
      the old ghost mirror (transparent-text overlay) is gone with the
      textarea pane — the realtime editor shows the suggestion directly. */
  const activeSuggestion = open && active >= 0 ? suggestions[active] : undefined;
  // the list stays mounted through its fade-out window; render the last
  // non-empty suggestion set so a mid-exit fetch clearing `suggestions`
  // cannot collapse the fading panel into an empty bordered box
  const { render: renderSuggest, closing: suggestClosing } = useExitPresence(showDropdown);
  const lastSuggestions = useRef(suggestions);
  if (suggestions.length > 0) {
    lastSuggestions.current = suggestions;
  }
  const exitSuggestions = lastSuggestions.current;

  return (
    // the bare (ask-card) root deliberately stays static: its suggestion
    // panel then anchors to the wrapping card (the nearest positioned
    // ancestor) and hangs off the card's bottom edge at the card's full
    // width, instead of floating inset over the card's action row
    <div className={variant === "bare" ? "w-full" : "relative w-full"} ref={boxRef}>
      <form
        className={
          variant === "bare"
            ? // grows with the ask pane; the row height follows the shape:
              // the hero's plain input holds the EDITOR's line height
              // (min-h-[3.25rem]) so the [classic|AI] flip moves only the
              // toolbar, not the whole card; the compact tier (results
              // column) keeps the one-line row.  The toolbar floats the
              // clear button over the editor's first line; the centered
              // plain row centers it with the input.
              `relative flex w-full gap-1 ${
                plain ? (compact ? "min-h-9 items-center" : "min-h-[3.25rem] items-center") : "min-h-9 items-start"
              }`
            : // the app-bar pill speaks the ask-card's focus language (the
              // accent border + soft ring), so the results header and the
              // hero read as one family.  With a trailing inset control the
              // right padding narrows to 4px so its arc shares the
              // capsule's center (the inset well is 40px: 4px margins all
              // around) — the edges ALIGN.
              `flex h-12 w-full items-center gap-1 rounded-full border border-line bg-surface ps-5 ${
                trailing ? "pe-1" : "pe-2"
              } shadow-card transition-all focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/30`
        }
        onSubmit={onSubmit}
        role="search"
      >
        <div className="relative min-w-0 flex-1">
          {variant === "bare" && !plain ? (
            /* the AI hero ask: the package realtime editor — markdown lifts
               in place as it is typed, no preview flip.  The editor's own
               chrome is stripped (transparent ground, no border): the AI
               input must read exactly like the classic one-line field on
               the ask-card's glass.  The toolbar rides on
               top so the markdown affordances are discoverable (B/I/S, the
               lists, the source toggle). The combobox aria and the ref ride
               the contenteditable via the passthrough props; the combobox
               keys (arrows/Escape/committing Enter) are captured BEFORE
               Lexical sees them — its own listeners would move the caret
               and split paragraphs under the open dropdown. */
            <LexicalEditor
              className="min-w-0 flex-1 rounded-none border-transparent bg-transparent shadow-none focus-within:border-transparent"
              editableProps={{
                "aria-activedescendant": active >= 0 && suggestions[active] ? `${listboxId}-${active}` : undefined,
                "aria-autocomplete": "list",
                "aria-controls": showDropdown ? listboxId : undefined,
                "aria-expanded": showDropdown ? true : undefined,
                autoCapitalize: "none",
                dir: "auto",
                role: "combobox",
                spellCheck: false,
              }}
              editableRef={setInputRef}
              label={t("search")}
              maxHeight="12rem"
              onChange={(value) => {
                // the programmatic import (autocomplete navigation) echoes
                // back through the OnChangePlugin with the SAME markdown —
                // treating it as fresh typing would clear the suggestion
                // selection it just set (the dead-arrows bug)
                if (value === query) {
                  return;
                }
                setQuery(value);
                setTyped(value);
                setTailSelect(null);
                setActive(-1); // fresh typing clears the suggestion selection
                setOpen(true);
              }}
              onImported={() => {
                setTailSelect(null);
              }}
              onKeyDownCapture={(event) => {
                if (event.nativeEvent.isComposing) {
                  return;
                }
                if ((event.key === "ArrowDown" || event.key === "ArrowUp") && open && suggestions.length > 0) {
                  event.preventDefault();
                  event.stopPropagation();
                  navigateSelection(event.key === "ArrowDown" ? 1 : -1);
                  return;
                }
                if (event.key === "Escape" && open) {
                  // restore the typed query first (a selection rewrites the
                  // input), then fold — Lexical never sees the key
                  event.preventDefault();
                  event.stopPropagation();
                  if (active >= 0) {
                    setActive(-1);
                    setQuery(typed);
                    setTailSelect(null);
                  }
                  setOpen(false);
                  return;
                }
                if (event.key !== "Enter") {
                  return;
                }
                const sends = sendKey === "shift-enter-send" ? event.shiftKey : !event.shiftKey;
                if (!sends) {
                  return;
                }
                // capture phase + stopPropagation: Lexical never sees the
                // committing Enter, so its paragraph split cannot fire and
                // no stray newline flashes before the send
                event.preventDefault();
                event.stopPropagation();
                if (open && active >= 0 && suggestions[active]) {
                  const selected = suggestions[active];
                  setQuery(selected.text);
                  setTailSelect(null);
                  submit(selected.text);
                } else {
                  setOpen(false);
                  submit(query);
                }
              }}
              placeholder={placeholder ?? t("search_placeholder")}
              selectTailFrom={tailSelect}
              value={query}
            />
          ) : (
            <input
              aria-activedescendant={active >= 0 && suggestions[active] ? `${listboxId}-${active}` : undefined}
              aria-autocomplete="list"
              aria-controls={showDropdown ? listboxId : undefined}
              aria-expanded={showDropdown}
              aria-label={t("search")}
              autoCapitalize="none"
              autoComplete="off"
              className={`relative w-full bg-transparent text-base outline-none placeholder:text-ink-3 ${
                activeSuggestion
                  ? // a non-extending suggestion owns the visual: the global
                    // accent ::selection must not paint over it
                    "selection:bg-transparent"
                  : // plain typed text: Ctrl+A shows the site-wide accent selection
                    "selection:bg-accent/30"
              }`}
              data-zjs-search-input=""
              dir="auto"
              name="q"
              onChange={(event) => {
                const value = event.target.value;
                setQuery(value);
                setTyped(value);
                setActive(-1); // fresh typing clears the suggestion selection
                setOpen(true);
              }}
              onFocus={() => setOpen(true)}
              onKeyDown={onKeyDown as unknown as KeyboardEventHandler<HTMLInputElement>}
              placeholder={placeholder ?? t("search_placeholder")}
              ref={setInputRef}
              role="combobox"
              spellCheck={false}
              type="text"
              value={query}
            />
          )}
        </div>
        {query ? (
          <button
            aria-label={t("clear")}
            className={`${ICON_BTN} ${variant === "bare" ? "mt-1 shrink-0" : ""}`}
            onClick={() => {
              // full reset: typed is the autocomplete baseline — leaving it
              // set keeps the stale dropdown open over an empty input and
              // lets Escape "restore" text the user just deleted
              setQuery("");
              setTyped("");
              setSuggestions([]);
              setActive(-1);
              inputRef.current?.focus();
            }}
            type="button"
          >
            <X className="size-4.5" />
          </button>
        ) : null}
        {variant !== "bare"
          ? // a host-provided trailing control REPLACES the submit circle —
            // the results pill puts its [classic|AI] mode button here and
            // submits with Enter
            (trailing ?? <SubmitCircle label={t("search")} loading={loading} />)
          : null}
      </form>

      {renderSuggest && exitSuggestions.length > 0 ? (
        <ul
          aria-label={t("search_suggestions")}
          className={cn(
            "absolute inset-x-0 top-full z-30 mt-2 max-h-80 overflow-auto",
            MENU,
            suggestClosing ? "pointer-events-none animate-fade-out" : "animate-fade-in",
          )}
          id={listboxId}
          inert={suggestClosing || undefined}
          role="listbox"
        >
          {exitSuggestions.map((suggestion, index) => (
            <li key={suggestion.text}>
              {/* option role on the button: role=option must not nest
                  interactive descendants (activedescendant targets this id) */}
              <button
                aria-selected={index === active}
                className={cn(MENU_ROW, "gap-2.5", index === active && "bg-surface-2")}
                id={`${listboxId}-${index}`}
                onMouseDown={(event) => {
                  // prevent blur before submit
                  event.preventDefault();
                  setQuery(suggestion.text);
                  submit(suggestion.text);
                }}
                onMouseEnter={() => {
                  setActive(index);
                }}
                role="option"
                type="button"
              >
                <Search className="size-3.5 shrink-0 text-ink-3" />
                <span className="truncate" dir="auto">
                  {suggestion.text}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
