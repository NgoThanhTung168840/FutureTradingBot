"""Full-resolution hindsight opportunity census, never a deployable policy."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import math
import os
import statistics
import time
from collections import defaultdict
from pathlib import Path

from .latency import latency_grid
from .session import MINUTE, TapeStore, utc_ms


FIELDS = ["symbol", "day", "session_min", "decision_ms", "activation_ms", "end_ms",
          "d_bps", "cost_bps", "latency_ms", "observations", "trade_count",
          "completed_trades", "gross_return_bps", "net_return_bps", "net_expectancy_bps",
          "overshoot_ratio", "structural_whipsaw_rate", "gross_loss_rate", "net_loss_rate",
          "max_drawdown_bps", "total_cost_bps"]


def _peak_rss_bytes():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        ctypes.windll.psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return int(counters.PeakWorkingSetSize) if ok else None
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value if os.uname().sysname == "Darwin" else value * 1024


def _session_rows(store, symbol, day, session_min, d_values, costs, latencies,
                  decision_delay_min, max_gap_ms):
    start_day = utc_ms(day + "T00:00:00Z")
    end_day = start_day + 24 * 60 * MINUTE
    for decision in range(start_day, end_day, session_min * MINUTE):
        activation = decision + decision_delay_min * MINUTE
        end = activation + session_min * MINUTE
        if end > end_day:
            yield {"symbol": symbol, "day": day, "session_min": session_min,
                   "decision_ms": decision, "status": "cross_day_excluded"}, []
            continue
        coverage = store.coverage(symbol, activation, end, max_gap_ms)
        window = {"symbol": symbol, "day": day, "session_min": session_min,
                  "decision_ms": decision, "activation_ms": activation,
                  "end_ms": end, "status": "complete" if coverage["complete"] else "data_incomplete",
                  "reason": coverage["reason"], "events": coverage["events"]}
        if not coverage["complete"]:
            yield window, []
            continue
        first = store.first_index(symbol, activation)
        first_price = store.prices[symbol][first]
        grid = latency_grid(store.rows(symbol, activation, end),
                            d_values, costs, latencies)
        rows = []
        for (d, cost, latency), result in grid.items():
            rows.append({"symbol": symbol, "day": day, "session_min": session_min,
                         "decision_ms": decision, "activation_ms": activation,
                         "end_ms": end, "d_bps": d, "cost_bps": cost,
                         "latency_ms": latency, "observations": result["observations"],
                         "trade_count": result["trade_count"],
                         "completed_trades": result["completed_trades"],
                         "gross_return_bps": result["gross_pnl_per_unit"] / first_price * 10000,
                         "net_return_bps": result["net_pnl_per_unit"] / first_price * 10000,
                         "net_expectancy_bps": result["net_expectancy_bps"],
                         "overshoot_ratio": result["overshoot_ratio_completed"],
                         "structural_whipsaw_rate": result["whipsaw_rate_completed"],
                         "gross_loss_rate": 1 - result["win_rate_gross"] if result["win_rate_gross"] is not None else None,
                         "net_loss_rate": 1 - result["win_rate_net"] if result["win_rate_net"] is not None else None,
                         "max_drawdown_bps": result["max_drawdown_bps_of_initial_notional"],
                         "total_cost_bps": result["total_cost_per_unit"] / first_price * 10000})
        yield window, rows


def _summarize(windows, grouped, d_values):
    output = []
    by_key = defaultdict(list)
    for window in windows:
        by_key[(window["symbol"], window["session_min"])].append(window)
    for key, events in grouped.items():
        symbol, session_min, cost, latency = key
        all_windows = by_key[(symbol, session_min)]
        complete = [w for w in all_windows if w["status"] == "complete"]
        positive_returns = []
        any_positive = stable = 0
        best_by_hour = defaultdict(lambda: [0, 0])
        for event in events:
            ordered = [event[d] for d in d_values]
            best = max(ordered, key=lambda r: r["net_return_bps"])
            positive = best["net_return_bps"] > 0
            any_positive += positive
            hour = dt.datetime.fromtimestamp(best["decision_ms"] / 1000, dt.timezone.utc).hour
            best_by_hour[hour][0] += 1
            best_by_hour[hour][1] += positive
            positive_returns.append(max(0, best["net_return_bps"]))
            good = [r["net_return_bps"] > 0 and r["completed_trades"] >= 3 for r in ordered]
            stable += any(good[i] and good[i+1] for i in range(len(good)-1))
        pos = sorted((x for x in positive_returns if x > 0), reverse=True)
        top_n = max(1, math.ceil(len(pos) * 0.05)) if pos else 0
        output.append({"symbol": symbol, "session_min": session_min,
                       "cost_bps": cost, "latency_ms": latency,
                       "decision_windows": len(all_windows),
                       "complete_windows": len(complete),
                       "data_incomplete_windows": sum(w["status"] == "data_incomplete" for w in all_windows),
                       "cross_day_excluded": sum(w["status"] == "cross_day_excluded" for w in all_windows),
                       "oracle_any_profitable_d_rate": any_positive / len(events) if events else None,
                       "oracle_adjacent_profitable_region_rate": stable / len(events) if events else None,
                       "oracle_top_5pct_profitable_sessions_share":
                           sum(pos[:top_n]) / sum(pos) if pos else None,
                       "oracle_opportunity_by_utc_hour": dict(sorted(best_by_hour.items())),
                       "oracle_warning": "Best D is chosen after the session; not an executable result."})
    return output


def run(root, symbols, days, session_lengths, d_values, costs, latencies,
        decision_delay_min, max_gap_ms, out):
    out.mkdir(parents=True, exist_ok=True)
    started_wall, started_cpu = time.perf_counter(), time.process_time()
    windows, grouped = [], defaultdict(list)
    rows_written = 0
    with gzip.open(out / "session_grid.csv.gz", "wt", encoding="utf-8", newline="") as data_stream:
        writer = csv.DictWriter(data_stream, fieldnames=FIELDS)
        writer.writeheader()
        for day in days:
            store = TapeStore.load(root, "aggTrades", symbols, [day])
            for symbol in symbols:
                for session_min in session_lengths:
                    for window, rows in _session_rows(
                            store, symbol, day, session_min, d_values, costs,
                            latencies, decision_delay_min, max_gap_ms):
                        windows.append(window)
                        writer.writerows(rows)
                        rows_written += len(rows)
                        if rows:
                            for cost in costs:
                                for latency in latencies:
                                    event = {r["d_bps"]: r for r in rows
                                             if r["cost_bps"] == cost and r["latency_ms"] == latency}
                                    grouped[(symbol, session_min, cost, latency)].append(event)
            print(f"completed {day}: {rows_written} grid rows", flush=True)
    for symbol in symbols:
        for session_min in session_lengths:
            for cost in costs:
                for latency in latencies:
                    grouped.setdefault((symbol, session_min, cost, latency), [])
    summary = {"symbols": symbols, "days": days, "session_minutes": session_lengths,
               "d_bps": d_values, "cost_bps": costs, "latency_ms": latencies,
               "decision_delay_min": decision_delay_min, "max_event_gap_ms": max_gap_ms,
               "full_resolution": True, "grid_rows": rows_written,
               "decision_windows": len(windows),
               "wall_seconds": time.perf_counter() - started_wall,
               "cpu_seconds": time.process_time() - started_cpu,
               "peak_rss_bytes": _peak_rss_bytes(),
               "opportunity": _summarize(windows, grouped, d_values)}
    (out / "window_status.json").write_text(json.dumps(windows, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data/phase2_2"))
    p.add_argument("--symbols", nargs="+", default=["SOLUSDT", "DOGEUSDT", "AVAXUSDT"])
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True, help="Inclusive UTC date")
    p.add_argument("--session-min", nargs="+", type=int, default=[30, 60])
    p.add_argument("--d-bps", nargs="+", type=float, default=[10, 20, 30, 50, 75, 100, 150, 200])
    p.add_argument("--cost-bps", nargs="+", type=float, default=[10, 13, 20])
    p.add_argument("--latency-ms", nargs="+", type=int, default=[0, 1000])
    p.add_argument("--decision-delay-min", type=int, default=1)
    p.add_argument("--max-event-gap-ms", type=int, default=300_000)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    first, last = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    if first > last or min(a.session_min + a.d_bps + a.cost_bps) <= 0:
        p.error("Invalid dates or grid")
    if any(x < 0 for x in a.latency_ms) or a.decision_delay_min < 0:
        p.error("Negative latency or decision delay")
    days = [(first + dt.timedelta(days=i)).isoformat() for i in range((last-first).days+1)]
    result = run(a.root, a.symbols, days, a.session_min, a.d_bps,
                 a.cost_bps, a.latency_ms, a.decision_delay_min,
                 a.max_event_gap_ms, a.out)
    print(json.dumps({k: result[k] for k in ("grid_rows", "decision_windows", "wall_seconds", "cpu_seconds", "peak_rss_bytes")}, indent=2))


if __name__ == "__main__":
    main()
