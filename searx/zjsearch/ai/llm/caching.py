# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Per-dialect request shaping: SDK create kwargs and prompt-cache strategy.

The ``params`` block passes through under its SDK names (no translation),
and the prompt-cache design rides here -- OpenAI's ``prompt_cache_key``
routing bucket and the Anthropic ``cache_control`` breakpoints.  The
doctrine is UNIFORM across every completion surface: the chat pumps AND
the structured-output gates (``jsongate``'s ``json_completion``) apply
the same markers -- the gate prompts are byte-stable per gate+schema, so
the prefix cache applies to them exactly like the loop turns (below the
provider's minimum cacheable length a marker is simply inert).  The
implicit-cache families need no wire marker: DashScope qwen caches
prefixes automatically.  Gemini pairs implicit caching (the default,
hits ride ``cached_content_token_count``) with an EXPLICIT pool for the
supported generations (2.5 through 3.x -- Gemini 4 gains cache control
only from 2027-01 and rides implicit meanwhile): ``sdk/gemini`` pools
one CachedContent per byte-stable system+tools prefix across runs
(1h TTL re-armed on use, refusals remembered, a stale reference dropped
and retried plain), so the fat prefixes re-read at the cached rate even
where the implicit cache would have evicted them; below the minimum
cacheable length the pool stays out.  Gemini's implicit caching also
bills nothing for storage -- only the explicit pool does (bounded by
the TTL).
"""

import typing as t

from . import config

_ANTHROPIC_DEFAULT_MAX_TOKENS = 16384
"""The Messages API has no default for ``max_tokens`` -- filled in when
``params`` does not carry one (reasoning models can burn it on thinking;
raise ``max_tokens`` there)."""

_ANTHROPIC_THINKING_BUDGET = 2048
"""The native progressive-thinking default for the Anthropic dialect:
extended thinking ON with a 2048-token budget.  ``params.thinking`` wins
when set (an explicit ``false`` opts out entirely)."""


def model_kwargs(params: dict[str, t.Any], kind: str, with_native_thinking: bool = True) -> dict[str, t.Any]:
    """The ``params`` entries as SDK create kwargs, VERBATIM under their SDK
    names -- the block mirrors the chosen SDK's own ``create()`` signature
    and nothing is translated (name the output cap ``max_tokens`` on the
    anthropic dialect, ``max_output_tokens`` on the openai / gemini dialects).
    Two transport-level necessities remain: the Anthropic Messages API has
    NO default for ``max_tokens`` (filled when ``params`` omits it), and
    the native progressive-thinking default -- ``with_native_thinking``
    lets callers that do not benefit from a reasoning phase (the JSON
    gates) opt out of it."""
    kwargs = {name: value for name, value in params.items() if value is not None}
    if kind == "anthropic":
        thinking = params.get("thinking")
        if thinking is None and with_native_thinking and "temperature" not in params:
            thinking = {"type": "enabled", "budget_tokens": _ANTHROPIC_THINKING_BUDGET}
        if thinking is not None:
            kwargs["thinking"] = thinking
        kwargs.setdefault("max_tokens", _ANTHROPIC_DEFAULT_MAX_TOKENS)
    return kwargs


def cache_body(cfg: dict[str, t.Any]) -> dict[str, t.Any]:
    """The extra_body with OpenAI's prompt-cache routing key folded in,
    UNCONDITIONALLY: ``prompt_cache_key`` improves the automatic prefix
    cache on the real API and is silently ignored by OpenAI-compatible
    servers that do not know it (LM Studio, vLLM, aggregators) -- the
    prompts here are byte-stable per mode+language by design, which is
    what makes prefix caching applicable anywhere.  The key buckets per
    model (LobeChat's user+model shape, minus the user dimension this
    server does not have).  Rides extra_body so no SDK signature is
    assumed."""
    body = dict(config.extra_body(cfg) or {})
    body.setdefault("prompt_cache_key", f"zjsearch-ai/{cfg.get('model')}")
    return body


def anthropic_cache_on(cfg: dict[str, t.Any]) -> bool:
    """Whether to mark Anthropic prompt-cache breakpoints: ON for every
    Anthropic-dialect endpoint by DEFAULT (LobeChat's stance -- the
    markers are part of the official block shape and gateways that forward
    blocks verbatim usually just work; the incremental breakpoints are
    what make the researcher loop cheap -- each turn re-reads the cached
    prefix at 0.1x), forced ON/OFF for any endpoint via the
    ``zjsearch.llm.cache_control`` setting (a gateway that validates
    strictly needs the off switch)."""
    flag = cfg.get("cache_control")
    if isinstance(flag, bool):
        return flag
    return True


def anthropic_cache_ttl(cfg: dict[str, t.Any]) -> dict[str, t.Any]:
    """The breakpoint TTL fragment: the official default is the 5-minute
    ephemeral (write at 1.25x base, refreshed on every hit); a deep
    research run's turns routinely sit MINUTES apart (tool execution,
    browser work), and a fixed-window implementation that does NOT
    refresh on hit expires the prefix between turns -- the whole
    conversation then re-reads at full price.  ``zjsearch.llm.cache_ttl:
    "1h"`` marks every breakpoint with the 1-hour retention instead
    (write at 2x base, the same 0.1x read): one saved mid-run miss pays
    for the write premium many times over.  The default stays the
    wire-native 5m marker -- a gateway that validates the ttl field
    strictly would 400 the WHOLE request, so the longer retention is
    strictly opt-in per deployment."""
    ttl = str(cfg.get("cache_ttl") or "").strip().lower()
    if ttl in ("1h", "3600"):
        return {"type": "ephemeral", "ttl": "1h"}
    return {"type": "ephemeral"}


def anthropic_cache_system(system_text: str, ttl: dict[str, t.Any] | None = None) -> list[dict[str, t.Any]]:
    """The system prompt as one cache-marked block: the breakpoint pins the
    byte-stable contract (role/identity/citations/markdown/voice -- the
    writer's ~3k tokens) plus the tools spec as the cached prefix."""
    return [{"type": "text", "text": system_text, "cache_control": ttl or {"type": "ephemeral"}}]


def anthropic_cache_tail(messages: list[dict[str, t.Any]], ttl: dict[str, t.Any] | None = None) -> None:
    """Mark the LAST content block of the final message as a cache
    breakpoint (Anthropic's incremental agent-loop pattern): the request
    before it is a prefix-cache hit, the new tail is written.  Anthropic
    allows 4 breakpoints; this design uses 3 (system, the last tool, and the message tail).  Mutates
    the pump's throwaway message list in place."""
    marker = ttl or {"type": "ephemeral"}
    if not messages:
        return
    content = messages[-1].get("content")
    if isinstance(content, str):
        messages[-1]["content"] = [{"type": "text", "text": content, "cache_control": marker}]
    elif isinstance(content, list) and content:
        content[-1] = {**content[-1], "cache_control": marker}


def gemini_cache_on(cfg: dict[str, t.Any]) -> bool:
    """Whether the gemini family may pool explicit CachedContent resources
    across runs (``sdk/gemini``'s pool): ON by DEFAULT for the supported
    generations -- 2.5 through 3.x per the context-caching docs' model
    list -- where the 90% read discount and the guaranteed residency
    outweigh the hourly storage bill (bounded by the 1h TTL with
    refresh-on-use); ``zjsearch.llm.gemini_cache: false`` turns the pool
    off entirely (implicit caching always applies regardless).  Gemini 4
    is not on the supported list yet (its cache control with TTL
    configuration lands 2027-01) and is served by implicit caching with
    the highest discount meanwhile."""
    flag = cfg.get("gemini_cache")
    if isinstance(flag, bool):
        return flag
    return True
