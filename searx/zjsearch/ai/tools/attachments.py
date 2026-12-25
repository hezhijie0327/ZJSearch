# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The multimodal source-attachment capability.

Image results ride along as OpenAI-shaped ``image_url`` content parts
(every dialect pump converts them to its own block shape).  The
``images`` setting picks the transport: ``base64`` (the default) fetches
each picture server-side and inlines it, ``url`` hands the reference to
the endpoint, anything else disables attachments.  Every candidate --
either direction -- passes the SSRF gate: same-origin ``/image``
links resolve to their original target first.
"""

import asyncio
import base64
import functools
import logging
import typing as t
from urllib.parse import parse_qs, urljoin, urlsplit

from searx import settings
from searx.extended_types import sxng_request
from searx.network.client import get_loop
from searx.network.network import Network
from searx.utils import gen_useragent
from searx.zjsearch.ai.core import barcodes
from searx.zjsearch.ai.core import convert as convert_service
from searx.zjsearch.ai.core import guard as core_guard
from searx.zjsearch.ai.llm import config as llm_config

logger = logging.getLogger(__name__)

_IMAGE_MAX_BYTES = 2 * 1024 * 1024
_IMAGE_FETCH_TIMEOUT = 8.0
_MAX_IMAGES = 4


@functools.lru_cache(maxsize=1)
def _image_network() -> Network:
    """Dedicated curl network for the server-side image fetches.  The default
    network is https-only (``enable_http`` False -- an engine-hardening
    choice); this one keeps the ``outgoing`` proxies / verify / Tor for
    remote endpoints and goes direct for loopback ones."""
    out = settings.get("outgoing", {})
    remote = not llm_config.endpoint_is_local(str(llm_config.llm_cfg().get("base_url") or ""))
    return Network(
        enable_http=True,
        verify=out.get("verify", True),
        enable_http2=out.get("enable_http2", True),
        max_connections=out.get("pool_connections", 10),
        proxies=out.get("proxies") if remote else None,
        using_tor_proxy=bool(out.get("using_tor_proxy", False)) and remote,
        max_redirects=out.get("max_redirects", 30),
        retries=0,
        logger_name="zjsearch_ai",
    )


def _absolute_url(url: str) -> str:
    """Same-origin relative links (``/image?url=...`` from the
    page-data) resolve against the instance; everything absolute passes
    through, non-http(s) results are dropped."""
    if url.startswith(("http://", "https://")):
        return url
    joined = urljoin(sxng_request.host_url, url)
    return joined if joined.startswith(("http://", "https://")) else ""


def _proxied_original(url: str) -> str | None:
    """The original image URL embedded in an ``/image`` link -- fetch
    it directly (the image network applies the outgoing proxies) instead of
    hopping through the instance's own proxy view."""
    parsed = urlsplit(url)
    if not parsed.path.endswith("/image"):
        return None
    return parse_qs(parsed.query).get("url", [None])[0]


def feed_image_url(url: str) -> str:
    """The public image URL behind a feed ``img=`` token -- the SAME image
    the model saw, in the shape the image network can fetch.  A raw
    http(s) URL passes through, and the deployment's same-origin
    ``/image?url=<raw>&h=<sig>`` proxy link resolves to its embedded
    original (the feed carries that shape whenever ``image_proxy`` is on --
    the tools used to reject it and tell the model to copy the very token
    they refused).  ``""`` when the token is neither shape."""
    token = str(url or "").strip()[:2000]
    original = _proxied_original(token)
    if original and original.startswith(("http://", "https://")):
        return original
    if token.startswith(("http://", "https://", "data:image/")):
        return token
    return ""


def _check_url(url: str) -> bool:
    """Literal-level gate for server-fetched URLs -- the shared
    public-address gate (:py:mod:`core.guard`) as a boolean.  Same-origin
    ``/image`` links are resolved by the caller before this gate and
    stay allowed (the proxy applies searx's own upstream validation)."""
    return core_guard.public_url_rejection(url) is None


async def _fetch_image(url: str) -> str:
    """One image as a ``data:`` URL -- ``""`` when the fetch fails, the body
    is too large or the content is not an image.  Runs on the network loop
    (see :py:func:`_fetch_images_b64`)."""
    try:
        # the hops re-gate MANUALLY (curl's auto-redirect never re-checks
        # the hop's host -- a public url that 302s to an intranet address
        # would ride the gate straight through)
        resp = await core_guard.gated_hops(
            url,
            lambda current: _image_network().request(
                "GET",
                current,
                timeout=_IMAGE_FETCH_TIMEOUT,
                allow_redirects=False,
                headers={"User-Agent": gen_useragent()},
            ),
        )
    except core_guard.GuardBlocked as exc:
        logger.warning("zjsearch_ai: image fetch refused (%s): %s", exc, url[:120])
        return ""
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch_ai: image fetch failed for %r: %r", url, exc)
        return ""
    content = resp.content
    if not content or len(content) > _IMAGE_MAX_BYTES:
        return ""
    mime = str(resp.headers.get("content-type") or "image/jpeg").split(";", maxsplit=1)[0].strip()
    if not mime.startswith("image/"):
        return ""
    return f"data:{mime};base64,{base64.b64encode(content).decode()}"


