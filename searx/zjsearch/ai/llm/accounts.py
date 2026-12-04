# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The run's model-spend ledger: ONE account for the non-LLM endpoints.

Every model class the run touches beyond the chat transport -- rerank,
decision, embedding, gates -- folds its spend into one
:class:`ModelAccount` the run owns; the settle reads
:py:meth:`ModelAccount.buckets` and the subagent promote merges deltas
against per-handle snapshots.  A new model class is one new kind string
in :py:data:`BUCKETS` plus the settle/client tiles.

Per-run BY DESIGN: the side-model services are stateless module-level
functions and one process serves concurrent runs, so run attribution
rides an explicit account the run passes with every call -- an ambient
context would have to survive the gather workers, the dispatch pools
and the driver thread, and this codebase already paid that lesson for
the flask request context.

THE CAPTURE LIVES AT THE SDK SURFACES (the source, one funnel per
shape): the :class:`llm.sdk.Sdk` wrapper folds every ``json_completion``
into ``gates`` and every ``embed`` into ``embedding`` -- all families,
failed-parse attempts included; :class:`llm.streaming.LlmStream` folds a
bound stream's finish meta the same way (the gates' plain-streaming
fallback); the ``decide`` surfaces record ``decision`` inside
themselves (the ledger binds at THEIR factories); ``rerank`` records at
its service dispatch (the one place that covers both legs -- the openai
leg rides a raw ``client.post`` no surface wraps); the loop's own
streams stay OUT (their usage rides the finish meta into the Tally -- a
surface-side record would double-count).

THE CAPTURE IS ABSOLUTE: every recording site goes through
:py:func:`record_spend`, which folds into the run's account when the
caller carries one and into :py:data:`SERVER_LEDGER` otherwise -- a
call site that forgot to pass the account degrades the ATTRIBUTION (the
spend reads as process-wide instead of run-scoped), never the capture.
The non-run callers are the browser-proxy routes (decision / embed /
rerank / tags) and every future standalone surface; their spend reads
through ``GET /zjsearch/debug/spend``."""

import threading
import typing as t

BUCKETS = ("rerank", "decision", "embedding", "gates")
"""The model classes one account tracks.  A new class appends here and
folds in at ITS SDK SURFACE (:py:func:`record_spend` -- the capture
layout is the module docstring's map), then shows up in the settle's
generic bucket merge -- the client's footer tiles read whatever
arrives."""


class ModelAccount:
    """One run's spend: per model class a bucket shaped by that class's
    own report (``calls`` plus whatever it bills -- ``tokens`` for the
    input-only side models, ``input``/``output`` for the LLM gates).
    Fail-open doctrine applies to the RECORDERS (a malformed usage dict
    degrades to calls-only); the account itself is bookkeeping and
    raises nothing."""

    def __init__(self) -> None:
        # each bucket's shape is its model class's own (calls + the spend
        # fields it reports) -- seeded with calls only
        self._buckets: dict[str, dict[str, int]] = {name: {"calls": 0} for name in BUCKETS}
        # record() is read-modify-write and its callers are no longer all
        # the driver thread -- the ranking cascade folds its spend from
        # the round's pool workers -- so the merge takes a lock
        self._lock = threading.Lock()

    def record(self, kind: str, calls: int = 1, **fields: int) -> None:
        """One endpoint settlement: ``calls`` endpoints answered plus any
        numeric spend fields the model class reports (the side models are
        input-only -- ``tokens=``; the LLM gates merge ``input=`` /
        ``output=``).  Fields MERGE numerically, so a bucket's shape is
        whatever its model class reports."""
        with self._lock:
            bucket = self._buckets.setdefault(str(kind), {"calls": 0})
            bucket["calls"] = bucket.get("calls", 0) + int(calls)
            for field, value in fields.items():
                bucket[field] = bucket.get(field, 0) + int(value or 0)

    def snapshot(self) -> dict[str, dict[str, int]]:
        """A deep copy of the current totals -- the subagent handle's
        promotion mark."""
        return {kind: dict(bucket) for kind, bucket in self._buckets.items()}

    def merge_delta(self, other: "ModelAccount", snap: dict[str, dict[str, int]]) -> None:
        """Fold ANOTHER account's not-yet-folded spend (a settled
        subagent's, against ``snap`` -- the mark this account's previous
        promotion left): a resumed subagent settles repeatedly, so a
        wholesale re-fold would double the spend.  SHAPE-AGNOSTIC: every
        bucket field merges numerically (calls and whatever the model
        class reports)."""
        totals = other.snapshot()
        for kind, bucket in totals.items():
            mark = snap.get(kind) or {}
            delta = {
                field: max(0, int(bucket.get(field) or 0) - int(mark.get(field) or 0))
                for field in bucket
                if int(bucket.get(field) or 0) > int(mark.get(field) or 0)
            }
            if delta:
                self.record(kind, **delta)
        snap.clear()
        snap.update(totals)

    def buckets(self) -> dict[str, dict[str, int]]:
        """The non-empty buckets for the settle's merge (a model class
        that never answered stays out of the wire event)."""
        return {
            kind: dict(bucket) for kind, bucket in self._buckets.items() if any(int(v or 0) for v in bucket.values())
        }

    def spend(self, kind: str) -> dict[str, int]:
        """One bucket's live totals (the callers that peek mid-run)."""
        return dict(self._buckets.get(kind) or {"calls": 0})


SERVER_LEDGER = ModelAccount()
"""The PROCESS-WIDE ledger: every SDK capture whose caller carries no run
account folds in here -- the browser-proxy routes (decision / embed /
rerank / tags) and any future standalone surface.  The capture doctrine
is absolute (anything through the SDK lands somewhere), a run restart
clears it, and the totals read through ``GET /zjsearch/debug/spend``."""


def record_spend(account: t.Any, bucket: str, **fields: int) -> None:
    """One SDK capture's fold: the run's ledger when the caller carries
    one, the process-wide :data:`SERVER_LEDGER` otherwise -- the ONE
    recording entry every capture site shares.  A forgotten account
    degrades the spend's ATTRIBUTION (process totals instead of the
    run's settle), never the capture itself."""
    (account if account is not None else SERVER_LEDGER).record(bucket, **fields)
