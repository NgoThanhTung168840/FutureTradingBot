"""Aggregate immutable Phase 2.2 opportunity grids by coin, D and scenario."""
from __future__ import annotations

import argparse
import csv
import gzip
from collections import defaultdict
from pathlib import Path


def aggregate(path):
    groups = defaultdict(lambda: {"sessions": 0, "positive": 0, "return_sum": 0.0,
                                  "trade_sum": 0, "completed_sum": 0,
                                  "cost_sum": 0.0, "worst": float("inf")})
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["symbol"], int(row["session_min"]), float(row["d_bps"]),
                   float(row["cost_bps"]), int(row["latency_ms"]))
            g = groups[key]
            net = float(row["net_return_bps"])
            g["sessions"] += 1
            g["positive"] += net > 0
            g["return_sum"] += net
            g["trade_sum"] += int(row["trade_count"])
            g["completed_sum"] += int(row["completed_trades"])
            g["cost_sum"] += float(row["total_cost_bps"])
            g["worst"] = min(g["worst"], net)
    result = []
    for key, g in sorted(groups.items()):
        n = g["sessions"]
        result.append({"symbol": key[0], "session_min": key[1], "d_bps": key[2],
                       "cost_bps": key[3], "latency_ms": key[4],
                       "sessions": n, "profitable_rate": g["positive"]/n,
                       "mean_net_return_bps": g["return_sum"]/n,
                       "total_net_return_bps_equal_notional": g["return_sum"],
                       "mean_trades": g["trade_sum"]/n,
                       "mean_completed_reversals": g["completed_sum"]/n,
                       "mean_trading_cost_bps": g["cost_sum"]/n,
                       "worst_session_return_bps": g["worst"]})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--grid", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    rows = aggregate(a.grid)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else [])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