def _fetch_images_b64(urls: list[str]) -> list[str]:
    """The images as ``data:`` URLs, fetched in parallel -- one round-trip to
    the network loop instead of one per picture (the fetches used to run
    sequentially: up to ``_MAX_IMAGES`` timeouts serialised before the LLM
    call could even start).  Failed slots come back ``""``; each fetch
    carries its own timeout, so the gather never hangs past it."""
    if not urls:
        return []

    async def fetch_all() -> list[str]:
        return list(await asyncio.gather(*(_fetch_image(url) for url in urls)))

    future = asyncio.run_coroutine_threadsafe(fetch_all(), get_loop())
    try:
        return future.result(_IMAGE_FETCH_TIMEOUT * 2)
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch_ai: image fetch round failed: %r", exc)
        return [""] * len(urls)


def _image_fetch_candidate(url: str, absolute: str) -> str | None:
    """The server-fetch URL for one client image reference -- ``None`` drops
    it (a rejection is logged).  Same-origin ``/image`` links carry
    the original URL as their target: fetch it directly through the image
    network (the outgoing proxies apply) instead of hopping through the
    instance's own proxy view.  "Same-origin" means the RESOLVED absolute
    keeps the request's host -- a protocol-relative ``//internal.host/x``
    must not masquerade as a relative link -- and every non-same-origin
    candidate passes the SSRF gate."""
    ref_host = (urlsplit(absolute).hostname or "").lower()
    own_host = (urlsplit(sxng_request.host_url).hostname or "").lower()
    if url.startswith("/") and ref_host == own_host:
        original = _proxied_original(absolute)
        if original is not None:
            if _check_url(original):
                return original
            logger.warning("zjsearch_ai: image URL rejected by the SSRF gate: %r", original)
            return None
        return absolute
    if _check_url(absolute):
        return absolute
    logger.warning("zjsearch_ai: image URL rejected by the SSRF gate: %r", absolute)
    return None


def attach_images(payload: dict[str, t.Any], cfg: dict[str, t.Any]) -> list[dict[str, t.Any]]:
    """OpenAI-shaped ``image_url`` content parts for the attached image
    results -- every dialect pump converts them to its own block shape.  The
    ``images`` setting picks the transport: ``base64`` (the default) fetches
    each picture server-side and inlines it, ``url`` hands the reference to
    the endpoint, anything else disables attachments."""
    mode = str(cfg.get("images", "base64")).lower()
    if mode not in ("base64", "url"):
        return []
    refs = payload.get("images")
    if not isinstance(refs, list):
        return []
    parts: list[dict[str, t.Any]] = []
    fetch_urls: list[str] = []
    for ref in refs:
        if len(parts) + len(fetch_urls) >= _MAX_IMAGES:
            break
        url = str(ref or "").strip()
        absolute = _absolute_url(url)
        if not absolute:
            continue
        if mode == "url":
            # the endpoint does the fetching, but the reference passes the
            # same gate -- an unchecked internal URL must not ride out
            candidate = _image_fetch_candidate(url, absolute)
            if candidate is not None:
                parts.append({"type": "image_url", "image_url": {"url": candidate}})
            continue
        candidate = _image_fetch_candidate(url, absolute)
        if candidate is not None:
            fetch_urls.append(candidate)
    if not fetch_urls:
        return parts
    # result lists repeat a host's images -- dedupe, order preserved
    for data in _fetch_images_b64(list(dict.fromkeys(fetch_urls))):
        if data:
            parts.append({"type": "image_url", "image_url": {"url": data}})
    return parts


MAX_UPLOADS = 4
"""Client-uploaded images per question -- four is what a vision model can
meaningfully consider and what keeps a request body sane."""
_UPLOAD_MIMES = ("image/jpeg", "image/png", "image/webp")
_MAX_UPLOAD_B64 = 4 * 1024 * 1024
"""Base64 length cap per image (~3 MB decoded) -- the client compresses to
well under this; the cap only guards abuse."""
_UPLOAD_TEXT_MIMES = ("text/markdown", "text/plain")
"""The first FILE kind: markdown/plain documents (the browser reads the
text and ships it as the attachment's `data` -- no server-side parsing)."""
_UPLOAD_CONVERT_MIMES: dict[str, str] = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-excel": "xls",
}
"""The binary FILE kinds the markitdown convert service reads: the
browser ships the document's base64 bytes and the server converts them
to markdown for the prompt block."""
_UPLOAD_DOC_B64_MAX = 24_000_000
"""The base64 ceiling of one convertible attachment (~18MB of bytes)."""
_MAX_FILE_CHARS = 60_000
"""Per-file text cap the server forwards -- the researcher's prompt block
caps each file again (30K) so two big files still fit the context."""


