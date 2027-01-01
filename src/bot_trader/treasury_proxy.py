"""Offline Treasury research proxy with annual rates in percentage points."""
from dataclasses import dataclass
from math import isfinite

from .treasury_curve import TreasuryRow


@dataclass(frozen=True)
class CurvePoint:
    years: float
    discount_factor: float
    zero_pct: float


def _point(years: float, discount: float) -> CurvePoint:
    if not isfinite(discount) or discount <= 0:
        raise ValueError(f"Invalid discount factor at {years} years")
    zero_pct = 200 * (discount ** (-1 / (2 * years)) - 1)
    return CurvePoint(years, discount, zero_pct)


def bootstrap_curve(row: TreasuryRow) -> tuple[CurvePoint, ...]:
    """Return the simple quarter-year point and 20 semiannual points with nominal zeros."""
    yields = (row.three_month, row.seven_year, row.ten_year)
    if any(not value.is_finite() or not -5 <= value <= 25 for value in yields):
        raise ValueError("Treasury yields must be finite and within [-5, 25] percent")
    short, seven, ten = map(float, yields)
    points = [_point(0.25, 1 / (1 + short / 400))]
    # The three-month anchor is never a semiannual coupon date.
    prior_sum = 0.0
    for period in range(1, 21):
        years = period / 2
        if years <= 7:
            par_pct = short + (seven - short) * (years - 0.25) / 6.75
        else:
            par_pct = seven + (ten - seven) * (years - 7) / 3
        coupon = par_pct / 200
        discount = (1 - coupon * prior_sum) / (1 + coupon)
        points.append(_point(years, discount))
        prior_sum += discount
    return tuple(points)


def price_note(
    curve: tuple[CurvePoint, ...], years: float, coupon_pct: float, face: float = 100.0
) -> float:
    """Price a fixed annual percentage coupon paid semiannually, on a coupon date."""
    if not isfinite(face) or face <= 0:
        raise ValueError("face must be finite and positive")
    if not isfinite(coupon_pct) or not -5 <= coupon_pct <= 25:
        raise ValueError("coupon_pct must be finite and within [-5, 25]")
    if not 0.5 <= years <= 10 or years % 0.5:
        raise ValueError("years must be a half-year multiple from 0.5 through 10")
    periods = int(2 * years)
    if len(curve) <= periods:
        raise ValueError("Missing discount factors through maturity")
    total = 0.0
    for period in range(1, periods + 1):
        point = curve[period]
        discount = point.discount_factor
        if point.years != period / 2 or not isfinite(discount) or discount <= 0:
            raise ValueError(f"Invalid discount factor at {period / 2} years")
        total += discount
    return face * (curve[periods].discount_factor + coupon_pct / 200 * total)
