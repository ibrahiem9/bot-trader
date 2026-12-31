import hashlib
from datetime import date
from decimal import Decimal

import pytest

from bot_trader.treasury_curve import TreasuryRow, load_treasury_curve

HEADER = "Date,3 Mo,7 Yr,10 Yr\n"
SAMPLE = (
    " 10 Yr ,Date,Extra, 3 Mo,7 Yr \r\n"
    '4.20,2024-01-08,"a,b", 5.1 ,4.01\r\n'
    "25,2024-01-05,x,-5,0\r\n"
)


def load(tmp_path, content):
    path = tmp_path / "curve.csv"
    path.write_bytes(content.encode())
    return load_treasury_curve(path)


def test_sorted_percentages_and_provenance(tmp_path):
    curve = load(tmp_path, SAMPLE)
    assert curve.rows == (
        TreasuryRow(date(2024, 1, 5), Decimal(-5), Decimal(0), Decimal(25)),
        TreasuryRow(date(2024, 1, 8), Decimal("5.1"), Decimal("4.01"), Decimal("4.20")),
    )
    assert curve.provenance() == {
        "sha256": hashlib.sha256(SAMPLE.encode()).hexdigest(),
        "row_count": 2,
        "first_date": "2024-01-05",
        "last_date": "2024-01-08",
        "coverage": {"Date": 2, "3 Mo": 2, "7 Yr": 2, "10 Yr": 2},
    }
    assert load(tmp_path, SAMPLE).provenance() == curve.provenance()


@pytest.mark.parametrize(("content", "error"), [
    ("Date,3 Mo,10 Yr\n", "7 Yr"),
    ("Date,3 Mo,7 Yr,10 Yr, 3 Mo \n", "3 Mo"),
    (HEADER, "No Treasury observations"),
    (HEADER + "2024-01-05,1,2\n", "fields"),
    (HEADER + "2024-01-05,1,2,3\n" * 2, "duplicate Date"),
    (HEADER + "2024-02-30,1,2,3", "invalid Date"),
    (HEADER + "20240105,1,2,3", "invalid Date"),
    (HEADER + ",1,2,3", "invalid Date"),
    (HEADER + "2024-01-05, ,2,3", "3 Mo"),
    (HEADER + "2024-01-05,1,N/A,3", "7 Yr"),
    (HEADER + '2024-01-05,1,2,"3', "Invalid CSV"),
])
def test_invalid_csv(tmp_path, content, error):
    with pytest.raises(ValueError, match=error):
        load(tmp_path, content)


@pytest.mark.parametrize("value", ["", "NaN", "inf", "-Infinity", "4%", "1_0", "-5.01", "25.01"])
def test_invalid_percentage(tmp_path, value):
    with pytest.raises(ValueError, match="10 Yr"):
        load(tmp_path, HEADER + f"2024-01-05,1,2,{value}")


def test_calendar_cutoff(tmp_path):
    curve = load(tmp_path, SAMPLE)
    friday, monday = curve.rows
    assert curve.as_of(monday.date) == friday
    assert curve.as_of(monday.date, lag_days=0) == monday
    assert curve.as_of(date(2024, 1, 9)) == monday
    assert curve.as_of(date(2024, 1, 9), lag_days=2) == friday
    with pytest.raises(ValueError, match="No Treasury row"):
        curve.as_of(friday.date)
    with pytest.raises(ValueError, match="lag_days"):
        curve.as_of(monday.date, lag_days=-1)
