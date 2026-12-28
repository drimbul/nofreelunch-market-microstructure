"""One private set of ClickHouse tables per run, with bounded JSONEachRow inserts."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
from uuid import uuid4

HERE = Path(__file__).resolve().parent


@contextmanager
def connection(mode):
    if mode == "embedded":
        from chdb import session

        db = session.Session()
        try:
            yield lambda sql: str(db.query(sql, "JSONEachRow"))
        finally:
            db.close()
        return

    if mode != "server":
        raise ValueError("Unsupported ClickHouse mode")

    def http(sql):
        request = Request(
            "http://127.0.0.1:18123/?database=replay&default_format=JSONEachRow",
            data=sql.encode(),
            headers={"X-ClickHouse-User": "replay",
                     "X-ClickHouse-Key": os.environ["REPLAY_PASSWORD"]})
        with urlopen(request, timeout=45) as response:
            return response.read().decode()

    yield http


@contextmanager
def tables(query):
    prefix = "demo_" + uuid4().hex + "_"

    def run(sql):
        statement, separator, payload = sql.partition("FORMAT JSONEachRow\n")
        statement = re.sub(r"\b(events|probes)\b", lambda m: prefix + m[0], statement)
        return query(statement + separator + payload)

    run((HERE / "schema.sql").read_text(encoding="utf8"))
    try:
        run("""CREATE TABLE probes (probe_id UInt64, instrument String,
                venue String, cutoff_us Int64) ENGINE = Memory""")
        yield run
    finally:
        run("DROP TABLE IF EXISTS probes")
        run("DROP TABLE IF EXISTS events")


def insert(run, name, rows, size=512):
    if name not in {"events", "probes"}:
        raise ValueError("Unknown table")
    # Only the SQL prefix is rewritten. Data fields are never SQL identifiers.
    for start in range(0, len(rows), size):
        batch = rows[start:start + size]
        body = "\n".join(json.dumps(r, separators=(",", ":")) for r in batch)
        run(f"INSERT INTO {name} FORMAT JSONEachRow\n{body}\n")


def select(run, sql):
    return [json.loads(line) for line in run(sql).splitlines() if line.strip()]
