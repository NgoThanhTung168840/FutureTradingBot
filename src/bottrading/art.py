"""ART Phase 1: causal trade-tape replay, separate from closed strategies.

Unit quantity, price-unit PnL. Cost is a round-trip bps proxy applied half
at entry and half at exit to each fill notional. No funding, leverage or BBO.
"""
from __future__ import annotations

import argparse
from array import array
import datetime as dt
import json
import math
from pathlib import Path
import random
import time

from .backtest import date_range, partitions
from .opportunity import _peak_rss_bytes

D_GRID = (20, 50, 100)
RATIOS = (("V0", 1.0), ("V1", 1.0), ("V2_1p5", 1.5), ("V2_2", 2.0))
COSTS = (0, 10, 13, 20)
LATENCIES = (0, 1000)
MAX_FILL_WAIT_MS = 10_000
DAY_MS = 86_400_000


def load_tape(root: Path, symbol: str, days: list[str]):
    """Read all partitions once; retain source order, including equal timestamps."""
    times, prices = array("q"), array("d")
    previous = None
    for row in partitions(root, "aggTrades", symbol, days):
        t, p = int(row["timestamp_ms"]), float(row["price"])
        if previous is not None and t < previous:
            raise ValueError("Nonmonotone source timestamp")
        if not math.isfinite(p) or p <= 0:
            raise ValueError("Invalid price")
        times.append(t); prices.append(p); previous = t
    if not times:
        raise ValueError("Empty tape")
    return times, prices


def _trade(side, entry, entry_t, exit_price, exit_t, cost_bps, high, low,
           terminal, entry_signal, exit_signal, entry_signal_t=None, exit_signal_t=None):
    gross = side * (exit_price - entry)
    cost = (entry + exit_price) * cost_bps / 20_000
    favourable = (high - entry) if side == 1 else (entry - low)
    return {"side": side, "entry": entry, "exit": exit_price,
            "entry_ms": entry_t, "exit_ms": exit_t,
            "entry_signal_price": entry_signal, "exit_signal_price": exit_signal,
            "entry_signal_ms":entry_signal_t, "exit_signal_ms":exit_signal_t,
            "gross": gross, "cost": cost, "net": gross-cost,
            "mfe": favourable, "terminal": terminal}


