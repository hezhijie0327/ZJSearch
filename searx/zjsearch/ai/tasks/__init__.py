# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The concrete tasks on the agent engine: AI Search (the depth tiers on
the researcher/writer split) and the report output shape.  A task owns
prompts, tool surface and post-processing; it runs ON the runtime, it is
not part of it.
"""