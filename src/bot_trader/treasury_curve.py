"""Offline admission of daily Treasury par yields in percentage points."""
from __future__ import annotations

import csv
import hashlib
import io
import re
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from operator import attrgetter
from pathlib import Path

REQUIRED_COLUMNS = ("Date", "3 Mo", "7 Yr", "10 Yr")


@dataclass(frozen=True)
class TreasuryRow:
    date: date
    three_month: Decimal
    seven_year: Decimal
    ten_year: Decimal


@dataclass(frozen=True)
class TreasuryCurve:
    rows: tuple[TreasuryRow, ...]
    sha256: str

    def provenance(self) -> dict:
        count = len(self.rows)
        return {
            "sha256": self.sha256,
            "row_count": count,
            "first_date": self.rows[0].date.isoformat(),
            "last_date": self.rows[-1].date.isoformat(),
            # Admission requires every field on every row.
            "coverage": {column: count for column in REQUIRED_COLUMNS},
        }

    def as_of(self, decision_date: date, lag_days: int = 1) -> TreasuryRow:
        """Select the latest observation on or before the calendar-day cutoff."""
        if type(lag_days) is not int or lag_days < 0:
            raise ValueError("lag_days must be a non-negative integer")
        cutoff = decision_date - timedelta(days=lag_days)
        end = bisect_right(self.rows, cutoff, key=attrgetter("date"))
        if not end:
            raise ValueError(f"No Treasury row on or before {cutoff}")
        return self.rows[end - 1]


def _yield_pct(value: str, column: str, line: int) -> Decimal:
    value = value.strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", value):
        raise ValueError(f"Line {line}: {column} requires a finite decimal percentage")
    result = Decimal(value)
    if not -5 <= result <= 25:
        raise ValueError(f"Line {line}: {column} outside [-5, 25] percent")
    return result


def load_treasury_curve(path: str | Path) -> TreasuryCurve:
    """Hash and parse the same local CSV bytes, rejecting incomplete observations."""
    raw = Path(path).read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    rows = {}
    try:
        headers = [name.strip() for name in next(reader, [])]
        for column in REQUIRED_COLUMNS:
            if headers.count(column) != 1:
                raise ValueError(f"Expected exactly one {column} column")
        for fields in reader:
            line = reader.line_num
            if len(fields) != len(headers):
                raise ValueError(f"Line {line}: expected {len(headers)} fields")
            record = dict(zip(headers, fields))
            value = record["Date"].strip()
            try:
                day = date.fromisoformat(value)
                if day.isoformat() != value:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"Line {line}: invalid Date, expected YYYY-MM-DD") from exc
            if day in rows:
                raise ValueError(f"Line {line}: duplicate Date {day}")
            rows[day] = TreasuryRow(
                day, *(_yield_pct(record[name], name, line) for name in REQUIRED_COLUMNS[1:])
            )
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV near line {reader.line_num}: {exc}") from exc
    if not rows:
        raise ValueError("No Treasury observations")
    return TreasuryCurve(tuple(rows[day] for day in sorted(rows)), hashlib.sha256(raw).hexdigest())
