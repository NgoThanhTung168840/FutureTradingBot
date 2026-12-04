"""Hand-calculated execution tape and independent grid/reference comparisons."""
import math
import unittest

from bottrading.backtest import backtest
from bottrading.grid import backtest_grid
from bottrading.latency import backtest_latency, latency_grid


def tape(prices):
    return [{"price": price, "timestamp_ms": i * 1000, "event_id": i}
            for i, price in enumerate(prices)]


class VerificationTests(unittest.TestCase):
    def test_hand_calculated_trailing_reversal_cost_terminal_drawdown(self):
        # D = 1 price unit. LONG 102 -> 103 after high 104; SHORT
        # 103 -> 101 after low 98; final LONG 101 is marked and costed.
        metrics, trades = backtest(tape([100, 102, 104, 103, 100, 98, 101]),
                                   100, "absolute", 10, return_trades=True)
        self.assertEqual([(t["side"], t["entry"], t["exit"], t["terminal"])
                          for t in trades],
                         [(1, 102, 103, False), (-1, 103, 101, False),
                          (1, 101, 101, True)])
        self.assertEqual([(t["entry_t"], t["exit_t"]) for t in trades],
                         [(1000, 3000), (3000, 6000), (6000, 6000)])
        self.assertEqual([t["overshoot"] for t in trades], [2, 5, 0])
        self.assertEqual([t["gross"] for t in trades], [1, 2, 0])
        for actual, expected in zip([t["cost"] for t in trades],
                                    [0.1025, 0.102, 0.101]):
            self.assertAlmostEqual(actual, expected, places=12)
        for actual, expected in zip([t["net"] for t in trades],
                                    [0.8975, 1.898, -0.101]):
            self.assertAlmostEqual(actual, expected, places=12)
        self.assertAlmostEqual(metrics["net_pnl_per_unit"], 2.6945, places=12)
        self.assertAlmostEqual(metrics["max_drawdown_per_unit_including_unrealized"],
                               3.1025, places=12)
        self.assertEqual(metrics["completed_trades"], 2)
        self.assertTrue(metrics["terminal_marked_and_costed"])

    def test_tick_size_rejects_d_below_tick(self):
        with self.assertRaisesRegex(ValueError, "tick size"):
            backtest(tape([100, 101]), 10, "absolute", 10, tick_size=0.2)
        with self.assertRaisesRegex(ValueError, "tick size"):
            backtest_grid(tape([100, 101]), [10], ["absolute"], [10], tick_size=0.2)

    def test_execution_latency_zero_matches_reference_and_delays_fill(self):
        rows = tape([100, 102, 103, 104, 102, 100, 101])
        reference = backtest(rows, 100, "absolute", 10)
        zero = backtest_latency(rows, 100, "absolute", 10, latency_ms=0)
        for key, value in reference.items():
            if isinstance(value, dict):
                for subkey, subvalue in value.items():
                    self._same(subvalue, zero[key][subkey], key + "." + subkey)
            else:
                self._same(value, zero[key], key)
        _, trades, signals = backtest_latency(rows, 100, "absolute", 10,
                                              latency_ms=1000, return_trades=True)
        self.assertEqual(signals[0], {"kind": "entry", "signal_t": 1000, "due_t": 2000})
        self.assertEqual(trades[0]["entry_t"], 2000)
        self.assertEqual(trades[0]["entry"], 103)
        self.assertGreaterEqual(trades[0]["exit_t"], signals[1]["due_t"])

    def test_grid_matches_reference_for_all_metrics_and_sampling(self):
        rows = tape([100, 101, 103, 102, 104, 100, 98, 101, 105, 99,
                     97, 102, 103, 96, 100, 102, 94, 99, 105, 101])
        for stride in (1, 2, 5):
            sampled = rows[::stride]
            grid = backtest_grid(iter(sampled), [50, 100, 200],
                                 ["absolute", "entry_pct"], [0, 10, 13])
            for (mode, d, cost), result in grid.items():
                expected = backtest(iter(sampled), d, mode, cost)
                self.assertEqual(result.keys(), expected.keys())
                for key in result:
                    if isinstance(expected[key], dict):
                        for subkey, value in expected[key].items():
                            self._same(value, result[key][subkey], key + "." + subkey)
                    else:
                        self._same(expected[key], result[key], key)

    def test_latency_grid_matches_individual_replays(self):
        rows = tape([100, 101, 105, 103, 98, 102, 108, 105, 97, 103])
        grid = latency_grid(rows, [50, 100], [10, 20], [0, 1000])
        for (d, cost, latency), result in grid.items():
            expected = backtest_latency(rows, d, "entry_pct", cost, latency)
            for key, value in expected.items():
                if isinstance(value, dict):
                    for subkey, subvalue in value.items():
                        self._same(subvalue, result[key][subkey], key + "." + subkey)
                else:
                    self._same(value, result[key], key)

    def _same(self, expected, actual, key):
        if isinstance(expected, float) and expected is not None:
            self.assertTrue(math.isclose(expected, actual, rel_tol=1e-12, abs_tol=1e-10),
                            f"{key}: {expected} != {actual}")
        else:
            self.assertEqual(expected, actual, key)


if __name__ == "__main__":
    unittest.main()
