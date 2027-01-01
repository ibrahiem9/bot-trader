"""Offline comparisons of explicitly dated Treasury par-yield captures."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

from bot_trader.treasury_curve import TreasuryCurve, TreasuryRow, load_treasury_curve

MAX_LAG_DAYS = 30
_COLUMNS = ("3 Mo", "7 Yr", "10 Yr")


@dataclass(frozen=True)
class VintageSnapshot:
    vintage_date: date
    curve: TreasuryCurve

    def __post_init__(self) -> None:
        if type(self.vintage_date) is not date:
            raise ValueError("vintage_date must be a date")


@dataclass(frozen=True)
class Revision:
    observation_date: date
    from_value: Decimal
    to_value: Decimal
    vintage_date: date


@dataclass(frozen=True)
class ColumnAudit:
    column: str
    max_absolute_revision: Decimal  # Relative to the latest vintage, in percentage points.
    revisions: tuple[Revision, ...]


@dataclass(frozen=True)
class LateAddition:
    observation_date: date
    vintage_date: date


@dataclass(frozen=True)
class SnapshotAudit:
    vintage_date: date
    first_date: date
    last_date: date
    has_revision: bool
    has_late_addition: bool


@dataclass(frozen=True)
class VintageAudit:
    columns: tuple[ColumnAudit, ...]
    late_additions: tuple[LateAddition, ...]
    snapshots: tuple[SnapshotAudit, ...]


@dataclass(frozen=True)
class LagViolation:
    vintage_date: date
    observation_date: date | None
    failing_vintage: date
    reason: str


def load_snapshots(pairs: Sequence[tuple[date, str | Path]]) -> tuple[VintageSnapshot, ...]:
    """Load local captures in vintage order, independent of input order."""
    if not pairs:
        raise ValueError("At least one vintage is required")
    paths = {}
    for vintage, path in pairs:
        if type(vintage) is not date:
            raise ValueError("vintage_date must be a date")
        if vintage in paths:
            raise ValueError(f"Duplicate vintage {vintage}")
        paths[vintage] = path

    snapshots = []
    for vintage, path in sorted(paths.items()):
        try:
            curve = load_treasury_curve(path)
        except (ValueError, OSError) as exc:
            raise ValueError(f"Vintage {vintage}: {exc}") from exc
        snapshots.append(VintageSnapshot(vintage, curve))
    return tuple(snapshots)


def _index(snapshots: Sequence[VintageSnapshot]) -> tuple[dict[date, TreasuryRow], ...]:
    if not snapshots:
        raise ValueError("At least one snapshot is required")
    if any(a.vintage_date >= b.vintage_date for a, b in pairwise(snapshots)):
        raise ValueError("Vintage dates must be strictly increasing")
    return tuple({row.date: row for row in snapshot.curve.rows} for snapshot in snapshots)


def _values(row: TreasuryRow) -> tuple[Decimal, Decimal, Decimal]:
    return row.three_month, row.seven_year, row.ten_year


def _exact_abs_diff(left: Decimal, right: Decimal) -> Decimal:
    """Return |right - left| exactly, independent of the caller's decimal context."""
    if not left.is_finite() or not right.is_finite():
        raise ValueError("Revisions require finite decimals")
    left_sign, left_digits, left_exp = left.as_tuple()
    right_sign, right_digits, right_exp = right.as_tuple()
    exponent = min(left_exp, right_exp)
    left_int = int("".join(map(str, left_digits))) * 10 ** (left_exp - exponent)
    right_int = int("".join(map(str, right_digits))) * 10 ** (right_exp - exponent)
    if left_sign:
        left_int = -left_int
    if right_sign:
        right_int = -right_int
    return Decimal(f"{abs(right_int - left_int)}E{exponent}")


def audit_vintages(snapshots: Sequence[VintageSnapshot]) -> VintageAudit:
    """Compare shared observations to the latest capture and log consecutive changes."""
    tables = _index(snapshots)
    maxima = dict.fromkeys(_COLUMNS, Decimal(0))
    revisions: dict[str, list[Revision]] = {column: [] for column in _COLUMNS}
    additions = []
    summaries: list[SnapshotAudit] = []
    seen: set[date] = set()
    previous: dict[date, TreasuryRow] = {}
    for snapshot, table in zip(snapshots, tables):
        vintage = snapshot.vintage_date
        revised = added = False
        for day, row in table.items():
            if day not in seen and any(s.first_date <= day <= s.last_date for s in summaries):
                additions.append(LateAddition(day, vintage))
                added = True
            if day in previous and previous[day] != row:
                for column, old, new in zip(_COLUMNS, _values(previous[day]), _values(row)):
                    if old != new:
                        revisions[column].append(Revision(day, old, new, vintage))
                        revised = True
            latest = tables[-1].get(day)
            if latest is not None and latest != row:
                for column, old, new in zip(_COLUMNS, _values(row), _values(latest)):
                    maxima[column] = max(maxima[column], _exact_abs_diff(old, new))
        rows = snapshot.curve.rows
        summaries.append(SnapshotAudit(vintage, rows[0].date, rows[-1].date, revised, added))
        seen.update(table)
        previous = table

    columns = tuple(ColumnAudit(c, maxima[c], tuple(revisions[c])) for c in _COLUMNS)
    return VintageAudit(columns, tuple(additions), tuple(summaries))


def _violations(
    snapshots: Sequence[VintageSnapshot], tables: tuple[dict[date, TreasuryRow], ...], lag_days: int
) -> tuple[LagViolation, ...]:
    failures = []
    for i, snapshot in enumerate(snapshots):
        vintage = snapshot.vintage_date
        try:
            row = snapshot.curve.as_of(vintage, lag_days)
        except (ValueError, OverflowError):
            failures.append(LagViolation(vintage, None, vintage, "no eligible row"))
            continue
        for j in range(i + 1, len(snapshots)):
            later = tables[j].get(row.date)
            if later != row:
                reason = "removed" if later is None else "revised"
                failures.append(LagViolation(vintage, row.date, snapshots[j].vintage_date, reason))
    return tuple(failures)


def lag_violations(snapshots: Sequence[VintageSnapshot], lag_days: int) -> tuple[LagViolation, ...]:
    """Report missing selections and every later mismatch for the selected dates."""
    if type(lag_days) is not int or lag_days < 0:
        raise ValueError("lag_days must be a non-negative integer")
    return _violations(snapshots, _index(snapshots), lag_days)


def lag_bound(snapshots: Sequence[VintageSnapshot]) -> int | None:
    """Return the first stable calendar lag from 0 through 30 days, if any."""
    tables = _index(snapshots)
    for lag in range(MAX_LAG_DAYS + 1):
        if not _violations(snapshots, tables, lag):
            return lag
    return None
