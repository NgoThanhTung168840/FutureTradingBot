from bottrading.decision_diagnostics import classify_d, classify_window, summarize
from bottrading.feasibility import fixed_d_diagnostics, random_and_simple, session_categories, trade_summary
from bottrading.time_bias import compare
from bottrading.k_boundary import analyze


def metric(n, mean, lcb):
    return {"completed_trades": n, "net_expectancy_bps": mean,
            "net_expectancy_lower_bound_1se_bps": lcb}


def test_funnel_orders_sample_mean_lcb_and_adjacency():
    grid = {10: metric(1, 5, None), 20: metric(3, -1, -2),
            30: metric(3, 2, -1), 50: metric(3, 3, 1)}
    assert [classify_d(grid[d]) for d in grid] == [
        "insufficient_completed", "negative_expectancy", "lcb_failed",
        "optimization_pass"]
    result = classify_window(grid, lambda d: metric(3, 2, 1), tuple(grid))
    assert result["reason"] == "no_adjacent_stable_d"


def test_optimization_pass_can_fail_validation():
    grid = {10: metric(3, 3, 1), 20: metric(3, 4, 2), 30: metric(3, -1, -2)}
    result = classify_window(grid, lambda d: metric(1, 4, None), tuple(grid))
    assert result["reason"] == "validation_failed"
    assert result["tested_d"] == 10
    assert result["selected_d"] is None


def test_funnel_counts_missing_data_separately_from_no_signal():
    rows = [{"symbol":"X", "day":"2026-10-22", "hour_utc":3,
             "reason":"insufficient_data", "per_d":{}},
            {"symbol":"X", "day":"2026-10-22", "hour_utc":4,
             "reason":"negative_expectancy", "per_d":{10:"negative_expectancy"}}]
    result=summarize(rows)
    assert result["by_symbol"][0]["reasons"] == {
        "insufficient_data":1, "negative_expectancy":1}
    assert result["by_symbol"][0]["rates"]["insufficient_data"] == .5


def test_forced_fixed_with_negative_training_score_abstains():
    params={"X":{"sessions":{"30":{"fixed_d_bps":50,
        "fixed_training_lcb_daily_return_bps":-1},
        "60":{"fixed_d_bps":50,"fixed_training_lcb_daily_return_bps":-1}}}}
    ledger=[{"symbol":"X","session_min":30,"policy":"fixed",
             "status":"evaluated","decision_ms":1,"return_13bps_1000ms":-4}]
    grid=[{"symbol":"X","session_min":30,"decision_ms":1,"d_bps":50,
           "trade_count":1,"net_return_bps":-4}]
    result=fixed_d_diagnostics(ledger,params,grid)[0]
    assert result["forced_total_bps"]==-4
    assert result["conditional_mean_bps_per_traded_session"]==-4
    assert result["forced_mean_bps_per_complete_decision"]==-4
    assert result["abstain_total_bps"]==0


def test_random_benchmark_uses_same_decision_grid_and_is_deterministic():
    params={"X":{"sessions":{"30":{"fixed_d_bps":200}}}}
    grid=[{"symbol":"X","session_min":30,"decision_ms":1,"d_bps":d,
           "net_return_bps":d/10} for d in (10.,20.,30.,50.,75.,100.,150.,200.)]
    a=random_and_simple(grid,params,20,1)
    assert a==random_and_simple(grid,params,20,1)
    assert a[0]["simple_d200_total_bps"]==20
    excluded=[r|{"decision_ms":2,"net_return_bps":999} for r in grid]
    filtered=random_and_simple(grid+excluded,params,20,1,{("X",30,1)})
    assert filtered==a


def test_session_categories_no_trade_is_not_loss():
    rows=[{"symbol":"X","session_min":30,"d_bps":50,"status":"complete",
           "trade_count":0,"net_return_bps":0},
          {"symbol":"X","session_min":30,"d_bps":50,"status":"complete",
           "trade_count":1,"net_return_bps":-2}]
    assert session_categories(rows)[0]["categories"]["no_trade"]==1
    assert session_categories(rows)[0]["categories"]["loss"]==1
    rows.append({"symbol":"X","session_min":30,"d_bps":50,"status":"incomplete",
                 "trade_count":0,"net_return_bps":0})
    assert session_categories(rows)[0]["categories"]["incomplete"]==1


def test_trade_concentration_uses_positive_net_only():
    trades=[{"symbol":"X","session_min":30,"net_bps_entry":v,
             "gross_bps_entry":v+13,"overshoot_ratio":.5,"whipsaw":True,
             "holding_ms":60000} for v in (10,5,-20)]
    sessions=[{"symbol":"X","session_min":30,"trades":3,
               "net_return_bps":-5,"prior_range_bps":100,"overshoot_ratio":.5}]
    result=trade_summary(trades,sessions)[0]
    assert result["top_5pct_positive_trades_share"]==10/15
    assert result["net_positive_trade_rate"]==2/3


def test_early_hours_are_reported_separately():
    params={"X":{"sessions":{"30":{"fixed_d_bps":50}}}}
    rows=[{"symbol":"X","session_min":30,"d_bps":50,
           "decision_ms":hour*3_600_000,"trade_count":1,
           "net_return_bps":value} for hour,value in ((1,2),(3,-3))]
    result=compare(rows,params)
    assert {r["time_group"] for r in result}=={"excluded_00_02","evaluated_03_plus"}
    assert {r["time_group"]:r["mean_return_bps"] for r in result}["excluded_00_02"]==2


def test_k_diagnostic_uses_training_features_and_frozen_d_grid():
    params={"X":{"volatility_regime_bounds_bps":[100,200]}}
    features=[{"symbol":"X","session_min":30,"decision_ms":1,"range_bps":80,
               "opt_complete":True,"val_complete":True,"session_complete":True}]
    grid=[{"symbol":"X","session_min":30,"decision_ms":1,"d_bps":d,
           "trade_count":int(d==50),"net_return_bps":-d/10} for d in (10.,20.,30.,50.,75.,100.,150.,200.)]
    result=analyze(features,grid,params,(.1,.5))
    assert [(r["k"],r["mean_selected_d_bps"]) for r in result]==[(.1,10.),(.5,30.)]
