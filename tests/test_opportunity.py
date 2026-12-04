"""Full-resolution opportunity grid and oracle labeling tests."""
import unittest
from array import array

from bottrading.opportunity import _session_rows, _summarize
from bottrading.session import MINUTE, TapeStore


class OpportunityTests(unittest.TestCase):
    def test_constant_prices_have_no_oracle_opportunity(self):
        store = TapeStore()
        origin = 1790812800000  # 2026-10-01 UTC
        store.times["X"] = array("q", [origin + i * MINUTE for i in range(24 * 60)])
        store.prices["X"] = array("d", [100.0] * (24 * 60))
        windows, rows = [], []
        for window, grid_rows in _session_rows(store, "X", "2026-10-01", 30,
                                               [50, 100], [10], [0], 0,
                                               2 * MINUTE):
            windows.append(window)
            rows.extend(grid_rows)
        self.assertEqual(len([w for w in windows if w["status"] == "complete"]), 48)
        self.assertEqual(len(rows), 48 * 2)
        self.assertTrue(all(r["completed_trades"] == 0 for r in rows))
        grouped = {("X", 30, 10, 0): [
            {d: next(r for r in rows if r["decision_ms"] == w["decision_ms"] and r["d_bps"] == d)
             for d in (50, 100)} for w in windows]}
        summary = _summarize(windows, grouped, [50, 100])[0]
        self.assertEqual(summary["oracle_any_profitable_d_rate"], 0)
        self.assertEqual(summary["oracle_adjacent_profitable_region_rate"], 0)

    def test_missing_window_is_not_zero_return(self):
        store = TapeStore()
        origin = 1790812800000
        store.times["X"] = array("q", [origin, origin + 20 * MINUTE,
                                           origin + 40 * MINUTE])
        store.prices["X"] = array("d", [100, 101, 102])
        windows = list(_session_rows(store, "X", "2026-10-01", 30,
                                     [50], [10], [0], 0, 2 * MINUTE))
        self.assertEqual(windows[0][0]["status"], "data_incomplete")
        self.assertEqual(windows[0][1], [])


if __name__ == "__main__":
    unittest.main()
