// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { AutoGrowTextarea } from "@hezhijie0327/zjdesign";
import { LexicalEditor } from "@hezhijie0327/zjdesign/editor";
import { useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { DISABLED, ICON_BTN } from "@hezhijie0327/zjdesign/styles";
import { LoaderCircle, Search, SendHorizontal, X } from "lucide-react";
// SubmitEvent is React's own (the DOM global of the same name is shadowed):
// FormEvent is the deprecated React-19 placeholder
import {
  type KeyboardEvent,
  type KeyboardEventHandler,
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
  markdown = false,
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
  /** bare only: the pane rides the package LexicalEditor (live markdown
      preview toggle) -- the AI hero ask composes markdown briefs. The ghost
      mirror does not apply there (a growing multi-line pane has no single
      line to dress); suggestion navigation itself keeps working. */
  markdown?: boolean;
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
      selectCompletion(typed);
      return;
    }
    const suggestion = suggestions[slot];
    if (!suggestion) {
      return;
    }
    setActive(slot);
    setQuery(suggestion.text);
    selectCompletion(suggestion.text);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    // IME composition (e.g. pinyin candidates) owns Enter and the arrows —
    // handling them here would submit mid-composition or break candidate
    // navigation
    if (event.nativeEvent.isComposing) {
      return;
    }
    if (event.key === "Enter") {
      // the bare ask pane is a textarea: Shift+Enter is a newline, only
      // plain Enter submits (the single-line input keeps today's contract:
      // every Enter submits)
      if (event.shiftKey && variant === "bare") {
        return;
      }
      // some embedded browsers never run the implicit form submission, so
      // Enter is always handled explicitly here
      event.preventDefault();
      if (open && active >= 0 && suggestions[active]) {
        const selected = suggestions[active];
        setQuery(selected.text);
        submit(selected.text);
      } else {
        setOpen(false);
        submit(query);
      }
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
  // the ghost mirror tracks ONE visual line (absolute overlay, vertically
  // centered) — a grown ask pane has no single line for it to dress, so
  // the mirror (and the transparent-text swap it needs) only applies to
  // the one-line state; suggestion selection itself keeps working, the
  // pane just shows the suggestion text directly
  const singleLinePane = variant === "bare" ? !query.includes("\n") && query.length <= 120 : true;
  /** the navigated suggestion split for the ghost layer: the typed prefix
      solid, the completion muted.  Case-INSENSITIVE prefix check — "Tes"
      still ghosts against "testicular torsion"; the ghost's solid span
      carries the suggestion's own casing so the mirror matches the input
      value exactly.  Non-extending suggestions just show plain ink text. */
  const activeSuggestion = open && active >= 0 && singleLinePane ? suggestions[active] : undefined;
  const ghost = activeSuggestion?.text.toLowerCase().startsWith(typed.toLowerCase())
    ? { typed: activeSuggestion.text.slice(0, typed.length), completion: activeSuggestion.text.slice(typed.length) }
    : null;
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
            ? // grows with the ask pane, one input-line tall at rest: the
              // clear button appearing on first keystroke must not grow the
              // row (the ask-card would jump); the markdown pane floats the
              // button over the textarea's first line (below the toolbar)
              `relative flex min-h-9 w-full ${markdown ? "items-start" : "items-center"} gap-1`
            : "flex h-12 w-full items-center gap-1 rounded-full border border-line bg-surface ps-5 pe-2 shadow-card transition-shadow focus-within:border-ink-3/40"
        }
        onSubmit={onSubmit}
        role="search"
      >
        <div className="relative min-w-0 flex-1">
          {/* ghost layer for the navigated suggestion: the typed prefix keeps
              its ink colour, the completion renders muted — a purely visual
              "this part is the suggestion" cue (the real input's text is
              transparent while the ghost shows; the caret stays visible via
              caret-ink).  whitespace-pre + same font metrics keep the mirror
              aligned with the input's single line. */}
          {ghost && !markdown ? (
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 flex items-center overflow-hidden whitespace-pre text-base"
            >
              <span className="text-ink">{ghost.typed}</span>
              <span className="text-ink-3">{ghost.completion}</span>
            </div>
          ) : null}
          {variant === "bare" && markdown ? (
            /* the AI hero ask: the package realtime editor — markdown lifts
               in place as it is typed, no preview flip. The combobox aria
               and the ref ride the contenteditable via the passthrough
               props, and Enter/Shift+Enter/IME semantics come from
               onKeyDown (the surface passes key events through). */
            <LexicalEditor
              className="min-w-0 flex-1 rounded-none border-0 focus-within:border-transparent"
              editableProps={{
                "aria-activedescendant": active >= 0 && suggestions[active] ? `${listboxId}-${active}` : undefined,
                "aria-autocomplete": "list",
                "aria-controls": showDropdown ? listboxId : undefined,
                autoCapitalize: "none",
                dir: "auto",
                onKeyDown: onKeyDown as unknown as KeyboardEventHandler<HTMLDivElement>,
                spellCheck: false,
              }}
              editableRef={setInputRef}
              label={t("search")}
              maxHeight="12rem"
              onChange={(value) => {
                setQuery(value);
                setTyped(value);
                setActive(-1); // fresh typing clears the suggestion selection
                setOpen(true);
              }}
              placeholder={placeholder ?? t("search_placeholder")}
              toolbar={false}
              value={query}
            />
          ) : variant === "bare" ? (
            /* the plain ask pane: grows with a pasted brief (capped ~8
               lines, then internal scroll) — Shift+Enter inserts the
               newline, plain Enter submits (onKeyDown above) */
            <AutoGrowTextarea
              aria-activedescendant={active >= 0 && suggestions[active] ? `${listboxId}-${active}` : undefined}
              aria-autocomplete="list"
              aria-controls={showDropdown ? listboxId : undefined}
              aria-label={t("search")}
              autoCapitalize="none"
              className={`relative w-full bg-transparent text-base outline-none placeholder:text-ink-3 ${
                ghost || activeSuggestion ? "selection:bg-transparent" : "selection:bg-accent/30"
              } ${ghost ? "text-transparent caret-ink" : ""}`}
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
              onKeyDown={onKeyDown}
              placeholder={placeholder ?? t("search_placeholder")}
              ref={setInputRef}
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
                ghost || activeSuggestion
                  ? // the ghost mirror (or a non-extending suggestion) owns the
                    // visual: the global accent ::selection must not paint over it
                    "selection:bg-transparent"
                  : // plain typed text: Ctrl+A shows the site-wide accent selection
                    "selection:bg-accent/30"
              } ${ghost ? "text-transparent caret-ink" : ""}`}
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
            className={`${ICON_BTN} ${markdown ? "absolute top-10 end-1.5 z-10" : ""}`}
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
        {variant !== "bare" ? <SubmitCircle label={t("search")} loading={loading} /> : null}
      </form>

      {renderSuggest && exitSuggestions.length > 0 ? (
        <ul
          aria-label={t("search_suggestions")}
          className={`absolute inset-x-0 top-full z-30 mt-2 max-h-80 overflow-auto rounded-2xl border border-line bg-surface py-1.5 shadow-pop ${
            suggestClosing ? "pointer-events-none animate-fade-out" : "animate-fade-in"
          }`}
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
                className={`flex w-full items-center gap-2.5 px-4 py-2 text-left text-[13px] ${
                  index === active ? "bg-surface-2" : ""
                } hover:bg-surface-2/70`}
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
