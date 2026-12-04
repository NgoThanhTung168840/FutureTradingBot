"""Training-only D/k calibration and Development-only parameter persistence."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path

from .latency import latency_grid
from .opportunity import _peak_rss_bytes
from .session import MINUTE, TapeStore, utc_ms


def read_opportunities(path):
    index = {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["symbol"], int(row["session_min"]), int(row["decision_ms"]),
                   float(row["d_bps"]), float(row["cost_bps"]), int(row["latency_ms"]))
            index[key] = {"return_bps": float(row["net_return_bps"]),
                          "completed": int(row["completed_trades"]),
                          "drawdown_bps": float(row["max_drawdown_bps"])}
    return index


def decision_features(root, symbols, days, session_lengths, delay_min, lookback_min=120,
                      max_gap_ms=300_000):
    """Load each day once; use only same-day events before each decision."""
    features = []
    for day in days:
        store = TapeStore.load(root, "aggTrades", symbols, [day])
        day_start = utc_ms(day + "T00:00:00Z")
        day_end = day_start + 24 * 60 * MINUTE
        for symbol in symbols:
            for session_min in session_lengths:
                for decision in range(day_start + (lookback_min + 60) * MINUTE,
                                      day_end, 60 * MINUTE):
                    if decision + (delay_min + session_min) * MINUTE > day_end:
                        continue
                    opt_start = decision - (lookback_min + 60) * MINUTE
                    val_start = decision - 60 * MINUTE
                    opt_coverage = store.coverage(symbol, opt_start, val_start, max_gap_ms)
                    val_coverage = store.coverage(symbol, val_start, decision, max_gap_ms)
                    session_coverage = store.coverage(
                        symbol, decision + delay_min * MINUTE,
                        decision + (delay_min + session_min) * MINUTE, max_gap_ms)
                    features.append({"symbol": symbol, "day": day,
                                     "session_min": session_min, "decision_ms": decision,
                                     "range_bps": store.range_bps(symbol, opt_start, val_start),
                                     "opt_complete": opt_coverage["complete"],
                                     "val_complete": val_coverage["complete"],
                                     "session_complete": session_coverage["complete"]})
    return features


def _day_lcb(items, key_fn):
    by_day = defaultdict(float)
    for item in items:
        by_day[item["day"]] += key_fn(item)
    values = list(by_day.values())
    if len(values) < 5:
        return None
    mean = statistics.mean(values)
    se = statistics.stdev(values) / math.sqrt(len(values))
    return mean - se


def _regime(value, bounds):
    return "low" if value <= bounds[0] else "mid" if value <= bounds[1] else "high"


def train_parameters(features, outcomes, d_grid, k_grid, cost=13, latency=1000):
    """Select parameters using Training only; a negative score remains visible."""
    params = {}
    symbols = sorted({x["symbol"] for x in features})
    for symbol in symbols:
        range_values = sorted({(x["decision_ms"], x["range_bps"])
                               for x in features if x["symbol"] == symbol and
                               x["opt_complete"] and x["range_bps"] is not None})
        values = sorted(value for _, value in range_values)
        if len(values) < 3:
            params[symbol] = {"reason": "insufficient_training_ranges"}
            continue
        bounds = [values[len(values)//3], values[2*len(values)//3]]
        params[symbol] = {"volatility_regime_bounds_bps": bounds, "sessions": {}}
        for session_min in sorted({x["session_min"] for x in features}):
            candidates = [x for x in features if x["symbol"] == symbol and
                          x["session_min"] == session_min and x["session_complete"] and
                          x["opt_complete"] and x["range_bps"] is not None]
            fixed = []
            for d in d_grid:
                valid = [x | {"outcome": outcomes[(symbol, session_min, x["decision_ms"], d, cost, latency)]}
                         for x in candidates if (symbol, session_min, x["decision_ms"], d, cost, latency) in outcomes]
                score = _day_lcb(valid, lambda x: x["outcome"]["return_bps"])
                if score is not None:
                    fixed.append((score, d))
            fixed_d = max(fixed)[1] if fixed else None
            regime_k = {}
            for regime in ("low", "mid", "high"):
                subset = [x for x in candidates if _regime(x["range_bps"], bounds) == regime]
                choices = []
                for k in k_grid:
                    mapped = []
                    for x in subset:
                        d = min(d_grid, key=lambda v: (abs(v - k * x["range_bps"]), v))
                        outcome = outcomes.get((symbol, session_min, x["decision_ms"], d, cost, latency))
                        if outcome is not None:
                            mapped.append(x | {"outcome": outcome})
                    score = _day_lcb(mapped, lambda x: x["outcome"]["return_bps"])
                    if score is not None:
                        choices.append((score, k))
                regime_k[regime] = {"k": max(choices)[1], "training_lcb_daily_return_bps": max(choices)[0]} if choices else None
            params[symbol]["sessions"][str(session_min)] = {
                "fixed_d_bps": fixed_d,
                "fixed_training_lcb_daily_return_bps": max(fixed)[0] if fixed else None,
                "k_by_regime": regime_k}
    return params


def _rolling_candidate(store, symbol, decision, d_grid, cost, latency,
                       lookback_min, max_gap_ms):
    opt_start = decision - (lookback_min + 60) * MINUTE
    val_start = decision - 60 * MINUTE
    if not store.coverage(symbol, opt_start, val_start, max_gap_ms)["complete"] or not store.coverage(symbol, val_start, decision, max_gap_ms)["complete"]:
        return None
    opt = latency_grid(store.rows(symbol, opt_start, val_start), d_grid, [cost], [latency])
    good = [d for d in d_grid if opt[(d, cost, latency)]["completed_trades"] >= 2 and
            (opt[(d, cost, latency)]["net_expectancy_lower_bound_1se_bps"] or 0) > 0]
    groups, current = [], []
    for d in d_grid:
        if d in good:
            current.append(d)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    groups = [x for x in groups if len(x) >= 2]
    if not groups:
        return None
    group = max(groups, key=lambda x: (len(x),
        sum(opt[(d, cost, latency)]["net_expectancy_lower_bound_1se_bps"] for d in x)/len(x)))
    d = group[(len(group)-1)//2]
    validation = latency_grid(store.rows(symbol, val_start, decision), [d], [cost], [latency])[(d, cost, latency)]
    if validation["completed_trades"] < 2 or (validation["net_expectancy_lower_bound_1se_bps"] or 0) <= 0:
        return None
    return {"d_bps": d, "validation_expectancy_bps": validation["net_expectancy_bps"],
            "validation_lcb_1se_bps": validation["net_expectancy_lower_bound_1se_bps"],
            "validation_net_session_return_bps": validation["net_pnl_per_unit"] /
                store.prices[symbol][store.first_index(symbol, val_start)] * 10000,
            "validation_completed": validation["completed_trades"],
            "stable_region_size": len(group)}


def evaluate(root, features, outcomes, params, d_grid, costs, latencies,
             primary_cost=13, primary_latency=1000, lookback_min=120,
             max_gap_ms=300_000):
    ledger = []
    days = sorted({x["day"] for x in features})
    by_day = defaultdict(list)
    for item in features:
        by_day[item["day"]].append(item)
    for day in days:
        symbols = sorted({x["symbol"] for x in by_day[day]})
        store = TapeStore.load(root, "aggTrades", symbols, [day])
        rolling_cache = {}
        for x in by_day[day]:
            symbol, session_min, decision = x["symbol"], x["session_min"], x["decision_ms"]
            trained = params.get(symbol, {}).get("sessions", {}).get(str(session_min), {})
            chosen = {"fixed": trained.get("fixed_d_bps"), "rolling": None, "volatility_scaled": None}
            all_complete = x["opt_complete"] and x["val_complete"] and x["session_complete"]
            if all_complete:
                cache_key = (symbol, decision)
                if cache_key not in rolling_cache:
                    rolling_cache[cache_key] = _rolling_candidate(
                        store, symbol, decision, d_grid, primary_cost,
                        primary_latency, lookback_min, max_gap_ms)
                rolling = rolling_cache[cache_key]
                chosen["rolling"] = rolling["d_bps"] if rolling else None
                bounds = params.get(symbol, {}).get("volatility_regime_bounds_bps")
                if bounds and x["range_bps"] is not None:
                    regime = _regime(x["range_bps"], bounds)
                    calibrated = trained.get("k_by_regime", {}).get(regime)
                    if calibrated:
                        chosen["volatility_scaled"] = min(d_grid, key=lambda d: (
                            abs(d - calibrated["k"] * x["range_bps"]), d))
            for policy, d in chosen.items():
                row = {"day": day, "symbol": symbol, "session_min": session_min,
                       "decision_ms": decision, "policy": policy,
                       "d_bps": d, "status": "data_incomplete" if not all_complete else
                                 "no_candidate" if d is None else "evaluated",
                       "range_bps": x["range_bps"]}
                if d is not None and all_complete:
                    for cost in costs:
                        for latency in latencies:
                            outcome = outcomes.get((symbol, session_min, decision, d, cost, latency))
                            if outcome is not None:
                                row[f"return_{cost:g}bps_{latency}ms"] = outcome["return_bps"]
                                row[f"drawdown_{cost:g}bps_{latency}ms"] = outcome["drawdown_bps"]
                if policy == "rolling" and rolling:
                    row.update(rolling)
                ledger.append(row)
        print(f"evaluated {day}: {len(ledger)} policy rows", flush=True)
    return ledger


def summarize(ledger, primary_cost=13, primary_latency=1000):
    by_key = defaultdict(list)
    for row in ledger:
        by_key[(row["symbol"], row["session_min"], row["policy"])].append(row)
    output = []
    field = f"return_{primary_cost:g}bps_{primary_latency}ms"
    dd_field = f"drawdown_{primary_cost:g}bps_{primary_latency}ms"
    for key, rows in by_key.items():
        evaluated = [r for r in rows if r["status"] == "evaluated" and field in r]
        returns = [r[field] for r in evaluated]
        selected = [r["d_bps"] for r in evaluated]
        sensitivity_fields = sorted({field_name for row in evaluated for field_name in row
                                     if field_name.startswith("return_")})
        output.append({"symbol": key[0], "session_min": key[1], "policy": key[2],
                       "decision_count": len(rows), "evaluated_sessions": len(evaluated),
                       "no_candidate": sum(r["status"] == "no_candidate" for r in rows),
                       "data_incomplete": sum(r["status"] == "data_incomplete" for r in rows),
                       "total_return_bps_equal_notional": sum(returns),
                       "mean_return_bps_per_decision_including_cash": sum(returns)/len(rows) if rows else None,
                       "profitable_session_rate": sum(x > 0 for x in returns)/len(returns) if returns else None,
                       "worst_session_return_bps": min(returns) if returns else None,
                       "max_session_drawdown_bps": max((r[dd_field] for r in evaluated), default=None),
                       "sensitivity_total_return_bps_equal_notional": {
                           name: sum(r.get(name, 0) for r in evaluated)
                           for name in sensitivity_fields},
                       "parameter_persistence_rate": sum(a == b for a, b in zip(selected, selected[1:]))/(len(selected)-1)
                           if len(selected) > 1 else None})
    return output


def compare_rankings(ledger, primary_cost=13, primary_latency=1000):
    """Coin selection uses only validation scores; session return is evaluation."""
    by_decision = defaultdict(list)
    for row in ledger:
        if row["policy"] == "rolling" and row["status"] == "evaluated":
            by_decision[(row["session_min"], row["decision_ms"])].append(row)
    field = f"return_{primary_cost:g}bps_{primary_latency}ms"
    output = []
    for session_min in sorted({row["session_min"] for row in ledger}):
        decisions = sorted({row["decision_ms"] for row in ledger
                            if row["policy"] == "rolling" and row["session_min"] == session_min})
        choices = {"raw_expectancy": [], "sample_aware_lcb": [],
                   "past_session_stability": []}
        disagreement = 0
        for decision in decisions:
            candidates = by_decision.get((session_min, decision), [])
            if not candidates:
                continue
            raw = max(candidates, key=lambda x: (x["validation_expectancy_bps"], x["symbol"]))
            robust = max(candidates, key=lambda x: (x["validation_lcb_1se_bps"],
                                                    x["stable_region_size"],
                                                    x["validation_completed"], x["symbol"]))
            session_stable = max(candidates, key=lambda x: (
                x["validation_net_session_return_bps"], x["stable_region_size"],
                x["validation_completed"], x["symbol"]))
            choices["raw_expectancy"].append(raw)
            choices["sample_aware_lcb"].append(robust)
            choices["past_session_stability"].append(session_stable)
            disagreement += raw["symbol"] != robust["symbol"]
        for method, selected in choices.items():
            returns = [x[field] for x in selected if field in x]
            output.append({"session_min": session_min, "method": method,
                           "decision_count": len(decisions),
                           "candidate_count": len(selected),
                           "no_candidate_rate": 1-len(selected)/len(decisions) if decisions else None,
                           "profitable_selected_rate": sum(x>0 for x in returns)/len(returns) if returns else None,
                           "total_return_bps_equal_notional": sum(returns),
                           "ranking_disagreements": disagreement})
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data/phase2_2"))
    p.add_argument("--training", type=Path, required=True)
    p.add_argument("--development", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--symbols", nargs="+", default=["SOLUSDT", "DOGEUSDT", "AVAXUSDT"])
    p.add_argument("--d-bps", nargs="+", type=float, default=[10,20,30,50,75,100,150,200])
    p.add_argument("--k-grid", nargs="+", type=float, default=[0.1,0.2,0.3,0.4,0.5])
    p.add_argument("--cost-bps", nargs="+", type=float, default=[10,13,20])
    p.add_argument("--latency-ms", nargs="+", type=int, default=[0,1000])
    p.add_argument("--primary-cost-bps", type=float, default=13)
    p.add_argument("--primary-latency-ms", type=int, default=1000)
    p.add_argument("--training-start", default="2026-10-01")
    p.add_argument("--training-end", default="2026-10-21")
    p.add_argument("--development-start", default="2026-10-22")
    p.add_argument("--development-end", default="2026-11-04")
    a = p.parse_args()
    start, cpu_start = time.perf_counter(), time.process_time()
    train_index = read_opportunities(a.training / "session_grid.csv.gz")
    dev_index = read_opportunities(a.development / "session_grid.csv.gz")
    train_first, train_last = dt.date.fromisoformat(a.training_start), dt.date.fromisoformat(a.training_end)
    dev_first, dev_last = dt.date.fromisoformat(a.development_start), dt.date.fromisoformat(a.development_end)
    if train_first > train_last or dev_first > dev_last or train_last >= dev_first:
        p.error("Training must precede Development with valid inclusive dates")
    train_days = [(train_first+dt.timedelta(days=i)).isoformat() for i in range((train_last-train_first).days+1)]
    dev_days = [(dev_first+dt.timedelta(days=i)).isoformat() for i in range((dev_last-dev_first).days+1)]
    train_features = decision_features(a.root, a.symbols, train_days, [30,60], 1)
    params = train_parameters(train_features, train_index, a.d_bps, a.k_grid,
                              a.primary_cost_bps, a.primary_latency_ms)
    dev_features = decision_features(a.root, a.symbols, dev_days, [30,60], 1)
    ledger = evaluate(a.root, dev_features, dev_index, params, a.d_bps,
                      a.cost_bps, a.latency_ms, a.primary_cost_bps, a.primary_latency_ms)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "training_parameters.json").write_text(json.dumps(params, indent=2), encoding="utf-8")
    (a.out / "development_ledger.json").write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    result = {"training_days": train_days, "development_days": dev_days,
              "primary_cost_bps": a.primary_cost_bps,
              "primary_execution_latency_ms": a.primary_latency_ms,
              "lookback_opt_min": 120, "lookback_validation_min": 60,
              "min_completed_for_rolling_lcb": 2,
              "calibration": "fixed D and regime-specific k maximize mean daily return minus one standard error on Training only",
              "summary": summarize(ledger, a.primary_cost_bps, a.primary_latency_ms),
              "ranking_comparison": compare_rankings(ledger, a.primary_cost_bps,
                                                       a.primary_latency_ms),
              "wall_seconds": time.perf_counter()-start,
              "cpu_seconds": time.process_time()-cpu_start,
              "peak_rss_bytes": _peak_rss_bytes()}
    (a.out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"wall_seconds": result["wall_seconds"], "summary_rows": len(result["summary"])}, indent=2))


if __name__ == "__main__":
    main()
