-- A quote at the cutoff itself is unavailable. Select the latest state
-- before checking validity, so a reset cannot revive an earlier quote.
SELECT p.probe_id, p.cutoff_us, p.venue,
       q.event_id, q.receive_us, q.bid, q.ask, q.bid_size, q.ask_size,
       multiIf(
           q.event_id = 0, 'missing',
           q.synced = 0, 'unsynced',
           q.bid <= 0 OR q.ask <= q.bid OR q.bid_size <= 0 OR q.ask_size <= 0, 'invalid',
           p.cutoff_us - q.receive_us > {max_age_us}, 'stale',
           'ok'
       ) AS status
FROM probes AS p
ASOF LEFT JOIN
(
    SELECT instrument, venue, receive_us, event_id, synced, bid, ask, bid_size, ask_size
    FROM events
    WHERE kind = 'quote'
    ORDER BY instrument, venue, receive_us, event_id DESC
    LIMIT 1 BY instrument, venue, receive_us
) AS q
ON p.instrument = q.instrument AND p.venue = q.venue AND p.cutoff_us > q.receive_us
ORDER BY p.probe_id
SETTINGS join_use_nulls = 0, max_threads = 1, max_memory_usage = 268435456
