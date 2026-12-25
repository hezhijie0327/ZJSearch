# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""zjsearch theme: shared HTTP plumbing for the AI routes.

The two AI features stream their answers over flask Responses with the
same no-proxy/no-cache header set, and both answer a stream that died
before its first token with the same plain-text 502 (the truncated
upstream reason rides in the body; the full detail is in the server
log).  This module is that contract -- one definition, both consumers.
"""

import logging
import typing as t

import flask

from searx.zjsearch.ai.llm import jsongate

logger = logging.getLogger(__name__)


def token_payload(gate: bool) -> dict[str, t.Any]:
    """The shared prologue every AI endpoint opens with: the feature gate
    (404) then the HMAC page-data token (403) -- the parsed JSON payload
    on success.  The implementation is the ``/api/v1`` kit's
    (:func:`searx.zjsearch.apikit.require_token`); ``authorize`` adds the
    question/context contract on top, the proxy endpoints (tags / embed /
    decision) consume the payload directly."""
    from searx.zjsearch import apikit  # pylint: disable=import-outside-toplevel

    return apikit.require_token(gate)


def authorize(gate: bool, *, context: bool = False) -> tuple[dict[str, t.Any], str, str]:
    """The shared route prologue of the question-taking AI endpoints: the
    feature gate (404), the HMAC token (403) and the request's question
    -- plus, for the features that take one, the client-assembled context
    (422 when either is missing).  Returns ``(payload, question,
    context)``; ``context`` is ``""`` when not requested."""
    from searx.zjsearch import apikit  # pylint: disable=import-outside-toplevel

    payload = token_payload(gate)
    # the question rides the researcher's prompt and the store projection --
    # a multi-MB body must not become a multi-MB prompt (the body itself is
    # bounded by MAX_CONTENT_LENGTH, this is the field's own guard)
    q = str(payload.get("q") or "").strip()[:16_000]
    ctx = str(payload.get("context") or "")[:32_000] if context else ""
    if not q:
        apikit.api_error(422, "question is required")
    if context and not ctx.strip():
        apikit.api_error(422, "context is required")
    return payload, q, ctx


def answer_lang(payload: dict[str, t.Any]) -> str:
    """The resolved reply language of a request: the page's language
    filter verbatim, empty/auto/all falling back to English (the two
    catalog languages rule lives in the prompts' language directive)."""
    lang = str(payload.get("lang") or "").strip()
    return "en" if lang in ("", "all", "auto") else lang


def _utf8_safe(iterator: t.Iterator[str]) -> t.Iterator[bytes]:
    """Yield UTF-8 bytes with lone surrogates scrubbed ('?'): a broken
    upstream string (an engine title, an LLM JSON escape decoded to an
    unpaired ``\\ud835``) would otherwise kill the response at the WSGI
    encode step -- werkzeug raises UnicodeEncodeError and the whole
    stream dies mid-flight (found by the audit round, 2026-11).  Encoding
    here also skips werkzeug's own per-item ``str.encode``."""
    for chunk in iterator:
        yield chunk.encode("utf-8", "replace")


def streaming_response(iterator: t.Iterator[str], mimetype: str) -> flask.Response:
    """A streamed response with the proxy/cache headers the AI endpoints
    need: ``X-Accel-Buffering: no`` keeps nginx from coalescing the
    stream, ``Cache-Control: no-cache`` keeps whiteNoise / browsers out.
    The body crosses the WSGI boundary as pre-encoded bytes (the lone
    surrogate scrub, ``_utf8_safe``)."""
    resp = flask.Response(flask.stream_with_context(_utf8_safe(iterator)), mimetype=mimetype)
    resp.headers["X-Accel-Buffering"] = "no"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def upstream_error_response(kind: str, payload: t.Any) -> flask.Response:
    """The 502 response for a stream that died before its first token:
    the same ``/api/v1`` JSON error shape as every other abort
    (``{"error", "message"}``), carrying the truncated upstream reason
    in ``message`` so the client surfaces the real provider detail.  An
    upstream that answered 200 with zero events (``kind == "end"``,
    reasoning-style models can spend very long on their thinking) gets
    its own operator hint."""
    if kind == "end":
        logger.warning(
            "zjsearch_ai: upstream produced no answer content -- reasoning-style models can spend very "
            "long on their thinking; disable thinking via zjsearch.llm.extra_body "
            "(e.g. chat_template_kwargs: {'enable_thinking': False}) or set params.max_tokens"
        )
    reason = jsongate.reason_of(payload if kind == "error" else None)
    resp = flask.jsonify({"error": "upstream_error", "message": f"AI upstream error: {reason}"})
    resp.status_code = 502
    resp.headers["Cache-Control"] = "no-cache"
    return resp
