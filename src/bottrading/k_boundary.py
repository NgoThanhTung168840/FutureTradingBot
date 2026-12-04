"""Explain Phase 2.2 volatility k grid boundary using Training only."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import statistics
from collections import defaultdict
from pathlib import Path
from .feasibility import D_GRID, load_grid
from .persistence import decision_features


def analyze(features, grid, params, k_grid=(.1,.2,.3,.4,.5)):
    outcomes={(r["symbol"],r["session_min"],r["decision_ms"],r["d_bps"]):r for r in grid}
    output=[]
    for symbol in sorted(params):
        bounds=params[symbol]["volatility_regime_bounds_bps"]
        for length in (30,60):
            for regime in ("low","mid","high"):
                sample=[f for f in features if f["symbol"]==symbol and f["session_min"]==length
                        and f["opt_complete"] and f["val_complete"] and f["session_complete"]
                        and f["range_bps"] is not None
                        and ("low" if f["range_bps"]<=bounds[0] else
                             "mid" if f["range_bps"]<=bounds[1] else "high")==regime]
                for k in k_grid:
                    selected=[]
                    for f in sample:
                        d=min(D_GRID,key=lambda v:(abs(v-k*f["range_bps"]),v))
                        row=outcomes.get((symbol,length,f["decision_ms"],d))
                        if row: selected.append((d,row))
                    if not selected: continue
                    output.append({"symbol":symbol,"session_min":length,"regime":regime,
                                   "k":k,"sessions":len(selected),
                                   "mean_selected_d_bps":statistics.mean(d for d,_ in selected),
                                   "traded_session_rate":sum(r["trade_count"]>0 for _,r in selected)/len(selected),
                                   "mean_net_return_bps":statistics.mean(r["net_return_bps"] for _,r in selected),
                                   "total_net_return_bps":sum(r["net_return_bps"] for _,r in selected)})
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("data/phase2_2"))
    p.add_argument("--phase2-2",type=Path,default=Path("results/phase2_2"))
    p.add_argument("--out",type=Path,default=Path("results/phase2_3/k_boundary.json"))
    a=p.parse_args()
    params=json.loads((a.phase2_2/"persistence/training_parameters.json").read_text())
    days=[(dt.date(2026,10,1)+dt.timedelta(days=i)).isoformat() for i in range(21)]
    features=decision_features(a.root,sorted(params),days,[30,60],1)
    grid=load_grid(a.phase2_2/"training/session_grid.csv.gz")
    result=analyze(features,grid,params)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(len(result))


if __name__=="__main__":main()
