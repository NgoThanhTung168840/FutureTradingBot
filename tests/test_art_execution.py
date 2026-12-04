"""Execution proxy diagnostics with exact signal/fill expectations."""
import unittest
from array import array
from pathlib import Path
import tempfile

from bottrading.art import replay
from bottrading.art_execution_diagnostics import fingerprint


class ExecutionDiagnosticsTests(unittest.TestCase):
    def test_fingerprint_changes_with_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"AIAUSDT"
            manifest=folder/"manifest.jsonl"
            api=folder/"normalized"/"aggTrades"/"AIAUSDT"/"2026-12-04.api.json"
            api.parent.mkdir(parents=True)
            manifest.write_text("archive-a",encoding="utf-8")
            api.write_text("api-a",encoding="utf-8")
            first=fingerprint(root,"AIAUSDT")
            manifest.write_text("archive-b",encoding="utf-8")
            self.assertNotEqual(first,fingerprint(root,"AIAUSDT"))

    def test_entry_timeout_and_delayed_first_trade(self):
        times = array("q", [0, 1, 20_000, 20_001])
        prices = array("d", [100, 101, 102, 103])
        strict = {}
        with self.assertRaisesRegex(ValueError, "Unpriced entry"):
            replay(times, prices, "V1", 100, 1, 0, 1000, diagnostics=strict)
        self.assertEqual(strict["timeouts"][0]["wait_ms"], 18_999)
        self.assertEqual(strict["timeouts"][0]["signal_price"], 101)
        delayed = {}
        summary, ledger = replay(times, prices, "V1", 100, 1, 0, 1000,
                                 fill_policy="next_trade", diagnostics=delayed)
        self.assertEqual(delayed["fills"][0]["fill_price"], 102)
        self.assertTrue(delayed["fills"][0]["exceeded_strict_timeout"])
        self.assertEqual((ledger[0]["entry"], ledger[0]["exit"], summary["net_pnl"]),
                         (102, 103, 1))

    def test_pending_exit_mfe_and_timeout_state(self):
        times = array("q", [0, 1, 1001, 1002, 1003, 20_000])
        prices = array("d", [100, 101, 103, 101.5, 104, 100])
        diagnostic = {}
        with self.assertRaisesRegex(ValueError, "Unpriced exit"):
            replay(times, prices, "V1", 100, 1, 0, 1000, diagnostics=diagnostic)
        x = diagnostic["timeouts"][0]
        self.assertEqual(x["position_side"], 1)
        self.assertEqual(x["entry_price"], 103)
        self.assertEqual(x["pending_mfe"], 1)
        self.assertEqual(x["last_observed_before_timeout_ms"], 1003)
        self.assertEqual(x["last_observed_before_timeout_price"], 104)
        self.assertEqual(x["unrealized_gross_before_timeout"], 1)
        self.assertEqual(x["wait_ms"], 17_998)


if __name__ == "__main__":
    unittest.main()
