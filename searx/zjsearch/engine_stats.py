# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""SQL-backed engine metrics (the upstream ``searx.metrics`` storages
persisted in the server store's SQLite database).

Upstream keeps the counters, histograms and error recorder in process
memory: per worker, lost on restart, and each worker sees only its own
traffic.  This module swaps the three storages after the upstream
bootstrap for SQLite-backed ones in the ZJSearch store database
(``zjsearch.db``, migration 0011), so every worker writes to and reads
from ONE table set: the instance statistics cover every user's requests
and survive a restart; the admin reset (``DELETE /api/v1/stats``) is the
only wipe.  The storage API mirrors upstream's so ``searx.metrics``'
module-level helpers (``counter``, ``histogram``, ``get_engines_stats``,
``get_reliabilities``) work unchanged.  Every DB failure degrades
fail-open (reads answer zero/empty, writes are dropped with a debug log):
metrics must never break a search."""

from __future__ import annotations

import json
import sqlite3
import threading
import typing as t

from searx import get_setting, logger
from searx.metrics.models import Histogram

logger = logger.getChild("zjsearch.engine_stats")

_WRITE_LOCK = threading.RLock()


def _key(args: t.Sequence[t.Any]) -> str:
    return json.dumps([str(a) for a in args], ensure_ascii=False, separators=(",", ":"))


def _conn() -> sqlite3.Connection:
    from searx.zjsearch.store.core import db as store_db  # pylint: disable=import-outside-toplevel

    return store_db.db().DB


def _read(sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
    try:
        return list(_conn().execute(sql, params).fetchall())
    except Exception as exc:  # pylint: disable=broad-except
        logger.debug("zjsearch engine_stats: read failed: %r", exc)
        return []


def _read_one(sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
    rows = _read(sql, params)
    return rows[0] if rows else None


def _write(statements: t.Sequence[tuple[str, t.Sequence[t.Any]]]) -> None:
    if not statements:
        return
    try:
        with _WRITE_LOCK:
            conn = _conn()
            with conn:
                for sql, params in statements:
                    conn.execute(sql, params)
    except Exception as exc:  # pylint: disable=broad-except
        logger.debug("zjsearch engine_stats: write failed: %r", exc)


class SqlCounterStorage:
    """``searx.metrics.models.CounterStorage`` over SQLite."""

    def configure(self, *args: t.Any) -> None:
        _write(
            [
                (
                    "INSERT OR IGNORE INTO engine_metrics_counters (key, value) VALUES (?, 0)",
                    (_key(args),),
                )
            ]
        )

    def configure_many(self, keys: t.Iterable[t.Sequence[t.Any]]) -> None:
        rows = [(_key(args),) for args in keys]
        if not rows:
            return
        try:
            with _WRITE_LOCK:
                conn = _conn()
                with conn:
                    conn.executemany(
                        "INSERT OR IGNORE INTO engine_metrics_counters (key, value) VALUES (?, 0)",
                        rows,
                    )
        except Exception as exc:  # pylint: disable=broad-except
            logger.debug("zjsearch engine_stats: configure counters failed: %r", exc)

    def get(self, *args: str) -> int:
        row = _read_one("SELECT value FROM engine_metrics_counters WHERE key = ?", (_key(args),))
        return int(row[0]) if row else 0

    def add(self, value: int, *args: str) -> None:
        _write(
            [
                (
                    "INSERT INTO engine_metrics_counters (key, value) VALUES (?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value = value + excluded.value",
                    (_key(args), int(value)),
                )
            ]
        )

    def clear(self) -> None:
        _write([("DELETE FROM engine_metrics_counters", ())])

    def dump(self) -> None:
        for row in _read("SELECT key, value FROM engine_metrics_counters ORDER BY key"):
            logger.debug("engine_stats counter %s = %s", row[0], row[1])


class SqlHistogram:
    """``searx.metrics.models.Histogram`` backed by SQLite rows: the summary
    (count/sum) and per-bucket counts persist, and every read property
    replays upstream's ``Histogram`` math over a snapshot so the percentiles
    and averages match byte-for-byte."""

    __slots__ = ("_key", "_width", "_size")

    def __init__(self, key: str, width: float, size: int) -> None:
        self._key = key
        self._width = width
        self._size = max(1, int(size))

    def observe(self, value: float) -> None:
        try:
            value = float(value)
            bucket = int(value / self._width) if self._width else 0
            if bucket < 0:
                bucket = 0
            elif bucket >= self._size:
                bucket = self._size - 1
            _write(
                [
                    (
                        "INSERT INTO engine_metrics_histograms (key, width, size, count, sum)"
                        " VALUES (?, ?, ?, 1, ?)"
                        " ON CONFLICT(key) DO UPDATE SET count = count + 1, sum = sum + excluded.sum",
                        (self._key, self._width, self._size, value),
                    ),
                    (
                        "INSERT INTO engine_metrics_histogram_buckets (key, bucket, n)"
                        " VALUES (?, ?, 1)"
                        " ON CONFLICT(key, bucket) DO UPDATE SET n = n + 1",
                        (self._key, bucket),
                    ),
                ]
            )
        except Exception as exc:  # pylint: disable=broad-except
            logger.debug("zjsearch engine_stats: histogram observe failed: %r", exc)

    def _snapshot(self) -> Histogram:
        row = _read_one("SELECT count, sum FROM engine_metrics_histograms WHERE key = ?", (self._key,))
        buckets = [0] * self._size
        for entry in _read("SELECT bucket, n FROM engine_metrics_histogram_buckets WHERE key = ?", (self._key,)):
            index = int(entry[0])
            if 0 <= index < self._size:
                buckets[index] = int(entry[1])
        histogram = Histogram(self._width, self._size)
        # upstream Histogram keeps its state on these attributes; seeding the
        # snapshot makes its percentage()/quartile math the single source
        histogram._quartiles = buckets  # pylint: disable=protected-access
        histogram._count = int(row[0]) if row else 0  # pylint: disable=protected-access
        histogram._sum = float(row[1]) if row else 0.0  # pylint: disable=protected-access
        return histogram

    @property
    def quartiles(self):
        return self._snapshot().quartiles

    @property
    def count(self):
        return self._snapshot().count

    @property
    def sum(self):
        return self._snapshot().sum

    @property
    def average(self):
        return self._snapshot().average

    @property
    def quartile_percentage(self):
        return self._snapshot().quartile_percentage

    @property
    def quartile_percentage_map(self):
        return self._snapshot().quartile_percentage_map

    def percentage(self, percentage):
        return self._snapshot().percentage(percentage)

    def __repr__(self) -> str:
        return f"SqlHistogram<{self._key}>"


class SqlHistogramStorage:
    """``searx.metrics.models.HistogramStorage`` over SQLite."""

    def __init__(self) -> None:
        self._dims: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def configure(self, width: float, size: int, *args: t.Any) -> SqlHistogram:
        key = _key(args)
        dims = (float(width), int(size))
        with self._lock:
            self._dims[key] = dims
        _write(
            [
                (
                    "INSERT OR IGNORE INTO engine_metrics_histograms (key, width, size, count, sum)"
                    " VALUES (?, ?, ?, 0, 0)",
                    (key, dims[0], dims[1]),
                )
            ]
        )
        return SqlHistogram(key, dims[0], dims[1])

    def configure_many(self, specs: t.Iterable[tuple[float, int, t.Sequence[t.Any]]]) -> None:
        rows = []
        dims: dict[str, tuple[float, int]] = {}
        for width, size, args in specs:
            key = _key(args)
            dim = (float(width), int(size))
            rows.append((key, dim[0], dim[1]))
            dims[key] = dim
        if not rows:
            return
        with self._lock:
            self._dims.update(dims)
        try:
            with _WRITE_LOCK:
                conn = _conn()
                with conn:
                    conn.executemany(
                        "INSERT OR IGNORE INTO engine_metrics_histograms (key, width, size, count, sum)"
                        " VALUES (?, ?, ?, 0, 0)",
                        rows,
                    )
        except Exception as exc:  # pylint: disable=broad-except
            logger.debug("zjsearch engine_stats: configure histograms failed: %r", exc)

    def get(self, *args: str) -> SqlHistogram | None:
        key = _key(args)
        with self._lock:
            dims = self._dims.get(key)
        if dims is None:
            row = _read_one("SELECT width, size FROM engine_metrics_histograms WHERE key = ?", (key,))
            if row is not None:
                dims = (float(row[0]), int(row[1]))
            elif len(args) >= 2 and tuple(args[-2:]) == ("result", "count"):
                dims = (1.0, 100)
            else:
                dims = (0.1, 600)
            with self._lock:
                self._dims[key] = dims
        return SqlHistogram(key, dims[0], dims[1])

    def clear_cache(self) -> None:
        with self._lock:
            self._dims.clear()

    def dump(self) -> None:
        for row in _read("SELECT key, count, sum FROM engine_metrics_histograms ORDER BY key"):
            logger.debug("engine_stats histogram %s count=%s sum=%s", row[0], row[1], row[2])


def _error_context_json(context: t.Any) -> str:
    return json.dumps(
        {
            "filename": str(getattr(context, "filename", "") or ""),
            "function": str(getattr(context, "function", "") or ""),
            "line_no": int(getattr(context, "line_no", 0) or 0),
            "code": str(getattr(context, "code", "") or ""),
            "exception_classname": getattr(context, "exception_classname", None),
            "log_message": getattr(context, "log_message", None),
            "log_parameters": list(getattr(context, "log_parameters", ()) or ()),
            "secondary": bool(getattr(context, "secondary", False)),
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def _error_context_from_json(raw: str) -> t.Any:
    from searx.metrics.error_recorder import ErrorContext  # pylint: disable=import-outside-toplevel

    data = json.loads(raw)
    data["log_parameters"] = tuple(data.get("log_parameters") or ())
    return ErrorContext(**data)


class _EngineErrors:
    """One engine's error-counter row map (the per-engine dict
    ``error_recorder.add_error_context`` reads/writes)."""

    def __init__(self, engine: str) -> None:
        self._engine = engine

    def get(self, context: t.Any, default: t.Any = None) -> t.Any:
        row = _read_one(
            "SELECT count FROM engine_metrics_errors WHERE engine = ? AND context = ?",
            (self._engine, _error_context_json(context)),
        )
        return int(row[0]) if row else default

    def __getitem__(self, context: t.Any) -> int:
        value = self.get(context)
        if value is None:
            raise KeyError(context)
        return int(value)

    def __setitem__(self, context: t.Any, value: int) -> None:
        _write(
            [
                (
                    "INSERT INTO engine_metrics_errors (engine, context, count) VALUES (?, ?, ?)"
                    " ON CONFLICT(engine, context) DO UPDATE SET count = excluded.count",
                    (self._engine, _error_context_json(context), int(value)),
                )
            ]
        )

    def items(self) -> list[tuple[t.Any, int]]:
        out: list[tuple[t.Any, int]] = []
        for row in _read("SELECT context, count FROM engine_metrics_errors WHERE engine = ?", (self._engine,)):
            try:
                out.append((_error_context_from_json(row[0]), int(row[1])))
            except Exception:  # pylint: disable=broad-except
                continue
        return out

    def clear(self) -> None:
        _write([("DELETE FROM engine_metrics_errors WHERE engine = ?", (self._engine,))])


class PersistentErrors:
    """The SQL-backed replacement for ``error_recorder.errors_per_engines``
    (mapping-like: ``keys`` / ``items`` / ``[]`` / ``setdefault`` /
    ``clear``)."""

    def keys(self) -> list[str]:
        return [str(row[0]) for row in _read("SELECT DISTINCT engine FROM engine_metrics_errors ORDER BY engine")]

    def __iter__(self):
        return iter(self.keys())

    def __len__(self) -> int:
        row = _read_one("SELECT COUNT(DISTINCT engine) FROM engine_metrics_errors")
        return int(row[0]) if row else 0

    def __contains__(self, engine: object) -> bool:
        row = _read_one("SELECT 1 FROM engine_metrics_errors WHERE engine = ? LIMIT 1", (str(engine),))
        return row is not None

    def __getitem__(self, engine: str) -> dict[t.Any, int]:
        return dict(_EngineErrors(str(engine)).items())

    def get(self, engine: str, default: t.Any = None) -> t.Any:
        return self[engine]

    def setdefault(self, engine: str, default: t.Any = None) -> _EngineErrors:
        return _EngineErrors(str(engine))

    def clear(self) -> None:
        _write([("DELETE FROM engine_metrics_errors", ())])

    def items(self) -> list[tuple[str, dict[t.Any, int]]]:
        return [(engine, self[engine]) for engine in self.keys()]


_COUNTER = SqlCounterStorage()
_HISTOGRAM = SqlHistogramStorage()
_ERRORS = PersistentErrors()


def configure(engine_names: t.Sequence[str] | None = None) -> None:
    """Create the metric rows for the deployment's engines -- the same key
    layout upstream ``searx.metrics.initialize`` configures."""
    from searx.engines import engines  # pylint: disable=import-outside-toplevel

    names = list(engine_names) if engine_names is not None else list(engines)
    max_timeout = 2
    for name in names:
        engine = engines.get(name)
        if engine is None:
            continue
        try:
            max_timeout = max(max_timeout, engine.timeout)
        except Exception:  # pylint: disable=broad-except
            pass
    width = 0.1
    size = int(1.5 * max_timeout / width)
    counter_keys: list[tuple[t.Any, ...]] = []
    histogram_specs: list[tuple[float, int, tuple[t.Any, ...]]] = []
    for name in names:
        counter_keys.extend(
            [
                ("engine", name, "search", "count", "sent"),
                ("engine", name, "search", "count", "successful"),
                ("engine", name, "search", "count", "error"),
                ("engine", name, "score"),
            ]
        )
        histogram_specs.extend(
            [
                (1.0, 100, ("engine", name, "result", "count")),
                (width, size, ("engine", name, "time", "http")),
                (width, size, ("engine", name, "time", "total")),
            ]
        )
    _COUNTER.configure_many(counter_keys)
    _HISTOGRAM.configure_many(histogram_specs)


def install() -> None:
    """Swap upstream's in-memory metric storages for the SQL-backed ones.
    Called once by the hijacked entrypoint after the upstream bootstrap
    (which ran its own in-memory ``initialize``)."""
    from searx import metrics  # pylint: disable=import-outside-toplevel
    from searx.metrics import error_recorder  # pylint: disable=import-outside-toplevel

    if not get_setting("general.enable_metrics"):
        return
    try:
        configure()
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch engine_stats: configure failed: %r", exc)
    metrics.counter_storage = _COUNTER
    metrics.histogram_storage = _HISTOGRAM
    metrics.errors_per_engines = _ERRORS
    error_recorder.errors_per_engines = _ERRORS


def reset(engine_names: t.Sequence[str] | None = None) -> None:
    """ADMIN reset: wipe every persisted metric row and re-create the
    configured keys (the boot-time layout) so the next search is ready."""
    from searx import metrics  # pylint: disable=import-outside-toplevel
    from searx.metrics import error_recorder  # pylint: disable=import-outside-toplevel

    try:
        with _WRITE_LOCK:
            conn = _conn()
            with conn:
                conn.execute("DELETE FROM engine_metrics_counters")
                conn.execute("DELETE FROM engine_metrics_histograms")
                conn.execute("DELETE FROM engine_metrics_histogram_buckets")
                conn.execute("DELETE FROM engine_metrics_errors")
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("zjsearch engine_stats: reset failed: %r", exc)
        return
    _HISTOGRAM.clear_cache()
    if get_setting("general.enable_metrics"):
        try:
            configure(engine_names)
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("zjsearch engine_stats: reconfigure failed: %r", exc)
        metrics.counter_storage = _COUNTER
        metrics.histogram_storage = _HISTOGRAM
        metrics.errors_per_engines = _ERRORS
        error_recorder.errors_per_engines = _ERRORS
        return
    from searx.engines import engines  # pylint: disable=import-outside-toplevel

    metrics.initialize(list(engine_names) if engine_names is not None else list(engines), False)
    error_recorder.errors_per_engines.clear()