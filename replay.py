"""Compare receive-time ClickHouse lookups with an indexed SQLite oracle."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from time import perf_counter

from engine import HERE, connection, insert, select, tables

UNIT = 1_000_000
COLUMNS = ("event_id", "receive_us", "bid", "ask", "bid_size", "ask_size")
TEXT = {"instrument", "venue", "kind"}


@dataclass(frozen=True)
class Rules:
    latency_us: int = 100_000
    hold_us: int = 5_000_000
    max_age_us: int = 1_000_000
    long_fee_bps: int = 5
    short_fee_bps: int = 4

    def __post_init__(self):
        if min(vars(self).values()) < 0 or not self.hold_us:
            raise ValueError("Invalid latency, holding time, age or fee")


def read_fixture(path):
    with path.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            yield {key: value if key in TEXT else int(value) if value else None
                   for key, value in row.items()}


def deduplicate(rows):
    by_id = {}
    for r in rows:
        key = r["event_id"]
        if key <= 0 or r["kind"] not in {"quote", "trade"} or r["synced"] not in (0, 1):
            raise ValueError("Invalid identity, kind or sync flag")
        if key in by_id and by_id[key] != r:
            raise ValueError(f"Conflicting event_id {key}")
        by_id[key] = r
    return list(by_id.values())


def make_probes(instrument, venues, decisions, rules):
    if len(venues) != 2 or venues[0] == venues[1]:
        raise ValueError("Two distinct venues required")
    rows = []
    for decision in decisions:
        entry = decision + rules.latency_us
        exit_time = entry + rules.hold_us + rules.latency_us
        for cutoff in (entry, exit_time):
            for venue in venues:
                rows.append(dict(probe_id=len(rows), instrument=instrument,
                                 venue=venue, cutoff_us=cutoff))
    return rows


def oracle(events, probes, max_age):
    # Independent ordered lookup, preserving the most recent invalid state.
    db = sqlite3.connect(":memory:")
    try:
        db.execute("""CREATE TABLE quotes (
            instrument TEXT, venue TEXT, receive_us INTEGER, event_id INTEGER,
            bid INTEGER, ask INTEGER, bid_size INTEGER, ask_size INTEGER, synced INTEGER
        )""")
        db.executemany("""INSERT INTO quotes VALUES
            (:instrument,:venue,:receive_us,:event_id,:bid,:ask,:bid_size,:ask_size,:synced)
            """, (e for e in events if e["kind"] == "quote"))
        db.execute("CREATE INDEX lookup ON quotes(instrument,venue,receive_us,event_id)")
        result = []
        for probe in probes:
            row = db.execute("""SELECT event_id,receive_us,bid,ask,bid_size,ask_size,synced
                FROM quotes WHERE instrument=:instrument AND venue=:venue
                AND receive_us < :cutoff_us ORDER BY receive_us DESC,event_id DESC LIMIT 1
                """, probe).fetchone()
            if row is None:
                result.append((0, 0, 0, 0, 0, 0, "missing"))
                continue
            _, received, bid, ask, buy_size, sell_size, synced = row
            if not synced:
                status = "unsynced"
            elif min(bid, buy_size, sell_size) <= 0 or ask <= bid:
                status = "invalid"
            elif probe["cutoff_us"] - received > max_age:
                status = "stale"
            else:
                status = "ok"
            result.append((*row[:6], status))
        return result
    finally:
        db.close()


def execute(four, rules):
    # Buy the first leg at its ask and sell the second at its bid.
    for stage, offset in (("entry", 0), ("exit", 2)):
        for quote in four[offset:offset + 2]:
            if quote[-1] != "ok":
                return stage + "_" + quote[-1], None, None
        long_quote, short_quote = four[offset:offset + 2]
        size = min(long_quote[5], short_quote[4]) if not offset else min(long_quote[4], short_quote[5])
        if size < UNIT:
            return stage + "_size", None, None
    buy, sell, unwind_long, unwind_short = four
    long_open, short_open = buy[3], sell[2]
    long_close, short_close = unwind_long[2], unwind_short[3]
    gross = long_close - long_open + short_open - short_close
    fees = ((long_open + long_close) * rules.long_fee_bps
            + (short_open + short_close) * rules.short_fee_bps)
    return "complete", Decimal(gross) / UNIT, Decimal(gross * 10000 - fees) / (UNIT * 10000)


def evaluate(raw, instrument, venues, decisions, rules=Rules(), mode="embedded"):
    events = deduplicate(raw)
    probes = make_probes(instrument, venues, decisions, rules)
    if not probes:
        raise ValueError("Empty probe schedule")
    expected = oracle(events, probes, rules.max_age_us)
    with connection(mode) as db, tables(db) as run:
        version = select(run, "SELECT version() AS v")[0]["v"]
        start = perf_counter()
        insert(run, "events", events)
        insert(run, "probes", probes)
        loaded = perf_counter()
        sql = (HERE / "asof.sql").read_text(encoding="utf8")
        rows = select(run, sql.format(max_age_us=rules.max_age_us))
        queried = perf_counter()
        counts = select(run, (HERE / "checks.sql").read_text(encoding="utf8"))
        if any(int(c['malformed']) or int(c['distinct_ids']) != int(c['n']) for c in counts):
            raise AssertionError("Ingest contract failed")
        if {r['kind']: int(r['n']) for r in counts} != dict(Counter(e['kind'] for e in events)):
            raise AssertionError("Unexpected ingested row counts")
        trades = select(run, """SELECT event_id, receive_us, event_us, source_us,
            trade_price, trade_size FROM events WHERE kind='trade' ORDER BY event_id""")
        trade_keys = ("event_id", "receive_us", "event_us", "source_us", "trade_price", "trade_size")
        actual_ticks = [tuple(int(t[k]) if t[k] is not None else None for k in trade_keys) for t in trades]
        input_ticks = sorted(tuple(t[k] for k in trade_keys) for t in events if t["kind"] == "trade")
        if actual_ticks != input_ticks:
            raise AssertionError("Trade round trip differs")
    actual = []
    for r, p in zip(rows, probes, strict=True):
        if (int(r["probe_id"]), int(r["cutoff_us"]), r["venue"]) != (p["probe_id"], p["cutoff_us"], p["venue"]):
            raise AssertionError("Probe order changed")
        actual.append((*[int(r[c]) for c in COLUMNS], r["status"]))
    mismatches = [i for i, pair in enumerate(zip(expected, actual, strict=True)) if pair[0] != pair[1]]
    if mismatches:
        raise AssertionError(f"ASOF mismatches at {mismatches[:8]}")
    outcomes = [execute(actual[i:i+4], rules) for i in range(0, len(actual), 4)]
    baseline = [execute(expected[i:i+4], rules) for i in range(0, len(expected), 4)]
    if outcomes != baseline:
        raise AssertionError("Execution inputs differ")
    complete = [row for row in outcomes if row[0] == "complete"]
    summary = dict(
        engine=version, mode=mode, input_rows=len(raw), unique_events=len(events),
        quotes=len(events)-len(trades), trade_ticks_checked=len(trades),
        probes=len(probes), mismatches=len(mismatches), rules=vars(rules),
        quote_status=dict(Counter(r[-1] for r in actual)),
        attempts=len(outcomes), outcomes=dict(Counter(row[0] for row in outcomes)),
        mean_gross=str(sum(r[1] for r in complete)/len(complete)) if complete else None,
        mean_net=str(sum(r[2] for r in complete)/len(complete)) if complete else None,
        batch_insert_ms=round(1000*(loaded-start), 2),
        asof_with_decode_ms=round(1000*(queried-loaded), 2))
    return summary, actual, outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("embedded", "server"), default="embedded")
    args = parser.parse_args()
    fixture = list(read_fixture(HERE / "synthetic.csv"))
    summary, _, _ = evaluate(fixture, "PAIR", ("CASH", "PERP"), [0, 10*UNIT, 20*UNIT], mode=args.mode)
    print(json.dumps(summary, indent=2))
