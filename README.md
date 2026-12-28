# NoFreeLunch | Market Replay Lab

Can a replay use only the quotes that were available when a hypothetical order arrived? This small example compares a **ClickHouse ASOF join** against an independent indexed **SQLite lookup**. Each check includes the quote identity, time, bid, ask, sizes and validity.

The original capture system stores market events in SQLite. This repository contains a separate offline ClickHouse research layer and a hand-built synthetic fixture. The recorder, private adapter, source databases and any live connections stay outside this package. The demo builds its SQLite reference in memory.

## Research context

NoFreeLunch is a personal quantitative research project exploring executable price discrepancies between related instruments across venues. The original capture layer used SQLite for lightweight event recording; this public lab demonstrates the subsequently validated ClickHouse research layer using fabricated market data.

In one private, bounded 20-minute market-data replay, the two query paths agreed on all 9,560 quote lookups across 4,706 events. Only 16 of 2,390 hypothetical scenarios passed the modeled freshness and displayed-size checks. This is a parity and feasibility check, not evidence of profitability or live execution. The private input data, venue identifiers, full collector and proprietary adapters are not distributed.

The public experiment focuses on strict receive-time ordering, executable bid/ask prices, missing or stale quotes, latency, size checks and transaction costs. All public fixture values are synthetic.

## Run locally

Tested with Python 3.12 on Windows x64. Use a Python environment with a compatible wheel for the pinned embedded engine.

```sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# On a POSIX shell use source .venv/bin/activate instead
python -m pip install -r requirements.txt
python replay.py
python -m unittest -v
```

The default run uses the embedded ClickHouse engine through chDB. It needs no server, API key or market data download. The script prints a JSON summary and fails on a parity error. Expect 12 lookups, zero mismatches, one fully priced round trip, one stale entry and one unsynchronized entry. See [measured results](RESULTS.md).

## Trace one decision

At time zero, the simulated orders arrive 100 ms later. The cash quote received at exactly 100 ms is excluded. The engine uses cash event 1 and perpetual event 2, then prices the exit with events 5 and 6. The test verifies all four IDs and the cash flows after fees.

| Component | Purpose |
| --- | --- |
| [synthetic.csv](synthetic.csv) | Fictional fixed-point quotes and one trade |
| [schema.sql](schema.sql) and [checks.sql](checks.sql) | MergeTree schema and ingest assertions |
| [asof.sql](asof.sql) | Strict backward lookup and quote status |
| [engine.py](engine.py) | Isolated tables and bounded bulk inserts |
| [replay.py](replay.py) | Schedule, SQLite reference, execution and CLI |
| [test_replay.py](test_replay.py) | Regression tests against the embedded engine |

[Methodology](METHODOLOGY.md) explains the timing, validity filters and limits of this simulation.

## Optional local server

This path requires Docker Compose and an available local port. Only the embedded path was executed during validation. The Compose file uses a different engine version and binds the HTTP port to loopback. Use a disposable password and a trusted, isolated local machine. The following commands use PowerShell.

```powershell
$env:REPLAY_PASSWORD = [guid]::NewGuid().ToString('N')
try {
    docker compose up -d --wait
    if ($LASTEXITCODE -ne 0) { throw "Server startup failed" }
    python replay.py --mode server
    if ($LASTEXITCODE -ne 0) { throw "Replay failed" }
} finally {
    docker compose down -v
    Remove-Item Env:REPLAY_PASSWORD
}
```

Run these commands from this dedicated demo directory only. The cleanup removes the demo containers and their disposable volumes. The server client uses the Python standard library. Unit tests always use the embedded engine.
