# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Text policy for the server-side knowledge base.

Everything the store's identity and retrieval keys on lives here: the
CJK-aware keyword segmentation behind ``search_text`` / BM25, the URL
normalisation behind source identity, the 600-char listing excerpt and
the ~1200-char segment packer shared by the embedding backfill and the
rerank split.  Pure functions, no store, no flask.
"""

from __future__ import annotations

import hashlib
import re
import typing as t
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SEGMENT_RE = re.compile(r"[a-z0-9_]+|[\u2e80-\u9fff\uf900-\ufaff\ufe30-\ufe4f]")
"""Latin/digit runs stay whole; every CJK character is its own token
(the same segmentation both recall legs are built on)."""

_FOLD_MAP = {
    "ß": "ss",
    "æ": "ae",
    "œ": "oe",
    "ø": "o",
    "đ": "d",
    "ł": "l",
    "ð": "d",
    "þ": "th",
}
_COMBINING = re.compile(r"[\u0300-\u036f]")
_DROP_PARAM = re.compile(r"^(?:utm_|ref|referrer|fbclid|gclid|spm|scm)", re.IGNORECASE)
_HEAD_CHARS = 600
_SEGMENT_TARGET = 1200


def fold_accents(text: str) -> str:
    for source, target in _FOLD_MAP.items():
        text = text.replace(source, target)
    return _COMBINING.sub("", unicodedata.normalize("NFD", text))


def segment_keywords(*parts: str) -> str:
    text = fold_accents(" ".join(part for part in parts if part).lower())
    return " ".join(SEGMENT_RE.findall(text))


def url_hash(url: str) -> str:
    """Stable source identity: fragment and tracking params dropped, host
    lowercased, trailing slash removed -- then a 16-hex digest.  The full
    URL is stored alongside, so collisions stay theoretical."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if not _DROP_PARAM.search(key)]
        normalized = urlunsplit(
            (parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query, doseq=True), "")
        )
        normalized = normalized.rstrip("/") or normalized
    except ValueError:
        normalized = raw
    return hashlib.sha256(normalized.encode("utf-8", "replace")).hexdigest()[:16]


def head_of(body: str) -> str:
    return (body or "")[:_HEAD_CHARS]


def body_segments(body: str, max_segments: int = 16, target: int = _SEGMENT_TARGET) -> list[str]:
    """Pack a long text into ~``target``-char segments on line boundaries
    (an over-long line hard-splits), capped at ``max_segments``.  Blank
    lines cost nothing; the tail past the cap stays unsegmented."""
    segments: list[str] = []
    if not body:
        return segments
    current = ""

    def flush() -> None:
        nonlocal current
        if current and len(segments) < max_segments:
            segments.append(current)
        current = ""

    for line in body.split("\n"):
        if len(segments) >= max_segments:
            return segments
        if not line.strip():
            continue
        if len(line) > target:
            flush()
            for at in range(0, len(line), target):
                if len(segments) >= max_segments:
                    return segments
                segments.append(line[at : at + target])
            continue
        if current and len(current) + len(line) + 1 > target:
            flush()
        if len(segments) >= max_segments:
            return segments
        current = f"{current}\n{line}" if current else line
    flush()
    return segments


def unique_tags(values: t.Iterable[str], limit: int = 12) -> list[str]:
    seen: list[str] = []
    for value in values:
        tag = str(value or "").strip()
        if tag and tag not in seen:
            seen.append(tag)
        if len(seen) >= limit:
            break
    return seen