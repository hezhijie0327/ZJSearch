// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Dropdown } from "@hezhijie0327/zjdesign";
import { Gauge, Telescope, Zap } from "lucide-react";
import type { AiSearchMode } from "@/features/ai/engine/runModel.ts";
import type { Translate } from "@/lib/i18n/instance.ts";
import { useT } from "@/lib/i18n/instance.ts";

/** The valid research depths, in wire order -- the single source of
    truth for parsing the `mode` URL param.  THREE user-facing tiers
    (Search / Deep Search / Deep Research -- the labels keep the short
    zh catalog names, the hints carry the identity): the deep tier's
    output FORMAT (report=outline document / deck=slide deck) is decided
    INSIDE the run at the rail's output-structure picker, not in the
    composer.  The wire forms are `mode: "deep"` + `report: true` /
    `deck: true` (see useAiSearch's body); legacy `?mode=deck` URLs keep
    parsing.  Server-side mirror: SEARCH_MODES in runs/profile.py (the
    three research depths; the report/deck flags are the output shapes
    on top).  Bare `deep` parses too: the depth probe's tier move lands
    there (the journal records the run's EFFECTIVE mode and the `mode`
    URL param carries it once the composer adopts the move -- the
    composer itself never submits it, the deep pick rides the report
    format). */
const DEPTH_MODES: readonly AiSearchMode[] = ["speed", "balanced", "deep", "report", "deck"];

/** Parse a raw `mode` param: anything unknown falls back to balanced.
    Legacy `?mode=deck` URLs keep landing on deep + the deck format. */
export function parseDepthMode(raw: string | null | undefined): AiSearchMode {
  return DEPTH_MODES.includes(raw as AiSearchMode) ? (raw as AiSearchMode) : "balanced";
}

/** True when the mode sits in the deep tier (bare, or either output
    shape on top of it). */
function isDeepMode(mode: AiSearchMode): boolean {
  return mode === "deep" || mode === "report" || mode === "deck";
}

/**
 * The research-depth dropdown's three tiers: Zap = SEARCH (the
 * AI-Overview-style quick answer), Gauge = DEEP SEARCH (multi-round
 * reading), Telescope = DEEP RESEARCH (the outline-driven machinery
 * behind both the report and the deck formats).  Three products on one
 * voice -- the labels keep the short names, the hints carry the
 * identity.  The labels carry the expectation -- a deep run is a
 * purchase.
 */
function depthOptions(t: Translate) {
  return [
    {
      value: "speed",
      label: t("mode_speed"),
      hint: t("mode_speed_desc"),
      icon: <Zap className="size-3.5 text-ink-3" />,
    },
    {
      value: "balanced",
      label: t("mode_balanced"),
      hint: t("mode_balanced_desc"),
      icon: <Gauge className="size-3.5 text-ink-3" />,
    },
    {
      value: "deep",
      label: t("mode_deep"),
      hint: t("mode_deep_desc"),
      icon: <Telescope className="size-3.5 text-ink-3" />,
    },
  ];
}

/**
 * The research-depth dropdown shared by the homepage hero and the
 * follow-up composers: THREE tiers (quick/balanced/deep).  The output
 * FORMAT (report|deck) is NOT a composer concern anymore -- it is
 * decided inside the run at the rail's output-structure picker (the
 * smart-report / smart-deck picks and deck templates flip the shape with
 * a confirmed steer), so
 * the composer asks only HOW DEEP.  The wire mode union and the `mode`
 * URL param are unchanged -- legacy `?mode=deck` still lands on a deck
 * run. */
export function DepthControls({ mode, onChange }: { mode: AiSearchMode; onChange: (mode: AiSearchMode) => void }) {
  const t = useT();
  return (
    <Dropdown
      ariaLabel={t("research_mode")}
      onChange={(value) => {
        // the deep tier keeps the wire shape that was showing (a first
        // entry from speed/balanced lands on the report format)
        onChange(value === "speed" || value === "balanced" ? value : isDeepMode(mode) ? mode : "report");
      }}
      options={depthOptions(t)}
      value={isDeepMode(mode) ? "deep" : mode}
    />
  );
}
