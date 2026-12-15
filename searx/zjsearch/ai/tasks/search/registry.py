# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run's source registries: the global [n] numbering, the two dedup
sets and the gallery whitelist.

One object per run -- every ``search_web`` / ``browse`` result and
every repeat of a known url passes through here, so the numbering stays
contiguous, exact repeats settle as ``duplicate`` without hitting the
engines again, and the writer's ``zjs-images`` fence can only cite urls
the model actually saw.
"""

import threading
from urllib.parse import unquote_plus

_GALLERY_POOL_MAX = 40
"""Image URLs the writer may embed (the validated whitelist of the
``zjs-images`` fence): image-bearing results enter the pool as they are
fed, first come first kept."""


_FED_VECTORS_MAX = 64
"""Stored embeddings of the sources ALREADY FED -- the cross-search dup
gate compares each new candidate against these (the oldest fall off; a
run's feed window never reaches this many)."""


class SourcesRegistry:
    """[n] numbering + query/page dedup + the gallery whitelist + the fed
    sources' embedding memory (the cross-search dup gate).

    Thread-safe BY LOCK: parallel subagents (v2.1 R3) share ONE registry
    -- every mutation takes the lock, so the [n] numbering stays
    contiguous and the dedup sets stay consistent across workers."""

    def __init__(self, sources_base: int = 0) -> None:
        self._lock = threading.Lock()
        # follow-up runs continue the global [n] numbering after the base
        self.next_n = sources_base + 1
        # every query this run already executed, normalized -> [query, n
        # results] -- a repeated query settles as ``duplicate`` without
        # hitting the engines
        self.ran: dict[str, list] = {}
        # every source url of this run -> its global [n]: a re-read or a
        # repeat of a known url reuses the number instead of minting a
        # duplicate source (the FEED dedup rides the same registry)
        self.url_n: dict[str, int] = {}
        # the url's feed metadata (title + snippet head) -- the read
        # gate's judgment material (what the model knows about the page
        # BEFORE spending the reader round trip)
        self.url_meta: dict[str, dict[str, str]] = {}
        # image urls fed to the model (img=... lines) -> their global [n]:
        # the validated whitelist of the writer's ``zjs-images`` fence
        self.gallery_pool: dict[str, int] = {}
        # (global [n], embedding) of every source whose line entered the
        # feed -- the cross-search semantic dup gate's comparison set
        # (reused diverse_order vectors; zero extra embed calls)
        self.fed_vectors: list[tuple[int, list[float]]] = []
        # the authoritative lanes have no url to dedup on: a plugin answer
        # / entity infobox's identity is its text (kind-prefixed) -> the
        # [n] it already holds, so a re-search of the same fact cites the
        # SAME source instead of minting a duplicate rail card
        self.lane_n: dict[str, int] = {}

    def mint(self) -> int:
        """The next global [n]."""
        with self._lock:
            n = self.next_n
            self.next_n += 1
            return n

    def known(self, norm_url: str) -> int | None:
        """The [n] a normalized url already holds, or ``None``."""
        if not norm_url:
            return None
        with self._lock:
            return self.url_n.get(norm_url)

    def note_url(self, norm_url: str, n: int) -> None:  # pylint: disable=invalid-name
        if norm_url:
            with self._lock:
                self.url_n[norm_url] = n

    def known_lane(self, key: str) -> int | None:
        """The [n] a direct answer / entity infobox's identity already
        holds, or ``None``.  The lanes have no url, so their text (kind-
        prefixed) is the dedup identity -- a re-search of the same fact
        reuses its number."""
        with self._lock:
            return self.lane_n.get(key)

    def note_lane(self, key: str, n: int) -> None:  # pylint: disable=invalid-name
        with self._lock:
            self.lane_n.setdefault(key, n)

    def note_gallery(self, img: str, n: int) -> None:  # pylint: disable=invalid-name
        """An image url joins the whitelist under its [n] (first come
        first kept -- the pool is capped)."""
        if not img:
            return
        with self._lock:
            if len(self.gallery_pool) < _GALLERY_POOL_MAX:
                self.gallery_pool.setdefault(img, n)

    def gallery_match(self, img: str) -> tuple[str, int] | None:
        """The pool entry a ``zjs-images`` fence URL names -> (the pool's
        canonical URL, its [n]), or ``None``.

        The writer tends to copy the CLEAN image URL out of the feed's
        proxied ``img=/image?url=...&h=...`` token (the percent-encoded
        proxy form is ugly; models "normalize" it).  The underlying URL
        is the same image the model actually saw -- the proxy's query
        carries it verbatim -- so a raw copy resolves through the pooled
        key, and the PROXIED form is what the client loads.  Everything
        the pool never saw still misses (the fence's whitelist)."""
        with self._lock:
            n = self.gallery_pool.get(img)
            if n is not None:
                return img, n
            if not img.startswith(("http://", "https://")):
                return None
            for key, key_n in self.gallery_pool.items():
                if key.partition("?")[2] and self._proxied_raw(key) == img:
                    return key, key_n
        return None

    @staticmethod
    def _proxied_raw(key: str) -> str:
        """The original image URL a proxied pool key wraps (``""`` for a
        raw/unproxied key or a query without ``url``)."""
        for part in key.partition("?")[2].split("&"):
            name, _, value = part.partition("=")
            if name == "url":
                return unquote_plus(value)
        return ""

    def note_meta(self, norm_url: str, title: str, snippet: str) -> None:
        if norm_url:
            with self._lock:
                self.url_meta.setdefault(norm_url, {"title": title[:300], "snippet": snippet[:400]})

    def note_vector(self, n: int, vector: list[float]) -> None:  # pylint: disable=invalid-name
        """A fed source's embedding joins the dup gate's comparison set
        (LRU-capped -- the oldest fall off, the feed window never gets
        that long)."""
        with self._lock:
            self.fed_vectors.append((n, vector))
            if len(self.fed_vectors) > _FED_VECTORS_MAX:
                del self.fed_vectors[: len(self.fed_vectors) - _FED_VECTORS_MAX]

    def note_query(self, dedup_key: str, query: str) -> None:
        with self._lock:
            self.ran[dedup_key] = [query, 0]