def _doc_extension(mime: str, name: str) -> "str | None":
    """The attachment's convert kind: ``text`` (verbatim forward), one of
    the markitdown extensions, or ``None`` (dropped).  The name suffix
    settles what a browser's vague mime reporting leaves open."""
    if mime in _UPLOAD_TEXT_MIMES:
        return "text"
    kind = _UPLOAD_CONVERT_MIMES.get(mime)
    if kind:
        return kind
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if suffix in ("md", "markdown", "mdx", "txt"):
        return "text"
    return suffix if convert_service.supported(suffix) and suffix not in ("html", "htm") else None


def _convert_b64(data: str, extension: str) -> str:
    """One base64 attachment as markdown -- ``""`` on any failure (an
    attachment is a bonus, never a gate; the conversion errors stay the
    caller's silent drop)."""
    try:
        raw = base64.b64decode(data, validate=False)
        return convert_service.to_markdown(raw, extension)
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch_ai: attachment conversion failed (%s): %r", extension, exc)
        return ""


def _text_payload(data: str) -> str:
    """A text upload's bytes as text: clients ship data URLs (base64 or
    percent-encoded), older ones raw text.  A decode failure keeps "" --
    an unreadable attachment is dropped, never forwarded as base64 soup."""
    if not data.startswith("data:"):
        return data
    header, _, payload = data.partition(",")
    if ";base64" in header:
        try:
            return base64.b64decode(payload).decode("utf-8", "replace")
        except Exception:  # pylint: disable=broad-exception-caught
            return ""
    from urllib.parse import unquote  # pylint: disable=import-outside-toplevel

    return unquote(payload)


def parse_uploads(raw):
    """Client-UPLOADED attachments -> validated pieces for the first user
    turn.  The bytes/text travel in the request body; the run projection
    persists them (bytes under ``attachments/``, extracted documents as
    searchable rows).  Anything wrong-kind, wrong-mime or oversized is
    dropped silently: an attachment is a bonus to the question, never a
    gate on it.
    RETURNS ``(images, files)`` -- image parts for the multimodal turn and
    markdown files as ``{name, text}`` for the prompt blocks."""
    images: list = []
    files: list = []
    decode_notes: list[str] = []
    if not isinstance(raw, list):
        return images, files
    for item in raw[:MAX_UPLOADS]:
        if not isinstance(item, dict):
            continue
        mime = str(item.get("mime") or "").lower()
        data = str(item.get("data") or "")
        name = str(item.get("name") or "")[:200]
        if item.get("kind") == "image" and mime in _UPLOAD_MIMES and data.startswith("data:" + mime + ";base64,"):
            if len(data) - len("data:" + mime + ";base64,") <= _MAX_UPLOAD_B64:
                images.append({"type": "image_url", "image_url": {"url": data}})
                # THE EAGER BARCODE DECODE: vision cannot read code
                # pixels, and a pasted QR's payload only reaches the run
                # as text -- decoded here, server-side, with zero model
                # action, riding the first turn beside the image itself
                for fmt, text in barcodes.read_data_url(data):
                    decode_notes.append(f"[{name or f'image {len(images)}'}] {fmt}: {text}")
        elif item.get("kind") == "file" and data:
            extension = _doc_extension(mime, name)
            if extension == "text":
                files.append({"name": name or "attachment.txt", "text": _text_payload(data)[:_MAX_FILE_CHARS]})
            elif extension and len(data) <= _MAX_UPLOAD_DOC_B64_MAX:
                text = _convert_b64(data, extension)
                if text:
                    files.append({"name": name or f"attachment.{extension}", "text": text[:_MAX_FILE_CHARS]})
    if decode_notes:
        images.insert(
            0,
            {
                "type": "text",
                "text": "<decoded_barcodes>\n" + "\n".join(decode_notes) + "\n</decoded_barcodes>",
            },
        )
    return images, files


def check_image_url(url: str) -> bool:
    """Public gate for tool-fetched result images (the SSRF question)."""
    return _check_url(url)


def fetch_image_data_urls(urls: list[str]) -> list[str]:
    """Fetch images as data URLs (the sync bridge over the shared loop) --
    the tool path's fetch; failed slots come back empty."""
    return _fetch_images_b64(urls)
