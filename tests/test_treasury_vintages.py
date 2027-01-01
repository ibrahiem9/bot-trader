from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext

import pytest

from bot_trader.treasury_vintages import (
    LagViolation,
    LateAddition,
    Revision,
    SnapshotAudit,
    audit_vintages,
    lag_bound,
    lag_violations,
    load_snapshots,
)

A, B, C, D, E = (date(2024, 1, day) for day in range(1, 6))


def capture(tmp_path, vintage, *rows):
    path = tmp_path / f"{vintage}.csv"
    path.write_text("Date,3 Mo,7 Yr,10 Yr\n" + "".join(f"{day},{values}\n" for day, values in rows))
    return vintage, path


def test_stable_sorted_and_immutable(tmp_path):
    snapshots = load_snapshots([
        capture(tmp_path, B, (A, "1.0,2,3"), (B, "4,5,6")),
        capture(tmp_path, A, (A, "1,2,3")),
    ])
    assert tuple(s.vintage_date for s in snapshots) == (A, B)
    assert lag_bound(snapshots) == 0
    report = audit_vintages(snapshots)
    assert all(c.max_absolute_revision == 0 and c.revisions == () for c in report.columns)
    assert report.late_additions == ()
    with pytest.raises(FrozenInstanceError):
        snapshots[0].vintage_date = C
    with pytest.raises(FrozenInstanceError):
        report.columns[0].revisions = ()
    with pytest.raises(FrozenInstanceError):
        report.snapshots = ()


def test_consecutive_events_and_latest_differences(tmp_path):
    anchor = date(2023, 12, 31)
    base = (anchor, "1,2,3")
    snapshots = load_snapshots([
        capture(tmp_path, B, base, (B, "2,3,4")),
        capture(tmp_path, C, base, (B, "2.1,4,4")),
        capture(tmp_path, D, base, (B, "2.3,3,4")),
    ])
    report = audit_vintages(snapshots)
    short, seven, ten = report.columns
    assert [c.column for c in report.columns] == ["3 Mo", "7 Yr", "10 Yr"]
    assert short.max_absolute_revision == Decimal("0.3")
    assert short.revisions == (
        Revision(B, Decimal(2), Decimal("2.1"), C),
        Revision(B, Decimal("2.1"), Decimal("2.3"), D),
    )
    assert seven.max_absolute_revision == 1
    assert len(seven.revisions) == 2
    assert ten.revisions == ()
    assert report.snapshots == (
        SnapshotAudit(B, anchor, B, False, False),
        SnapshotAudit(C, anchor, B, True, False),
        SnapshotAudit(D, anchor, B, True, False),
    )
    assert lag_violations(snapshots, 0) == (
        LagViolation(B, B, C, "revised"),
        LagViolation(B, B, D, "revised"),
        LagViolation(C, B, D, "revised"),
    )
    assert lag_bound(snapshots) == 2
    assert lag_violations(snapshots, 2) == ()


def test_gap_from_nonadjacent_capture_and_temporary_removal(tmp_path):
    a, b, c = ((day, "1,2,3") for day in (A, B, C))
    snapshots = load_snapshots([
        capture(tmp_path, C, a, c),
        capture(tmp_path, D, a),
        capture(tmp_path, E, a, b, c),
    ])
    report = audit_vintages(snapshots)
    assert report.late_additions == (LateAddition(B, E),)
    assert report.snapshots[-1] == SnapshotAudit(E, A, C, False, True)
    assert lag_violations(snapshots, 0) == (LagViolation(C, C, D, "removed"),)
    assert lag_bound(snapshots) == 1


def test_no_provable_lag(tmp_path):
    snapshots = load_snapshots([
        capture(tmp_path, A, (A, "1,2,3")),
        capture(tmp_path, B, (A, "1,2,4")),
    ])
    assert lag_bound(snapshots) is None
    assert lag_violations(snapshots, 1) == (LagViolation(A, None, A, "no eligible row"),)
    for invalid in (-1, False, 1.0, "1"):
        with pytest.raises(ValueError):
            lag_violations(snapshots, invalid)


@pytest.mark.parametrize("precision", [28, 2, 1])
def test_revision_differences_ignore_caller_decimal_context(tmp_path, precision):
    snapshots = load_snapshots([
        capture(tmp_path, A, (A, "1.23,2,3"), (B, "1.123456789012345678901234567890,2,3")),
        capture(tmp_path, B, (A, "2.46,2,3"), (B, "1.123456789012345678901234567891,2,3")),
    ])
    with localcontext() as context:
        context.prec = precision
        report = audit_vintages(snapshots)
    assert report.columns[0].max_absolute_revision == Decimal("1.23")
    assert report.columns[0].revisions == (
        Revision(A, Decimal("1.23"), Decimal("2.46"), B),
        Revision(
            B,
            Decimal("1.123456789012345678901234567890"),
            Decimal("1.123456789012345678901234567891"),
            B,
        ),
    )


def test_revision_difference_supports_long_decimal_coefficients(tmp_path):
    high_precision = "1." + "0" * 4300 + "1"
    snapshots = load_snapshots([
        capture(tmp_path, A, (A, "1,2,3")),
        capture(tmp_path, B, (A, f"{high_precision},2,3")),
    ])
    with localcontext() as context:
        context.prec = 2
        report = audit_vintages(snapshots)
    assert report.columns[0].max_absolute_revision == Decimal("1E-4301")


def test_reject_invalid_inputs(tmp_path):
    first = capture(tmp_path, A, (A, "1,2,3"))
    second = capture(tmp_path, B, (A, "1,2,3"))
    for pairs in ([], [first, first], [("bad", first[1])], [(datetime(2024, 1, 1, tzinfo=UTC), first[1])]):
        with pytest.raises(ValueError):
            load_snapshots(pairs)
    with pytest.raises(ValueError, match="2024-01-03.*10 Yr"):
        load_snapshots([capture(tmp_path, C, (A, "1,2,N/A"))])

    a, b = load_snapshots([first, second])
    for invalid in ((), (b, a), (a, a)):
        for operation in (audit_vintages, lag_bound, lambda items: lag_violations(items, 0)):
            with pytest.raises(ValueError):
                operation(invalid)


@pytest.mark.parametrize(("day", "expected"), [(2, 30), (1, None)])
def test_lag_search_includes_day_30_and_stops_there(tmp_path, day, expected):
    base = (date(2023, 12, 31), "1,2,3")
    changed = date(2024, 1, day)
    snapshots = load_snapshots([
        capture(tmp_path, date(2024, 1, 31), base, (changed, "1,2,3")),
        capture(tmp_path, date(2024, 2, 1), base, (changed, "1,2,4")),
    ])
    assert lag_bound(snapshots) == expected
