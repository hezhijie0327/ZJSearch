# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The google-genai SDK factory -- the Gemini family.

The factory binds deployment config + base_url into a :class:`GeminiSdk`
(generate_content stream pump with thought-part capture, single-tier
native structured output, and the family's embeddings API).  The wire
internals port from the former dialect module unchanged -- only the
binding moved.

THE EXPLICIT CACHE POOL (``zjsearch.llm.gemini_cache``): the supported
generations (2.5 through 3.x -- Gemini 4 gains cache control with TTL
configuration only from 2027-01 and rides implicit caching meanwhile)
also get a REAL CachedContent per byte-stable system+tools prefix,
pooled across runs (one resource per prefix per process, keyed by
base+key+model+content digest): every turn of every run re-reads the
fat prefix at the cached rate even where the implicit cache would have
evicted them.  THE POOL NEVER SITS ON A TURN: a cold miss spawns the
create in the BACKGROUND and the turn rides the plain request (implicit
caching covers the interim), later turns reference the resource; a hit
past half the TTL spawns the background re-arm.  The lifecycle is
self-bounding -- a 1h TTL, the storage bill never runs past the last
hit plus an hour; a create refusal (the wrong generation, a gateway
without the caches routes, a prefix below the model's minimum) is
remembered per key and the pool stays out; a STALE reference that fails
the stream start is dropped in place and the same turn retries plain.
The gate completions (``json_completion``) stay out -- their prefixes
ride below the minimum cacheable length and implicit caching covers
them.
"""

import asyncio
import base64
import hashlib
import json
import logging
import re
import queue
import time
import typing as t

from .. import accounts, caching, usage
from ..config import dimensions, embedding_passthrough, params
from . import clients
from .base import json_args_of, system_of

KIND = "gemini"
JSON_TIERS = 1
"""one native tier: ``response_json_schema`` (the ``strict`` flag is
accepted and ignored)."""

logger = logging.getLogger(__name__)

_MAGIC_THOUGHT_SIGNATURE = b"skip_thought_signature_validator"
"""Gemini 2.5+/3 return ``thoughtSignature`` values on their parts and
VALIDATE that multi-turn conversations (and function-calling loops) echo
them back -- a replayed history without the signatures is rejected.  The
agent loop replays history every turn but does not store the realtime
signatures, so every part this dialect synthesizes carries LobeHub's
magic bypass literal instead (the value Vertex AI also accepts).
@see https://ai.google.dev/gemini-api/docs/thought-signatures"""

_THINKING_CAPABLE = re.compile(r"gemini-(\d+)(?:\.(\d+))?", re.IGNORECASE)
"""Gemini 2.5+ generation models return thought parts when
``thinkingConfig.includeThoughts`` is set; older generations either
ignore or reject the flag, so the native visibility injection is
version-gated (LobeHub's model-version sniff)."""

_CACHE_TTL = "3600s"
"""The pooled cache's lifetime (the API's own default): a hit past half
the age re-arms it through ``caches.update``, and anything idle simply
expires -- the storage bill never runs past the last hit plus an hour,
no sweeper."""

_CACHE_TTL_SECONDS = 3600.0
_CACHE_REFRESH_AT = 1800.0
_CACHE_REFUSED_MAX = 256
"""The refusal set's cap: a gateway refusing creates mints one mark per
prefix; past the cap the set resets (the refused gateway's keys re-probe
-- one wasted call each, bounded)."""
_CACHE_MIN_CHARS = 24_000
"""The stable prefix's floor (~6k tokens of English): below it the
request cannot meet even the smallest generation's minimum cacheable
length (6,144 tokens on the 3.x flashes, 4,096 elsewhere), so the pool
stays out and implicit caching covers the prefix."""

_CACHE_POOL: dict[tuple[str, str, str, str], dict[str, t.Any]] = {}
_CACHE_PENDING: set[tuple[str, str, str, str]] = set()
_CACHE_REFUSED: set[tuple[str, str, str, str]] = set()
"""The pool is process state on the shared loop only (every pump runs
there), keyed ``(base, api_key, model, prefix-digest)``; ``_PENDING``
marks the background creates in flight (a miss while one is running
just stays out -- implicit caching serves the interim turns);
``_REFUSED`` remembers the keys whose create call was rejected so one
wrong-generation deployment pays the 400 exactly once per prefix."""


def _thinking_capable(model: str) -> bool:
    match = _THINKING_CAPABLE.search(model or "")
    if not match:
        return False
    major, minor = int(match.group(1)), int(match.group(2) or 0)
    return major > 2 or (major == 2 and minor >= 5)


def _cache_capable(model: str) -> bool:
    """Explicit caching's supported generations: 2.5 through 3.x per the
    context-caching docs' model list.  Gemini 4 is NOT on it (its cache
    control with TTL configuration lands 2027-01; implicit caching --
    with the HIGHEST discount, 95% -- serves it meanwhile), and a name
    the version sniff cannot read rides the fail-open (one create
    attempt, remembered on refusal)."""
    match = _THINKING_CAPABLE.search(model or "")
    if not match:
        return True
    major, minor = int(match.group(1)), int(match.group(2) or 0)
    return major <= 3 and (major != 2 or minor >= 5)


def _cache_key(base: str, api_key: str, model: str, system: str, tools_json: str) -> tuple[str, str, str, str]:
    """The FLAT pool key ``(base, api_key, model, prefix-digest)``: the
    digest names the byte-stable system+tools content, so a prompt or
    toolset change mints a fresh resource and the old one expires by
    TTL.  (Flat on purpose -- an unpacking split of the endpoint triple
    from the digest was the bug that collapsed every prefix of one
    endpoint into a single pool entry.)"""
    digest = hashlib.sha1(f"{model}\x00{system}\x00{tools_json}".encode("utf-8")).hexdigest()
    return base, api_key, model, digest


async def _cache_create_bg(
    client: t.Any, model: str, key: tuple[str, str, str, str], system: str, declarations: t.Any
) -> None:
    """The BACKGROUND half of the pool: the create call never sits on a
    turn's critical path (a gateway took 10-24s for one -- the first
    turn would pay it every cold start).  The turn that missed spawns
    this and rides the plain request (implicit caching covers the
    interim); when the resource lands it joins the pool and LATER turns
    reference it.  A refusal is remembered (the wrong generation, a
    gateway without the caches routes) and the pool stays out for the
    key."""
    try:
        cached = await client.aio.caches.create(
            model=model,
            config={
                "system_instruction": system,
                "tools": declarations,
                "ttl": _CACHE_TTL,
                "display_name": f"zjsearch-{key[3][:8]}",
            },
        )
    except Exception as exc:  # pylint: disable=broad-except
        _CACHE_REFUSED.add(key)
        logger.warning(
            "zjsearch_ai: gemini explicit cache refused for %s (%.140s) -- implicit caching stands",
            model,
            str(exc),
        )
        return
    finally:
        # the pending mark is a DEDUPE gate for concurrent cold starts, not a
        # state: left in it would block this prefix from ever pooling again
        # (the empty-name/refusal early returns never removed it once)
        _CACHE_PENDING.discard(key)
        _sweep_dead_pools()
    name = str(getattr(cached, "name", "") or "")
    if not name:
        return
    created = time.monotonic()
    _CACHE_POOL[key] = {"name": name, "created": created, "deadline": created + _CACHE_TTL_SECONDS}
    logger.debug("zjsearch_ai: gemini explicit cache pooled: %s", name)


def _sweep_dead_pools() -> None:
    """Drop expired pool entries and stale refusal/pending marks: the
    pools key on the system digest (which carries <today>), so without a
    sweep they grow one entry per prefix per day for the process's life."""
    now = time.monotonic()
    for key in [k for k, v in _CACHE_POOL.items() if now >= v["deadline"]]:
        _CACHE_POOL.pop(key, None)
    if len(_CACHE_REFUSED) > _CACHE_REFUSED_MAX:
        _CACHE_REFUSED.clear()


async def _cache_rearm_bg(client: t.Any, key: tuple[str, str, str, str]) -> None:
    """The background re-arm: ``caches.update`` with the same TTL moves
    the resource's expiry to now+1h.  The pool entry is marked re-armed
    OPTIMISTICALLY before the call (a busy prefix must not queue on it);
    if the call fails the mismatch only means a later turn hits the
    stale-reference drop and rebuilds -- the pump's own recovery."""
    entry = _CACHE_POOL.get(key)
    if entry is None:
        return
    now = time.monotonic()
    entry["created"] = now
    entry["deadline"] = now + _CACHE_TTL_SECONDS
    try:
        await client.aio.caches.update(name=entry["name"], config={"ttl": _CACHE_TTL})
    except Exception as exc:  # pylint: disable=broad-except
        logger.debug("zjsearch_ai: gemini cache re-arm skipped: %r", exc)


async def _cached_content(
    client: t.Any,
    cfg: dict[str, t.Any],
    base: str,
    system: str,
    tools: list[dict[str, t.Any]],
    declarations: t.Any,
) -> tuple[str | None, tuple[str, str, str, str] | None]:
    """The pooled CachedContent name for this request's stable prefix,
    or ``(None, key)`` when the pool stays out (flag off, unsupported
    generation, prefix below the floor, create refused or still building
    in the background).  NEVER a blocking side call: a miss spawns the
    background create and the turn rides the plain request (implicit
    caching covers the interim turns), a hit past half the TTL spawns
    the background re-arm.  ``key`` rides back even on a ``None`` name
    so the pump's stale-reference recovery can pop the entry."""
    if not caching.gemini_cache_on(cfg) or not system:
        return None, None
    model = str(cfg.get("model") or "")
    if not _cache_capable(model):
        return None, None
    tools_json = json.dumps(tools or [], sort_keys=True, ensure_ascii=False, default=str)
    if len(system) + len(tools_json) < _CACHE_MIN_CHARS:
        return None, None
    key = _cache_key(base, str(cfg.get("api_key") or ""), model, system, tools_json)
    if key in _CACHE_REFUSED:
        return None, key
    now = time.monotonic()
    entry = _CACHE_POOL.get(key)
    if entry is not None:
        if now < entry["deadline"]:
            if now - entry["created"] >= _CACHE_REFRESH_AT:
                asyncio.get_running_loop().create_task(_cache_rearm_bg(client, key))
            return str(entry["name"]), key
        _CACHE_POOL.pop(key, None)
    if key not in _CACHE_PENDING:
        _CACHE_PENDING.add(key)
        asyncio.get_running_loop().create_task(_cache_create_bg(client, model, key, system, declarations))
    return None, key


def _content_config(
    cfg: dict[str, t.Any],
    system: str | None,
    *,
    native_thinking: bool,
    **extra: t.Any,
) -> t.Any:
    """The GenerateContentConfig of one request: the ``params``-derived
    kwargs plus the NATIVE progressive-thinking visibility -- Gemini does
    not return thought parts unless ``thinkingConfig.includeThoughts`` is
    set (the user's own budget passes through; the JSON gates opt out)."""
    from google.genai import types  # pylint: disable=import-outside-toplevel

    kwargs = caching.model_kwargs(params(cfg), KIND, with_native_thinking=native_thinking)
    if native_thinking and _thinking_capable(str(cfg.get("model") or "")):
        thinking = dict(kwargs.get("thinking_config") or {})
        thinking.setdefault("include_thoughts", True)
        kwargs["thinking_config"] = thinking
    return types.GenerateContentConfig(system_instruction=system, **kwargs, **extra)


def _messages(messages: list[dict[str, t.Any]]) -> tuple[t.Any, list[t.Any]]:
    """(system_instruction, contents) in google-genai shape: text parts pass
    through, inline base64 images become ``Part.from_bytes`` blocks -- the
    Gemini API takes no remote image references on this path.  Assistant
    tool calls become ``function_call`` parts (role ``model``), canonical
    ``tool`` results ``function_response`` parts (role ``user``).  Every
    part carries the magic ``thoughtSignature`` bypass -- replayed history
    without echoed signatures is rejected by the API."""
    from google.genai import types  # pylint: disable=import-outside-toplevel

    system = system_of(messages)
    contents: list[t.Any] = []
    for message in messages:
        role = message.get("role")
        if role == "system":
            continue
        if role == "tool":
            contents.append(
                types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            function_response=types.FunctionResponse(
                                name=str(message.get("name") or "tool"),
                                response={"result": str(message.get("content") or "")},
                            ),
                            thought_signature=_MAGIC_THOUGHT_SIGNATURE,
                        )
                    ],
                )
            )
            continue
        parts: list[t.Any] = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            signature_b64 = tc.get("thought_signature")
            signature = base64.b64decode(signature_b64) if signature_b64 else _MAGIC_THOUGHT_SIGNATURE
            parts.append(
                types.Part(
                    function_call=types.FunctionCall(
                        name=str(fn.get("name") or ""), args=json_args_of(fn.get("arguments"))
                    ),
                    thought_signature=signature,
                )
            )
        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    parts.append(types.Part(text=str(part.get("text")), thought_signature=_MAGIC_THOUGHT_SIGNATURE))
                elif part.get("type") == "image_url":
                    m = re.match(
                        r"^data:(image/[^;,]+);base64,(.*)$",
                        str((part.get("image_url") or {}).get("url") or ""),
                        re.DOTALL,
                    )
                    if m:
                        parts.append(
                            types.Part(
                                inline_data=types.Blob(data=base64.b64decode(m.group(2)), mime_type=m.group(1)),
                                thought_signature=_MAGIC_THOUGHT_SIGNATURE,
                            )
                        )
                    else:
                        logger.warning("zjsearch_ai: gemini dialect skips a non-inline image part")
        elif content:
            parts.append(types.Part(text=str(content), thought_signature=_MAGIC_THOUGHT_SIGNATURE))
        if parts:
            contents.append(types.Content(role="model" if role == "assistant" else "user", parts=parts))
    return system or None, contents


