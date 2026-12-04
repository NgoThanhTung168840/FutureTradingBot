"""Reproducible reference-vs-single-pass benchmark on normalized partitions."""
import argparse
import datetime as dt
import json
import math
import time
from pathlib import Path

from .backtest import backtest, partitions
from .grid import backtest_grid


def _compare(a, b, path=""):
    if isinstance(a, dict):
        if a.keys() != b.keys():
            raise AssertionError(f"Keys differ at {path}")
        for key in a:
            _compare(a[key], b[key], path + "." + key)
    elif isinstance(a, float) and b is not None:
        if not math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-10):
            raise AssertionError(f"{path}: {a} != {b}")
    elif a != b:
        raise AssertionError(f"{path}: {a} != {b}")


def run(root, kind, symbol, dates, d_values, modes, costs, stride=1):
    reference = {}
    start = time.perf_counter()
    for mode in modes:
        for d in d_values:
            for cost in costs:
                reference[(mode, d, cost)] = backtest(
                    partitions(root, kind, symbol, dates, stride), d, mode, cost)
    baseline_seconds = time.perf_counter() - start
    start = time.perf_counter()
    optimized = backtest_grid(partitions(root, kind, symbol, dates, stride),
                              d_values, modes, costs)
    optimized_seconds = time.perf_counter() - start
    if reference.keys() != optimized.keys():
        raise AssertionError("Grid keys differ")
    for key in reference:
        _compare(reference[key], optimized[key], str(key))
    return {"symbol": symbol, "kind": kind, "dates": dates,
            "sample_every": stride, "d_bps": d_values, "modes": modes,
            "cost_bps": costs, "configurations": len(reference),
            "reference_seconds": baseline_seconds,
            "single_pass_seconds": optimized_seconds,
            "speedup": baseline_seconds / optimized_seconds,
            "all_metrics_equivalent": True,
            "environment": "wall-clock on local machine; includes decompression/CSV parse"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data"))
    p.add_argument("--kind", choices=["trades", "aggTrades"], default="aggTrades")
    p.add_argument("--symbol", required=True)
    p.add_argument("--start", required=True)
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--d-bps", nargs="+", type=float, default=[20, 50, 100])
    p.add_argument("--mode", nargs="+", choices=["absolute", "entry_pct"], default=["absolute", "entry_pct"])
    p.add_argument("--cost-bps", nargs="+", type=float, default=[0, 10, 13])
    p.add_argument("--sample-every", type=int, default=1)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.days < 1 or a.sample_every < 1:
        p.error("days and sample-every must be positive")
    first = dt.date.fromisoformat(a.start)
    dates = [(first + dt.timedelta(days=i)).isoformat() for i in range(a.days)]
    result = run(a.root, a.kind, a.symbol, dates, a.d_bps, a.mode, a.cost_bps,
                 a.sample_every)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
