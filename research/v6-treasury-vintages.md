# V6 Treasury par-yield vintage audit

This offline audit is a research input. It does not freeze a rule or produce a
strategy signal. No ETF returns are inspected.

## Public evidence and limits

Treasury references and when each was checked:

- [Daily Treasury Par Yield Curve Rates](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve)
  — checked live 2027-01-01 (HTTP 200). The page states that par yields come from
  indicative bid-side quotes obtained by the Federal Reserve Bank of New York at
  or near 3:30 PM each trading day, and Treasury's methodology page states rates
  are usually available by 6:00 PM Eastern Time each trading day but may be
  delayed due to system problems or other issues. The CSV archive exposes only
  the current vintage, including for historical years, so a download today
  cannot establish what an earlier decision maker saw. Only separately
  preserved, dated snapshots can be audited. Retain the capture evidence and
  each admitted file's SHA-256. A prior source-inventory check on 2026-11-18
  found 1,750 dated rows for 2017-2023 with SHA-256
  `258a594eb64e9d21d9e8574b0b8580b0a5230dce56bb284ec6aa49a9a260897f`.
- [Treasury Yield Curve Methodology](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology)
  — checked live 2027-01-01 (HTTP 200). The page states it was revised and
  updated on 2025-02-18, that Treasury does not provide the computer formulation
  of its yield curve derivation program, and that Treasury reviews its
  methodology on a regular basis. Treasury's
  [par yield page](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve)
  states that on 12/6/2021 Treasury began using a monotone convex spline (MC)
  method for its official par yield curves and discontinued the quasi-cubic
  Hermite spline (HS) methodology. Treat 2021-12-06 as a structural break; a
  difference between observations across the break is never an ordinary
  revision. Evaluate coverage and timing separately on each side, and
  investigate any retrospective methodology restatement separately before
  interpreting the change log.
- [Daily Treasury Rate Archives](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives)
  — checked live 2027-01-01 (HTTP 200). The archive offers year-based downloads
  only; it has no selector for earlier publication vintages.

## What the audit counts

A snapshot pairs a caller-supplied vintage date with a complete local curve
accepted by `load_treasury_curve`. The date asserts availability, without proving
an intraday release time. Missing required values reject the file. Missing dates
are left absent. `load_snapshots` sorts unique dates. The analysis functions
require a nonempty, strictly increasing sequence.

For each of `3 Mo`, `7 Yr` and `10 Yr`, `audit_vintages` logs a revision when
the same observation date exists in consecutive snapshots with unequal decimal
values. It records the observation date, old and new values and later vintage.
The maximum absolute revision is the largest absolute difference in percentage
points between any snapshot and the latest on shared dates, zero if unchanged.
The event log preserves intermediate changes even when they later reverse.

A late addition is the first appearance of a date inside any earlier snapshot's
inclusive first-to-last observation range. Range extensions and reappearances
after removal do not count. Each snapshot reports its endpoints and flags for
revisions and late additions newly observed at that step. Both start false.

## Calendar-day lag bound

For each vintage V, `lag_violations` selects the last row dated on or before
V minus the candidate lag in calendar days using that capture's `as_of`.
No eligible row is a failure. The selected observation must remain present
with all three yields identical in every later capture. Each mismatch records
the selecting vintage, observation date and failing vintage. A missing selection
has no observation date. A later backfill does not cause a fresh selection.

`lag_bound` tries every integer from 0 through 30 in ascending order until
one has no violations. Stability need not be monotonic. `None` means the
supplied vintages cannot prove a safe lag within that search. Even zero only
describes the captures tested. Gaps between captures can hide revisions,
removals and publication delays. The existing `lag_days=1` remains a
conservative assumption without historical certification.
