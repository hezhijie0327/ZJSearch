// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { PhaseStrip as PackagePhaseStrip, type PhaseStripState } from "@hezhijie0327/zjdesign";
import type { AiSearchStage } from "@/features/ai/engine/runModel.ts";
import { useT } from "@/lib/i18n/instance.ts";

export type { PhaseStripState };

const LABELS: Record<AiSearchStage, "ai_phase_ideate" | "ai_phase_plan" | "ai_phase_research" | "ai_phase_write"> = {
  ideate: "ai_phase_ideate",
  plan: "ai_phase_plan",
  research: "ai_phase_research",
  write: "ai_phase_write",
};

/** The run's macro-stage spine (plan → research → write), riding the
    package PhaseStrip: the wire stage enum maps onto the generic segments
    (the ideate run is ITS OWN single segment -- rendering the
    three-segment research spine with two dead segments would read as a
    search that never searched). */
export function PhaseStrip({ stage, state = "streaming" }: { stage?: AiSearchStage; state?: PhaseStripState }) {
  const t = useT();
  if (!stage) {
    return null;
  }
  const order: readonly AiSearchStage[] = stage === "ideate" ? ["ideate"] : ["plan", "research", "write"];
  return (
    <PackagePhaseStrip
      current={stage}
      segments={order.map((name) => ({ key: name, label: t(LABELS[name]) }))}
      state={state}
    />
  );
}
