# V6 Treasury par-yield source admission

V6 remains discovery-only. `bot_trader.treasury_curve.load_treasury_curve(path)`
reads a local UTF-8 CSV offline. After trimming header whitespace, it requires
exactly one each of `Date`, `3 Mo`, `7 Yr` and `10 Yr` in any order. Extra columns
are ignored. Every row must match the header width. The file must contain at least
one observation with a unique ISO date (`YYYY-MM-DD`) per row.

The loader returns immutable rows sorted by date. The three yields are plain
decimal percentages stored as `Decimal` values. For example, `4.25` means 4.25%.
The inclusive range of −5% through 25% is a screening choice that allows negative
rates and high historical yields while catching gross unit errors. Blank,
non-numeric, non-finite or out-of-range required values reject the whole file.

`curve.provenance()` reports the SHA-256 of the original bytes, row count,
first and last ISO dates and valid observation counts per required column.
Complete coverage describes supplied rows only. It cannot establish that every
publication date is present.

## Decision timing

`curve.as_of(decision_date, lag_days=1)` returns the latest observation dated
on or before the decision date minus the lag in calendar days. A Monday decision
can use Friday's observation if the weekend has no rows. Only an explicit zero
lag permits same-day observations. Invalid lags and cutoffs with no eligible
observation raise `ValueError`.

The one-day lag is a conservative assumption. This slice does **not** certify
historical publication vintages or a par-curve-to-price calculation. Both remain
the next V6 source gate before freezing a rule or examining ETF returns.
