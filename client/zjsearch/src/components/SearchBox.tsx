// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { TipTapEditor } from "@hezhijie0327/zjdesign/editor";
import { useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { cn, DISABLED, ICON_BTN, MENU, MENU_ROW } from "@hezhijie0327/zjdesign/styles";
import { LoaderCircle, Search, SendHorizontal, X } from "lucide-react";
// SubmitEvent is React's own (the DOM global of the same name is shadowed):
// FormEvent is the deprecated React-19 placeholder
import { type KeyboardEvent, type ReactNode, type SubmitEvent, useEffect, useId, useRef, useState } from "react";
import { fetchJson } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useRouter } from "@/lib/router.tsx";
import { useSettings } from "@/lib/settings.ts";

interface Suggestion {
  /** the query inserted on pick (the row's own suggestion text) */
  text: string;
  /** the entity's display name (/zjsearch/suggest rich row) */
  title?: string;
  /** the entity's kind — the row's muted second line */
  subtitle?: string;
  /** the already-proxied thumbnail URL (/image_proxy?…) */
  img?: string;
}

/** The /zjsearch/suggest payload (the theme's rich autocomplete): the
    server answers {"q", "items"} with the merged, BM25-ranked rows. */
function parseSuggestions(payload: unknown): Suggestion[] {
  const items = payload && typeof payload === "object" ? (payload as { items?: unknown }).items : null;
  if (!Array.isArray(items)) {
    return [];
  }
  const suggestions: Suggestion[] = [];
  for (const item of items) {
    if (!item || typeof item !== "object") {
      continue;
    }
    const record = item as Record<string, unknown>;
    const text = typeof record.text === "string" ? record.text : "";
    if (!text) {
      continue;
    }
    const suggestion: Suggestion = { text };
    if (typeof record.title === "string") {
      suggestion.title = record.title;
    }
    if (typeof record.subtitle === "string") {
      suggestion.subtitle = record.subtitle;
    }
    if (typeof record.img === "string") {
      suggestion.img = record.img;
    }
    suggestions.push(suggestion);
  }
  return suggestions;
}

/** The stock /autocompleter shape (the fallback): [prefix, [suggestions],
    [], [], relevances] or the bare suggestions array. */
