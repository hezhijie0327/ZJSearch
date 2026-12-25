# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The rerank-model service: config + the provider legs.

A dedicated block (``zjsearch.rerank``) with its own SDK selection, the
same pattern as the embedding service: the chat transport and the rerank
model are independent deployments.  ``zjsearch.rerank.sdk`` picks the
wire:

- ``openai`` (default) -- the OpenAI SDK's generic ``client.post(<path>)``
  serving every HTTP-shape gateway: bigmodel, Jina, SiliconFlow, real
  Cohere -- all the ``/rerank`` industry convention, which is the
  DEFAULT path; the dashscope compatible-api's ``/reranks`` is the
  documented outlier, overridden with the ``path`` key.
- ``dashscope`` -- Alibaba's native TextReRank SDK (gte-rerank family),
  delegated to the family surface (``sdk.dashscope.DashscopeSdk.rerank``),
  with ``base_url`` riding verbatim (a dedicated MaaS workspace includes
  its own ``/api/v1``).

Both legs share the fail-open contract: ``(None, 0)`` on any skip, one
debug line, the caller's previous order stands.  The RANKING POLICY
(head selection, the BM25 fusion, where the order lands) lives in
``tasks.search.rank`` -- this module is the provider, not the strategy.
NOTE: the wires ride their SDKs' own HTTP stacks -- the searx network
layer (proxies / the named-network escape hatch) applies to neither; a
rerank gateway behind Tor wants the openai leg pointed at a local
forwarding proxy instead.
"""

import concurrent.futures
import logging
import threading
import typing as t

from searx.zjsearch.ai.llm import accounts
from searx.zjsearch.ai.llm.config import extra_body, extra_headers
from searx.zjsearch.ai.llm.sdk.dashscope import factory as dashscope_factory

from searx.zjsearch.ai.core import config as core_config

logger = logging.getLogger(__name__)

SDKS = ("openai", "dashscope")
"""The ``zjsearch.rerank.sdk`` values -- one wire per provider family."""

CALL_TIMEOUT = 20.0
"""One rerank call's total budget, in seconds.  A healthy gateway answers
30 docs in well under a second; the budget only exists so a HUNG upstream
cannot stall the run driver (every rerank call site runs inside a
settlement drain or the write phase -- the SDK default timeout would hold
a search round hostage for minutes).  On expiry the caller's previous
order stands, fail-open like every other skip."""

_CALLERS: "concurrent.futures.ThreadPoolExecutor" = concurrent.futures.ThreadPoolExecutor(
    max_workers=4, thread_name_prefix="zjs-rerank"
)
"""The bounded dispatch pool: the sync SDK calls run here so a hung
gateway holds a pool worker, never the caller's thread.  A worker lost to
a genuinely wedged socket is reclaimed by the gateway's own TCP timeout
eventually; the pool degrades to fewer parallel reranks, the run proceeds."""

_clients: dict[tuple[str, str], t.Any] = {}
_clients_lock = threading.Lock()
"""The openai leg's sync clients, cached per (base_url, api_key) -- the
same pool-reuse discipline as ``sdk.clients`` (a fresh client per call
paid a new connection handshake on EVERY search of EVERY round)."""

_WARNED: set[str] = set()
_WARNED_LOCK = threading.Lock()
"""The legs whose failure already warned once -- a misconfigured rerank
gateway (a 404 path, a rejected model) failed open SILENTLY at DEBUG
level for its whole life, and the only symptom was a ranking that quietly
stopped improving; the first failure per leg speaks at WARNING, the rest
stay DEBUG (a flapping gateway must not spam the log every round)."""


def _warn_once(key: str, message: str) -> None:
    """WARNING on the first failure of a leg, DEBUG afterwards."""
    with _WARNED_LOCK:
        first = key not in _WARNED
        _WARNED.add(key)
    if first:
        logger.warning(message)
    else:
        logger.debug("%s", message)


DEFAULT_PATH = "/rerank"
"""The openai leg's default request path -- the industry convention
(Cohere, Jina, bigmodel, SiliconFlow all serve it); the dashscope
compatible-api's ``/reranks`` is the outlier, overridden with
``path: /reranks``."""


def cfg() -> dict[str, t.Any]:
    """The ``zjsearch.rerank`` settings block (absent unless the
    deployment defines it)."""
    return core_config.zj_block("rerank")


def sdk(cfg_block: dict[str, t.Any] | None = None) -> str:
    """The selected rerank wire: ``openai`` (default) or ``dashscope`` --
    unknown values fall back to the default, like every family
    selection."""
    block = cfg_block if cfg_block is not None else cfg()
    kind = str(block.get("sdk") or "openai")
    return kind if kind in SDKS else "openai"


def enabled(cfg_block: dict[str, t.Any] | None = None) -> bool:
    """The rerank feature flag: ``zjsearch.rerank.enabled``."""
    block = cfg_block if cfg_block is not None else cfg()
    return block.get("enabled") is not False


def rerank_key(cfg_block: dict[str, t.Any]) -> str:
    """The effective API key: the ``api_key`` setting first, then the
    ``ZJSEARCH_RERANK_KEY`` environment."""
    return core_config.env_key(cfg_block, "ZJSEARCH_RERANK_KEY")


def configured(cfg_block: dict[str, t.Any] | None = None) -> bool:
    """True when the openai leg may run: model and base_url present (the
    key rides the env)."""
    block = cfg_block if cfg_block is not None else cfg()
    return bool(block.get("model") and block.get("base_url"))


def rerank(query: str, docs: list[str], account: t.Any = None) -> tuple[list[int] | None, int]:
    """The provider dispatch: one rerank call on the configured wire.
    RETURNS ``(order, tokens)`` -- ``order`` maps rank position -> doc
    index (a full permutation) and ``tokens`` is the billed prompt-token
    count; ``(None, 0)`` on any skip, fail-open.  ``account`` (the run's
    spend ledger) binds the attribution -- the record rides
    :py:func:`accounts.record_spend` HERE (the ONE entry every rerank
    caller shares; a caller with no account folds into the process-wide
    SERVER_LEDGER, the browser-proxy route included).  The sync SDK call
    runs on the bounded dispatch pool under :py:data:`CALL_TIMEOUT` -- a
    hung upstream frees the caller (previous order stands) instead of
    parking the settlement drain."""
    block = cfg()
    if not enabled(block) or not block.get("model"):
        return None, 0
    future = _CALLERS.submit(_dispatch, block, query, docs)
    try:
        order, tokens = future.result(CALL_TIMEOUT)
    except concurrent.futures.TimeoutError:
        logger.warning("zjsearch rerank: no answer within %.0fs, keeping the previous order", CALL_TIMEOUT)
        return None, 0
    if order is not None:
        accounts.record_spend(account, "rerank", tokens=tokens)
    return order, tokens


SDK_PACKAGES = {"openai": "openai", "dashscope": "dashscope"}
"""The import name per wire family -- the install gate's lookup."""


