# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The Anthropic SDK factory -- the Messages API family.

The factory binds deployment config + base_url into an :class:`AnthropicSdk`
(chat pump with thinking-block capture, single-tier native structured
output; the family ships no embeddings API).  The wire internals port
from the former dialect module unchanged -- only the binding moved.
"""

import re
import queue
import typing as t

from anthropic import BadRequestError, UnprocessableEntityError  # pylint: disable=import-outside-toplevel

from .. import caching, usage
from ..config import extra_body, extra_headers, params
from . import clients
from .base import json_args_of, system_of

KIND = "anthropic"
JSON_TIERS = 1
"""one native tier: ``output_config.format`` speaks strict json_schema and
has no weaker native mode (the ``strict`` flag is accepted and ignored)."""


def _image(part: dict[str, t.Any]) -> dict[str, t.Any]:
    """OpenAI ``image_url`` content part -> Anthropic ``image`` block: the
    Messages API takes inline base64 / a URL source instead of a data URL."""
    url = str((part.get("image_url") or {}).get("url") or "")
    m = re.match(r"^data:(image/[^;,]+);base64,(.*)$", url, re.DOTALL)
    if m:
        return {"type": "image", "source": {"type": "base64", "media_type": m.group(1), "data": m.group(2)}}
    return {"type": "image", "source": {"type": "url", "url": url}}


def _message(message: dict[str, t.Any], thinking_on: bool) -> dict[str, t.Any]:
    """One chat message in Anthropic shape: text parts already match, image
    parts convert, and a canonical assistant tool-call message becomes
    ``tool_use`` content blocks."""
    calls = message.get("tool_calls")
    if calls:
        content: list[dict[str, t.Any]] = []
        if thinking_on:
            # a tool-use turn that reasoned REPLAYS its thinking blocks
            # (text + signature) ahead of everything else -- the API
            # validates the echo and rejects the request without it
            for block in message.get("reasoning_blocks") or []:
                if block.get("text") and block.get("signature"):
                    content.append(
                        {
                            "type": "thinking",
                            "thinking": str(block["text"]),
                            "signature": str(block["signature"]),
                        }
                    )
        text = message.get("content")
        if text:
            content.append({"type": "text", "text": str(text)})
        for tc in calls:
            fn = tc.get("function") or {}
            content.append(
                {
                    "type": "tool_use",
                    "id": str(tc.get("id") or ""),
                    "name": str(fn.get("name") or ""),
                    "input": json_args_of(fn.get("arguments")),
                }
            )
        return {"role": "assistant", "content": content}
    content = message.get("content")
    if not isinstance(content, list):
        return message
    parts = [_image(p) if p.get("type") == "image_url" else p for p in content]
    return {**message, "content": parts}


def _messages(messages: list[dict[str, t.Any]], thinking_on: bool) -> list[dict[str, t.Any]]:
    """The whole conversation in Messages-API shape.  Consecutive canonical
    ``tool`` results fold into ONE user message of ``tool_result`` blocks
    (the API wants every ``tool_use`` answered from the user side)."""
    out: list[dict[str, t.Any]] = []
    tool_blocks: list[dict[str, t.Any]] = []

    def flush() -> None:
        if tool_blocks:
            out.append({"role": "user", "content": list(tool_blocks)})
            tool_blocks.clear()

    for message in messages:
        if message.get("role") == "tool":
            tool_blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": str(message.get("tool_call_id") or ""),
                    "content": str(message.get("content") or ""),
                }
            )
            continue
        flush()
        if message.get("role") != "system":
            out.append(_message(message, thinking_on))
    flush()
    return out


class AnthropicSdk:
    """The bound Anthropic family surface."""

    json_tiers = JSON_TIERS

    def __init__(self, cfg: dict[str, t.Any], base: str, family: str):
        self.cfg = cfg
        self.base = base
        self.family = family

    @property
    def kind(self) -> str:
        return KIND

    async def pump(  # pylint: disable=too-many-branches, too-many-statements, too-many-locals
        self,
        messages: list[dict[str, t.Any]],
        events: "queue.Queue[tuple[str, t.Any]]",
        relay_reasoning: bool = False,
        tools: list[dict[str, t.Any]] | None = None,
    ) -> None:
        """The Messages-API pump: relay ``text_delta`` and -- when
        ``relay_reasoning`` is set -- ``thinking_delta`` events.  ``tool_use``
        blocks stream as ``content_block_start`` + ``input_json_delta``
        fragments, collected per block index.  The message's ``stop_reason``
        and usage land in one terminal ``("finish", meta)`` event."""
        cfg = self.cfg
        client = clients.anthropic_client(cfg, self.base, family=self.family)
        tool_specs: list[dict[str, t.Any]] = (
            [
                {
                    "name": tool["name"],
                    "description": tool.get("description") or "",
                    "input_schema": tool.get("inputSchema"),
                }
                for tool in tools
            ]
            if tools
            else []
        )
        system_text = system_of(messages)
        system: t.Any = system_text or None
        wire_kwargs = caching.model_kwargs(params(cfg), KIND)
        thinking_on = (
            isinstance(wire_kwargs.get("thinking"), dict) and str(wire_kwargs["thinking"].get("type")) == "enabled"
        )
        msgs = _messages(messages, thinking_on)
        ttl = caching.anthropic_cache_ttl(cfg)
        if caching.anthropic_cache_on(cfg):
            # explicit prompt caching, LobeChat's THREE anchors (system, last
            # tool, last message -- 3 of Anthropic's 4 breakpoints, no
            # bookkeeping): the tools spec is the run's biggest byte-stable
            # prefix and the last-tool marker anchors it ahead of the system
            # block; the tail breakpoint makes every researcher turn a
            # prefix-hit plus a small tail write
            if system_text:
                system = caching.anthropic_cache_system(system_text, ttl)
            if tool_specs:
                tool_specs[-1] = {**tool_specs[-1], "cache_control": ttl}
            caching.anthropic_cache_tail(msgs, ttl)
        extra: dict[str, t.Any] = {"tools": tool_specs} if tool_specs else {}
        kwargs: dict[str, t.Any] = {
            "model": str(cfg.get("model")),
            "system": system,
            "messages": msgs,
            "stream": True,
            "timeout": clients.sdk_timeout(),
            "extra_headers": extra_headers(cfg),
            "extra_body": extra_body(cfg),
            **wire_kwargs,
            **extra,
        }
        try:
            stream = await client.messages.create(**kwargs)
        except (BadRequestError, UnprocessableEntityError):
            # an endpoint that rejects the NATIVE thinking default (gateways to
            # non-Anthropic backends mostly) still streams -- retry once without
            # it AND without the reasoning echo (the echo is only valid when the
            # request enables thinking).  A user-SET thinking param that errors
            # lands here too: their configuration is simply not supported by
            # the endpoint.
            kwargs.pop("thinking", None)
            kwargs["messages"] = _messages(messages, False)
            if caching.anthropic_cache_on(cfg):
                # the rebuild from the RAW list dropped the tail breakpoint
                # the first pass applied -- without re-stamping it this
                # turn re-writes the whole history at full price
                caching.anthropic_cache_tail(kwargs["messages"], ttl)
            stream = await client.messages.create(**kwargs)
        calls: dict[int, dict[str, str]] = {}
        finish: str | None = None
        input_tokens = 0
        output_tokens = 0
        cached_tokens = 0
        cache_write_tokens = 0
        model: str | None = None
        thinking_blocks: list[dict[str, str]] = []
        current_thinking: dict[str, str] | None = None
        try:
            async for event in stream:
                if event.type == "message_start":
                    usage_meta = getattr(event.message, "usage", None)
                    # the API-REPORTED model id (what the endpoint actually ran)
                    model = str(getattr(event.message, "model", "") or "") or None
                    if usage_meta is not None:
                        input_tokens = int(getattr(usage_meta, "input_tokens", 0) or 0)
                        # the cache counters ride message_start (reads at 0.1x,
                        # writes at 1.25x -- the incremental agent-loop pattern's
                        # whole point is a fat read number here)
                        cached_tokens = int(getattr(usage_meta, "cache_read_input_tokens", 0) or 0)
                        cache_write_tokens = int(getattr(usage_meta, "cache_creation_input_tokens", 0) or 0)
                    continue
                if event.type == "message_delta":
                    usage_meta = getattr(event, "usage", None)
                    if usage_meta is not None:
                        if getattr(usage_meta, "output_tokens", None):
                            output_tokens = int(usage_meta.output_tokens or 0)
                        # the CACHE counters ride message_delta on compatible
                        # gateways (the token-plan anthropic surface puts
                        # cache_read/creation here and leaves message_start
                        # with bare input/output -- the live wire test
                        # 2026-12: the real run's 700k-token research billed
                        # at full price WHILE its prefixes were hitting the
                        # cache, invisible because the counters were read
                        # from message_start only).  A non-None delta value
                        # wins; the official API reports them on
                        # message_start and keeps delta's None -- both
                        # shapes land.
                        cache_read = getattr(usage_meta, "cache_read_input_tokens", None)
                        if cache_read is not None:
                            cached_tokens = int(cache_read or 0)
                        cache_created = getattr(usage_meta, "cache_creation_input_tokens", None)
                        if cache_created is not None:
                            cache_write_tokens = int(cache_created or 0)
                    stop_reason = getattr(event.delta, "stop_reason", None)
                    if stop_reason:
                        finish = usage.ANTHROPIC_STOP_REASONS.get(str(stop_reason), str(stop_reason))
                    continue
                if event.type == "content_block_start":
                    block = event.content_block
                    if getattr(block, "type", "") == "tool_use":
                        calls[event.index] = {"id": str(block.id or ""), "name": str(block.name or ""), "arguments": ""}
                    elif getattr(block, "type", "") == "thinking":
                        # capture the thinking BLOCK (text + signature): the
                        # Messages API validates that a tool-use turn replays its
                        # thinking blocks on the next request
                        current_thinking = {"text": "", "signature": ""}
                    continue
                if event.type == "content_block_stop":
                    if current_thinking is not None:
                        thinking_blocks.append(current_thinking)
                        current_thinking = None
                    continue
                if event.type != "content_block_delta":
                    continue
                delta = event.delta
                # delta is a discriminated union (text_delta / thinking_delta /
                # signature_delta / input_json_delta / citations_delta) -- only
                # the first two carry prose; bare attribute access on the others
                # killed the whole stream (SignatureDelta has no .text)
                if delta.type == "thinking_delta":
                    if current_thinking is not None:
                        current_thinking["text"] += str(delta.thinking or "")
                    if relay_reasoning and delta.thinking:
                        events.put(("think", str(delta.thinking)))
                elif delta.type == "signature_delta":
                    if current_thinking is not None and delta.signature:
                        current_thinking["signature"] += str(delta.signature)
                elif delta.type == "text_delta" and delta.text:
                    events.put(("delta", str(delta.text)))
                elif delta.type == "input_json_delta":
                    slot = calls.get(event.index)
                    if slot is not None and delta.partial_json:
                        slot["arguments"] += str(delta.partial_json)
            if calls:
                events.put(("tool_calls", [calls[index] for index in sorted(calls)]))
            usage_meta = (
                {
                    # the AGGREGATE prompt total (miss + cache reads + cache
                    # writes) -- anthropic's input_tokens excludes the cache
                    # parts while openai/gemini/dashscope report inclusive,
                    # and the canonical usage contract (usage.py) is ONE
                    # shape: the client's hit rate reads cached/input
                    "input": input_tokens + cached_tokens + cache_write_tokens,
                    "output": output_tokens,
                    "thoughts": None,
                    "cached": cached_tokens,
                    "cache_write": cache_write_tokens,
                    # the thinking blocks ride the finish meta so the agent loop
                    # can echo them back on the next request (signature included)
                    "thinking_blocks": thinking_blocks,
                }
                if (input_tokens or output_tokens)
                else None
            )
            events.put(("finish", {"finish": finish, "usage": usage_meta, "model": model}))
        finally:
            await stream.close()

    async def json_completion(  # pylint: disable=unused-argument
        self,
        messages: list[dict[str, t.Any]],
        name: str,
        schema: dict[str, t.Any],
        strict: bool,
    ) -> tuple[str, dict[str, t.Any] | None]:
        client = clients.anthropic_client(self.cfg, self.base, family=self.family)
        # the deployment's params may carry their own ``output_config``
        # (an effort knob) -- MERGE it under the gate's format key instead
        # of passing both (a duplicate kwarg is a TypeError)
        gate_kwargs = caching.model_kwargs(params(self.cfg), KIND, with_native_thinking=False)
        user_output = gate_kwargs.pop("output_config", None)
        output = {"format": {"type": "json_schema", "schema": schema}}
        if isinstance(user_output, dict):
            output = {**user_output, **output}
        # the SAME cache anchors the pump uses (system + tail) -- the gate
        # prompts are byte-stable per gate+schema, so the recurring ones
        # (the judge systems, the extractor's fat schemas) re-read at
        # 0.1x; below the model's minimum cacheable length the markers
        # are simply inert
        system_text = system_of(messages)
        system: t.Any = system_text or None
        gate_msgs = _messages(messages, False)
        ttl = caching.anthropic_cache_ttl(self.cfg)
        if caching.anthropic_cache_on(self.cfg):
            if system_text:
                system = caching.anthropic_cache_system(system_text, ttl)
            caching.anthropic_cache_tail(gate_msgs, ttl)
        response = await client.messages.create(
            model=str(self.cfg.get("model")),
            system=system,
            messages=gate_msgs,
            output_config=output,
            timeout=clients.sdk_timeout(),
            extra_headers=extra_headers(self.cfg),
            extra_body=extra_body(self.cfg),
            **gate_kwargs,
        )
        text = "".join(str(block.text) for block in response.content or [] if getattr(block, "type", "") == "text")
        raw_usage = getattr(response, "usage", None)
        usage_meta = (
            {
                # the AGGREGATE prompt total (the pump's canonical shape --
                # anthropic's raw input_tokens excludes the cache parts)
                "input": (
                    int(getattr(raw_usage, "input_tokens", 0) or 0)
                    + int(getattr(raw_usage, "cache_read_input_tokens", 0) or 0)
                    + int(getattr(raw_usage, "cache_creation_input_tokens", 0) or 0)
                ),
                "output": int(getattr(raw_usage, "output_tokens", 0) or 0),
                "thoughts": None,
                "cached": int(getattr(raw_usage, "cache_read_input_tokens", 0) or 0),
                "cache_write": int(getattr(raw_usage, "cache_creation_input_tokens", 0) or 0),
            }
            if raw_usage is not None
            else None
        )
        return text, usage_meta

    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError("the Anthropic family ships no embeddings API")


def factory(  # pylint: disable=unused-argument
    cfg: dict[str, t.Any], base: str, kind: str = KIND, family: str = "anthropic"
) -> AnthropicSdk:
    """The Anthropic family factory: config + base_url bound into one
    callable surface."""
    return AnthropicSdk(cfg, base, family)
