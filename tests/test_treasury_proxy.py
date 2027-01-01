from datetime import date
from decimal import Decimal
from itertools import pairwise

import pytest

from bot_trader.treasury_curve import TreasuryRow
from bot_trader.treasury_proxy import bootstrap_curve, price_note


def row(short, seven, ten):
    return TreasuryRow(date(2024, 1, 5), Decimal(short), Decimal(seven), Decimal(ten))


def test_flat_curve():
    curve = bootstrap_curve(row(4, 4, 4))
    assert len(curve) == 21
    assert curve[0].years == 0.25
    assert curve[0].discount_factor == pytest.approx(1 / 1.01)
    assert curve[0].zero_pct == pytest.approx(4.02)
    for n, point in enumerate(curve[1:], 1):
        assert point.years == n / 2
        assert point.discount_factor == pytest.approx(1.02 ** -n)
        assert point.zero_pct == pytest.approx(4)
        assert price_note(curve, point.years, 4) == pytest.approx(100)
    assert price_note(curve, 2, 0, face=500) == pytest.approx(500 / 1.02**4)


@pytest.mark.parametrize("short, seven, ten", [(2, 4, 6), (6, 5, 4)])
def test_sloped_curve(short, seven, ten):
    curve = bootstrap_curve(row(short, seven, ten))
    for left, right in pairwise(curve):
        assert left.discount_factor > right.discount_factor > 0
        assert (right.zero_pct - left.zero_pct) * (ten - short) > 0
    assert price_note(curve, 7, seven) == pytest.approx(100)
    assert price_note(curve, 10, ten) == pytest.approx(100)
    assert price_note(curve, 2.5, (2 * short + seven) / 3) == pytest.approx(100)
    assert price_note(curve, 8.5, (seven + ten) / 2) == pytest.approx(100)


def test_negative_rates_allow_discounts_above_one():
    curve = bootstrap_curve(row(-5, -5, -5))
    assert curve[-1].discount_factor > 1
    assert price_note(curve, 10, -5) == pytest.approx(100)


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-5.01", "25.01"])
def test_invalid_yield(bad):
    with pytest.raises(ValueError, match="yields"):
        bootstrap_curve(row(4, bad, 4))


def test_inconsistent_nodes():
    with pytest.raises(ValueError, match="discount factor"):
        bootstrap_curve(row(1, 1, 25))


@pytest.mark.parametrize("years", [0, 0.25, 1.1, 10.5, float("nan")])
def test_invalid_maturity(years):
    with pytest.raises(ValueError, match="years"):
        price_note(bootstrap_curve(row(4, 4, 4)), years, 4)


@pytest.mark.parametrize("face", [0, -1, float("inf"), float("nan")])
def test_invalid_face(face):
    with pytest.raises(ValueError, match="face"):
        price_note(bootstrap_curve(row(4, 4, 4)), 7, 4, face)


def test_invalid_coupon_and_incomplete_grid():
    curve = bootstrap_curve(row(4, 4, 4))
    with pytest.raises(ValueError, match="coupon_pct"):
        price_note(curve, 7, float("nan"))
    with pytest.raises(ValueError, match="discount factor"):
        price_note(curve[:-1], 10, 4)
    with pytest.raises(ValueError, match="discount factor"):
        price_note(curve[1:], 7, 4)


def test_steep_inversion_can_imply_negative_forward_rates():
    curve = bootstrap_curve(row(6, 4, 3))
    assert 0 < curve[-2].discount_factor < curve[-1].discount_factor
    assert price_note(curve, 10, 3) == pytest.approx(100)
