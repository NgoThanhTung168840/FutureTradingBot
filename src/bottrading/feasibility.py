"""Phase 2.3 descriptive and past-only feasibility diagnostics."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

from .latency import backtest_latency
from .persistence import decision_features
from .session import MINUTE, TapeStore

COST, LATENCY = 13, 1000
D_GRID = (10.,20.,30.,50.,75.,100.,150.,200.)


def quantile(values, p):
    if not values:
        return None
    ordered=sorted(values)
    return ordered[int(p*(len(ordered)-1))]


def session_categories(rows):
    """Mutually exclusive: incomplete, no trade, profitable, loss, flat."""
    counts=defaultdict(int)
    by_group=defaultdict(list)
    for r in rows:
        key=(r["symbol"],int(r["session_min"]),float(r["d_bps"]))
        if r["status"]!="complete":
            category="incomplete"
        elif int(r["trade_count"])==0:
            category="no_trade"
        else:
            value=float(r["net_return_bps"])
            category="profit" if value>0 else "loss" if value<0 else "flat"
        counts[(*key,category)]+=1
        by_group[key].append(r)
    return [{"symbol":key[0],"session_min":key[1],"d_bps":key[2],
             "total_windows":len(group),
             "categories":{cat:counts[(*key,cat)] for cat in
                           ("incomplete","no_trade","profit","loss","flat")}}
            for key,group in sorted(by_group.items())]


def load_grid(path, cost=COST, latency=LATENCY):
    rows=[]
    with gzip.open(path,"rt",encoding="utf-8",newline="") as stream:
        for row in csv.DictReader(stream):
            if float(row["cost_bps"])==cost and int(row["latency_ms"])==latency:
                rows.append({"symbol":row["symbol"],"day":row["day"],
                             "session_min":int(row["session_min"]),
                             "decision_ms":int(row["decision_ms"]),
                             "d_bps":float(row["d_bps"]),
                             "status":"complete", "trade_count":int(row["trade_count"]),
                             "net_return_bps":float(row["net_return_bps"]),
                             "drawdown_bps":float(row["max_drawdown_bps"]),
                             "overshoot_ratio":float(row["overshoot_ratio"]) if row["overshoot_ratio"] else None,
                             "whipsaw_rate":float(row["structural_whipsaw_rate"]) if row["structural_whipsaw_rate"] else None})
    return rows


def fixed_d_diagnostics(ledger, training_params, grid):
    index={(r["symbol"],r["session_min"],r["decision_ms"],r["d_bps"]):r for r in grid}
    output=[]
    for symbol in sorted(training_params):
        for session_min in (30,60):
            profile=training_params[symbol]["sessions"][str(session_min)]
            fixed=profile["fixed_d_bps"]
            decision_rows=[r for r in ledger if r["symbol"]==symbol and
                           r["session_min"]==session_min and r["policy"]=="fixed"]
            evaluated=[r for r in decision_rows if r["status"]=="evaluated"]
            traded=[]
            for r in evaluated:
                item=index.get((symbol,session_min,r["decision_ms"],fixed))
                if item and item["trade_count"]>0:
                    traded.append(item["net_return_bps"])
            all_returns=[r["return_13bps_1000ms"] for r in evaluated]
            score=profile["fixed_training_lcb_daily_return_bps"]
            output.append({"symbol":symbol,"session_min":session_min,"fixed_d_bps":fixed,
                           "training_lcb_daily_return_bps":score,
                           "forced_decisions":len(decision_rows),
                           "complete_decisions":len(evaluated),
                           "traded_sessions":len(traded),
                           "no_trade_sessions":len(evaluated)-len(traded),
                           "profitable_traded_sessions":sum(x>0 for x in traded),
                           "loss_traded_sessions":sum(x<0 for x in traded),
                           "forced_total_bps":sum(all_returns),
                           "forced_mean_bps_per_complete_decision":sum(all_returns)/len(evaluated)
                               if evaluated else None,
                           "conditional_mean_bps_per_traded_session":statistics.mean(traded) if traded else None,
                           "abstain_if_training_lcb_nonpositive":score is None or score<=0,
                           "abstain_total_bps":0 if score is None or score<=0 else sum(all_returns)})
    return output


def random_and_simple(grid, params, repetitions=1000, seed=2303, decision_keys=None):
    """Same complete decision clock and cost/latency; never select by future outcome."""
    by_window=defaultdict(dict)
    for r in grid:
        if decision_keys is not None and (r["symbol"],r["session_min"],r["decision_ms"]) not in decision_keys:
            continue
        by_window[(r["symbol"],r["session_min"],r["decision_ms"])][r["d_bps"]]=r
    output=[]
    for symbol in sorted(params):
        for length in (30,60):
            windows=[values for (s,l,_),values in sorted(by_window.items())
                     if s==symbol and l==length and all(d in values for d in D_GRID)]
            if not windows:
                continue
            simple=[w[200.]["net_return_bps"] for w in windows]
            random_totals=[]
            rng=random.Random(seed+length+sum(map(ord,symbol)))
            for _ in range(repetitions):
                random_totals.append(sum(w[rng.choice(D_GRID)]["net_return_bps"]
                                         for w in windows))
            fixed=params[symbol]["sessions"][str(length)]["fixed_d_bps"]
            fixed_total=sum(w[fixed]["net_return_bps"] for w in windows)
            output.append({"symbol":symbol,"session_min":length,"windows":len(windows),
                           "fixed_d":fixed,"fixed_total_bps":fixed_total,
                           "simple_d200_total_bps":sum(simple),
                           "cash_total_bps":0,
                           "random_d_uniform_seed":seed,
                           "random_repetitions":repetitions,
                           "random_total_median_bps":statistics.median(random_totals),
                           "random_total_p05_bps":quantile(random_totals,.05),
                           "random_total_p95_bps":quantile(random_totals,.95),
                           "fixed_beats_random_fraction":sum(fixed_total>x for x in random_totals)/repetitions})
    return output


def range_prediction(root, symbols, training_grid, development_grid, params):
    """Past 120m range bins set on Training; compare train and future Development."""
    train_days=[(dt.date(2026,10,1)+dt.timedelta(days=i)).isoformat() for i in range(21)]
    dev_days=[(dt.date(2026,10,22)+dt.timedelta(days=i)).isoformat() for i in range(14)]
    train_features=decision_features(root,symbols,train_days,[30,60],1)
    dev_features=decision_features(root,symbols,dev_days,[30,60],1)
    output=[]
    for symbol in symbols:
        unique=sorted({(f["decision_ms"],f["range_bps"]) for f in train_features
                       if f["symbol"]==symbol and f["opt_complete"] and f["range_bps"] is not None})
        ordered=sorted(value for _,value in unique)
        bounds=[ordered[len(ordered)//3],ordered[2*len(ordered)//3]]
        for length in (30,60):
            d=params[symbol]["sessions"][str(length)]["fixed_d_bps"]
            for phase,features,grid in (("Training",train_features,training_grid),
                                        ("Development",dev_features,development_grid)):
                outcome={(r["symbol"],r["session_min"],r["decision_ms"]):r
                         for r in grid if r["d_bps"]==d}
                for label in ("low","mid","high"):
                    selected=[]
                    for f in features:
                        if f["symbol"]!=symbol or f["session_min"]!=length or not all(
                            f[k] for k in ("opt_complete","val_complete","session_complete")):
                            continue
                        value=f["range_bps"]
                        group="low" if value<=bounds[0] else "mid" if value<=bounds[1] else "high"
                        if group==label and (symbol,length,f["decision_ms"]) in outcome:
                            selected.append(outcome[(symbol,length,f["decision_ms"])])
                    output.append({"symbol":symbol,"session_min":length,"phase":phase,
                                   "range_regime":label,"training_bounds_bps":bounds,
                                   "sessions":len(selected),
                                   "traded_sessions":sum(x["trade_count"]>0 for x in selected),
                                   "mean_return_bps":statistics.mean(x["net_return_bps"] for x in selected)
                                       if selected else None,
                                   "profitable_rate":sum(x["net_return_bps"]>0 for x in selected)/len(selected)
                                       if selected else None})
    return output


def trade_distribution(root, ledger, out):
    """Replay only the Phase 2.2 fixed-D Development decisions for trade detail."""
    by_day=defaultdict(list)
    for r in ledger:
        if r["policy"]=="fixed" and r["status"]=="evaluated":
            by_day[r["day"]].append(r)
    trades=[]
    sessions=[]
    for day,items in sorted(by_day.items()):
        store=TapeStore.load(root,"aggTrades",sorted({x["symbol"] for x in items}),[day])
        for item in items:
            start=item["decision_ms"]+MINUTE
            end=start+item["session_min"]*MINUTE
            tape=store.rows(item["symbol"],start,end)
            metrics,raw,_=backtest_latency(tape,item["d_bps"],"entry_pct",COST,LATENCY,True)
            first=store.prices[item["symbol"]][store.first_index(item["symbol"],start)]
            session_return=metrics["net_pnl_per_unit"]/first*10000
            if abs(session_return-item["return_13bps_1000ms"])>1e-7:
                raise AssertionError("Trade replay differs from committed Phase 2.2 ledger")
            sessions.append({"symbol":item["symbol"],"session_min":item["session_min"],
                             "decision_ms":item["decision_ms"],"trades":len(raw),
                             "net_return_bps":session_return,
                             "prior_range_bps":item["range_bps"],
                             "overshoot_ratio":metrics["overshoot_ratio_completed"],
                             "whipsaw_rate":metrics["whipsaw_rate_completed"]})
            for t in raw:
                trades.append({"symbol":item["symbol"],"session_min":item["session_min"],
                               "decision_ms":item["decision_ms"],
                               "net_bps_entry":t["net"]/t["entry"]*10000,
                               "gross_bps_entry":t["gross"]/t["entry"]*10000,
                               "cost_bps_entry":t["cost"]/t["entry"]*10000,
                               "overshoot_ratio":t["overshoot"]/t["d"] if t["d"] else None,
                               "whipsaw":t["overshoot"]<=t["d"],
                               "holding_ms":t["exit_t"]-t["entry_t"],
                               "terminal":t["terminal"]})
        print(f"replayed trades {day}: {len(trades)}",flush=True)
    out.mkdir(parents=True,exist_ok=True)
    (out/"fixed_trades.json").write_text(json.dumps(trades),encoding="utf-8")
    (out/"fixed_sessions.json").write_text(json.dumps(sessions),encoding="utf-8")
    return trade_summary(trades,sessions)


def trade_summary(trades,sessions):
    output=[]
    for symbol in sorted({x["symbol"] for x in sessions}):
        for length in (30,60):
            ts=[x for x in trades if x["symbol"]==symbol and x["session_min"]==length]
            ss=[x for x in sessions if x["symbol"]==symbol and x["session_min"]==length]
            positives=sorted((x["net_bps_entry"] for x in ts if x["net_bps_entry"]>0),reverse=True)
            top=max(1,math.ceil(.05*len(positives))) if positives else 0
            traded=[x for x in ss if x["trades"]>0]
            profitable=[x for x in traded if x["net_return_bps"]>0]
            losing=[x for x in traded if x["net_return_bps"]<0]
            output.append({"symbol":symbol,"session_min":length,
                           "sessions":len(ss),"no_trade_sessions":len(ss)-len(traded),
                           "profitable_sessions":len(profitable),"loss_sessions":len(losing),
                           "trades":len(ts),"net_trade_bps_p10":quantile([x["net_bps_entry"] for x in ts],.1),
                           "net_trade_bps_median":quantile([x["net_bps_entry"] for x in ts],.5),
                           "net_trade_bps_p90":quantile([x["net_bps_entry"] for x in ts],.9),
                           "gross_positive_trade_rate":sum(x["gross_bps_entry"]>0 for x in ts)/len(ts) if ts else None,
                           "net_positive_trade_rate":len(positives)/len(ts) if ts else None,
                           "overshoot_ratio_median":quantile([x["overshoot_ratio"] for x in ts],.5),
                           "whipsaw_rate":sum(x["whipsaw"] for x in ts)/len(ts) if ts else None,
                           "holding_minutes_median":quantile([x["holding_ms"]/60000 for x in ts],.5),
                           "top_5pct_positive_trades_share":sum(positives[:top])/sum(positives) if positives else None,
                           "prior_range_median_profitable":quantile([x["prior_range_bps"] for x in profitable],.5),
                           "prior_range_median_losing":quantile([x["prior_range_bps"] for x in losing],.5),
                           "realized_overshoot_median_profitable":quantile([x["overshoot_ratio"] for x in profitable
                               if x["overshoot_ratio"] is not None],.5),
                           "realized_overshoot_median_losing":quantile([x["overshoot_ratio"] for x in losing
                               if x["overshoot_ratio"] is not None],.5)})
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("data/phase2_2"))
    p.add_argument("--phase2-2",type=Path,default=Path("results/phase2_2"))
    p.add_argument("--out",type=Path,default=Path("results/phase2_3/feasibility"))
    a=p.parse_args()
    source=a.phase2_2
    params=json.loads((source/"persistence/training_parameters.json").read_text(encoding="utf-8"))
    ledger=json.loads((source/"persistence/development_ledger.json").read_text(encoding="utf-8"))
    train=load_grid(source/"training/session_grid.csv.gz")
    dev=load_grid(source/"development/session_grid.csv.gz")
    a.out.mkdir(parents=True,exist_ok=True)
    result={"fixed_forced_vs_abstain":fixed_d_diagnostics(ledger,params,dev),
            "random_and_simple":random_and_simple(dev,params,decision_keys={
                (r["symbol"],r["session_min"],r["decision_ms"])
                for r in ledger if r["policy"]=="fixed" and r["status"]=="evaluated"}),
            "range_prediction":range_prediction(a.root,sorted(params),train,dev,params),
            "trade_distribution":trade_distribution(a.root,ledger,a.out),
            "scope":"Development only for out-of-sample scores; range thresholds from Training; cost 13 bps; execution latency 1000 ms; 1 minute decision delay"}
    (a.out/"summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({"groups":len(result["trade_distribution"]),
                      "fixed":result["fixed_forced_vs_abstain"]},indent=2))


if __name__=="__main__":
    main()
