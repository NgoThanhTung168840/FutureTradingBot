"""Streaming trade-tape research, not an executable fill backtest.

Each symbol/date is a normalized CSV.GZ or Parquet partition from collect.py.
No leverage, funding or account/order API. Missing partitions fail closed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import math
from pathlib import Path


def read_partition(path):
    if path.suffix == ".parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError as exc:
            raise RuntimeError("Parquet requires pyarrow") from exc
        pfile = pq.ParquetFile(path)
        for batch in pfile.iter_batches(batch_size=100_000, columns=["timestamp_raw", "timestamp_ms", "price", "event_id"]):
            for row in batch.to_pylist():
                yield row
    else:
        with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                yield {"timestamp_raw": int(row["timestamp_raw"]),
                       "timestamp_ms": int(row["timestamp_ms"]),
                       "price": float(row["price"]), "event_id": int(row["event_id"])}


def partitions(root, kind, symbol, dates, sample_every=1):
    for date in dates:
        folder = root / "normalized" / kind / symbol
        candidates = [folder / (date + ".parquet"), folder / (date + ".csv.gz")]
        found = [p for p in candidates if p.exists()]
        if len(found) != 1:
            raise FileNotFoundError(f"Expected one normalized partition for {symbol} {date}: {found}")
        for i, row in enumerate(read_partition(found[0])):
            if i % sample_every == 0:
                yield row


def date_range(start, count):
    first = dt.date.fromisoformat(start)
    return [(first + dt.timedelta(days=i)).isoformat() for i in range(count)]


def backtest(rows, d_bps, mode, cost_bps, tick_size=0.0, return_trades=False):
    if d_bps <= 0 or mode not in ("absolute", "entry_pct"):
        raise ValueError("Invalid D or mode")
    if cost_bps < 0:
        raise ValueError("Negative cost")
    p0 = first_t = last_t = None
    side = 0
    entry = extreme = entry_t = d_current = None
    realized = 0.0
    peak = drawdown = 0.0
    trades = []
    observations = 0
    for r in rows:
        price, t = float(r["price"]), int(r["timestamp_ms"])
        if p0 is None:
            p0, first_t = price, t
            d_abs = p0 * d_bps / 10000
            if tick_size and d_abs < tick_size:
                raise ValueError("D below tick size")
        if t < last_t if last_t is not None else False:
            raise ValueError("Nonmonotone timestamps")
        last_t = t
        observations += 1
        if side == 0:
            if price >= p0 + d_abs:
                side = 1
            elif price <= p0 - d_abs:
                side = -1
            else:
                continue
            entry = extreme = price
            entry_t = t
            d_current = d_abs if mode == "absolute" else entry * d_bps / 10000
            if tick_size and d_current < tick_size:
                raise ValueError("D below tick size")
        else:
            extreme = max(extreme, price) if side == 1 else min(extreme, price)
            trigger = extreme - d_current if side == 1 else extreme + d_current
            crossed = price <= trigger if side == 1 else price >= trigger
            if crossed:
                gross = side * (price - entry)
                # Full round-trip cost expressed in bps of mean entry/exit notional.
                cost = (entry + price) / 2 * cost_bps / 10000
                net = gross - cost
                trades.append({"side": side, "entry": entry, "exit": price,
                               "entry_t": entry_t, "exit_t": t,
                               "overshoot": side * (extreme - entry),
                               "d": d_current, "gross": gross, "cost": cost,
                               "net": net, "terminal": False})
                realized += net
                side = -side
                entry = extreme = price
                entry_t = t
                d_current = d_abs if mode == "absolute" else entry * d_bps / 10000
        # Conservative mark: include estimated cost to complete current round trip.
        estimated_cost = (entry + price) / 2 * cost_bps / 10000
        equity = realized + side * (price - entry) - estimated_cost
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    if p0 is None:
        raise ValueError("Empty input")
    terminal_open = bool(side)
    if side:
        gross = side * (price - entry)
        cost = (entry + price) / 2 * cost_bps / 10000
        trades.append({"side": side, "entry": entry, "exit": price,
                       "entry_t": entry_t, "exit_t": last_t,
                       "overshoot": side * (extreme - entry),
                       "d": d_current, "gross": gross, "cost": cost,
                       "net": gross - cost, "terminal": True})
    metrics = summarize(trades, p0, first_t, last_t, drawdown, observations,
                        terminal_open, d_bps, mode, cost_bps)
    return (metrics, trades) if return_trades else metrics


def summarize(trades, p0, first_t, last_t, drawdown, observations,
              terminal_open, d_bps, mode, cost_bps):
    completed = [x for x in trades if not x["terminal"]]
    n = len(trades)
    gross = sum(x["gross"] for x in trades)
    net = sum(x["net"] for x in trades)
    cost = sum(x["cost"] for x in trades)
    positive = sum(x["net"] for x in trades if x["net"] > 0)
    negative = -sum(x["net"] for x in trades if x["net"] < 0)
    losses = max_streak = 0
    for x in trades:
        losses = losses + 1 if x["net"] < 0 else 0
        max_streak = max(max_streak, losses)
    hours = (last_t - first_t) / 3_600_000 if last_t > first_t else 0
    net_trade_bps = [10000 * x["net"] / x["entry"] for x in trades]
    mean_net_bps = sum(net_trade_bps) / n if n else None
    se_net_bps = (math.sqrt(sum((x - mean_net_bps) ** 2 for x in net_trade_bps) /
                            (n - 1) / n) if n >= 2 else None)
    def side_stats(side):
        subset = [x for x in trades if x["side"] == side]
        return {"count": len(subset), "net_pnl_per_unit": sum(x["net"] for x in subset),
                "net_expectancy_bps": 10000 * sum(x["net"] / x["entry"] for x in subset) / len(subset)
                if subset else None}
    return {"mode": mode, "d_bps": d_bps, "cost_bps": cost_bps,
            "observations": observations, "start_ms": first_t, "end_ms": last_t,
            "hours": hours, "completed_trades": len(completed),
            "terminal_marked_and_costed": terminal_open, "trade_count": n,
            "gross_pnl_per_unit": gross, "net_pnl_per_unit": net,
            "total_cost_per_unit": cost,
            "gross_expectancy_bps": 10000 * sum(x["gross"] / x["entry"] for x in trades) / n if n else None,
            "net_expectancy_bps": mean_net_bps,
            "net_trade_standard_error_bps": se_net_bps,
            "net_expectancy_lower_bound_1se_bps": mean_net_bps - se_net_bps if se_net_bps is not None else None,
            "net_pnl_per_hour_per_unit": net / hours if hours else None,
            "net_pnl_bps_initial_notional_per_hour": net / p0 * 10000 / hours if hours else None,
            "trades_per_hour": n / hours if hours else None,
            "win_rate_net": sum(x["net"] > 0 for x in trades) / n if n else None,
            "win_rate_gross": sum(x["gross"] > 0 for x in trades) / n if n else None,
            "profit_factor_net": positive / negative if negative else None,
            "max_drawdown_per_unit_including_unrealized": drawdown,
            "max_drawdown_bps_of_initial_notional": drawdown / p0 * 10000,
            "max_consecutive_losses": max_streak,
            "overshoot_ratio_completed": sum(x["overshoot"] / x["d"] for x in completed) / len(completed)
            if completed else None,
            "whipsaw_rate_completed": sum(x["overshoot"] <= x["d"] for x in completed) / len(completed)
            if completed else None,
            "average_holding_ms_completed": sum(x["exit_t"] - x["entry_t"] for x in completed) / len(completed)
            if completed else None,
            "break_even_cost_bps_mean_notional": 10000 * gross /
            sum((x["entry"] + x["exit"]) / 2 for x in trades) if n else None,
            "long": side_stats(1), "short": side_stats(-1)}


def svg_lines(path, data, title):
    if not data:
        return
    w, h = 760, 420
    xs = [x for x, _ in data]
    ys = [y for _, y in data]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(0, min(ys)), max(ys)
    if xmax == xmin:
        xmax += 1
    if ymax == ymin:
        ymax += 1
    px = lambda x: 60 + 650 * (x - xmin) / (xmax - xmin)
    py = lambda y: 350 - 290 * (y - ymin) / (ymax - ymin)
    pts = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in data)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">
<rect width="100%" height="100%" fill="white"/><text x="60" y="30" font-size="18">{title}</text>
<path d="M60 60V350H710" fill="none" stroke="black"/>
<path d="M60 {py(0):.1f}H710" stroke="#aaa" stroke-dasharray="4 4"/>
<polyline points="{pts}" fill="none" stroke="#1565c0" stroke-width="2"/>
<text x="380" y="395" text-anchor="middle">D at entry (bps)</text>
<text x="20" y="210" transform="rotate(-90 20 210)" text-anchor="middle">Net expectancy (bps/trade)</text>
<text x="60" y="369">{xmin:g}</text><text x="710" y="369" text-anchor="end">{xmax:g}</text>
<text x="52" y="64" text-anchor="end">{ymax:.2f}</text>
<text x="52" y="350" text-anchor="end">{ymin:.2f}</text></svg>'''
    path.write_text(svg, encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data"))
    p.add_argument("--kind", choices=["trades", "aggTrades"], default="trades")
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--start", required=True, help="UTC YYYY-MM-DD")
    p.add_argument("--window-days", type=int, default=7,
                   help="Equal optimization and validation window length")
    p.add_argument("--step-days", type=int, default=7)
    p.add_argument("--folds", type=int, default=1)
    p.add_argument("--d-bps", nargs="+", type=float, required=True)
    p.add_argument("--mode", choices=["absolute", "entry_pct", "both"], default="both")
    p.add_argument("--tick-size", type=float, default=0,
                   help="Reject D below this known symbol tick size; use one symbol if set")
    p.add_argument("--sample-every", type=int, default=1,
                   help="Keep each Nth event within each day for resolution sensitivity; 1=all")
    p.add_argument("--cost-bps", nargs="+", type=float,
                   default=[0, 5, 10, 13, 15, 20, 30],
                   help="Total round-trip stress costs in bps")
    p.add_argument("--entry-fee-bps", type=float, default=5)
    p.add_argument("--exit-fee-bps", type=float, default=5)
    p.add_argument("--spread-bps-roundtrip", type=float, default=0)
    p.add_argument("--slippage-bps-roundtrip", type=float, default=0)
    p.add_argument("--selection-cost-bps", type=float,
                   help="If omitted, sum of fee, spread and slippage components")
    p.add_argument("--min-trades", type=int, default=30)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if min(a.window_days, a.step_days, a.folds, a.min_trades, a.sample_every) <= 0 or min(a.d_bps) <= 0:
        p.error("Invalid window, folds, trades or D")
    if a.tick_size < 0 or (a.tick_size and len(a.symbols) != 1):
        p.error("tick-size must be nonnegative and applies to exactly one symbol")
    components = {"entry_fee_bps": a.entry_fee_bps, "exit_fee_bps": a.exit_fee_bps,
                  "spread_bps_roundtrip": a.spread_bps_roundtrip,
                  "slippage_bps_roundtrip": a.slippage_bps_roundtrip}
    if min(components.values()) < 0 or min(a.cost_bps) < 0:
        p.error("Costs must be nonnegative")
    if a.selection_cost_bps is None:
        a.selection_cost_bps = sum(components.values())
    if a.selection_cost_bps not in a.cost_bps:
        a.cost_bps = sorted(set(a.cost_bps + [a.selection_cost_bps]))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "cost_assumptions.json").write_text(json.dumps({
        "components": components, "selection_total_cost_bps": a.selection_cost_bps,
        "sensitivity_total_cost_bps": a.cost_bps,
        "note": "Gross uses trade price; spread/slippage are separate proxies. Funding unavailable."
    }, indent=2), encoding="utf-8")
    modes = ["absolute", "entry_pct"] if a.mode == "both" else [a.mode]
    results = []
    selections = []
    from .grid import backtest_grid
    for symbol in a.symbols:
        for fold in range(a.folds):
            origin = (dt.date.fromisoformat(a.start) + dt.timedelta(days=fold * a.step_days)).isoformat()
            opt_days = date_range(origin, a.window_days)
            val_origin = (dt.date.fromisoformat(origin) + dt.timedelta(days=a.window_days)).isoformat()
            val_days = date_range(val_origin, a.window_days)
            phase_grids = {
                phase: backtest_grid(partitions(a.root, a.kind, symbol, dates, a.sample_every),
                                     a.d_bps, modes, a.cost_bps, a.tick_size)
                for phase, dates in (("optimization", opt_days), ("validation", val_days))
            }
            for mode in modes:
                fold_rows = []
                for phase, dates in (("optimization", opt_days), ("validation", val_days)):
                    for d in a.d_bps:
                        for cost in a.cost_bps:
                            metrics = phase_grids[phase][(mode, d, cost)]
                            row = {"symbol": symbol, "fold": fold, "phase": phase,
                                   "start": dates[0], "end": dates[-1],
                                   "sample_every": a.sample_every, "tick_size_checked": a.tick_size,
                                   **metrics}
                            results.append(row)
                            fold_rows.append(row)
                opt = {r["d_bps"]: r for r in fold_rows if r["phase"] == "optimization"
                       and r["cost_bps"] == a.selection_cost_bps}
                valid_d = sorted(d for d, r in opt.items() if r["trade_count"] >= a.min_trades
                                 and r["net_expectancy_bps"] is not None and r["net_expectancy_bps"] > 0)
                groups = []
                current = []
                grid = sorted(set(a.d_bps))
                for d in grid:
                    if d in valid_d:
                        current.append(d)
                    elif current:
                        groups.append(current)
                        current = []
                if current:
                    groups.append(current)
                groups = [g for g in groups if len(g) >= 2]
                if groups:
                    chosen_group = max(groups, key=lambda g: (len(g),
                        sum(opt[d]["net_expectancy_bps"] for d in g) / len(g)))
                    chosen = chosen_group[(len(chosen_group) - 1) // 2]
                    validation = next(r for r in fold_rows if r["phase"] == "validation"
                                      and r["d_bps"] == chosen and
                                      r["cost_bps"] == a.selection_cost_bps)
                    selections.append({"symbol": symbol, "fold": fold, "mode": mode,
                                       "selected_d_bps": chosen,
                                       "stable_range_bps": [min(chosen_group), max(chosen_group)],
                                       "optimization_net_expectancy_bps": opt[chosen]["net_expectancy_bps"],
                                       "validation_net_expectancy_bps": validation["net_expectancy_bps"],
                                       "validation_trade_count": validation["trade_count"],
                                       "validation_start": val_days[0], "validation_end": val_days[-1]})
                else:
                    selections.append({"symbol": symbol, "fold": fold, "mode": mode,
                                       "selected_d_bps": None, "reason": "No adjacent positive-D region with enough trades"})
    (a.out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (a.out / "selections.json").write_text(json.dumps(selections, indent=2), encoding="utf-8")
    with (a.out / "results.csv").open("w", newline="", encoding="utf-8") as f:
        keys = ["symbol", "fold", "phase", "start", "end", "mode", "d_bps", "cost_bps",
                "trade_count", "completed_trades", "gross_pnl_per_unit", "net_pnl_per_unit",
                "net_expectancy_bps", "profit_factor_net", "max_drawdown_bps_of_initial_notional",
                "win_rate_net", "overshoot_ratio_completed", "whipsaw_rate_completed",
                "trades_per_hour", "net_pnl_bps_initial_notional_per_hour",
                "average_holding_ms_completed", "break_even_cost_bps_mean_notional"]
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)
    for symbol in a.symbols:
        for mode in modes:
            subset = [r for r in results if r["symbol"] == symbol and r["mode"] == mode
                      and r["fold"] == 0 and r["phase"] == "validation"
                      and r["cost_bps"] == a.selection_cost_bps and r["net_expectancy_bps"] is not None]
            svg_lines(a.out / f"{symbol}_{mode}_validation.svg",
                      [(r["d_bps"], r["net_expectancy_bps"]) for r in subset],
                      f"{symbol} {mode} validation, cost {a.selection_cost_bps:g} bps")
    print(json.dumps({"rows": len(results), "selections": selections, "out": str(a.out)}, indent=2))


if __name__ == "__main__":
    main()
