# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The SDK registry: ONE factory per family, centrally managed.

:py:func:`resolve` binds deployment config into the family's SDK surface
(:py:func:`llm.sdk.openai.factory` and friends).  ``family`` separates
client cache namespaces -- the chat transport and the embedding feature
can share a base_url while carrying different keys, and never share a
cached client.

The ``zjsearch.llm.sdk`` values (canonical after ``config.SDK_ALIASES``):
``openai.chat_completions`` / ``openai.responses`` / ``anthropic`` /
``gemini`` / ``dashscope``.  Adding a family means adding one module here with a
``factory(cfg, base, kind, family)`` plus one registry line in
:py:func:`resolve`.
"""

import logging
import queue
import typing as t

from .. import accounts
from .. import config
from .. import retry as retry_policy
from .anthropic import AnthropicSdk, factory as anthropic_factory
from .ark import ArkSdk, factory as ark_factory
from .dashscope import DashscopeSdk, factory as dashscope_factory
from .gemini import GeminiSdk, factory as gemini_factory
from .openai import OpenaiSdk, factory as openai_factory

logger = logging.getLogger(__name__)

SDK_PACKAGES = config.SDK_PACKAGES
"""Re-exported: the import name each canonical kind needs (the install
gates' ``sdk_missing`` check)."""


class _CountingQueue:
    """The commit boundary's counter: every event the pump hands over
    counts as committed -- a failure AFTER the first event means the
    stream was alive and never retries (the consumer already saw it)."""

    __slots__ = ("_sink", "committed")

    def __init__(self, sink: "queue.Queue[t.Any]") -> None:
        self._sink = sink
        self.committed = 0

    def put(self, item: t.Any) -> None:
        self.committed += 1
        self._sink.put(item)


class Sdk:
    """The structural surface every family factory returns -- the
    framework programs against THIS, never against a concrete family.

    - ``kind`` / ``base`` -- the resolved wire kind and endpoint base.
    - ``json_tiers`` -- how many native structured-output attempts
      :py:func:`llm.jsongate.json_completion` should try.
    - ``pump(messages, events, relay_reasoning, tools)`` (async) -- drive
      the SDK stream into the queue (the LlmStream contract).
    - ``json_completion(messages, name, schema, strict) -> (text, usage)``
      (async).
    - ``embed(texts) -> (vectors, usage)`` (async; non-embedding families
      raise).

    THE USAGE CAPTURE LIVES HERE (one funnel, every family): a bound
    ``account`` (the run's spend ledger) sees EVERY ``json_completion``
    and ``embed`` this surface resolves -- the gate completions fold into
    the ``gates`` bucket, the embedding batches into ``embedding`` --
    regardless of which family served them, and a family added tomorrow
    reports through the same two lines.  The chat pumps stay OUT (their
    usage rides the finish meta into the loop's Tally -- recording here
    would double-count), and the decision families record inside their
    own ``decide`` surfaces (the ledger binds at THEIR factories).
    """

    kind: str
    base: str
    json_tiers: int

    def __init__(self, impl: t.Any, kind: str, base: str, account: t.Any = None):
        self._impl = impl
        self.kind = kind
        self.base = base
        self.json_tiers = int(getattr(impl, "json_tiers", 1))
        # the run's spend ledger (llm.accounts.ModelAccount) -- the
        # wrapper folds every capture-shaped call into it.  None is a
        # ROUTING choice, not an escape: those captures fold into the
        # process-wide SERVER_LEDGER (the browser proxies, the standalone
        # routes, and any caller that forgot to pass the account)
        self.account = account

    async def pump(
        self,
        messages: list[dict[str, t.Any]],
        events: "queue.Queue[tuple[str, t.Any]]",
        relay_reasoning: bool = False,
        tools: list[dict[str, t.Any]] | None = None,
    ) -> None:
        """The family pump behind ONE retry boundary: a request failure
        BEFORE its first committed event is retried invisibly (status /
        Retry-After classified, jittered exponential backoff); once the
        stream was alive the failure propagates to the loop's own
        recovery paths."""

        bridge = _CountingQueue(events)

        async def run() -> None:
            bridge.committed = 0  # the boundary is PER ATTEMPT
            await self._impl.pump(messages, bridge, relay_reasoning, tools)

        await retry_policy.with_retry(
            run,
            committed=lambda: bridge.committed,
            label=f"{self.kind} stream",
        )

    async def json_completion(
        self,
        messages: list[dict[str, t.Any]],
        name: str,
        schema: dict[str, t.Any],
        strict: bool,
    ) -> tuple[str, dict[str, t.Any] | None]:
        text, usage = await self._impl.json_completion(messages, name, schema, strict)
        # the capture point: every RESOLVED completion folds in -- a tier
        # whose payload failed the parse already spent its tokens (the
        # gate retries it), so recording lands before the caller's parse,
        # per attempt.  NO account is a routing choice, not an escape:
        # record_spend folds into the process-wide SERVER_LEDGER then.
        if usage:
            accounts.record_spend(
                self.account,
                "gates",
                input=int(usage.get("input") or 0),
                output=int(usage.get("output") or 0),
            )
        return text, usage

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], dict[str, t.Any] | None]:
        vectors, usage = await self._impl.embed(texts)
        # the token-billed families carry ``input``; the character-billed
        # one (gemini) carries ``chars`` -- each folds under its own name
        if usage:
            spend: dict[str, int] = {"tokens": int(usage.get("input") or 0)}
            if usage.get("chars"):
                spend["chars"] = int(usage["chars"])
            accounts.record_spend(self.account, "embedding", **spend)
        return vectors, usage


def resolve(cfg: dict[str, t.Any], family: str | None = None, account: t.Any = None) -> Sdk:
    """The configured family's bound SDK surface.  ``family`` overrides the
    client cache namespace (the embedding service passes ``"embedding"``);
    the default namespaces per family (``openai`` / ``anthropic`` /
    ``gemini``) keep the chat transport's cache shape.  ``account`` (the
    run's spend ledger) binds the wrapper's usage capture -- every
    ``json_completion`` / ``embed`` through this surface folds into it."""
    kind, base = config.endpoint(cfg)
    if kind in ("openai.chat_completions", "openai.responses"):
        impl = openai_factory(cfg, base, kind, family or "openai")
    elif kind == "anthropic":
        impl = anthropic_factory(cfg, base, kind, family or "anthropic")
    elif kind == "dashscope":
        impl = dashscope_factory(cfg, base, kind, family or "dashscope")
    elif kind == "ark":
        impl = ark_factory(cfg, base, kind, family or "ark")
    else:
        impl = gemini_factory(cfg, base, kind, family or "gemini")
    return Sdk(impl, kind, base, account=account)


def sdk_missing(cfg: dict[str, t.Any]) -> str | None:
    """The missing SDK package for the configured family, or ``None`` when
    it imports (the install gate the routes share)."""
    return config.sdk_missing(cfg)


__all__ = [
    "SDK_PACKAGES",
    "AnthropicSdk",
    "ArkSdk",
    "DashscopeSdk",
    "GeminiSdk",
    "OpenaiSdk",
    "Sdk",
    "resolve",
    "sdk_missing",
]
