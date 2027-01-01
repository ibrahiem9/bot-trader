# V6 Treasury price proxy

This is a research proxy, not a validated strategy signal, not an official
Treasury/Fed zero curve, and not a rule freeze. Before use, compare the
implied discount factors and zero rates with independent official curve
evidence for matching dates, maturities and compounding conventions.

## Construction

Pass one admitted `TreasuryRow` to `bot_trader.treasury_proxy.bootstrap_curve`.
Selection and publication timing remain upstream as described in
[v6 source admission](v6-treasury-source-admission.md). Record the input hash,
as-of cutoff and selected row date for reproduction. The proxy checks finite
Decimal yields in [−5, 25] percentage points and uses Python floats for the
calculation. A quote of 4 means 4% annually.

Let p(t) denote the annual par quote in percentage points at t years.
Between consecutive anchors a and b from (0.25, 7, 10), use
`p(t) = p(a) + (p(b) - p(a)) * (t - a) / (b - a)`. No extrapolation is used.

- Discount one unit at three months using simple interest,
  `D(0.25) = 1 / (1 + p(0.25) / 400)`.
- For n from 1 through 20, set t = n/2 and half-year coupon per unit
  `c = p(t) / 200`. Solve the unit par price equation sequentially with
  `D(t) = (1 - c * sum(D(i/2) for i = 1..n-1)) / (1 + c)`.
  The first sum is zero. Three months anchors interpolation only and
  contributes no coupon.
- Return an immutable tuple of frozen points in increasing maturity order.
  Each reports years, dimensionless discount factor and nominal annual
  semiannually compounded zero rate in percentage points,
  `zero_pct = 200 * (D(t) ** (-1 / (2*t)) - 1)`. Thus a flat 4% par curve
  gives a 4.02% three-month zero and 4% zeros at all coupon dates.

## Hypothetical note

`price_note(curve, years, coupon_pct, face=100)` assumes settlement just
after a coupon payment, equal half-years and bullet repayment at n/2 years
for n from 1 to 20. For positive finite face F and annual coupon q in the
same percentage range as the yields, the price in face currency units is
`F * (D(n/2) + (q / 200) * sum(D(i/2) for i = 1..n))`.
Setting q to p(n/2) recovers face up to floating-point rounding.

There is no accrued interest, calendar adjustment, tax treatment, spread,
default or trading cost. Negative coupons are mathematical scenarios.
Negative rates can produce factors above one. Nonpositive or nonfinite
factors invalidate the bootstrap. Positive factors alone do not establish
plausible forward rates. Three anchors leave most maturities dependent on
interpolation, and repricing par by construction only checks internal consistency.
