// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { TipTapEditor } from "@hezhijie0327/zjdesign/editor";
import { useExitPresence } from "@hezhijie0327/zjdesign/hooks";
import { cn, ICON_BTN, MENU, MENU_ROW } from "@hezhijie0327/zjdesign/styles";
import { Search, Sparkles, X } from "lucide-react";
// SubmitEvent is React's own (the DOM global of the same name is shadowed):
// FormEvent is the deprecated React-19 placeholder
import {
  type KeyboardEvent,
  type SubmitEvent,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { fetchJson, fetchStreamed } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useSettings } from "@/lib/settings.ts";
import { isMacPlatform } from "@/lib/useSendKey.ts";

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

/** One row list: the stream events' `items` (the theme's rich
    autocomplete rows, merged and BM25-ranked by the server). */
function parseSuggestionItems(items: unknown): Suggestion[] {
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

/** The suggestion panel's default height cap: 24rem, about seven rich
    rows — the screen-height limit can only make it shorter. */
const PANEL_MAX = 384;

/** The ask-AI row's shortcut hint: Option on Apple keyboards (whose key
    is RETURN), Alt+Enter elsewhere — two keycaps, never one string. */
const ASK_AI_KEYS: readonly [string, string] = isMacPlatform() ? ["Option", "Return"] : ["Alt", "Enter"];

/** The stock endpoint's rows (the fallback when the stream fails: an old
    server, a partial deploy) — plain strings, no rich metadata. */
async function fetchClassicSuggestions(q: string, signal: AbortSignal): Promise<Suggestion[]> {
  try {
    // absolute path: the box also renders on nested routes (info pages),
    // where a relative URL would resolve against the current directory
    const payload = await fetchJson<unknown>(`/autocompleter?q=${encodeURIComponent(q)}`, { signal });
    return parseClassicSuggestions(payload);
  } catch {
    /* aborted or failed - keep previous suggestions */
  }
  return [];
}

/** The /zjsearch/suggest NDJSON stream: one `batch` per provider as it
    answers (the first paint is the FASTEST provider, not the slowest),
    then the BM25-`ranked` list, then `done`.  Each row batch replaces the
    list; the caller keeps the selection stable while it walks. */
async function streamSuggestions(q: string, signal: AbortSignal, onRows: (rows: Suggestion[]) => void): Promise<void> {
  const response = await fetchStreamed(`/zjsearch/suggest?stream=1&q=${encodeURIComponent(q)}`, {
    headers: { Accept: "application/x-ndjson" },
    signal,
  });
  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error("suggest stream answered without a body");
  }
  const decoder = new TextDecoder();
  let buffer = "";
  const handle = (line: string) => {
    const event = JSON.parse(line) as { e?: unknown; items?: unknown };
    if ((event.e === "batch" || event.e === "ranked") && Array.isArray(event.items)) {
      onRows(parseSuggestionItems(event.items));
    }
  };
  for (;;) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    let index = buffer.indexOf("\n");
    while (index >= 0) {
      const line = buffer.slice(0, index).trim();
      buffer = buffer.slice(index + 1);
      if (line) {
        handle(line);
      }
      index = buffer.indexOf("\n");
    }
  }
  const tail = buffer.trim();
  if (tail) {
    handle(tail);
  }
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
  onAskAi,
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
  /** the AI hop: when provided, the suggestion panel gains its last row
      — `{query} - Ask AI` with the Option/Alt+Enter hint — and the same
      shortcut on the input submits the query into the AI research mode
      (the results pill's [classic|AI] switch retired in its favour). */
  onAskAi?: (q: string) => void;
}) {
  const t = useT();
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
  // the streamed batches may reorder the list under a keyboard-walked
  // selection: while the user is walking (active >= 0) the fresh rows are
  // held back, so the row under the caret never changes identity; the hold
  // flushes when the walk releases (the wrap past the ends) or the next
  // query starts
  const pendingRows = useRef<Suggestion[] | null>(null);
  const activeRef = useRef(-1);
  activeRef.current = active;
  const applyRows = useCallback((rows: Suggestion[]) => {
    if (activeRef.current >= 0) {
      pendingRows.current = rows;
      return;
    }
    setSuggestions(rows);
  }, []);
  const flushRows = useCallback(() => {
    if (pendingRows.current) {
      setSuggestions(pendingRows.current);
      pendingRows.current = null;
    }
  }, []);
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

  /** Focus into a box that already holds a query opens the dropdown too:
      the results pill mounts prefilled (`initialQuery`) and a back/forward
      restore hands the text back — `open` used to come from typing alone,
      so clicking the prefilled pill never showed suggestions.  The fetch
      effect keys on `open`, so the focus starts the same debounced stream. */
  const openOnFocus = () => {
    if (query.trim() && settings.autocomplete && !disableAutocomplete) {
      setOpen(true);
    }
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
    // nothing to fetch until the panel can show: a mount with a
    // server-provided query (the results page) must not spend the fan-out
    if (!open) {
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
    // a fresh query starts a fresh stream: drop the previous hold
    pendingRows.current = null;
    const timer = window.setTimeout(() => {
      void streamSuggestions(trimmed, controller.signal, applyRows).catch(() => {
        // the stream itself failed (an old server, a network blip): the
        // stock endpoint still answers, plain rows
        if (controller.signal.aborted) {
          return;
        }
        void fetchClassicSuggestions(trimmed, controller.signal).then((items) => {
          if (items.length > 0) {
            applyRows(items);
          }
        });
      });
    }, 300);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [typed, open, settings.autocomplete, settings.suggest_min, disableAutocomplete, applyRows]);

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

  // folding the dropdown releases the keyboard walk: the active row and the
  // ghost candidate must not outlive the panel (an outside click used to
  // leave the dimmed remainder floating in the input)
  useEffect(() => {
    if (!open) {
      setActive(-1);
      setGhost(null);
    }
  }, [open]);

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
      // and any held-back stream batches land now
      setActive(-1);
      setGhost(null);
      flushRows();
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

  // the panel shows while there are suggestions OR the ask-AI row (a
  // non-empty query + a host that supports the AI hop)
  const askText = query.trim();
  const showAskRow = Boolean(onAskAi && askText);
  const showDropdown = open && (suggestions.length > 0 || showAskRow);
  // the list stays mounted through its fade-out window; render the last
  // non-empty suggestion set so a mid-exit fetch clearing `suggestions`
  // cannot collapse the fading panel into an empty bordered box
  const { render: renderSuggest, closing: suggestClosing } = useExitPresence(showDropdown);
  const lastSuggestions = useRef(suggestions);
  if (suggestions.length > 0) {
    lastSuggestions.current = suggestions;
  }
  const exitSuggestions = lastSuggestions.current;
  // the open panel renders the LIVE rows; the snapshot only carries the
  // close fade (a fresh query with zero rows must not flash the previous
  // query's list while the ask-AI row holds the panel open)
  const panelSuggestions = suggestClosing ? exitSuggestions : suggestions;
  // The panel's height follows the viewport: a fixed 20rem cap let a
  // low-sitting anchor (the centered hero card) hang the list's tail off
  // screen.  The panel always opens BELOW its anchor (no upward float) and
  // scrolls inside the space actually left to the viewport's bottom edge,
  // so the visible row count follows the screen height.
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelMax, setPanelMax] = useState(PANEL_MAX);
  useLayoutEffect(() => {
    if (!showDropdown) {
      return;
    }
    const measure = () => {
      const panel = panelRef.current;
      const anchor = (panel?.offsetParent ?? null) as HTMLElement | null;
      if (!panel || !anchor) {
        return;
      }
      const rect = anchor.getBoundingClientRect();
      // the default cap, tightened to the space between the anchor's
      // bottom and the viewport's bottom (the 24px leaves the 8px gap and
      // a little breathing room)
      setPanelMax(Math.max(96, Math.min(PANEL_MAX, window.innerHeight - rect.bottom - 24)));
    };
    measure();
    window.addEventListener("resize", measure);
    return () => {
      window.removeEventListener("resize", measure);
    };
  }, [showDropdown]);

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
              // hero read as one family.  The trailing edge carries ONLY the
              // clear X (Google's shape -- no submit circle; Enter submits,
              // the AI hop lives in the suggestion panel's ask row).
              `flex h-12 w-full items-center gap-1 rounded-full border border-line bg-surface ps-4 pe-2 shadow-card transition-all focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/30`
        }
        onFocus={openOnFocus}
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
              "aria-controls": showDropdown && panelSuggestions.length > 0 ? listboxId : undefined,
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
              // the AI hop: Option/Alt+Enter submits the typed query into
              // the AI research mode (the suggestion panel's last row shows
              // the same shortcut)
              if (onAskAi && event.altKey && event.key === "Enter") {
                event.preventDefault();
                event.stopPropagation();
                if (query.trim()) {
                  setOpen(false);
                  inputRef.current?.blur();
                  onAskAi(query.trim());
                }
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
              // the classic search and the navbar pill: Enter submits —
              // the arrow-walked suggestion when one is active (the ghost
              // selection), the typed text otherwise
              event.preventDefault();
              event.stopPropagation();
              if (open && active >= 0 && suggestions[active]) {
                const selected = suggestions[active];
                setQuery(selected.text);
                submit(selected.text);
              } else {
                submit(query);
              }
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
      </form>

      {renderSuggest && (panelSuggestions.length > 0 || showAskRow) ? (
        <div
          className={cn(
            "absolute inset-x-0 top-full z-30 flex flex-col overflow-hidden",
            "mt-2",
            MENU,
            suggestClosing ? "pointer-events-none animate-fade-out" : "animate-fade-in",
          )}
          ref={panelRef}
          style={{ maxHeight: panelMax }}
        >
          {panelSuggestions.length > 0 ? (
            <ul
              aria-label={t("search_suggestions")}
              className="min-h-0 flex-1 overflow-auto"
              id={listboxId}
              inert={suggestClosing || undefined}
              role="listbox"
            >
              {panelSuggestions.map((suggestion, index) => (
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
          {showAskRow ? (
            // the AI hop's row: the typed query rides into the AI research
            // mode (the pill's retired [classic|AI] switch's replacement)
            <button
              className={cn(MENU_ROW, "shrink-0 gap-3 border-t border-line/70 py-2")}
              onMouseDown={(event) => {
                // prevent blur before the hop
                event.preventDefault();
                setOpen(false);
                inputRef.current?.blur();
                onAskAi?.(askText);
              }}
              type="button"
            >
              {/* the rich rows' 36px tile: the AI row sits on the same
                  visual tier as the entity thumbnails above it */}
              <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent-soft text-accent">
                <Sparkles className="size-4" />
              </span>
              <span className="min-w-0 flex-1 truncate" dir="auto">
                {t("suggest_ask_ai", { q: askText })}
              </span>
              <span className="flex shrink-0 items-center gap-1">
                <kbd className="rounded border border-line px-1.5 py-0.5 font-mono text-[10px] text-ink-3">
                  {ASK_AI_KEYS[0]}
                </kbd>
                <span aria-hidden="true" className="text-[10px] text-ink-3">
                  +
                </span>
                <kbd className="rounded border border-line px-1.5 py-0.5 font-mono text-[10px] text-ink-3">
                  {ASK_AI_KEYS[1]}
                </kbd>
              </span>
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