def sdk_missing(cfg_block: dict[str, t.Any] | None = None) -> str | None:
    """The missing SDK package for the configured wire, or ``None`` when
    it imports (the install gate, embed's pattern)."""
    import importlib.util  # pylint: disable=import-outside-toplevel

    package = SDK_PACKAGES.get(sdk(cfg_block), "openai")
    if importlib.util.find_spec(package) is None:
        return package
    return None


def _dispatch(cfg_block: dict[str, t.Any], query: str, docs: list[str]) -> tuple[list[int] | None, int]:
    family = sdk(cfg_block)
    # FAIL-OPEN: a missing/broken SDK transport answers no-order (the
    # caller keeps its previous order) instead of crashing into the
    # route's 500 -- the configured() gate cannot see an ImportError
    try:
        if family == "dashscope":
            return _dashscope(cfg_block, query, docs)
        return _openai(cfg_block, query, docs)
    except Exception as err:  # pylint: disable=broad-except
        logger.warning("zjsearch rerank: the wire failed (%r) -- keeping the previous order", err)
        return None, 0


def _openai_client(cfg_block: dict[str, t.Any]) -> t.Any:
    """The openai leg's sync client, cached per (base_url, api_key)."""
    from openai import OpenAI  # pylint: disable=import-outside-toplevel

    base = str(cfg_block.get("base_url") or "").rstrip("/")
    key = (base, rerank_key(cfg_block))
    with _clients_lock:
        client = _clients.get(key)
        if client is None:
            client = OpenAI(
                api_key=key[1],
                base_url=base or None,
                default_headers=extra_headers(cfg_block) or None,
                timeout=CALL_TIMEOUT,
                max_retries=0,
            )
            _clients[key] = client
    return client


