# Synthetic verification results

A local invocation of `python replay.py` used Python 3.12.10, chdb-core 26.12.0 and embedded ClickHouse 26.12.1.1. Inputs came exclusively from [synthetic.csv](synthetic.csv).

| Check | Observed |
| --- | ---: |
| Input rows | 11 |
| Exact duplicate removed | 1 |
| Quotes loaded | 9 |
| Trade ticks verified | 1 |
| Quote lookups | 12 |
| SQLite mismatches | 0 |
| Usable / stale / unsynchronized lookups | 6 / 4 / 2 |
| Complete / stale entry / unsynchronized entry | 1 / 1 / 1 |
| Batch insert including probes | 10.82 ms |
| ASOF query including JSON decoding | 10.96 ms |

Timings describe one small run, excluding engine startup and the SQLite reference. They carry no throughput or comparative speed claim.

## Hand check

The fictional round trip buys cash at 100, sells the perpetual at 103, sells cash at 101 and covers the perpetual at 102. Gross cash flow is 2 units. Fees equal `(100 + 101) × 0.0005 + (103 + 102) × 0.0004 = 0.1825`. The expected net value is **1.8175 synthetic units**. These numbers serve as a deterministic test vector.

All eight tests passed with `python -m unittest -v`. They cover duplicate conflicts, ingestion validity, strict cutoffs, equal-time ordering, fee arithmetic, missing quotes, stale and unsynchronized states, instrument isolation, invalid prices, insufficient size and delayed exits.

The optional Docker server path remains unverified at runtime. The public fixture provides no evidence about market profitability or completeness of a live feed.
