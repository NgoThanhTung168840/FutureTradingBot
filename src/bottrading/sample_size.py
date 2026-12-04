"""Completed reversal sample sizes in past-only two and three hour windows."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
from collections import defaultdict
from pathlib import Path

from .latency import latency_grid
from .session import MINUTE, TapeStore, utc_ms


def study(root, symbols, start, end, d_values=(20, 50, 100), lookbacks=(120, 180),
          cost=13, latency=1000, max_gap_ms=300_000):
    rows = []
    day = dt.date.fromisoformat(start)
    last = dt.date.fromisoformat(end)
    while day <= last:
        label = day.isoformat()
        store = TapeStore.load(root, "aggTrades", symbols, [label])
        first = utc_ms(label + "T00:00:00Z")
        for symbol in symbols:
            for lookback in lookbacks:
                for decision in range(first + lookback * MINUTE, first + 24*60*MINUTE, 60*MINUTE):
                    begin = decision - lookback * MINUTE
                    coverage = store.coverage(symbol, begin, decision, max_gap_ms)
                    if not coverage["complete"]:
                        rows.append({"symbol": symbol, "day": label, "lookback_min": lookback,
                                     "decision_ms": decision, "status": "data_incomplete"})
                        continue
                    summaries = latency_grid(store.rows(symbol, begin, decision),
                                             d_values, [cost], [latency])
                    for d in d_values:
                        s = summaries[(d, cost, latency)]
                        rows.append({"symbol": symbol, "day": label, "lookback_min": lookback,
                                     "decision_ms": decision, "d_bps": d,
                                     "status": "evaluated", "completed_reversals": s["completed_trades"],
                                     "net_expectancy_bps": s["net_expectancy_bps"]})
        print(f"sampled {label}: {len(rows)} rows", flush=True)
        day += dt.timedelta(days=1)
    return rows


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["status"] == "evaluated":
            groups[(row["symbol"], row["lookback_min"], row["d_bps"])].append(row["completed_reversals"])
    result = []
    for (symbol, lookback, d), counts in sorted(groups.items()):
        ordered = sorted(counts)
        result.append({"symbol": symbol, "lookback_min": lookback, "d_bps": d,
                       "windows": len(counts), "median": statistics.median(counts),
                       "p10": ordered[int(.1*(len(ordered)-1))],
                       "p90": ordered[int(.9*(len(ordered)-1))],
                       "at_least_2_rate": sum(x >= 2 for x in counts)/len(counts),
                       "at_least_3_rate": sum(x >= 3 for x in counts)/len(counts),
                       "at_least_30_rate": sum(x >= 30 for x in counts)/len(counts)})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data/phase2_2"))
    p.add_argument("--symbols", nargs="+", default=["SOLUSDT", "DOGEUSDT", "AVAXUSDT"])
    p.add_argument("--start", default="2026-10-01")
    p.add_argument("--end", default="2026-10-21")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    rows = study(a.root, a.symbols, a.start, a.end)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "windows.json").write_text(json.dumps(rows), encoding="utf-8")
    (a.out / "summary.json").write_text(json.dumps(summarize(rows), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
