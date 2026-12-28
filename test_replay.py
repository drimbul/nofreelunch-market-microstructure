"""Regression tests for the fixture, join and price arithmetic."""
from decimal import Decimal
import unittest

from replay import HERE, Rules, UNIT, deduplicate, evaluate, execute, read_fixture


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = list(read_fixture(HERE / "synthetic.csv"))
        cls.summary, cls.observed, cls.fills = evaluate(
            cls.raw, "PAIR", ("CASH", "PERP"), [0, 10*UNIT, 20*UNIT])

    def test_duplicate_and_trade_round_trip(self):
        self.assertEqual(self.summary["unique_events"], 10)
        self.assertEqual(self.summary["trade_ticks_checked"], 1)
        self.assertEqual(self.summary["mismatches"], 0)
        with self.assertRaises(ValueError):
            deduplicate(self.raw + [dict(self.raw[0], bid=7)])

    def test_strict_cutoff_and_fee_math(self):
        self.assertEqual([r[0] for r in self.observed[:4]], [1, 2, 5, 6])
        self.assertEqual(self.fills[0], ("complete", Decimal(2), Decimal("1.8175")))
        self.assertEqual(execute(self.observed[:4], Rules(long_fee_bps=0, short_fee_bps=0))[2], 2)

    def test_stale_and_unsynced_do_not_fall_back(self):
        self.assertEqual(self.fills[1][0], "entry_stale")
        self.assertEqual(self.observed[9][0], 10)
        self.assertEqual(self.fills[2][0], "entry_unsynced")

    def test_missing_at_zero_latency(self):
        _, states, fills = evaluate(self.raw, "PAIR", ("CASH", "PERP"), [0], Rules(latency_us=0))
        self.assertEqual(states[0][-1], "missing")
        self.assertEqual(fills[0], ("entry_missing", None, None))

    def test_age_boundary_and_symbol_isolation(self):
        rows = [self.raw[0], dict(self.raw[0], event_id=100, instrument="OTHER", receive_us=120000)]
        _, states, _ = evaluate(rows, "PAIR", ("CASH", "PERP"), [950000, 950001])
        self.assertEqual(states[0][0], 1)
        self.assertEqual(states[0][-1], "ok")
        self.assertEqual(states[4][-1], "stale")

    def test_invalid_latest_and_exit_size(self):
        rows = self.raw + [dict(self.raw[0], event_id=40, receive_us=99999, bid=100*UNIT)]
        _, _, fills = evaluate(rows, "PAIR", ("CASH", "PERP"), [0])
        self.assertEqual(fills[0][0], "entry_invalid")
        rows = [dict(r, ask_size=UNIT-1) if r["event_id"] == 6 else r for r in self.raw]
        _, _, fills = evaluate(rows, "PAIR", ("CASH", "PERP"), [0])
        self.assertEqual(fills[0], ("exit_size", None, None))

    def test_delayed_exit_is_unknown(self):
        _, _, fills = evaluate(self.raw, "PAIR", ("CASH", "PERP"), [0], Rules(hold_us=7*UNIT))
        self.assertEqual(fills[0], ("exit_stale", None, None))

    def test_ingest_contract(self):
        bad = [dict(r, trade_size=0) if r["kind"] == "trade" else r for r in self.raw]
        with self.assertRaisesRegex(AssertionError, "Ingest contract"):
            evaluate(bad, "PAIR", ("CASH", "PERP"), [0])


if __name__ == "__main__":
    unittest.main()
