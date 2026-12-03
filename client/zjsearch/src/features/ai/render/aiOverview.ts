// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

// MOVED to the package's ai domain — this shim keeps every host
// import path stable (the single source of truth now lives in
// @hezhijie0327/zjdesign/ai).

export type { AiRunMeta, AiSearchGallery, AiSourceMeta } from "@hezhijie0327/zjdesign/ai";
export {
  aiSourceMeta,
  buildAiContext,
  collectAiImages,
  extractRunMeta,
  splitAnswerStream,
  splitGallerySegments,
} from "@hezhijie0327/zjdesign/ai";
