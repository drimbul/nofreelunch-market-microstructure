-- Ingest contract. The caller checks both counts against the input.
SELECT kind, count() AS n, uniqExact(event_id) AS distinct_ids,
       countIf(event_id = 0 OR synced > 1 OR empty(instrument) OR empty(venue)
               OR (kind = 'trade' AND (trade_size <= 0 OR trade_price <= 0))) AS malformed
FROM events
GROUP BY kind
SETTINGS max_threads = 1, max_memory_usage = 268435456
