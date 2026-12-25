# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run corpus: the research's own retrievable memory.

Everything a report section might need to cite -- search results, page
full-texts, ledger facts, recorded tables -- lands here as chunks while
the research runs; the synthesizer packs each section's context from a
BM25 retrieval over it (the classic page's CJK tokenizer, one source of
truth with the feed ranking), re-scored by the deployment's rerank
provider when configured, with an embedding-cosine rescue when BM25 has
zero signal.  Every stage fails open: a dead reranker or embedding
leaves the BM25 order standing, and an empty corpus packs nothing (the
section writes from the ledger facts alone).
"""

import logging
import typing as t

from searx.zjsearch.ranking import bm25_rank, cjk_tokenize
from searx.zjsearch.ai.llm import embed as embed_service
from searx.zjsearch.ai.llm import rerank as rerank_service

logger = logging.getLogger(__name__)

CHUNK_CHARS = 1_200
"""A chunk is roughly one readable paragraph block -- long page texts
are split at line boundaries near this size."""
MAX_CHUNKS = 900
"""The run corpus cap (a 120-round deep run lands around 300-600; the
cap only guards pathological runs -- the OLDEST chunks recycle first,
the ledger facts and tables always survive)."""
RERANK_HEAD = 24
"""How many BM25 hits the rerank model re-scores per pack."""
PACK_BUDGET_DEFAULT = 9_000
"""Default per-section context budget in characters."""
EMBED_RESCUE_LIMIT = 120
"""The embedding rescue embeds at most this many chunk heads (one batch
round trip; the corpus head is where BM25's zero signal lives anyway)."""
REPEAT_COSINE = 0.92
"""The cross-section repeat threshold (the memory-dedup floor -- the one
shared notion of "reads as the same material again")."""


class Corpus:
    """The run's chunk store + its retriever."""

    def __init__(self, account: t.Any = None) -> None:
        self._chunks: list[dict[str, t.Any]] = []
        # the run's spend ledger (Searches state owns it): the pack's
        # rerank + embedding spend records here so the model-stats card
        # sees the report synthesizer's calls too, not just the search
        # cascade's
        self._account = account

    def add(self, text: str, *, ref_n: int = 0, title: str = "", url: str = "", kind: str = "result") -> None:
        """Ingest one material item, split into line-boundary chunks.  ``n``
        is the item's global [n] (0 = uncited, e.g. a ledger fact's
        context).  Tables and facts never split (they are short); a long
        page becomes several chunks sharing one [n]."""
        text = str(text or "").strip()
        if not text:
            return
        if len(text) <= CHUNK_CHARS or kind in ("fact", "table"):
            self._push(text, ref_n, title, url, kind)
            return
        lines = text.split("\n")
        buf: list[str] = []
        size = 0
        for line in lines:
            if size + len(line) > CHUNK_CHARS and buf:
                self._push("\n".join(buf), ref_n, title, url, kind)
                buf, size = [], 0
            buf.append(line)
            size += len(line) + 1
        if buf:
            self._push("\n".join(buf), ref_n, title, url, kind)

    def _push(self, text: str, ref_n: int, title: str, url: str, kind: str) -> None:
        if len(self._chunks) >= MAX_CHUNKS:
            # recycle the OLDEST non-essential chunk (facts/tables/reader
            # full-texts outlive mere result snippets)
            for i, chunk in enumerate(self._chunks):
                if chunk["kind"] == "result":
                    del self._chunks[i]
                    break
            else:
                self._chunks.pop(0)
        self._chunks.append({"n": ref_n, "text": text, "title": title, "url": url, "kind": kind})

    def __len__(self) -> int:
        return len(self._chunks)

    def texts_for(self, ref_n: int) -> list[dict[str, t.Any]]:
        """The chunks ingested under one global [n], in ingestion order --
        the by-reference lane's view of a gathered source (a result's
        snippet, a read page's archived text, a lane's answer)."""
        return [chunk for chunk in self._chunks if chunk["n"] == ref_n]

    def absorb_new(self, other: "Corpus", seen: "set[int]") -> None:
        """The DELTA absorb (a resumed subagent's follow-up chunks): only
        chunks whose object identity is not in ``seen`` fold over, and
        the newly folded ones are added to it.  A positional mark would
        drift -- the corpus EVICTS oldest chunks at capacity, so indexes
        shift between two promotions."""
        for chunk in other._chunks:  # pylint: disable=protected-access
            mark = id(chunk)
            if mark in seen:
                continue
            seen.add(mark)
            self._chunks.append(chunk)

    def pack(  # pylint: disable=too-many-locals, too-many-branches
        self,
        query: str,
        *,
        k: int = 14,
        budget: int = PACK_BUDGET_DEFAULT,
        avoid: list[list[float]] | None = None,
    ) -> list[str]:
        """The section's key material: the top-k chunks as numbered feed
        lines (``[n] title — text``), most-relevant first, within the
        character budget.  BM25 ranks, the rerank provider re-scores the
        head, the embedding cosine rescues a zero-signal query; any
        failure leaves the previous stage's order standing."""
        if not self._chunks or not query.strip():
            return []
        order = self._bm25_order(query)
        if order is None:
            order = self._embed_rescue(query)
        if order is None:
            order = list(range(len(self._chunks)))
        if avoid:
            # the CROSS-SECTION dedup: chunks whose vector clears the repeat
            # threshold against an already-written section are DEMOTED (the
            # report's License-Out section must not re-pack the pipeline
            # section's material verbatim); one batch embed over the
            # retrieval head, any failure keeps the order standing
            try:
                cand = order[:RERANK_HEAD]
                batch = embed_service.run_batch([self._head(i) for i in cand], timeout=8.0, account=self._account)
                if batch and len(batch[0]) == len(cand):
                    drop = {
                        cand[j]
                        for j in range(len(cand))
                        if any(embed_service.cosine(batch[0][j], av) > REPEAT_COSINE for av in avoid)
                    }
                    order = [i for i in order if i not in drop]
            except Exception as exc:  # pylint: disable=broad-except
                logger.debug("zjsearch corpus: cross-section dedup skipped: %r", exc)
        if rerank_service.configured() and len(order) > 1:
            heads = [self._head(i) for i in order[:RERANK_HEAD]]
            reranked: list[int] | None = None
            try:
                reranked, _tokens = rerank_service.rerank(query, heads, account=self._account)
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch corpus: rerank failed: %r", exc)
            if reranked is not None and len(reranked) == len(heads):
                head_idx = [order[slot] for slot in reranked]  # pylint: disable=not-an-iterable
                order = head_idx + order[RERANK_HEAD:]
        out: list[str] = []
        used = 0
        seen: set[int] = set()
        for i in order:
            chunk = self._chunks[i]
            line = self._line(chunk)
            if len(line) + used > budget:
                break
            key = chunk["n"] or id(chunk)
            if key in seen and chunk["n"]:
                continue
            seen.add(key)
            out.append(line)
            used += len(line) + 1
            if len(out) >= k:
                break
        return out

    def _bm25_order(self, query: str) -> list[int] | None:
        """The SHARED ranking core over the run corpus (one BM25
        implementation in the fork -- the tokenizer, the snippet-tuned
        k1/b and the base-order fusion are the same ones the page and the
        feed use).  Chunks carry no title, so the title field is empty and
        the body alone decides; ``bm25_rank`` answers ``None`` on zero
        signal, and the caller's embedding rescue takes over."""
        bodies = [cjk_tokenize(chunk["text"]) for chunk in self._chunks]
        try:
            return bm25_rank(
                query,
                [[] for _ in bodies],
                bodies,
                texts=[str(chunk["text"]) for chunk in self._chunks],
            )
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch corpus: bm25 failed: %r", exc)
            return None

    def _embed_rescue(self, query: str) -> list[int] | None:
        """The zero-signal rescue: cosine between the query and the corpus
        heads (one batch embed; a slow or dead embedding upstream leaves
        the chronological order standing)."""
        if not embed_service.configured():
            return None
        head = self._chunks[:EMBED_RESCUE_LIMIT]
        try:
            batch = embed_service.run_batch(
                [query] + [chunk["text"][:400] for chunk in head], timeout=8.0, account=self._account
            )
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch corpus: embed rescue failed: %r", exc)
            return None
        if not batch:
            return None
        vectors = batch[0]
        if len(vectors) != len(head) + 1:
            return None
        probe = vectors[0]
        scored = sorted(range(len(head)), key=lambda i: -embed_service.cosine(vectors[i + 1], probe))
        return scored + list(range(EMBED_RESCUE_LIMIT, len(self._chunks)))

    def _head(self, i: int) -> str:
        chunk = self._chunks[i]
        return f"{chunk['title']}. {chunk['text']}"[:400]

    @staticmethod
    def _line(chunk: dict[str, t.Any]) -> str:
        n = chunk["n"]
        prefix = f"[{n}] " if n else ""
        title = f"{chunk['title']} — " if chunk["title"] and chunk["title"] != chunk["text"][:80] else ""
        return f"{prefix}{title}{chunk['text']}"