def _openai(cfg_block: dict[str, t.Any], query: str, docs: list[str]) -> tuple[list[int] | None, int]:
    """The OpenAI-SDK leg: ONE generic ``client.post(<path>)`` serves every
    HTTP-shape gateway (the path rides ``zjsearch.rerank.path``).
    ``cast_to=object``: the response parses generically.  ``extra_headers``
    ride the client's default headers, ``extra_body`` merges into the
    request body 1:1 (a gateway header, a provider-private field like
    ``return_documents``)."""
    client = _openai_client(cfg_block)
    path = str(cfg_block.get("path") or DEFAULT_PATH)
    body: dict[str, t.Any] = {
        "model": str(cfg_block["model"]),
        "query": query,
        "documents": docs,
        "top_n": len(docs),
        **(extra_body(cfg_block) or {}),
    }
    try:
        response = client.post(
            path,
            body=body,
            cast_to=object,
        )
    except Exception as exc:  # pylint: disable=broad-except
        _warn_once(
            f"openai:{path}:{cfg_block.get('base_url')}",
            f"zjsearch rerank: the openai leg failed ({path} on {cfg_block.get('base_url')}),"
            " keeping the previous order -- rerank adds nothing until this endpoint answers:"
            f" {exc!r}",
        )
        return None, 0
    results = response.get("results") if isinstance(response, dict) else None
    if not isinstance(results, list) or not results:
        logger.debug("zjsearch rerank: no usable results, keeping the previous order")
        return None, 0
    order: list[int] = []
    for item in results:
        try:
            index = int(item.get("index", -1))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0 <= index < len(docs) and index not in order:
            order.append(index)
    if not order:
        return None, 0
    order += [i for i in range(len(docs)) if i not in set(order)]
    usage = response.get("usage") if isinstance(response, dict) else None
    try:
        tokens = int(usage.get("prompt_tokens") or 0) if isinstance(usage, dict) else 0
    except (TypeError, ValueError):
        tokens = 0
    return order, tokens


def _dashscope(cfg_block: dict[str, t.Any], query: str, docs: list[str]) -> tuple[list[int] | None, int]:
    """The native DashScope TextReRank leg: the FAMILY surface
    (``sdk.dashscope`` -- TextReRank is a DashscopeSdk method like
    Generation / TextEmbedding), bound to this block's key / model /
    base.  The base_http_api_url override rides the factory; the whole
    block travels so its ``extra_headers`` / ``extra_body`` reach the
    family surface's ``_call_extras``."""
    bound = {
        **cfg_block,
        "api_key": rerank_key(cfg_block),
        "model": str(cfg_block["model"]),
        "base_url": str(cfg_block.get("base_url") or "").strip(),
    }
    try:
        return dashscope_factory(bound, bound["base_url"], "dashscope", "rerank").rerank(query, docs)
    except Exception as exc:  # pylint: disable=broad-except
        _warn_once(
            f"dashscope:{bound['base_url']}",
            f"zjsearch rerank: the dashscope leg failed ({bound['base_url']}), keeping the"
            f" previous order -- rerank adds nothing until this endpoint answers: {exc!r}",
        )
        return None, 0
