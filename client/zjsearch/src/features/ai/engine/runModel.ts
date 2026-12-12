// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The run's wire contract lives in the package (`@hezhijie0327/zjdesign/ai`):
 *  one definition shared by the host and the package's tool rows. This module
 *  keeps the engine's historical import path and adds the app-side fold state. */

export type {
  AiAskQuestion,
  AiCalendarAlmanac,
  AiCalendarFinding,
  AiCalendarLunar,
  AiCalendarPayload,
  AiDecision,
  AiEngineInventory,
  AiSearchArtifact,
  AiSearchAttachment,
  AiSearchCall,
  AiSearchMode,
  AiSearchOutline,
  AiSearchPhase,
  AiSearchRun,
  AiSearchSource,
  AiSearchStage,
  AiSearchStep,
  AiToolMatch,
} from "@hezhijie0327/zjdesign/ai";

import type { AiSearchPhase, AiSearchRun, AiSearchSource } from "@hezhijie0327/zjdesign/ai";

/** The fold's state: the threaded runs plus the thread-wide surfaces
    (phase, flat [n] registry, conversation identity). */
export interface Core {
  phase: AiSearchPhase;
  runs: AiSearchRun[];
  /** the flat [n] registry across the thread (citation jumps, follow-up
      numbering base) */
  sources: AiSearchSource[];
  error: string | null;
  threadId: string;
}

/** Entries as step indices: think/say/calls events route by entry id. */
export type EntryIndex = { think?: number; intent?: number; calls?: number };
