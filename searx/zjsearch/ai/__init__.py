# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""zjsearch theme: the AI stack, layered by dependency.

- :py:mod:`searx.zjsearch.ai.core` -- cross-cutting foundations with
  zero AI semantics (settings-block readers, the HMAC token gate, the
  shared text guards, the SSRF gate, the NDJSON stream wrapper, the wire
  alphabet);
- :py:mod:`searx.zjsearch.ai.llm` -- the providers: ONE factory per SDK
  family centrally registered, the stream queue-bridge, prompt-cache
  shaping, tiered structured output, the embedding/rerank/decision
  services;
- :py:mod:`searx.zjsearch.ai.browser` -- the built-in render engine
  (Camoucat, formerly Camoufox), beside llm: it renders and extracts, it never
  calls a model;
- :py:mod:`searx.zjsearch.ai.agent` -- the provider-agnostic agent
  engine: the timeline-op wire protocol, the phase-machine loop, the
  tool-executor contract, the reasoning echo, the fence splitter;
- :py:mod:`searx.zjsearch.ai.prompts` -- the prompt library (byte-stable
  material consumed by tasks and tools);
- :py:mod:`searx.zjsearch.ai.tools` -- the tool registry: ONE module (or
  package) per tool family;
- :py:mod:`searx.zjsearch.ai.runtime` -- run hosting: the live-run
  registry, the journal shadow and the shared run profile (modes,
  budgets, capability gates);
- :py:mod:`searx.zjsearch.ai.tasks` -- the concrete products on the
  engine: AI Search (depth tiers on the researcher/writer split) and the
  report output shape;
- :py:mod:`searx.zjsearch.ai.api` -- the thin HTTP edge (``routes/``
  endpoints + ``pages/`` shells).

Dependencies point strictly downwards: api -> tasks -> runtime -> tools
-> agent -> llm -> core; browser sits beside llm and prompts is material
consumed by tasks/tools.  The endpoints are stateless and opt-in: nothing
registers unless ``zjsearch`` is enabled and fully configured.
"""

import logging

import flask

from searx import settings
from searx.zjsearch.ai.llm import config as llm_config

logger = logging.getLogger(__name__)


def _capabilities() -> dict[str, dict[str, str] | None]:
    """The per-page AI capability payloads for the ``globals()`` data macro
    (a Jinja environment global, so EVERY render path -- the homepage, the
    upstream render fallback, the streamed mirror -- carries them): ``ai``
    is the AI Overview entry point, ``ai_search`` the AI Search one,
    ``embedding`` the history-search one, ``decision`` the browser's
    judgment proxy, ``rerank`` the recall's cross-encoder proxy.  Each is
    ``None`` when its feature flag is off or the transport is
    unconfigured; the macro omits the key then and the client hides the
    feature's entry point."""

    from searx.zjsearch.ai.api.routes import (  # pylint: disable=import-outside-toplevel
        decision,
        embed,
        rerank,
    )
    from searx.zjsearch.ai.runtime import profile as run_profile  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.schedule.api import routes as schedule_routes  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.share.api import routes as share_routes  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.store.api import routes as knowledge_routes  # pylint: disable=import-outside-toplevel

    return {
        "ai_overview": run_profile.overview_capability(),
        "ai_search": run_profile.capability(),
        "embedding": embed.capability(),
        "decision": decision.capability(),
        "rerank": rerank.capability(),
        "knowledge": knowledge_routes.capability(),
        "schedule": schedule_routes.capability(),
        "share": share_routes.capability(),
    }


def install(app: flask.Flask) -> None:
    """Chain the installs; called from the package install
    (``searx.zjsearch``).  Route modules register their own endpoints and
    stay silent when not configured."""
    from searx.zjsearch.ai.api import install as api_install  # pylint: disable=import-outside-toplevel

    if llm_config.llm_cfg().get("enabled") and settings.get("server", {}).get("secret_key") == "ultrasecretkey":
        logger.warning("zjsearch.ai runs with the default server.secret_key -- answer tokens are forgeable")
    api_install(app)
    app.jinja_env.globals["zjs_ai_capabilities"] = _capabilities