function parseClassicSuggestions(payload: unknown): Suggestion[] {
  if (!Array.isArray(payload)) {
    return [];
  }
  const items = Array.isArray(payload[1]) ? (payload[1] as unknown[]) : payload;
  return items.filter((item): item is string => typeof item === "string").map((text) => ({ text }));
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

async function fetchSuggestions(q: string, signal: AbortSignal): Promise<Suggestion[]> {
  // silent failure by design: suggestions are best-effort.  The theme's
  // own endpoint answers rich rows (entity title/subtitle + proxied
  // thumbnail); a server without it (old python, a partial deploy) falls
  // back to the stock autocompleter so the box never goes silent.
  const query = encodeURIComponent(q);
  try {
    // absolute paths: the box also renders on nested routes (info pages),
    // where a relative URL would resolve against the current directory
    return parseSuggestions(await fetchJson<unknown>(`/zjsearch/suggest?q=${query}`, { signal }));
  } catch {
    /* aborted or failed - try the classic endpoint */
  }
  try {
    return parseClassicSuggestions(await fetchJson<unknown>(`/autocompleter?q=${query}`, { signal }));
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
  /** a host control replacing the pill's submit circle (the results pill
      puts its [classic|AI] mode button here — Enter submits).  The default
      is the accent search circle. */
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
  // the keyboard-navigated candidate rides as the GHOST: the typed text
  // stays put and the suggestion's remainder renders dimmed after the caret
  // (the Google contract — the TipTap decoration owns the ghost, it never
  // enters the document). Null = no ghost. Cleared by typing, Escape, and
  // the fold. */}
  const [ghost, setGhost] = useState<string | null>(null);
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
    // the theme's own floor (zjsearch.suggestions.min, default 0): the
    // stock autocomplete_min does not gate this endpoint
    if (!trimmed || trimmed.length < settings.suggest_min) {
      setSuggestions([]);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void fetchSuggestions(trimmed, controller.signal)
        .then((items) => {
          setSuggestions(items);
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
  }, [typed, settings.autocomplete, settings.suggest_min, disableAutocomplete]);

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

  /** Keep the keyboard-walked row inside the capped listbox's view. INSTANT
      scrollTop math — native smooth scrolling is the silently-dropped
      primitive (lib/motion.ts), and the hover lane must never scroll, so
      this lives on the keyboard path only. */
  const revealActive = (slot: number) => {
    const list = document.getElementById(listboxId);
    const row = document.getElementById(`${listboxId}-${slot}`);
    if (!list || !row) {
      return;
    }
    const listBox = list.getBoundingClientRect();
    const rowBox = row.getBoundingClientRect();
    if (rowBox.top < listBox.top) {
      list.scrollTop += rowBox.top - listBox.top;
    } else if (rowBox.bottom > listBox.bottom) {
      list.scrollTop += rowBox.bottom - listBox.bottom;
    }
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
      // wrapped past the ends: back to what the user typed — the ghost folds
      setActive(-1);
      setGhost(null);
      return;
    }
    const suggestion = suggestions[slot];
    if (!suggestion) {
      return;
    }
    setActive(slot);
    const rem = suggestion.text.slice(typed.length);
    // the input text stays put; the remainder rides the ghost decoration
    setGhost(rem || null);
    revealActive(slot);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    // IME composition (e.g. pinyin candidates) owns Enter and the arrows —
    // handling them here would submit mid-composition or break candidate
    // navigation
    if (event.nativeEvent.isComposing) {
      return;
    }
    if (event.key === "ArrowDown" && suggestions.length > 0) {
      // preventDefault only when the walk really runs: an unconditional one
      // poisons the native event (defaultPrevented) and ProseMirror's
      // eventBelongsToView then drops it — the editor's own key handlers
      // (the slash menu's arrows) would never fire
      event.preventDefault();
      navigateSelection(1);
      return;
    }
    if (event.key === "ArrowUp" && suggestions.length > 0) {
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
        setGhost(null);
      }
      setOpen(false);
      return;
    }
  };

  const showDropdown = open && suggestions.length > 0;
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
              `flex h-12 w-full items-center gap-1 rounded-full border border-line bg-surface ps-4 ${
                trailing ? "pe-1" : "pe-2"
              } shadow-card transition-all focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/30`
        }
        onSubmit={onSubmit}
        role="search"
      >
        <div className="relative min-w-0 flex-1">
          {/* THE unified input surface — every variant rides the same
              TipTap engine: the AI ask (bare, markdown, toolbar, the
              selection bubble), the classic hero (bare, single-line) and
              the results navbar pill (compact, single-line). The
              autocomplete layer wraps it: the suggestion fetch keyed on the
              typed baseline, the dropdown below, and the combobox keys
              (arrows/Escape/committing Enter) captured BEFORE TipTap sees
              them — its own listeners would move the caret and split
              paragraphs under the open dropdown. */}
          <TipTapEditor
            className={
              variant === "bare"
                ? "min-w-0 flex-1 rounded-none border-transparent bg-transparent shadow-none focus-within:border-transparent"
                : "rounded-none border-transparent bg-transparent shadow-none"
            }
            /* the bare ask faces share the p-3 surface tier — the [classic|AI]
               flip must not change the card's height; only the navbar pill
               (and other non-bare hosts) ride the compact text-base tier */
            compact={variant !== "bare"}
            editableProps={{
              "aria-activedescendant": active >= 0 && suggestions[active] ? `${listboxId}-${active}` : undefined,
              "aria-autocomplete": "list",
              "aria-controls": showDropdown ? listboxId : undefined,
              "aria-expanded": showDropdown ? true : undefined,
              autoCapitalize: "none",
              role: "combobox",
              spellCheck: false,
            }}
            editableRef={setInputRef}
            ghostText={ghost}
            label={t("search")}
            maxHeight={variant === "bare" && !plain ? "12rem" : undefined}
            onChange={(value) => {
              // the programmatic set (the autocomplete navigation) echoes
              // back with the SAME markdown — treating it as fresh typing
              // would clear the suggestion selection it just set (the
              // dead-arrows bug)
              if (value === query) {
                return;
              }
              setQuery(value);
              setTyped(value);
              setGhost(null);
              setActive(-1); // fresh typing clears the suggestion selection
              setOpen(true);
            }}
            onKeyDownCapture={(event) => {
              // the input-method composition owns Enter and the arrows —
              // handling them here would submit mid-composition or break
              // candidate navigation
              if (event.nativeEvent.isComposing) {
                return;
              }
              // the combobox keys: the arrows walk the suggestions, Escape
              // restores the typed query and folds (both surfaces)
              onKeyDown(event as unknown as KeyboardEvent<HTMLInputElement>);
              if (event.defaultPrevented) {
                return;
              }
              if (event.key !== "Enter") {
                return;
              }
              // the slash menu owns Enter while it is open — its ProseMirror
              // keymap commits the pick and swallows the key; the capture
              // handler here must neither submit nor stop the event
              if (inputRef.current?.dataset.zjsSlashOpen === "1") {
                return;
              }
              if (variant === "bare" && !plain) {
                // the AI ask: the send-key behavior gates (the shift-enter
                // mirror); the navigated suggestion is adopted; otherwise
                // the ask fires — and without the send key, Shift+Enter is
                // the newline and TipTap splits
                const sends = sendKey === "shift-enter-send" ? event.shiftKey : !event.shiftKey;
                if (!sends) {
                  return;
                }
                event.preventDefault();
                event.stopPropagation();
                if (open && active >= 0 && suggestions[active]) {
                  const selected = suggestions[active];
                  setQuery(selected.text);
                  submit(selected.text);
                } else {
                  submit(query);
                }
                return;
              }
              // the classic search and the navbar pill: any Enter submits
              // (the native form behavior) — the paragraph split is
              // prevented
              event.preventDefault();
              event.stopPropagation();
              submit(query);
            }}
            placeholder={placeholder ?? t("search_placeholder")}
            singleLine={variant !== "bare" || plain}
            toolbar={variant === "bare" && !plain}
            value={query}
          />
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
            "absolute inset-x-0 top-full z-30 mt-2 max-h-[min(20rem,40dvh)] overflow-auto",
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
                  // hover parity with the keyboard walk: the hovered
                  // candidate rides the same ghost decoration
                  setGhost(suggestion.text.slice(typed.length) || null);
                }}
                role="option"
                type="button"
              >
                {suggestion.img ? (
                  <img
                    alt=""
                    className="size-9 shrink-0 rounded-lg object-cover"
                    onError={(event) => {
                      // a dead thumbnail never leaves a broken-image glyph
                      event.currentTarget.style.visibility = "hidden";
                    }}
                    referrerPolicy="no-referrer"
                    src={suggestion.img}
                  />
                ) : (
                  <Search className="size-3.5 shrink-0 text-ink-3" />
                )}
                <span className="flex min-w-0 flex-col">
                  <span className="truncate" dir="auto">
                    {suggestion.title ?? suggestion.text}
                  </span>
                  {suggestion.subtitle ? (
                    <span className="truncate text-xs text-ink-3" dir="auto">
                      {suggestion.subtitle}
                    </span>
                  ) : null}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