class GeminiSdk:
    """The bound Gemini family surface."""

    json_tiers = JSON_TIERS

    def __init__(self, cfg: dict[str, t.Any], base: str, family: str, account: t.Any = None):
        self.cfg = cfg
        self.base = base
        self.family = family
        # the run's spend ledger -- only the DECISION surface records (the
        # chat/embedding usage rides the SDK wrapper's capture)
        self.account = account

    @property
    def kind(self) -> str:
        return KIND

    async def pump(  # pylint: disable=too-many-locals, too-many-branches, too-many-statements
        self,
        messages: list[dict[str, t.Any]],
        events: "queue.Queue[tuple[str, t.Any]]",
        relay_reasoning: bool = False,
        tools: list[dict[str, t.Any]] | None = None,
    ) -> None:
        """The Gemini pump: relay chunk text; thought parts (Gemini 2.5
        thinking) become think events.  ``functionCall`` parts arrive fully
        formed (no fragment assembly) and collect into one tool_calls event;
        the API has no call ids, so stable synthetic ones are assigned.  The
        candidates' ``finishReason`` and ``usageMetadata`` land in one
        terminal ``("finish", meta)`` event.  The stable prefix rides the
        explicit cache pool when it can (``_cached_content``): the request
        then carries ``cached_content`` INSTEAD of the system instruction
        and the tools -- they live in the resource -- and a stale
        reference that fails the stream start is dropped and the same
        turn retried plain (the pool's entry went with it)."""
        from google.genai import types  # pylint: disable=import-outside-toplevel

        cfg = self.cfg
        client = clients.gemini_client(cfg, self.base, family=self.family)
        system, contents = _messages(messages)
        # the declarations take an OpenAPI-schema dict; lowercase JSON-schema
        # type names are accepted by the v1beta API.  The neutral spec is
        # MCP-shaped (inputSchema) -- map the fields explicitly, the
        # annotations hints are not a Gemini declaration field.
        declarations: list[t.Any] = (
            [
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=tool["name"],
                            description=tool.get("description") or "",
                            parameters=tool.get("inputSchema"),
                        )
                        for tool in tools
                    ]
                )
            ]
            if tools
            else []
        )
        cache_name, cache_key = await _cached_content(client, cfg, self.base, system or "", tools or [], declarations)
        if cache_name:
            genai_config = _content_config(cfg, None, native_thinking=True, cached_content=cache_name)
        else:
            genai_config = _content_config(cfg, system, native_thinking=True)
            if declarations:
                genai_config.tools = declarations
        try:
            stream = await client.aio.models.generate_content_stream(
                model=str(cfg.get("model")), contents=contents, config=genai_config
            )
        except Exception:
            if not cache_name:
                raise
            # the pooled reference went stale (expired early, swept, a
            # gateway that lost it) -- drop the entry and rerun the turn
            # on its own system+tools; the pool refills on a later turn
            if cache_key is not None:
                _CACHE_POOL.pop(cache_key, None)
            logger.warning("zjsearch_ai: gemini cached-content reference failed -- retrying the turn plain")
            genai_config = _content_config(cfg, system, native_thinking=True)
            if declarations:
                genai_config.tools = declarations
            stream = await client.aio.models.generate_content_stream(
                model=str(cfg.get("model")), contents=contents, config=genai_config
            )
        calls: list[dict[str, str]] = []
        finish: str | None = None
        usage_meta: dict[str, t.Any] | None = None
        model: str | None = None
        try:
            async for chunk in stream:
                if model is None:
                    # the API-REPORTED model version (riders on every chunk)
                    model = str(getattr(chunk, "model_version", "") or "") or None
                meta = getattr(chunk, "usage_metadata", None)
                if meta is not None:
                    thoughts = getattr(meta, "thoughts_token_count", None)
                    cached = getattr(meta, "cached_content_token_count", None)
                    usage_meta = {
                        "input": int(getattr(meta, "prompt_token_count", 0) or 0),
                        "output": int(getattr(meta, "candidates_token_count", 0) or 0),
                        "thoughts": int(thoughts) if thoughts else None,
                        "cached": int(cached) if cached else 0,
                        "cache_write": 0,
                    }
                candidates = chunk.candidates or []
                if candidates:
                    reason = getattr(candidates[0], "finish_reason", None)
                    if reason:
                        name = getattr(reason, "name", None) or str(reason)
                        finish = usage.GEMINI_FINISH_REASONS.get(name, name.lower())
                parts = candidates[0].content.parts if candidates and candidates[0].content else []
                for part in parts or []:
                    fc = getattr(part, "function_call", None)
                    if fc is not None and getattr(fc, "name", None):
                        call: dict[str, str] = {
                            "id": f"call_{len(calls)}",
                            "name": str(fc.name),
                            "arguments": json.dumps(dict(fc.args or {})),
                        }
                        # Gemini 3 validates that function calls carry their
                        # thought signature back on the next request -- capture
                        # the REAL one (b64 str) for the canonical history
                        signature = getattr(part, "thought_signature", None)
                        if signature:
                            call["thought_signature"] = base64.b64encode(signature).decode()
                        calls.append(call)
                        continue
                    if not part.text:
                        continue
                    if part.thought:
                        if relay_reasoning:
                            events.put(("think", str(part.text)))
                    else:
                        events.put(("delta", str(part.text)))
        finally:
            # a cancelled pump (idle timeout, client disconnect, budget) must
            # not abandon the SDK generator with its HTTP connection open --
            # every sibling pump closes in a finally.  google-genai's stream
            # is an ASYNC GENERATOR: aclose(), not close() (a bare .close()
            # raised AttributeError out of this finally and swallowed the
            # finish event the body had already queued).
            closer = getattr(stream, "aclose", None) or getattr(stream, "close", None)
            if closer is not None:
                await closer()
        if calls:
            events.put(("tool_calls", calls))
        events.put(("finish", {"finish": finish, "usage": usage_meta, "model": model}))

    async def json_completion(  # pylint: disable=unused-argument
        self,
        messages: list[dict[str, t.Any]],
        name: str,
        schema: dict[str, t.Any],
        strict: bool,
    ) -> tuple[str, dict[str, t.Any] | None]:
        client = clients.gemini_client(self.cfg, self.base, family=self.family)
        system, contents = _messages(messages)
        # response_json_schema takes a RAW JSON Schema dict (response_schema
        # wants genai's OpenAPI dialect -- the SDK docs redirect standard
        # JSON Schema there); response_mime_type is required alongside
        genai_config = _content_config(
            self.cfg,
            system,
            native_thinking=False,
            response_mime_type="application/json",
            response_json_schema=schema,
        )
        response = await client.aio.models.generate_content(
            model=str(self.cfg.get("model")), contents=contents, config=genai_config
        )
        meta = getattr(response, "usage_metadata", None)
        usage_meta = (
            {
                "input": int(getattr(meta, "prompt_token_count", 0) or 0),
                "output": int(getattr(meta, "candidates_token_count", 0) or 0),
                "thoughts": int(getattr(meta, "thoughts_token_count", 0) or 0) or None,
                "cached": int(getattr(meta, "cached_content_token_count", 0) or 0),
                "cache_write": 0,
            }
            if meta is not None
            else None
        )
        return str(getattr(response, "text", "") or ""), usage_meta

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], dict[str, t.Any] | None]:
        """One embeddings batch in input order (the column width rides the
        ``params.output_dimensionality`` key -- llm.embed owns the width
        resolution).  The SDK's embed_content response carries NO token
        usage -- only the enterprise ``billable_character_count``, passed
        through when present."""
        from google.genai import types  # pylint: disable=import-outside-toplevel

        client = clients.gemini_client(self.cfg, self.base, family=self.family)
        # EmbedContentConfig fields verbatim from the passthrough; the column
        # width rides the gemini name (params.output_dimensionality wins when
        # set -- dimensions() resolves exactly that value)
        conf = {**embedding_passthrough(self.cfg), "output_dimensionality": dimensions(self.cfg, "gemini")}
        response = await client.aio.models.embed_content(
            model=str(self.cfg.get("model")),
            contents=[text[:8000] for text in texts],
            config=types.EmbedContentConfig(**conf),
        )
        # batch embed_content returns the embeddings in input order
        chars = getattr(getattr(response, "metadata", None), "billable_character_count", None)
        meta = {"chars": chars} if chars else None
        return [list(item.values or []) for item in response.embeddings or []], meta

    async def _decide_impl(
        self,
        state: t.Any,
        questions: dict[str, dict[str, t.Any]],
        timeout: float | None,
        images: list[dict[str, str]] | None,
    ) -> dict[str, t.Any] | None:
        """The async half of :py:meth:`decide` -- one Decisions-wire call on
        the shared loop.  The state rides a plain string when it is one and
        a JSON text block when it is structured; the resolved images ride
        inline ``image`` blocks (``data`` base64, ``resolution: medium``)
        after the state text.  Unknown answer types drop (the wire's own
        lenient union); the answers map back into the canonical shapes the
        decision service's consumers already read."""
        import time as _time  # pylint: disable=import-outside-toplevel

        client = clients.gemini_client(self.cfg, self.base, family=self.family)
        model = str(self.cfg.get("model"))
        # the internal wiring keys are not wire fields (the typesafe
        # family strips ``image_refs`` the same way)
        wire_questions = {
            name: {k: v for k, v in question.items() if k in ("type", "instructions", "criteria")}
            for name, question in questions.items()
        }
        if isinstance(state, str):
            wire_input: t.Any = state
        else:
            wire_input = json.dumps(state, ensure_ascii=False)
        if images:
            blocks: list[dict[str, t.Any]] = [{"type": "text", "text": str(wire_input)}]
            for asset in images:
                blocks.append(
                    {
                        "type": "image",
                        "data": asset["data_base64"],
                        "mime_type": f"image/{asset['format']}",
                        "resolution": "medium",
                    }
                )
            wire_input = blocks
        started = _time.monotonic()
        response = await client.aio.decisions.create(
            input=wire_input,
            # the official REST body carries the BARE model id
            # ("model": "gemini-decision-1" per the Decisions docs)
            model=model,
            questions=wire_questions,
            timeout=timeout,
        )
        answers: dict[str, dict[str, t.Any]] = {}
        for name, raw in (getattr(response, "answers", None) or {}).items():
            kind = str(getattr(raw, "type", "") or "")
            if kind not in ("noul", "choice", "score"):
                continue  # the wire's forward-compat unknowns stay out
            dump = getattr(raw, "model_dump", None)
            answers[name] = dump(mode="json", exclude_none=True) if dump else {"type": kind, "value": str(raw)}
        if not answers:
            return None
        usage = getattr(response, "usage", None)
        usage_meta: dict[str, int] = {}
        if usage is not None:
            usage_meta = {
                "input_tokens": int(getattr(usage, "total_input_tokens", 0) or 0),
                "output_tokens": int(getattr(usage, "total_output_tokens", 0) or 0),
            }
        accounts.record_spend(
            self.account,
            "decision",
            tokens=usage_meta.get("input_tokens") or 0,
            output=usage_meta.get("output_tokens") or 0,
        )
        return {
            "answers": answers,
            "usage": usage_meta,
            "latency_ms": int((_time.monotonic() - started) * 1000),
        }

    def decide(
        self,
        state: t.Any,
        questions: dict[str, dict[str, t.Any]],
        timeout: float | None = None,
        images: list[dict[str, str]] | None = None,
    ) -> dict[str, t.Any] | None:
        """One decision-model judgment over Google's Decisions wire (the
        ``gemini-decision-1`` family, ``POST /v1beta/decisions`` -- no
        colon in the path, so colon-hostile gateways are unaffected).
        SYNC surface like the openai / typesafe families (the decision
        service runs on calling threads); the async half bridges onto the
        shared network loop where the SDK client was built (the embedding
        batches' pattern).  ``state`` passes through (str) or serializes
        (JSON object); ``images`` are the service-resolved assets riding
        inline base64 ``image`` blocks.  Raised errors propagate (the
        service owns the fail-open); the spend folds through
        :py:func:`accounts.record_spend`."""
        from asyncio import run_coroutine_threadsafe  # pylint: disable=import-outside-toplevel

        from searx.network.client import get_loop  # pylint: disable=import-outside-toplevel

        return run_coroutine_threadsafe(self._decide_impl(state, questions, timeout, images), get_loop()).result(
            timeout
        )


def factory(
    cfg: dict[str, t.Any], base: str, kind: str = KIND, family: str = "gemini", account: t.Any = None
) -> GeminiSdk:
    """The Gemini family factory: config + base_url bound into one
    callable surface.  ``account`` (the run's spend ledger) binds the
    decision surface's capture -- the registry's other factories'
    pattern."""
    return GeminiSdk(cfg, base, family, account=account)
