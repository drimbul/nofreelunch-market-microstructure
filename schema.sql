CREATE TABLE events
(
    event_id UInt64,
    instrument LowCardinality(String),
    venue LowCardinality(String),
    kind LowCardinality(String),
    receive_us Int64,
    event_us Nullable(Int64),
    source_us Nullable(Int64),
    synced UInt8,
    bid Int64,
    ask Int64,
    bid_size Int64,
    ask_size Int64,
    trade_price Int64,
    trade_size Int64
)
ENGINE = MergeTree
ORDER BY (instrument, venue, kind, receive_us, event_id)
