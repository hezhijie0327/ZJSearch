# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The scheduled tasks' settings block (``zjsearch.schedule``).

Scheduled tasks fire the same AI research run the ``/api/v1/runs`` route
executes, so the feature is available only when the store AND the AI
search transport are configured.  The block is optional; the defaults
below carry the deployment.
"""

from __future__ import annotations

import typing as t

from searx.zjsearch.ai.core import config as core_config
from searx.zjsearch.store import config as store_config

DEFAULT_MAX_WORKERS = 4
DEFAULT_MAX_PER_ACCOUNT = 20
DEFAULT_MISFIRE_GRACE_SECONDS = 3600
DEFAULT_RUN_HISTORY_KEEP = 30

MODES = ("speed", "balanced", "deep", "report", "deck")
"""The research mode values a task stores: the composer's ``AiSearchMode``
wire set (``report``/``deck`` are the deep tier's output shapes)."""


def cfg() -> dict[str, t.Any]:
    """The ``zjsearch.schedule`` settings block."""
    return core_config.zj_block("schedule")


def _int(name: str, default: int, low: int = 1) -> int:
    try:
        value = int(cfg().get(name) or default)
    except (TypeError, ValueError):
        value = default
    return max(low, value)


def enabled() -> bool:
    return bool(cfg().get("enabled", True))


def max_workers() -> int:
    return _int("max_workers", DEFAULT_MAX_WORKERS)


def max_per_account() -> int:
    return _int("max_per_account", DEFAULT_MAX_PER_ACCOUNT)


def misfire_grace_seconds() -> int:
    return _int("misfire_grace_seconds", DEFAULT_MISFIRE_GRACE_SECONDS, low=0)


def run_history_keep() -> int:
    return _int("run_history_keep", DEFAULT_RUN_HISTORY_KEEP)


def ai_available() -> bool:
    """The AI search route's own install gate: feature flag + configured
    transport + importable SDK."""
    from searx.zjsearch.ai.llm import config as llm_config  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.llm import sdk as sdk_registry  # pylint: disable=import-outside-toplevel
    from searx.zjsearch.ai.runtime import profile as run_profile  # pylint: disable=import-outside-toplevel

    cfg_llm = llm_config.llm_cfg()
    return bool(run_profile.enabled() and llm_config.configured(cfg_llm) and sdk_registry.sdk_missing(cfg_llm) is None)


def available() -> bool:
    """Whether the schedule feature exists on this deployment: store +
    AI search transport + the feature switch."""
    return bool(store_config.configured() and enabled() and ai_available())
