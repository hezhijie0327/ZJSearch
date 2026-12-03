// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The AI run footer: zjsearch's semantics (the usage dialects, the halt
 *  vocabulary, the finish reasons) mapped onto the package UsageFooter —
 *  the presentation lives family-wide, this file is the i18n + domain
 *  mapping only. */

import { formatTokens, UsageFooter } from "@hezhijie0327/zjdesign";
import type { AiTranslate } from "@hezhijie0327/zjdesign/ai";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Ban,
  Brain,
  BrainCircuit,
  CircleCheck,
  Database,
  DatabaseZap,
  Flag,
  Network,
  Scale,
  ShieldAlert,
  Wrench,
} from "lucide-react";
import type { ReactNode } from "react";
import { haltLabelText, haltReasonText } from "@/features/ai/render/halts.ts";
import { useT } from "@/lib/i18n/instance.ts";

/** The run's consolidated token usage -- the shape every dialect's usage
    capture produces (AI Search's finish wire event and the AI Overview's
    trailing meta sentinel both carry it). */
interface AiUsagePhase {
  input: number;
  output: number;
  thoughts?: number;
  cached?: number;
  cache_write?: number;
}

export interface AiUsage {
  input: number;
  output: number;
  thoughts: number | null;
  cached: number;
  cache_write: number;
  /** the PER-PHASE split (the loop's research turns vs the writer) and the
      gates' account (the small completions: research gate, clarify,
      standalone rewrite, related fallback, memory extraction) -- the row
      shows the totals; every segment toggles ITS metric's distribution */
  research?: AiUsagePhase | null;
  write?: AiUsagePhase | null;
  gates?: (AiUsagePhase & { calls: number }) | null;
  /** the ranking cascade's endpoint spend (NOT LLM tokens) */
  rerank?: { calls: number; tokens: number };
  /** the decision model's judgments (input-only) */
  decision?: { calls: number; tokens: number };
  /** the server-side embedding spend (input-only) */
  embedding?: { calls: number; tokens: number };
}

/** Mount the package row once the run settles; every finish reason gets a
    visible state (truncation "length" and friends are warnings the user
    must see, never silently swallowed). */
export function AiRunFooter({
  finish,
  model,
  usage,
  haltReason,
}: {
  finish?: string | null;
  model?: string | null;
  usage?: AiUsage | null;
  /** the settle's machine key for a guard-caused early end of the
      research (stalled / time_budget / round_budget / loop_detected) --
      an honest guard note the user must see, never silently swallowed */
  haltReason?: string | null;
}) {
  const t = useT();
  if (!finish && !usage && !model && !haltReason) {
    return null;
  }
  const icon = (node: ReactNode) => <span className="inline-flex size-3 shrink-0">{node}</span>;
  let outcome: { tone: "ok" | "warn" | "danger" | "neutral"; text: string; icon?: ReactNode } | null = null;
  if (finish === "length") {
    outcome = {
      icon: icon(<AlertTriangle aria-hidden="true" className="size-3" />),
      text: t("ai_finish_length"),
      tone: "warn",
    };
  } else if (finish === "content_filter") {
    outcome = {
      icon: icon(<ShieldAlert aria-hidden="true" className="size-3" />),
      text: t("ai_finish_content_filter"),
      tone: "danger",
    };
  } else if (finish === "refusal") {
    outcome = {
      icon: icon(<Ban aria-hidden="true" className="size-3" />),
      text: t("ai_finish_refusal"),
      tone: "danger",
    };
  } else if (finish === "tool_calls") {
    outcome = {
      icon: icon(<Wrench aria-hidden="true" className="size-3" />),
      text: t("ai_finish_tool_calls"),
      tone: "neutral",
    };
  } else if (finish && finish !== "stop") {
    outcome = {
      icon: icon(<AlertTriangle aria-hidden="true" className="size-3" />),
      text: t("ai_finish_other", { reason: finish }),
      tone: "warn",
    };
  } else if (finish === "stop") {
    outcome = {
      icon: icon(<CircleCheck aria-hidden="true" className="size-3" />),
      text: t("ai_finish_stop"),
      tone: "ok",
    };
  }
  const segments = usage
    ? [
        {
          icon: icon(<ArrowUp aria-hidden="true" className="size-3" />),
          title: t("ai_usage_input_title"),
          value: formatTokens(usage.input),
        },
        {
          icon: icon(<ArrowDown aria-hidden="true" className="size-3" />),
          title: t("ai_usage_output_title"),
          value: formatTokens(usage.output),
        },
        ...(usage.thoughts
          ? [
              {
                icon: icon(<Brain aria-hidden="true" className="size-3" />),
                title: t("ai_usage_thinking_title"),
                value: formatTokens(usage.thoughts),
              },
            ]
          : []),
        ...(usage.cached
          ? [
              {
                icon: icon(<Database aria-hidden="true" className="size-3" />),
                title: t("ai_usage_cached_title"),
                value: formatTokens(usage.cached),
              },
            ]
          : []),
        ...(usage.cache_write
          ? [
              {
                icon: icon(<DatabaseZap aria-hidden="true" className="size-3" />),
                title: t("ai_usage_cache_write_title"),
                value: formatTokens(usage.cache_write),
              },
            ]
          : []),
        // the non-generating endpoints' input-only buckets (each shows its
        // TOKENS; the tooltip names the model class)
        ...(usage.rerank
          ? [
              {
                icon: icon(<ArrowUpDown aria-hidden="true" className="size-3" />),
                title: t("ai_usage_rerank_title"),
                value: formatTokens(usage.rerank.tokens),
              },
            ]
          : []),
        ...(usage.decision
          ? [
              {
                icon: icon(<Scale aria-hidden="true" className="size-3" />),
                title: t("ai_usage_decision_title"),
                value: formatTokens(usage.decision.tokens),
              },
            ]
          : []),
        ...(usage.embedding
          ? [
              {
                icon: icon(<Network aria-hidden="true" className="size-3" />),
                title: t("ai_usage_embedding_title"),
                value: formatTokens(usage.embedding.tokens),
              },
            ]
          : []),
      ]
    : [];
  const halt = haltReason
    ? (() => {
        const label = haltLabelText(haltReason, t as unknown as AiTranslate);
        const detail = haltReasonText(haltReason, t as unknown as AiTranslate);
        return { label, detail, icon: icon(<Flag aria-hidden="true" className="size-3" />) };
      })()
    : null;
  return (
    <UsageFooter
      halt={halt}
      model={
        model
          ? {
              icon: icon(<BrainCircuit aria-hidden="true" className="size-3" />),
              name: model,
              title: t("ai_run_model_title"),
            }
          : null
      }
      outcome={outcome}
      segments={segments}
    />
  );
}
