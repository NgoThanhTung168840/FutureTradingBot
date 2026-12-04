"""Hand-calculated ART state and cost checks."""
import unittest
from array import array

from bottrading.art import replay, synthetic_paths


def run(prices, version="V1", ratio=1, latency=0, cost=0, times=None):
    if times is None: times = list(range(len(prices)))
    return replay(array("q", times), array("d", prices), version, 100, ratio, cost, latency)


class ARTTests(unittest.TestCase):
    def test_trend_and_terminal(self):
        s, t = run([100, 101, 102, 103, 105])
        self.assertEqual(len(t), 1)
        self.assertTrue(t[0]["terminal"])
        self.assertEqual((t[0]["entry"], t[0]["exit"], t[0]["gross"]), (101, 105, 4))
        self.assertEqual(s["net_pnl"], 4)

    def test_short_trend(self):
        _, t = run([100, 99, 98, 97, 95])
        self.assertEqual((t[0]["side"], t[0]["gross"]), (-1, 4))

    def test_stop_wait_vs_reverse(self):
        prices = [100, 101, 102, 100, 101, 102]
        v0, t0 = run(prices, "V0")
        v1, t1 = run(prices, "V1")
        self.assertEqual((t0[0]["entry"], t0[0]["exit"], t0[0]["gross"]), (101, 100, -1))
        self.assertEqual(t0[1]["side"], -1)
        self.assertEqual(t1[1]["side"], 1)
        self.assertEqual(t1[1]["entry"], 101)
        self.assertEqual(v0["completed_trades"], 2)
        self.assertEqual(v1["completed_trades"], 1)

    def test_entry_distance_and_no_same_event_reentry(self):
        _, trades = run([100, 101, 102, 103, 100, 100], "V2", 2)
        self.assertEqual(trades[0]["entry"], 102)
        self.assertEqual(trades[0]["exit"], 100)
        self.assertEqual(len(trades), 1)

    def test_fee_and_latency_fill(self):
        _, trades = run([100, 101, 102, 104, 102, 101], latency=2,
                        times=[0, 1, 3, 4, 5, 7], cost=20)
        self.assertEqual(trades[0]["entry_signal_price"], 101)
        self.assertEqual(trades[0]["entry"], 102)
        self.assertEqual(trades[0]["exit_signal_price"], 102)
        self.assertEqual(trades[0]["exit"], 101)
        self.assertAlmostEqual(trades[0]["cost"], .203)

    def test_same_timestamp_order(self):
        _, trades = run([100, 101, 102, 100], times=[0, 0, 0, 0])
        self.assertEqual(trades[0]["entry"], 101)
        self.assertEqual(trades[0]["gross"], -1)

    def test_flat_sideway_and_gap(self):
        s, trades = run([100, 100.2, 99.8, 100.1])
        self.assertEqual(s["trade_count"], 0)
        self.assertEqual(s["time_flat_fraction"], 1)
        _, gap = run([100, 101, 105, 90])
        self.assertEqual(gap[0]["exit"], 90)
        self.assertEqual(gap[0]["gross"], -11)

    def test_random_walk_no_artificial_gross_edge(self):
        # Common random paths, arithmetic zero-drift increments, terminal MTM.
        import statistics
        gross = []
        for kind, times, prices in synthetic_paths(paths=100):
            if kind != "random_walk": break
            summary, _ = replay(times, prices, "V1", 50, 1, 0, 0)
            gross.append(summary["gross_bps_initial"])
        self.assertLess(abs(statistics.mean(gross)),
                        3*statistics.stdev(gross)/len(gross)**.5)

    def test_unpriced_fill_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "Unpriced entry"):
            run([100, 101, 102], times=[0, 1, 30_000], latency=1000)

    def test_cost_drawdown_and_daily_mark(self):
        day = 86_400_000
        summary, trades = run([100, 101, 103, 102, 100], cost=10,
                              times=[day-2, day-1, day+1, day+2, day+3])
        self.assertEqual(trades[0]["gross"], -1)
        self.assertAlmostEqual(trades[0]["cost"], (101+100)*.001/2)
        self.assertAlmostEqual(summary["net_pnl"], -1.1005)
        self.assertGreater(summary["max_drawdown"], 0)
        self.assertEqual(summary["completed_trades"], 1)

    def test_prefix_decisions_do_not_use_future(self):
        _, prefix = run([100, 101, 103, 102])
        _, extended = run([100, 101, 103, 102, 110, 120])
        self.assertEqual(prefix[0]["entry_signal_price"], extended[0]["entry_signal_price"])
        self.assertEqual(prefix[0]["entry"], extended[0]["entry"])
        self.assertEqual(prefix[0]["exit_signal_price"], extended[0]["exit_signal_price"])

    def test_mtm_uses_terminal_even_without_exit(self):
        s, t = run([100, 101, 105])
        self.assertEqual(s["completed_trades"], 0)
        self.assertEqual(s["terminal_trades"], 1)
        self.assertEqual(s["net_pnl"], 4)

    def test_multi_cost_replay_matches_scalar(self):
        times=array("q",[0,1,2,3,4,5,6,7,8])
        prices=array("d",[100,101,104,102,99,100,103,100,98])
        all_costs,_=replay(times,prices,"V1",100,1,(0,10,13,20),0,True)
        for cost in (0,10,13,20):
            one,_=replay(times,prices,"V1",100,1,cost,0,True)
            for metric in ("gross_pnl","total_cost","net_pnl","max_drawdown",
                           "net_expectancy_bps","trade_count","time_in_market_fraction"):
                self.assertEqual(all_costs[cost][metric],one[metric])
            self.assertEqual(all_costs[cost]["daily_marks"],one["daily_marks"])


if __name__ == "__main__": unittest.main()
