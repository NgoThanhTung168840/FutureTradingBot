"""Audit the frozen Phase 2.2 candidate gate without changing it."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from collections import Counter, defaultdict
from pathlib import Path

from .latency import latency_grid
from .session import MINUTE, TapeStore, utc_ms

D_GRID = (10, 20, 30, 50, 75, 100, 150, 200)
COST, LATENCY = 13, 1000


def classify_d(summary):
    if summary["completed_trades"] < 2:
        return "insufficient_completed"
    if summary["net_expectancy_bps"] <= 0:
        return "negative_expectancy"
    if (summary["net_expectancy_lower_bound_1se_bps"] or 0) <= 0:
        return "lcb_failed"
    return "optimization_pass"


def contiguous_groups(d_grid, eligible):
    groups, current = [], []
    for d in d_grid:
        if d in eligible:
            current.append(d)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def classify_window(opt, validation, d_grid=D_GRID):
    """Return exact Phase 2.2 gate result and mutually exclusive final reason."""
    per_d = {d: classify_d(opt[d]) for d in d_grid}
    good = {d for d, state in per_d.items() if state == "optimization_pass"}
    groups = [g for g in contiguous_groups(d_grid, good) if len(g) >= 2]
    counts = Counter(per_d.values())
    if not groups:
        if counts["optimization_pass"]:
            reason = "no_adjacent_stable_d"
        elif counts["lcb_failed"]:
            reason = "lcb_failed"
        elif counts["negative_expectancy"]:
            reason = "negative_expectancy"
        else:
            reason = "insufficient_completed"
        return {"reason": reason, "selected_d": None, "per_d": per_d,
                "optimization_pass_d": sorted(good), "validation": None}
    group = max(groups, key=lambda g: (len(g),
        sum(opt[d]["net_expectancy_lower_bound_1se_bps"] for d in g)/len(g)))
    chosen = group[(len(group)-1)//2]
    val = validation(chosen)
    passed = val["completed_trades"] >= 2 and (val["net_expectancy_lower_bound_1se_bps"] or 0) > 0
    return {"reason": "selected" if passed else "validation_failed",
            "selected_d": chosen if passed else None, "tested_d": chosen,
            "per_d": per_d, "optimization_pass_d": sorted(good),
            "stable_region": group,
            "validation": {"completed": val["completed_trades"],
                           "net_expectancy_bps": val["net_expectancy_bps"],
                           "lcb_1se_bps": val["net_expectancy_lower_bound_1se_bps"]}}


def run(root, symbols, first, last, out, lookback=120, max_gap_ms=300_000):
    records = []
    day = dt.date.fromisoformat(first)
    end = dt.date.fromisoformat(last)
    while day <= end:
        label = day.isoformat()
        store = TapeStore.load(root, "aggTrades", symbols, [label])
        midnight = utc_ms(label + "T00:00:00Z")
        for symbol in symbols:
            for decision in range(midnight + (lookback+60)*MINUTE,
                                  midnight + 24*60*MINUTE, 60*MINUTE):
                opt_start, val_start = decision-(lookback+60)*MINUTE, decision-60*MINUTE
                row = {"symbol": symbol, "day": label,
                       "hour_utc": (decision-midnight)//(60*MINUTE),
                       "decision_ms": decision}
                opt_cov = store.coverage(symbol, opt_start, val_start, max_gap_ms)
                val_cov = store.coverage(symbol, val_start, decision, max_gap_ms)
                if not opt_cov["complete"] or not val_cov["complete"]:
                    row.update({"reason": "insufficient_data", "opt_coverage": opt_cov,
                                "validation_coverage": val_cov, "per_d": {}})
                    records.append(row)
                    continue
                opt_grid = latency_grid(store.rows(symbol, opt_start, val_start),
                                        D_GRID, [COST], [LATENCY])
                opt = {d: opt_grid[(d,COST,LATENCY)] for d in D_GRID}
                def validate(d):
                    return latency_grid(store.rows(symbol, val_start, decision),
                                        [d], [COST], [LATENCY])[(d,COST,LATENCY)]
                row.update(classify_window(opt, validate))
                row["opt_metrics_by_d"] = {str(d): {
                    "completed": opt[d]["completed_trades"],
                    "net_expectancy_bps": opt[d]["net_expectancy_bps"],
                    "lcb_1se_bps": opt[d]["net_expectancy_lower_bound_1se_bps"]}
                    for d in D_GRID}
                records.append(row)
        print(f"diagnosed {label}: {len(records)} decisions", flush=True)
        day += dt.timedelta(days=1)
    out.mkdir(parents=True, exist_ok=True)
    (out/"decisions.json").write_text(json.dumps(records), encoding="utf-8")
    summary = summarize(records)
    (out/"summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def summarize(records):
    reasons=Counter(r["reason"] for r in records)
    total=len(records)
    funnel={"scheduled":total,
            "data_complete":total-reasons["insufficient_data"],
            "some_d_has_two_completed":total-reasons["insufficient_data"]-reasons["insufficient_completed"],
            "some_d_positive_expectancy":sum(reasons[k] for k in
                ("lcb_failed","no_adjacent_stable_d","validation_failed","selected")),
            "some_d_positive_lcb":sum(reasons[k] for k in
                ("no_adjacent_stable_d","validation_failed","selected")),
            "adjacent_d_region":reasons["validation_failed"]+reasons["selected"],
            "validation_pass":reasons["selected"]}
    def grouped(keys):
        groups = defaultdict(list)
        for row in records:
            groups[tuple(row[k] for k in keys)].append(row)
        output=[]
        for key,rows in sorted(groups.items()):
            stage={str(d):dict(Counter(r["per_d"].get(d) for r in rows
                                        if d in r["per_d"])) for d in D_GRID}
            output.append({**dict(zip(keys,key)),"decisions":len(rows),
                "reasons":dict(Counter(r["reason"] for r in rows)),
                "rates":{k:v/len(rows) for k,v in Counter(r["reason"] for r in rows).items()},
                "d_stage_counts":stage,
                "d_stage_rates":{d:{k:v/sum(counts.values()) for k,v in counts.items()}
                                 if counts else {} for d,counts in stage.items()}})
        return output
    return {"rule": "Frozen Phase 2.2: opt 120m, validation 60m; >=2 completed; LCB 1 SE >0; adjacent D; selected D validation passes",
            "total_decisions": total, "sequential_funnel":funnel,
            "sequential_funnel_rates_of_scheduled":{k:v/total for k,v in funnel.items()} if total else {},
            "by_symbol": grouped(["symbol"]),
            "by_day": grouped(["day"]), "by_utc_hour": grouped(["hour_utc"]),
            "by_symbol_day": grouped(["symbol", "day"]),
            "by_symbol_hour": grouped(["symbol", "hour_utc"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data/phase2_2"))
    p.add_argument("--symbols", nargs="+", default=["SOLUSDT","DOGEUSDT","AVAXUSDT"])
    p.add_argument("--start", default="2026-10-22")
    p.add_argument("--end", default="2026-11-04")
    p.add_argument("--out", type=Path, default=Path("results/phase2_3/funnel"))
    a=p.parse_args()
    print(json.dumps(run(a.root,a.symbols,a.start,a.end,a.out)["by_symbol"],indent=2))


if __name__ == "__main__":
    main()
