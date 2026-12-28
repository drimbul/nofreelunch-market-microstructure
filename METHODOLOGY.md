# Replay methodology

## Event contract

Each row represents a top-of-book state or a trade. The key is a positive event ID unique across the input batch. Repeating an identical row is harmless. Conflicting versions of an ID abort the run. Each execution creates fresh tables. Deduplication applies to that execution only.

| Field | Meaning |
| --- | --- |
| instrument, venue | Common underlying and distinct execution channel |
| receive_us | Local availability time in integer microseconds, the replay clock |
| event_us, source_us | Optional publication and transaction timestamps in microseconds |
| synced | Whether the reconstructed state is usable |
| bid, ask, bid_size, ask_size | Top prices and displayed sizes, each scaled by 1,000,000 |
| trade_price, trade_size | Trade fields with the same scale |

The fixture uses a relative clock. Real inputs must use a common epoch and clock domain. Unknown source timestamps stay null. Inactive numeric fields are zero. Trades are checked separately and never substitute for quotes.

## Selection and validation

1. Load events and scheduled lookups in batches of up to 512 rows using JSONEachRow. Check row counts, IDs, channel labels, flags and trade values.
2. For each instrument, venue and receive time, keep the largest event ID. This assumes IDs encode local order within a timestamp.
3. Join on instrument and venue with a strict inequality `receive_us < cutoff_us`. The reference uses SQLite ordered by receive time and ID descending with a limit of one.
4. Classify the selected state in order as missing, unsynchronized, invalid, stale or usable. Zero sizes, nonpositive bids and locked or crossed prices are invalid. A quote aged exactly one second passes the freshness rule. A newer unusable state blocks fallback to older quotes.
5. Compare all selected IDs, times, prices, quantities and statuses. Compare the trade fields and timestamps against input. Both lookup paths feed one execution function. A separate test pins the hand-calculated cash flow.

Age is measured from local receipt. It cannot detect a recently delivered quote delayed upstream. The simulation assumes one synchronized receiver clock.

## Execution assumptions

Decisions are fixed in advance. Both legs arrive 100 ms after the decision. The exit decision occurs five seconds after entry arrival, with another 100 ms for exit. Each attempt stands alone.

| Stage | Long one cash unit | Short one perpetual unit |
| --- | --- | --- |
| Entry | Buy at ask | Sell at bid |
| Exit | Sell at bid | Buy at ask |
| Illustrative fee per fill | 5 basis points | 4 basis points |

At each stage both required sides must display at least one unit. Incomplete exits have unknown P&L and remain visible in outcome counts. The model assumes equal contract multipliers and common price units. Gross cash flow equals cash exit minus cash entry plus perpetual entry minus perpetual exit. Net cash flow deducts each fill's absolute notional times its fee rate.

This is an execution arithmetic check. It cannot establish actual fills, queue priority, depth beyond the best price, leg risk, borrow availability, funding, FX risk or strategy performance. Overlapping attempts must never be summed as a portfolio. The code materializes the sample in memory and targets bounded validation runs.