def replay(times, prices, version="V1", d_bps=50, e_ratio=1.0,
           cost_bps=13, latency_ms=1000, daily=False, mark_interval_ms=DAY_MS,
           fill_policy="strict", diagnostics=None):
    """One-pass state machine. Signal event cannot also be its fill/re-entry event.

    FLAT E is anchored to the first observed price after reset; position D to
    its confirmed entry fill. Pending orders block signal processing. A fill
    must occur at the first event >= signal+latency within 10 seconds; otherwise
    fail closed. Terminal position is marked at the final event, not held open.
    """
    multi = isinstance(cost_bps, (tuple, list))
    costs = tuple(cost_bps) if multi else (cost_bps,)
    if version not in ("V0", "V1", "V2") or min(d_bps, e_ratio) <= 0 or not costs or min(costs) < 0 or latency_ms < 0 or mark_interval_ms <= 0 or fill_policy not in ("strict", "next_trade"):
        raise ValueError("Invalid configuration")
    if len(times) != len(prices) or not times:
        raise ValueError("Empty or mismatched tape")
    p0, t0 = float(prices[0]), int(times[0])
    if p0 <= 0:
        raise ValueError("Invalid initial price")
    flat_anchor = flat_high = flat_low = p0
    side = 0; entry = entry_t = entry_signal = entry_signal_t = None
    high = low = None
    pending = None
    pending_detail = None
    if diagnostics is not None:
        diagnostics.setdefault("fills", [])
        diagnostics.setdefault("timeouts", [])
    trades = []; daily_marks = {c: [] for c in costs}
    realized = {c: 0.0 for c in costs}
    peak = {c: 0.0 for c in costs}; max_dd = {c: 0.0 for c in costs}
    last_t = t0; last_p = p0; previous_t = None
    exposure_ms = 0; last_side = 0; last_mark_t = t0
    next_day = (t0 // mark_interval_ms + 1) * mark_interval_ms
    entries = 0; reentries = 0
    for t_raw, p_raw in zip(times, prices):
        t, p = int(t_raw), float(p_raw)
        if previous_t is not None and t < previous_t:
            raise ValueError("Nonmonotone source timestamp")
        if not math.isfinite(p) or p <= 0:
            raise ValueError("Invalid price")
        while daily and t >= next_day:
            for c in costs:
                mark = realized[c] + (last_side * (last_p-entry) - (entry+last_p)*c/20_000 if last_side else 0)
                daily_marks[c].append({"day_end_ms": next_day, "equity": mark})
            next_day += mark_interval_ms
        exposure_ms += (t-last_mark_t) if last_side != 0 else 0
        last_mark_t = t
        consumed = False
        if pending is not None:
            action, target, signal_price, signal_side = pending
            if pending_detail is not None and t <= target + MAX_FILL_WAIT_MS:
                pending_detail["last_observed_before_timeout_ms"] = t
                pending_detail["last_observed_before_timeout_price"] = p
                pending_detail["pending_mfe"] = max(pending_detail["pending_mfe"],
                    max(0.0, side*(p-entry)) if action == "exit" and side else 0.0)
            if t >= target:
                wait = t-target
                if wait > MAX_FILL_WAIT_MS and fill_policy == "strict":
                    if diagnostics is not None:
                        diagnostics["timeouts"].append({**pending_detail, "first_trade_ms": t,
                            "first_trade_price": p, "wait_ms": wait,
                            "price_delta_bps": (p/signal_price-1)*10_000,
                            "position_side": side,
                            "unrealized_gross_before_timeout": side*(pending_detail["last_observed_before_timeout_price"]-entry) if side else 0.0})
                    raise ValueError(f"Unpriced {action} fill: gap {t-target} ms")
                if diagnostics is not None:
                    diagnostics["fills"].append({**pending_detail, "fill_ms": t,
                        "fill_price": p, "wait_ms": wait,
                        "price_delta_bps": (p/signal_price-1)*10_000,
                        "exceeded_strict_timeout": wait > MAX_FILL_WAIT_MS})
                if action == "entry":
                    side = signal_side; entry = p; entry_t = t; entry_signal = signal_price
                    entry_signal_t = pending_detail["signal_ms"]
                    high = low = p; entries += 1; reentries += entries > 1
                else:
                    trade = _trade(side, entry, entry_t, p, t, 0,
                                   high, low, False, entry_signal, signal_price,
                                   entry_signal_t, pending_detail["signal_ms"])
                    trades.append(trade)
                    for c in costs:
                        realized[c] += trade["gross"]-(entry+p)*c/20_000
                    if version == "V0":
                        side = -side; entry = p; entry_t = t; entry_signal = signal_price
                        entry_signal_t = pending_detail["signal_ms"]
                        high = low = p; entries += 1; reentries += 1
                    else:
                        side = 0; entry = entry_t = entry_signal = entry_signal_t = high = low = None
                        flat_anchor = flat_high = flat_low = p
                pending = None; pending_detail = None; consumed = True
        if not consumed and pending is None:
            if side == 0:
                flat_high = max(flat_high, p); flat_low = min(flat_low, p)
                e_abs = flat_anchor * d_bps * e_ratio / 10_000
                go_long = p-flat_low >= e_abs
                go_short = flat_high-p >= e_abs
                if go_long != go_short:
                    pending = ("entry", t+latency_ms, p, 1 if go_long else -1)
                    pending_detail = {"action":"entry", "signal_ms":t, "target_ms":t+latency_ms,
                                      "signal_price":p, "signal_side":1 if go_long else -1,
                                      "position_side":0, "entry_price":None, "pending_mfe":0.0,
                                      "last_observed_before_timeout_ms":t,
                                      "last_observed_before_timeout_price":p}
                # Ambiguous equal-event excursions are skipped, never resolved
                # using a favourable future price.
            else:
                high = max(high, p); low = min(low, p)
                d_abs = entry * d_bps / 10_000
                exit_signal = (p <= high-d_abs) if side == 1 else (p >= low+d_abs)
                if exit_signal:
                    pending = ("exit", t+latency_ms, p, 0)
                    pending_detail = {"action":"exit", "signal_ms":t, "target_ms":t+latency_ms,
                                      "signal_price":p, "signal_side":0,
                                      "position_side":side, "entry_price":entry,
                                      "pending_mfe":max(0.0,side*(p-entry)),
                                      "last_observed_before_timeout_ms":t,
                                      "last_observed_before_timeout_price":p}
        if pending is not None and latency_ms == 0 and pending[1] == t:
            action, _, signal_price, signal_side = pending
            if diagnostics is not None:
                diagnostics["fills"].append({**pending_detail,"fill_ms":t,"fill_price":p,
                    "wait_ms":0,"price_delta_bps":0.0,"exceeded_strict_timeout":False})
            if action == "entry":
                side = signal_side; entry = p; entry_t = t; entry_signal = signal_price
                entry_signal_t = pending_detail["signal_ms"]
                high = low = p; entries += 1; reentries += entries > 1
            else:
                trade = _trade(side, entry, entry_t, p, t, 0,
                               high, low, False, entry_signal, signal_price,
                               entry_signal_t, pending_detail["signal_ms"])
                trades.append(trade)
                for c in costs:
                    realized[c] += trade["gross"]-(entry+p)*c/20_000
                if version == "V0":
                    side = -side; entry = p; entry_t = t; entry_signal = signal_price
                    entry_signal_t = pending_detail["signal_ms"]
                    high = low = p; entries += 1; reentries += 1
                else:
                    side = 0; entry = entry_t = entry_signal = entry_signal_t = high = low = None
                    flat_anchor = flat_high = flat_low = p
            pending = None; pending_detail = None
        for c in costs:
            equity = realized[c] + (side*(p-entry)-(entry+p)*c/20_000 if side else 0)
            peak[c] = max(peak[c], equity); max_dd[c] = max(max_dd[c], peak[c]-equity)
        previous_t = last_t = t; last_p = p; last_side = side
    if side:
        trade = _trade(side, entry, entry_t, last_p, last_t, 0,
                       high, low, True, entry_signal, pending[2] if pending else None,
                       entry_signal_t, pending_detail["signal_ms"] if pending_detail else None)
        trades.append(trade)
    if diagnostics is not None and pending_detail is not None:
        diagnostics["terminal_pending"] = {**pending_detail, "last_trade_ms":last_t,
                                            "last_trade_price":last_p}
    summaries = {}
    costed = {}
    for c in costs:
        costed[c] = [{**x, "cost": (x["entry"]+x["exit"])*c/20_000,
                      "net": x["gross"]-(x["entry"]+x["exit"])*c/20_000} for x in trades]
        if daily:
            daily_marks[c].append({"day_end_ms": last_t,
                                   "equity": sum(x["net"] for x in costed[c])})
        summaries[c] = summarize(costed[c], p0, t0, last_t, max_dd[c], exposure_ms,
                                 entries, reentries, daily_marks[c])
    return (summaries, trades) if multi else (summaries[costs[0]], costed[costs[0]])


def summarize(trades, p0, t0, end, max_dd, exposure_ms, entries, reentries, daily_marks):
    gross = sum(x["gross"] for x in trades); cost = sum(x["cost"] for x in trades)
    net = gross-cost; n = len(trades)
    wins = [x["net"] for x in trades if x["net"] > 0]
    losses = [-x["net"] for x in trades if x["net"] < 0]
    completed = [x for x in trades if not x["terminal"]]
    max_streak = streak = 0
    for x in trades:
        streak = streak+1 if x["net"] < 0 else 0; max_streak = max(max_streak, streak)
    total_ms = max(0, end-t0)
    # Cost proxy is quoted in price units for one fixed unit of the asset.
    return {"gross_pnl": gross, "total_cost": cost, "net_pnl": net,
            "gross_bps_initial": gross/p0*10_000, "net_bps_initial": net/p0*10_000,
            "gross_expectancy_bps": sum(x["gross"]/x["entry"]*10_000 for x in trades)/n if n else None,
            "net_expectancy_bps": sum(x["net"]/x["entry"]*10_000 for x in trades)/n if n else None,
            "trade_count": n, "completed_trades": len(completed),
            "terminal_trades": n-len(completed), "turnover_notional": sum(x["entry"]+x["exit"] for x in trades),
            "profit_factor": sum(wins)/sum(losses) if losses else None,
            "max_drawdown": max_dd, "max_drawdown_bps_initial": max_dd/p0*10_000,
            "average_win": sum(wins)/len(wins) if wins else None,
            "average_loss": sum(losses)/len(losses) if losses else None,
            "max_consecutive_losses": max_streak,
            "time_in_market_fraction": exposure_ms/total_ms if total_ms else 0,
            "time_flat_fraction": 1-exposure_ms/total_ms if total_ms else 1,
            "average_holding_ms": sum(x["exit_ms"]-x["entry_ms"] for x in trades)/n if n else None,
            "whipsaw_frequency_completed": sum(x["gross"] <= 0 for x in completed)/len(completed) if completed else None,
            "reentry_count": reentries,
            "top_10pct_profit_share": sum(sorted(wins, reverse=True)[:max(1, math.ceil(len(wins)*.1))])/sum(wins) if wins else None,
            "favourable_excursion_capture_ratio": (
                sum(max(0, x["gross"]) for x in trades) /
                sum(x["mfe"] for x in trades) if sum(x["mfe"] for x in trades) > 0 else None),
            "daily_marks": daily_marks}


def synthetic_paths(seed=20261205, n=2000, paths=100):
    rng = random.Random(seed)
    for kind in ("random_walk", "drift", "mean_reverting", "regime_switching"):
        for _ in range(paths):
            price = 100.0; values = array("d", [price])
            for j in range(1, n):
                noise = rng.gauss(0, .2)
                if kind == "drift": noise += .015
                elif kind == "mean_reverting": noise += -.03*(price-100)
                elif kind == "regime_switching": noise += .025 if (j//250)%2 == 0 else -.025
                price = max(.01, price+noise); values.append(price)
            yield kind, array("q", range(n)), values


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data/phase2_2"))
    p.add_argument("--out", type=Path, default=Path("results/art_phase1"))
    p.add_argument("--symbols", nargs="+", default=["SOLUSDT", "DOGEUSDT", "AVAXUSDT"])
    p.add_argument("--synthetic-only", action="store_true")
    a = p.parse_args(); a.out.mkdir(parents=True, exist_ok=True)
    began = time.perf_counter(); results=[]; monte=[]; invalid=[]
    for kind, times, prices in synthetic_paths():
        for version, ratio in RATIOS:
            row, _ = replay(times, prices, "V2" if version.startswith("V2") else version,
                            50, ratio, 13, 0)
            monte.append({"process": kind, "version": version, "net_bps_initial": row["net_bps_initial"],
                          "gross_bps_initial": row["gross_bps_initial"]})
    (a.out/"monte_carlo.json").write_text(json.dumps(monte), encoding="utf-8")
    if not a.synthetic_only:
        days = date_range("2026-10-01", 35)
        checkpoint = a.out/"results.partial.jsonl"
        invalid_checkpoint = a.out/"invalid.partial.jsonl"
        if checkpoint.exists():
            results = [json.loads(line) for line in checkpoint.read_text(encoding="utf-8").splitlines() if line]
        if invalid_checkpoint.exists():
            invalid = [json.loads(line) for line in invalid_checkpoint.read_text(encoding="utf-8").splitlines() if line]
        done = {(r["symbol"],r["d_bps"],r["version"],r["cost_bps"],r["latency_ms"])
                for r in results+invalid}
        for symbol in a.symbols:
            load_start = time.perf_counter(); times, prices = load_tape(a.root, symbol, days)
            load_s = time.perf_counter()-load_start
            for d in D_GRID:
                for version, ratio in RATIOS:
                    for latency in LATENCIES:
                        remaining=[c for c in COSTS if (symbol,d,version,c,latency) not in done]
                        if not remaining: continue
                        start = time.perf_counter()
                        try:
                            summaries, _ = replay(times, prices, "V2" if version.startswith("V2") else version,
                                                  d, ratio, tuple(remaining), latency, daily=True)
                        except ValueError as exc:
                            for cost in remaining:
                                row={"symbol":symbol,"version":version,"d_bps":d,
                                     "e_bps":d*ratio,"cost_bps":cost,"latency_ms":latency,
                                     "error":str(exc)}
                                invalid.append(row)
                                with invalid_checkpoint.open("a",encoding="utf-8") as out:
                                    out.write(json.dumps(row)+"\n")
                                done.add((symbol,d,version,cost,latency))
                            continue
                        elapsed=time.perf_counter()-start
                        for cost in remaining:
                            summary=summaries[cost]
                            marks = summary.pop("daily_marks")
                            row={"symbol":symbol,"version":version,"d_bps":d,
                                 "e_bps":d*ratio,"cost_bps":cost,"latency_ms":latency,
                                 "rows":len(times),"load_seconds":load_s,
                                 "replay_seconds":elapsed, **summary,
                                 "daily_marks":marks}
                            results.append(row)
                            with checkpoint.open("a",encoding="utf-8") as out:
                                out.write(json.dumps(row)+"\n")
                            done.add((symbol,d,version,cost,latency))
            del times, prices
    (a.out/"summary.json").write_text(json.dumps({"spec":{"d_grid":D_GRID,"ratios":RATIOS,
        "costs":COSTS,"latencies":LATENCIES,"max_fill_wait_ms":MAX_FILL_WAIT_MS},
        "results":results,"invalid":invalid,"benchmark":{"wall_seconds":time.perf_counter()-began,
        "peak_rss_bytes":_peak_rss_bytes()}}, indent=2), encoding="utf-8")


if __name__ == "__main__": main()
