"""Compare fixed-D outcomes at excluded 00–02 UTC and evaluated 03+ clocks."""
from __future__ import annotations
import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from .feasibility import load_grid


def compare(grid, params):
    groups=defaultdict(list)
    for row in grid:
        symbol,length=row["symbol"],row["session_min"]
        if row["d_bps"]!=params[symbol]["sessions"][str(length)]["fixed_d_bps"]:
            continue
        hour=(row["decision_ms"]//3_600_000)%24
        minute=(row["decision_ms"]//60_000)%60
        if minute!=0:
            continue
        group="excluded_00_02" if hour<3 else "evaluated_03_plus"
        groups[(symbol,length,group)].append(row)
    result=[]
    for (symbol,length,group),rows in sorted(groups.items()):
        result.append({"symbol":symbol,"session_min":length,"time_group":group,
                       "complete_windows":len(rows),
                       "traded_sessions":sum(r["trade_count"]>0 for r in rows),
                       "profitable_sessions":sum(r["net_return_bps"]>0 for r in rows),
                       "mean_return_bps":statistics.mean(r["net_return_bps"] for r in rows)
                           if rows else None})
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phase2-2",type=Path,default=Path("results/phase2_2"))
    p.add_argument("--out",type=Path,default=Path("results/phase2_3/time_bias.json"))
    a=p.parse_args()
    params=json.loads((a.phase2_2/"persistence/training_parameters.json").read_text())
    grid=load_grid(a.phase2_2/"development/session_grid.csv.gz")
    result=compare(grid,params)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":main()
