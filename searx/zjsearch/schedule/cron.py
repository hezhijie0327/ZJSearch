# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The 5-field cron expression parser and timezone-aware next-run calculator.

Standard crontab grammar: ``minute hour day-of-month month day-of-week``
with ``*``, lists, ranges and steps (``*/15``, ``1-5``, ``0,30``,
``10-20/2``).  Day-of-week is ``0`` or ``7`` = Sunday.  When BOTH
day-of-month and day-of-week are restricted, a day matches if either
matches (Vixie cron semantics); otherwise the restricted one decides.

The next-run calculator steps in the task's IANA timezone through real
wall times: nonexistent spring-forward times are skipped and ambiguous
fall-back times resolve to the earliest matching epoch after the cursor.
Pure stdlib (``zoneinfo``) -- no scheduler dependency.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class CronError(ValueError):
    """An invalid cron expression or timezone (the API answers 422)."""


class CronSpec:  # pylint: disable=too-few-public-methods
    """The parsed sets; ``dom_star``/``dow_star`` carry the Vixie OR rule."""

    __slots__ = ("minutes", "hours", "days", "months", "weekdays", "dom_star", "dow_star")

    def __init__(
        self,
        minutes: frozenset[int],
        hours: frozenset[int],
        days: frozenset[int],
        months: frozenset[int],
        weekdays: frozenset[int],
        dom_star: bool,
        dow_star: bool,
    ) -> None:
        self.minutes = minutes
        self.hours = hours
        self.days = days
        self.months = months
        self.weekdays = weekdays
        self.dom_star = dom_star
        self.dow_star = dow_star


_FIELDS: tuple[tuple[str, int, int], ...] = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day", 1, 31),
    ("month", 1, 12),
    ("weekday", 0, 7),
)

_MAX_YEARS_SEARCH = 8


def _parse_part(part: str, low: int, high: int, name: str) -> set[int]:
    if not part:
        raise CronError(f"empty {name} field")
    base, slash, step_raw = part.partition("/")
    if slash:
        try:
            step = int(step_raw)
        except ValueError as exc:
            raise CronError(f"invalid {name} step {step_raw!r}") from exc
        if step <= 0:
            raise CronError(f"invalid {name} step {step_raw!r}")
    else:
        step = 1
    if base == "*":
        start, end = low, high
    elif "-" in base:
        left, _, right = base.partition("-")
        try:
            start, end = int(left), int(right)
        except ValueError as exc:
            raise CronError(f"invalid {name} range {base!r}") from exc
        if start > end:
            raise CronError(f"invalid {name} range {base!r}")
    else:
        try:
            start = int(base)
        except ValueError as exc:
            raise CronError(f"invalid {name} value {base!r}") from exc
        end = high if slash else start
    if start < low or end > high or start > end:
        raise CronError(f"{name} out of range {low}-{high}: {part!r}")
    return set(range(start, end + 1, step))


def _parse_field(raw: str, low: int, high: int, name: str) -> set[int]:
    values: set[int] = set()
    for part in raw.split(","):
        values |= _parse_part(part.strip(), low, high, name)
    if not values:
        raise CronError(f"empty {name} field")
    return values


def parse(expr: str) -> CronSpec:
    """Parse and validate a 5-field cron expression."""
    fields = str(expr or "").strip().split()
    if len(fields) != 5:
        raise CronError("cron must have 5 fields: minute hour day month weekday")
    parsed = [_parse_field(raw, low, high, name) for raw, (name, low, high) in zip(fields, _FIELDS)]
    minutes, hours, days, months, weekdays_raw = parsed
    # cron weekday 0/7 = Sunday -> python weekday Monday=0..Sunday=6
    weekdays = frozenset((value - 1) % 7 for value in weekdays_raw)
    return CronSpec(
        minutes=frozenset(minutes),
        hours=frozenset(hours),
        days=frozenset(days),
        months=frozenset(months),
        weekdays=weekdays,
        dom_star=fields[2].startswith("*"),
        dow_star=fields[4].startswith("*"),
    )


def zone(tz_name: str) -> ZoneInfo:
    """Resolve the task's IANA timezone."""
    try:
        return ZoneInfo(str(tz_name or "").strip())
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise CronError(f"unknown timezone {tz_name!r}") from exc


def validate_timezone(tz_name: str) -> str:
    """Validate an IANA timezone name; returns the stripped name."""
    name = str(tz_name or "").strip()
    zone(name)
    return name


def _day_matches(spec: CronSpec, day: date) -> bool:
    if day.month not in spec.months:
        return False
    dom_ok = day.day in spec.days
    dow_ok = day.weekday() in spec.weekdays
    if spec.dom_star and spec.dow_star:
        return True
    if spec.dom_star:
        return dow_ok
    if spec.dow_star:
        return dom_ok
    return dom_ok or dow_ok


def _local_epochs(naive: datetime, tzinfo: ZoneInfo) -> list[float]:
    """The real epochs of a local wall time: both folds for an ambiguous
    time, empty for a nonexistent spring-forward gap."""
    epochs: set[float] = set()
    for fold in (0, 1):
        aware = naive.replace(tzinfo=tzinfo, fold=fold)
        epoch = aware.timestamp()
        if datetime.fromtimestamp(epoch, tzinfo).replace(tzinfo=None) == naive:
            epochs.add(epoch)
    return sorted(epochs)


def next_after(expr: str | CronSpec, tz_name: str, after_epoch: float) -> float | None:
    """The first matching epoch strictly after ``after_epoch``, or ``None``
    when the expression has no match in the next 8 years."""
    spec = expr if isinstance(expr, CronSpec) else parse(expr)
    tz = zone(tz_name)
    start_day = datetime.fromtimestamp(after_epoch, tz).date()
    hours = sorted(spec.hours)
    minutes = sorted(spec.minutes)
    for offset in range(_MAX_YEARS_SEARCH * 366 + 1):
        day = start_day + timedelta(days=offset)
        if not _day_matches(spec, day):
            continue
        best: float | None = None
        for hour in hours:
            for minute in minutes:
                naive = datetime.combine(day, time(hour, minute))
                for epoch in _local_epochs(naive, tz):
                    if epoch > after_epoch and (best is None or epoch < best):
                        best = epoch
        if best is not None:
            return best
    return None


def next_runs(expr: str, tz_name: str, after_epoch: float, count: int = 3) -> list[float]:
    """The next ``count`` matching epochs strictly after ``after_epoch``."""
    spec = parse(expr)
    zone(tz_name)
    runs: list[float] = []
    cursor = after_epoch
    for _ in range(max(0, count)):
        epoch = next_after(spec, tz_name, cursor)
        if epoch is None:
            break
        runs.append(epoch)
        cursor = epoch
    return runs


def ms_of_epoch(value: float | None) -> float | None:
    return None if value is None else float(value) * 1000.0


__all__ = ["CronError", "CronSpec", "next_after", "next_runs", "parse", "validate_timezone"]
