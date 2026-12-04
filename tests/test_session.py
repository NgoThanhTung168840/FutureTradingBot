"""Causal boundary, delay, abstention, stop and extension tests."""
import unittest
from array import array

from bottrading.session import (MINUTE, SessionSpec, TapeStore, build_prior,
                                run_policy, select_candidate, simulate_session,
                                stable_d, summarize_ledger)


def store(points):
    result = TapeStore()
    result.times["X"] = array("q", [int(t) for t, _ in points])
    result.prices["X"] = array("d", [float(p) for _, p in points])
    return result


class SessionTests(unittest.TestCase):
    def test_windows_are_half_open_and_future_cannot_change_selection(self):
        prices = [100, 103, 110, 107, 98, 101, 112, 109, 95, 98] * 4
        a = store([(i * MINUTE, p) for i, p in enumerate(prices)])
        b = store([(i * MINUTE, p if i < 30 else p * 3)
                   for i, p in enumerate(prices)])
        self.assertEqual(len(list(a.rows("X", 0, 20 * MINUTE))), 20)
        self.assertEqual(len(list(a.rows("X", 20 * MINUTE, 30 * MINUTE))), 10)
        spec = SessionSpec(optimization_min=20, validation_min=10,
                           d_grid=(100, 200), min_completed=1)
        before = select_candidate(a, ["X"], 30 * MINUTE, spec)
        after = select_candidate(b, ["X"], 30 * MINUTE, spec)
        self.assertEqual(before, after)
        self.assertTrue(before)
        self.assertEqual(before[0]["decision_ms"], 30 * MINUTE)

    def test_no_candidate_and_prior_temporal_guard(self):
        a = store([(i * MINUTE, 100) for i in range(40)])
        spec = SessionSpec(optimization_min=20, validation_min=10,
                           d_grid=(100, 200), min_completed=1)
        self.assertEqual(select_candidate(a, ["X"], 30 * MINUTE, spec), [])
        with self.assertRaisesRegex(ValueError, "trained after"):
            select_candidate(a, ["X"], 30 * MINUTE, spec, "prior",
                             {"trained_until_ms": MINUTE, "regions_bps": {"X": [100]}})
        ledger = run_policy(a, ["X"], 30 * MINUTE, 40 * MINUTE,
                            SessionSpec(20, 10, 5, step_min=5,
                                        d_grid=(100, 200), min_completed=1))
        self.assertEqual(ledger[0]["status"], "no_candidate")

    def test_decision_delay_is_distinct_from_execution_latency(self):
        decision = 90 * MINUTE
        activation = 91 * MINUTE
        a = store([(decision - MINUTE, 100), (decision + 30_000, 200),
                   (activation, 100), (activation + 1000, 102),
                   (activation + 2000, 103), (activation + 3000, 105),
                   (121 * MINUTE, 104)])
        spec = SessionSpec(session_min=30, decision_delay_min=1,
                           execution_latency_ms=1000)
        result = simulate_session(a, "X", 100, decision, spec, 122 * MINUTE)
        self.assertEqual(result["activation_ms"], activation)
        self.assertEqual(result["first_eligible_trade_ms"], activation)
        self.assertEqual(result["signals"][0]["signal_t"], activation + 1000)
        self.assertEqual(result["trades"][0]["entry_t"], activation + 2000)
        self.assertEqual(result["trades"][0]["entry"], 103)
        self.assertEqual(result["reason"], "session_end")

    def test_extension_uses_preboundary_state_and_stop_closes(self):
        a = store([(0, 100), (MINUTE, 102), (29 * MINUTE, 105),
                   (30 * MINUTE, 104), (59 * MINUTE, 106), (60 * MINUTE, 105)])
        base = SessionSpec(session_min=30, extension="none")
        fixed = simulate_session(a, "X", 100, 0, base, 61 * MINUTE)
        extended = simulate_session(a, "X", 100, 0,
                                    SessionSpec(session_min=30, extension="pnl",
                                                max_extensions=1, market_range_min_bps=50),
                                    61 * MINUTE)
        self.assertEqual((fixed["exit_ms"], fixed["extensions"]), (30 * MINUTE, 0))
        self.assertEqual((extended["exit_ms"], extended["extensions"]), (60 * MINUTE, 1))
        b = store([(0, 100), (MINUTE, 102), (2 * MINUTE, 98), (30 * MINUTE, 98)])
        stopped = simulate_session(b, "X", 100, 0,
                                   SessionSpec(stop_loss_bps=100), 31 * MINUTE)
        self.assertEqual(stopped["reason"], "stop_loss")
        self.assertEqual(stopped["exit_ms"], 2 * MINUTE)
        self.assertEqual(stopped["terminal_reason"], "stop_loss")

    def test_stable_d_needs_adjacent_values(self):
        base = lambda x: {"completed_trades": 5, "net_expectancy_bps": x}
        self.assertIsNone(stable_d({10: base(2), 20: base(-1), 50: base(2)},
                                   (10, 20, 50), 3))
        self.assertEqual(stable_d({10: base(2), 20: base(3), 50: base(-1)},
                                  (10, 20, 50), 3), 10)

    def test_historical_prior_is_fitted_before_decision(self):
        prices = [100, 103, 110, 107, 98, 101, 112, 109, 95, 98] * 5
        a = store([(i * MINUTE, p) for i, p in enumerate(prices)])
        prior = build_prior(a, ["X"], 0, 20 * MINUTE, (100, 200), 0, 1)
        self.assertEqual(prior["trained_until_ms"], 20 * MINUTE)
        self.assertIn("X", prior["regions_bps"])
        spec = SessionSpec(optimization_min=20, validation_min=10,
                           d_grid=(100, 200), min_completed=1)
        # At T=50, short-window optimization starts at minute 20.
        with self.assertRaisesRegex(ValueError, "training-calibrated"):
            select_candidate(a, ["X"], 50 * MINUTE, spec, "prior", prior)
        prior["k_by_symbol"] = {"X": 0.25}
        select_candidate(a, ["X"], 50 * MINUTE, spec, "prior", prior)
        with self.assertRaisesRegex(ValueError, "trained after"):
            select_candidate(a, ["X"], 49 * MINUTE, spec, "prior", prior)

    def test_future_boundary_price_cannot_authorize_market_extension(self):
        a = store([(0, 100), (29 * MINUTE, 100),
                   (30 * MINUTE, 120), (60 * MINUTE, 120)])
        result = simulate_session(a, "X", 100, 0,
                                  SessionSpec(extension="market", max_extensions=1,
                                              market_range_min_bps=50), 61 * MINUTE)
        self.assertEqual(result["extensions"], 0)
        self.assertEqual(result["exit_ms"], 30 * MINUTE)

    def test_session_boundary_closes_open_position_with_cost(self):
        a = store([(0, 100), (MINUTE, 102), (29 * MINUTE, 104),
                   (30 * MINUTE, 104)])
        result = simulate_session(a, "X", 100, 0,
                                  SessionSpec(session_min=30, cost_bps=10),
                                  31 * MINUTE)
        self.assertEqual(result["reason"], "session_end")
        self.assertEqual(len(result["trades"]), 1)
        trade = result["trades"][0]
        self.assertEqual((trade["entry"], trade["exit"], trade["terminal"]),
                         (102, 104, True))
        self.assertAlmostEqual(trade["cost"], 0.103, places=12)
        self.assertAlmostEqual(trade["net"], 1.897, places=12)

    def test_unclosed_position_blocks_next_session_and_invalidates_total(self):
        a = store([(0, 100), (MINUTE, 102), (2 * MINUTE, 104)])
        spec = SessionSpec(session_min=30, step_min=30)
        ledger = run_policy(a, ["X"], 0, 65 * MINUTE, spec, "fixed", "X", 100)
        self.assertEqual([x["status"] for x in ledger],
                         ["unclosed", "blocked_unclosed"])
        self.assertTrue(ledger[0]["position_open"])
        self.assertEqual(ledger[1]["reason"], "unclosed_position")
        summary = summarize_ledger(ledger)
        self.assertEqual(summary["unclosed_sessions"], 1)
        self.assertEqual(summary["blocked_by_unclosed"], 1)
        self.assertIsNone(summary["total_return_bps_equal_notional_no_compounding"])

    def test_window_coverage_rejects_internal_gap_and_excludes_pnl(self):
        a = store([(0, 100), (MINUTE, 102), (20 * MINUTE, 104),
                   (29 * MINUTE, 103), (30 * MINUTE, 103)])
        coverage = a.coverage("X", 0, 30 * MINUTE, max_gap_ms=5 * MINUTE)
        self.assertFalse(coverage["complete"])
        self.assertEqual(coverage["reason"], "internal_event_gap")
        result = simulate_session(a, "X", 100, 0,
                                  SessionSpec(session_min=30), 31 * MINUTE)
        self.assertEqual(result["status"], "data_incomplete")
        summary = summarize_ledger([result])
        self.assertEqual(summary["traded_sessions"], 0)
        self.assertEqual(summary["data_incomplete_sessions"], 1)


if __name__ == "__main__":
    unittest.main()
