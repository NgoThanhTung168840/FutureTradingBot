from bottrading.persistence import compare_rankings, summarize, train_parameters
from bottrading.sample_size import summarize as sample_summary
from bottrading.opportunity_table import aggregate
import csv
import gzip


def test_sample_distribution_counts_thresholds():
    rows = [{"symbol": "X", "lookback_min": 120, "d_bps": 50,
             "status": "evaluated", "completed_reversals": n} for n in (0, 2, 3, 30)]
    result = sample_summary(rows)[0]
    assert result["median"] == 2.5
    assert result["at_least_2_rate"] == .75
    assert result["at_least_3_rate"] == .5
    assert result["at_least_30_rate"] == .25


def test_training_calibration_uses_only_supplied_training_outcomes():
    features = [{"symbol": "X", "session_min": 30, "decision_ms": i,
                 "day": f"2026-10-{i+1:02d}", "range_bps": 100+i,
                 "opt_complete": True, "session_complete": True} for i in range(5)]
    outcomes = {}
    for x in features:
        for d in (10, 20):
            outcomes[("X", 30, x["decision_ms"], d, 13, 1000)] = {
                "return_bps": 2 if d == 20 else -2}
    params = train_parameters(features, outcomes, [10, 20], [.1, .2])
    assert params["X"]["sessions"]["30"]["fixed_d_bps"] == 20


def test_unclosed_or_missing_session_is_not_counted_as_cash_return():
    rows = [{"symbol": "X", "session_min": 30, "policy": "fixed",
             "status": "data_incomplete", "d_bps": 50},
            {"symbol": "X", "session_min": 30, "policy": "fixed",
             "status": "evaluated", "d_bps": 50,
             "return_13bps_1000ms": -4, "drawdown_13bps_1000ms": 5}]
    result = summarize(rows)[0]
    assert result["data_incomplete"] == 1
    assert result["evaluated_sessions"] == 1
    assert result["total_return_bps_equal_notional"] == -4


def test_ranking_can_disagree_when_sample_aware_score_is_lower():
    rows = []
    for symbol, raw, robust, ret in (("A", 40, 2, -5), ("B", 10, 7, 3)):
        rows.append({"symbol": symbol, "session_min": 30, "policy": "rolling",
                     "status": "evaluated", "decision_ms": 1,
                     "validation_expectancy_bps": raw,
                     "validation_lcb_1se_bps": robust,
                     "stable_region_size": 2, "validation_completed": 3,
                     "validation_net_session_return_bps": robust,
                     "return_13bps_1000ms": ret})
    result = compare_rankings(rows)
    assert {x["method"]: x["total_return_bps_equal_notional"] for x in result} == {
        "raw_expectancy": -5, "sample_aware_lcb": 3,
        "past_session_stability": 3}


def test_coin_d_table_aggregates_sessions_without_hindsight_selection(tmp_path):
    path = tmp_path / "grid.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["symbol", "session_min", "d_bps",
            "cost_bps", "latency_ms", "net_return_bps", "trade_count",
            "completed_trades", "total_cost_bps"])
        writer.writeheader()
        writer.writerows([
            {"symbol":"X", "session_min":30, "d_bps":50, "cost_bps":13,
             "latency_ms":1000, "net_return_bps":5, "trade_count":2,
             "completed_trades":1, "total_cost_bps":26},
            {"symbol":"X", "session_min":30, "d_bps":50, "cost_bps":13,
             "latency_ms":1000, "net_return_bps":-9, "trade_count":4,
             "completed_trades":3, "total_cost_bps":52}])
    result = aggregate(path)[0]
    assert result["mean_net_return_bps"] == -2
    assert result["profitable_rate"] == .5
    assert result["mean_completed_reversals"] == 2
