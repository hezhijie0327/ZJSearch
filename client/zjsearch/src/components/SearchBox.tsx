// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import type { SearchSuggestion } from "@hezhijie0327/zjdesign";
import { SearchBox as FamilySearchBox, Kbd } from "@hezhijie0327/zjdesign";
import type { SendKeyBehavior } from "@hezhijie0327/zjdesign/chat";
import { cn, MENU_ROW } from "@hezhijie0327/zjdesign/styles";
import { Sparkles } from "lucide-react";
import type { KeyboardEvent } from "react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { apiPath, fetchJson, fetchStreamed } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import { useSettings } from "@/lib/settings.ts";
import { useNavPending } from "@/lib/useNavPending.ts";
import { isMacPlatform } from "@/lib/useSendKey.ts";

interface Suggestion {
  /** the query inserted on pick (the row's own suggestion text) */
  text: string;
  /** the entity's display name (/api/v1/suggest rich row) */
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

/** The /api/v1/suggest NDJSON stream: one `batch` per provider as it
    answers (the first paint is the FASTEST provider, not the slowest),
    then the BM25-`ranked` list, then `done`.  Each row batch replaces the
    list; the caller keeps the selection stable while it walks. */
async function streamSuggestions(q: string, signal: AbortSignal, onRows: (rows: Suggestion[]) => void): Promise<void> {
  const response = await fetchStreamed(apiPath(`/suggest?stream=1&q=${encodeURIComponent(q)}`), {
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

/** ZJSearch's search box: the server-side suggestion stream wiring around
 *  the family `SearchBox` (the ONE chrome — capsule / bare variants live in
 *  @hezhijie0327/zjdesign). This file owns the data lane only: the NDJSON
 *  suggest stream + classic fallback, the debounce, the keyboard walk, the
 *  ghost remainder and the ask-AI hop row. */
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
      editor composer (toolbar + realtime markdown). */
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
  // the disc's pending face: true from a submit until the landing payload
  // applies (CSS swaps the magnifier for a spinning ring, see base.css)
  const { pending, markSubmitted } = useNavPending();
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
  // enters the document). Null = no ghost.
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
  const inputRef = useRef<HTMLDivElement | null>(null);
  const setInputRef = (el: HTMLDivElement | null) => {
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
      markSubmitted();
      onSubmitQuery(trimmed);
    }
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

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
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

  const isBare = variant === "bare";
  const askText = query.trim();
  const showAskRow = Boolean(onAskAi && askText);

  const handleChange = (value: string) => {
    // the programmatic set (the autocomplete navigation) echoes back with
    // the SAME markdown — treating it as fresh typing would clear the
    // suggestion selection it just set (the dead-arrows bug)
    if (value === query) {
      return;
    }
    setQuery(value);
    setTyped(value);
    setGhost(null);
    setActive(-1); // fresh typing clears the suggestion selection
    setOpen(true);
  };

  const handleKeyDownCapture = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.nativeEvent.isComposing) {
      return;
    }
    // the AI hop: Option/Alt+Enter submits the typed query into the AI
    // research mode (the suggestion panel's last row shows the same shortcut)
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
    // the combobox keys: the arrows walk the suggestions, Escape restores
    // the typed query and folds (both surfaces)
    onKeyDown(event);
    if (event.defaultPrevented) {
      return;
    }
    if (event.key !== "Enter") {
      return;
    }
    // the slash menu owns Enter while it is open — its ProseMirror keymap
    // commits the pick and swallows the key; the capture handler here must
    // neither submit nor stop the event
    if (inputRef.current?.dataset.zjsSlashOpen === "1") {
      return;
    }
    if (isBare && !plain) {
      // the AI ask: the send-key behavior gates (the shift-enter mirror);
      // the navigated suggestion is adopted; otherwise the ask fires — and
      // without the send key, Shift+Enter is the newline and TipTap splits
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
    // the classic search and the navbar pill: Enter submits — the
    // arrow-walked suggestion when one is active (the ghost selection), the
    // typed text otherwise
    event.preventDefault();
    event.stopPropagation();
    if (open && active >= 0 && suggestions[active]) {
      const selected = suggestions[active];
      setQuery(selected.text);
      submit(selected.text);
    } else {
      submit(query);
    }
  };

  const suggestionRows: SearchSuggestion[] = suggestions.map((suggestion) => ({
    image: suggestion.img,
    label: suggestion.text,
    subtitle: suggestion.subtitle,
    title: suggestion.title,
    value: suggestion.text,
  }));

  const footer = showAskRow ? (
    // the AI hop's row: the typed query rides into the AI research mode
    // (the pill's retired [classic|AI] switch's replacement)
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
      {/* the rich rows' 36px tile: the AI row sits on the same visual tier
          as the entity thumbnails above it */}
      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent-soft text-accent">
        <Sparkles className="size-4" />
      </span>
      <span className="min-w-0 flex-1 truncate" dir="auto">
        {t("suggest_ask_ai", { q: askText })}
      </span>
      <span className="flex shrink-0 items-center gap-1">
        <Kbd>{ASK_AI_KEYS[0]}</Kbd>
        <Kbd>{ASK_AI_KEYS[1]}</Kbd>
      </span>
    </button>
  ) : undefined;

  return (
    <div
      className={isBare ? "w-full" : "relative w-full"}
      data-pending={pending || undefined}
      data-zjs-search-input=""
      ref={boxRef}
    >
      <FamilySearchBox
        activeIndex={active}
        clearLabel={t("clear")}
        compact={!isBare}
        dense={compact}
        editableProps={{
          "aria-activedescendant": active >= 0 && suggestions[active] ? `${listboxId}-${active}` : undefined,
          "aria-autocomplete": "list",
          "aria-controls": listboxId,
          "aria-expanded": open ? "true" : "false",
          autoCapitalize: "none",
          role: "combobox",
          spellCheck: false,
        }}
        editableRef={setInputRef}
        footer={footer}
        ghostText={ghost}
        label={t("search")}
        listboxId={listboxId}
        maxHeight={isBare && !plain ? "12rem" : undefined}
        onChange={handleChange}
        onClear={() => {
          // full reset: typed is the autocomplete baseline — leaving it set
          // keeps the stale dropdown open over an empty input and lets
          // Escape "restore" text the user just deleted
          setQuery("");
          setTyped("");
          setSuggestions([]);
          setActive(-1);
          setGhost(null);
          inputRef.current?.focus();
        }}
        onKeyDownCapture={handleKeyDownCapture}
        onOpenChange={setOpen}
        onSubmit={submit}
        onSuggestionHover={(index) => {
          setActive(index);
          // hover parity with the keyboard walk: the hovered candidate rides
          // the same ghost decoration
          setGhost(suggestions[index]?.text.slice(typed.length) || null);
        }}
        onSuggestionSelect={(suggestion) => {
          submit(suggestion.value);
        }}
        open={open}
        placeholder={placeholder ?? t("search_placeholder")}
        singleLine={!isBare || plain}
        suggestions={suggestionRows}
        suggestionsLabel={t("search_suggestions")}
        toolbar={isBare && !plain}
        value={query}
        variant={isBare ? "bare" : "capsule"}
      />
    </div>
  );
}
