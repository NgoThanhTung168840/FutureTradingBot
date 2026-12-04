"""Causal minute-scale session research; no orders or live scanner."""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
from array import array
from dataclasses import dataclass
from pathlib import Path

from .backtest import partitions
from .grid import backtest_grid
from .latency import Replay, backtest_latency

MINUTE = 60_000


def utc_ms(value):
    return int(dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


class TapeStore:
    """Compact, sorted prices/timestamps loaded once per symbol for many windows."""
    def __init__(self):
        self.times = {}
        self.prices = {}

    @classmethod
    def load(cls, root, kind, symbols, dates):
        store = cls()
        for symbol in symbols:
            times, prices = array("q"), array("d")
            previous = None
            for row in partitions(root, kind, symbol, dates):
                stamp = int(row["timestamp_ms"])
                if previous is not None and stamp < previous:
                    raise ValueError(f"Nonmonotone time for {symbol}")
                times.append(stamp)
                prices.append(float(row["price"]))
                previous = stamp
            store.times[symbol], store.prices[symbol] = times, prices
        return store

    def rows(self, symbol, start_ms, end_ms):
        """Half-open [start,end); each event is created only when requested."""
        times, prices = self.times[symbol], self.prices[symbol]
        lo, hi = bisect.bisect_left(times, start_ms), bisect.bisect_left(times, end_ms)
        for i in range(lo, hi):
            yield {"timestamp_ms": times[i], "price": prices[i]}

    def first_index(self, symbol, stamp):
        return bisect.bisect_left(self.times[symbol], stamp)

    def range_bps(self, symbol, start_ms, end_ms):
        times, prices = self.times[symbol], self.prices[symbol]
        lo, hi = bisect.bisect_left(times, start_ms), bisect.bisect_left(times, end_ms)
        if lo >= hi:
            return None
        values = prices[lo:hi]
        return (max(values) - min(values)) / values[0] * 10000

    def coverage(self, symbol, start_ms, end_ms, max_gap_ms=300_000):
        """Observable event coverage; a long quiet spell is marked unknown, not filled."""
        times = self.times[symbol]
        lo, hi = bisect.bisect_left(times, start_ms), bisect.bisect_left(times, end_ms)
        if lo == hi:
            return {"complete": False, "reason": "empty_window", "events": 0}
        if times[lo] - start_ms > max_gap_ms:
            return {"complete": False, "reason": "late_first_event", "events": hi-lo}
        if end_ms - times[hi-1] > max_gap_ms:
            return {"complete": False, "reason": "early_last_event", "events": hi-lo}
        for i in range(lo+1, hi):
            if times[i] - times[i-1] > max_gap_ms:
                return {"complete": False, "reason": "internal_event_gap", "events": hi-lo}
        return {"complete": True, "reason": None, "events": hi-lo}


@dataclass(frozen=True)
class SessionSpec:
    optimization_min: int = 120
    validation_min: int = 60
    session_min: int = 30
    decision_delay_min: int = 0
    execution_latency_ms: int = 0
    step_min: int = 30
    d_grid: tuple[float, ...] = (20, 50, 100)
    cost_bps: float = 10.0
    min_completed: int = 30
    min_validation_completed: int = 3
    stop_loss_bps: float | None = None
    extension: str = "none"  # none, pnl, market, both
    max_extensions: int = 0
    market_range_min_bps: float = 50.0
    market_lookback_min: int = 30
    max_event_gap_ms: int = 300_000
    market_min_completed: int = 2
    market_min_overshoot_ratio: float = 1.0
    market_max_whipsaw_rate: float = 0.5

    def __post_init__(self):
        if min(self.optimization_min, self.validation_min, self.session_min,
               self.step_min, self.market_lookback_min) <= 0:
            raise ValueError("Windows and step must be positive")
        if min(self.decision_delay_min, self.execution_latency_ms,
               self.min_completed, self.min_validation_completed,
               self.max_extensions, self.cost_bps) < 0:
            raise ValueError("Negative session parameter")
        if self.extension not in ("none", "pnl", "market", "both"):
            raise ValueError("Invalid extension rule")
        if not self.d_grid or any(d <= 0 for d in self.d_grid):
            raise ValueError("Invalid D grid")
        if self.stop_loss_bps is not None and self.stop_loss_bps <= 0:
            raise ValueError("Stop loss must be positive")
        if self.max_event_gap_ms <= 0:
            raise ValueError("max_event_gap_ms must be positive")
        if self.market_min_completed < 1 or self.market_min_overshoot_ratio < 0 or not 0 <= self.market_max_whipsaw_rate <= 1:
            raise ValueError("Invalid market structure thresholds")


def stable_d(opt_metrics, d_grid, min_completed):
    """Choose middle D in the longest adjacent positive region, or abstain."""
    group = stable_region(opt_metrics, d_grid, min_completed)
    return group[(len(group) - 1) // 2] if group else None


def stable_region(opt_metrics, d_grid, min_completed):
    """Return the predeclared adjacent D region; no isolated winner."""
    ordered = sorted(set(d_grid))
    groups, current = [], []
    for d in ordered:
        result = opt_metrics[d]
        if result["completed_trades"] >= min_completed and (result["net_expectancy_bps"] or 0) > 0:
            current.append(d)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    groups = [g for g in groups if len(g) >= 2]
    if not groups:
        return []
    return max(groups, key=lambda g: (len(g),
        sum(opt_metrics[d]["net_expectancy_bps"] for d in g) / len(g)))


def build_prior(store, symbols, start_ms, end_ms, d_grid, cost_bps, min_completed):
    """Fit regions only on [start,end), for future decisions after end."""
    if end_ms <= start_ms:
        raise ValueError("Invalid prior training interval")
    regions = {}
    for symbol in symbols:
        try:
            grid = backtest_grid(store.rows(symbol, start_ms, end_ms),
                                 d_grid, ["entry_pct"], [cost_bps])
        except ValueError as exc:
            if str(exc) == "Empty input":
                continue
            raise
        opt = {d: grid[("entry_pct", d, cost_bps)] for d in d_grid}
        region = stable_region(opt, d_grid, min_completed)
        if region:
            regions[symbol] = region
    return {"trained_from_ms": start_ms, "trained_until_ms": end_ms,
            "regions_bps": regions, "cost_bps": cost_bps,
            "min_completed": min_completed,
            "note": "Training interval ends before all evaluation decisions."}


def select_candidate(store, symbols, decision_ms, spec, policy="short", prior=None):
    """All selection inputs end strictly before decision_ms."""
    opt_start = decision_ms - (spec.optimization_min + spec.validation_min) * MINUTE
    val_start = decision_ms - spec.validation_min * MINUTE
    if policy == "prior":
        if prior is None or prior["trained_until_ms"] > opt_start:
            raise ValueError("Historical prior missing or trained after optimization start")
    candidates = []
    for symbol in symbols:
        if not store.coverage(symbol, opt_start, val_start, spec.max_event_gap_ms)["complete"]:
            continue
        if not store.coverage(symbol, val_start, decision_ms, spec.max_event_gap_ms)["complete"]:
            continue
        if policy == "short":
            try:
                grid = _window_grid(store, symbol, opt_start, val_start,
                                    spec.d_grid, spec)
            except ValueError as exc:
                if str(exc) == "Empty input":
                    continue
                raise
            opt = {d: grid[("entry_pct", d, spec.cost_bps)] for d in spec.d_grid}
            chosen = stable_d(opt, spec.d_grid, spec.min_completed)
        elif policy == "prior":
            allowed = prior["regions_bps"].get(symbol, [])
            if not allowed:
                continue
            observed_range = store.range_bps(symbol, opt_start, val_start)
            if observed_range is None:
                continue
            coefficient = prior.get("k_by_symbol", {}).get(symbol)
            if coefficient is None:
                raise ValueError("Prior lacks training-calibrated volatility coefficient")
            target = observed_range * coefficient
            chosen = min(allowed, key=lambda d: (abs(d - target), d))
            opt = None
        else:
            raise ValueError("Unknown selection policy")
        if chosen is None:
            continue
        try:
            validation = _window_grid(store, symbol, val_start, decision_ms,
                                      [chosen], spec)[
                                           ("entry_pct", chosen, spec.cost_bps)]
        except ValueError as exc:
            if str(exc) == "Empty input":
                continue
            raise
        lower_bound = validation["net_expectancy_lower_bound_1se_bps"]
        if validation["completed_trades"] < spec.min_validation_completed or lower_bound is None or lower_bound <= 0:
            continue
        candidates.append({"symbol": symbol, "d_bps": chosen,
                           "validation_net_expectancy_bps": validation["net_expectancy_bps"],
                           "validation_lower_bound_1se_bps": lower_bound,
                           "validation_completed": validation["completed_trades"],
                           "optimization_start_ms": opt_start,
                           "validation_start_ms": val_start,
                           "decision_ms": decision_ms})
    candidates.sort(key=lambda x: (-x["validation_lower_bound_1se_bps"],
                                   -x["validation_completed"], x["symbol"]))
    return candidates


def _window_grid(store, symbol, start_ms, end_ms, d_values, spec):
    if spec.execution_latency_ms == 0:
        return backtest_grid(store.rows(symbol, start_ms, end_ms),
                             d_values, ["entry_pct"], [spec.cost_bps])
    return {("entry_pct", d, spec.cost_bps): backtest_latency(
                store.rows(symbol, start_ms, end_ms), d, "entry_pct",
                spec.cost_bps, spec.execution_latency_ms) for d in d_values}


def _extend(replay, store, symbol, boundary, spec):
    positive = replay.equity > 0
    current_range = store.range_bps(symbol, boundary - spec.market_lookback_min * MINUTE, boundary)
    recent = [trade for trade in replay.trades
              if not trade["terminal"] and
              boundary - spec.market_lookback_min * MINUTE <= trade["exit_t"] < boundary]
    structure = (len(recent) >= spec.market_min_completed and
                 sum(trade["overshoot"] / trade["d"] for trade in recent) / len(recent)
                 >= spec.market_min_overshoot_ratio and
                 sum(trade["overshoot"] <= trade["d"] for trade in recent) / len(recent)
                 <= spec.market_max_whipsaw_rate)
    market = current_range is not None and current_range >= spec.market_range_min_bps and structure
    return {"none": False, "pnl": positive, "market": market,
            "both": positive and market}[spec.extension]


def simulate_session(store, symbol, d_bps, decision_ms, spec, evaluation_end_ms):
    activation = decision_ms + spec.decision_delay_min * MINUTE
    boundary = activation + spec.session_min * MINUTE
    if boundary > evaluation_end_ms:
        raise ValueError("Session extends beyond evaluation interval")
    replay = Replay(d_bps, spec.cost_bps, "entry_pct", spec.execution_latency_ms)
    extensions = 0
    stop_pending = False
    exit_reason = None
    times, prices = store.times[symbol], store.prices[symbol]
    first = store.first_index(symbol, activation)
    last = store.first_index(symbol, evaluation_end_ms)
    for i in range(first, last):
        t, price = times[i], prices[i]
        if not stop_pending and t >= boundary:
            if extensions < spec.max_extensions and boundary + spec.session_min * MINUTE <= evaluation_end_ms and _extend(replay, store, symbol, boundary, spec):
                extensions += 1
                boundary += spec.session_min * MINUTE
            else:
                if replay.p0 is None:
                    return {"status": "no_trade", "reason": "no_market_event", "decision_ms": decision_ms,
                            "activation_ms": activation, "symbol": symbol, "d_bps": d_bps}
                metrics = replay.finish(price, t, "session_end")
                exit_reason = "session_end"
                break
        status = replay.step(price, t)
        if status == "stopped":
            metrics = replay.finish(reason="stop_loss")
            exit_reason = "stop_loss"
            break
        if spec.stop_loss_bps is not None and not stop_pending and replay.p0 is not None:
            if replay.equity <= -replay.p0 * spec.stop_loss_bps / 10000:
                status = replay.schedule_stop(t)
                stop_pending = True
                if status == "stopped":
                    metrics = replay.finish(reason="stop_loss")
                    exit_reason = "stop_loss"
                    break
    else:
        open_position = bool(replay.side)
        return {"status": "unclosed" if open_position else "no_trade",
                "position_open": open_position,
                "last_observed_ms": replay.last_t,
                "provisional_mark_pnl_per_unit": replay.equity if open_position else None,
                "reason": "no_trade_at_or_after_boundary_or_stop_due",
                "decision_ms": decision_ms, "activation_ms": activation,
                "symbol": symbol, "d_bps": d_bps}
    coverage = store.coverage(symbol, activation, min(boundary, evaluation_end_ms),
                              spec.max_event_gap_ms)
    return {"status": ("traded" if metrics["trade_count"] else "no_trade")
            if coverage["complete"] else "data_incomplete",
            "coverage": coverage,
            "reason": exit_reason, "symbol": symbol, "d_bps": d_bps,
            "decision_ms": decision_ms, "activation_ms": activation,
            "first_eligible_trade_ms": times[first] if first < last else None,
            "exit_ms": replay.last_t, "extensions": extensions,
            "session_net_pnl_per_unit": metrics["net_pnl_per_unit"],
            "session_return_bps": metrics["net_pnl_per_unit"] / replay.p0 * 10000,
            "session_max_drawdown_bps": metrics["max_drawdown_bps_of_initial_notional"],
            "trade_count": metrics["trade_count"], "completed_trades": metrics["completed_trades"],
            "terminal_reason": replay.trades[-1]["reason"] if replay.trades and replay.trades[-1]["terminal"] else None,
            "trades": replay.trades, "signals": replay.signals}


def run_policy(store, symbols, start_ms, end_ms, spec, policy="short",
               fixed_symbol=None, fixed_d_bps=None, prior=None, coin_selection=True):
    """Decision ledger, including no-candidate and occupied opportunities."""
    if not coin_selection and fixed_symbol not in symbols:
        raise ValueError("Single-coin policy requires fixed_symbol in universe")
    ledger = []
    occupied_until = -1
    unresolved = False
    for decision in range(start_ms, end_ms, spec.step_min * MINUTE):
        if decision + (spec.decision_delay_min + spec.session_min) * MINUTE > end_ms:
            break
        if decision < occupied_until:
            ledger.append({"status": "blocked_unclosed" if unresolved else "no_trade",
                           "reason": "unclosed_position" if unresolved else "active_session",
                           "decision_ms": decision})
            continue
        if policy == "fixed":
            if fixed_symbol is None or fixed_d_bps is None:
                raise ValueError("Fixed profile required")
            candidates = [{"symbol": fixed_symbol, "d_bps": fixed_d_bps, "decision_ms": decision}]
        else:
            scope = symbols if coin_selection else [fixed_symbol]
            candidates = select_candidate(store, scope, decision, spec, policy, prior)
        if not candidates:
            ledger.append({"status": "no_candidate", "decision_ms": decision, "policy": policy})
            continue
        profile = candidates[0]
        session = simulate_session(store, profile["symbol"], profile["d_bps"],
                                   decision, spec, end_ms)
        session.update({"policy": policy, "top_candidates": candidates[:3]})
        ledger.append(session)
        if session.get("exit_ms") is not None:
            occupied_until = session["exit_ms"]
        elif session["status"] == "unclosed":
            occupied_until = end_ms
            unresolved = True
    return ledger


def summarize_ledger(ledger):
    traded = [x for x in ledger if x["status"] == "traded"]
    opportunities = len(ledger)
    returns = [x["session_return_bps"] for x in traded]
    unclosed = sum(x["status"] == "unclosed" for x in ledger)
    return {"decision_count": opportunities, "traded_sessions": len(traded),
            "no_candidate_count": sum(x["status"] == "no_candidate" for x in ledger),
            "unclosed_sessions": unclosed,
            "blocked_by_unclosed": sum(x["status"] == "blocked_unclosed" for x in ledger),
            "data_incomplete_sessions": sum(x["status"] == "data_incomplete" for x in ledger),
            "no_trade_rate": 1 - len(traded) / opportunities if opportunities else None,
            "profitable_session_rate": sum(x > 0 for x in returns) / len(returns) if returns else None,
            "average_session_return_bps": sum(returns) / len(returns) if returns else None,
            "closed_sessions_return_bps": sum(returns),
            "total_return_bps_equal_notional_no_compounding": None if unclosed else sum(returns),
            "mean_return_bps_per_decision_including_cash":
                None if unclosed or not opportunities else sum(returns) / opportunities,
            "worst_session_return_bps": min(returns) if returns else None,
            "max_session_drawdown_bps": max((x["session_max_drawdown_bps"] for x in traded), default=None)}


def benchmark_abcd(store, symbols, start_ms, end_ms, spec, fixed_symbol, fixed_d_bps):
    """Compare A continuous, B fixed sessions, C rolling D, D coin+D on one clock."""
    if fixed_symbol not in symbols:
        raise ValueError("Fixed symbol must be in universe")
    continuous_rows = store.rows(fixed_symbol,
                                 start_ms + spec.decision_delay_min * MINUTE, end_ms)
    continuous = backtest_latency(continuous_rows, fixed_d_bps, "entry_pct",
                                  spec.cost_bps, spec.execution_latency_ms)
    a = {"policy": "A_continuous_fixed", "symbol": fixed_symbol,
         "d_bps": fixed_d_bps,
         "total_return_bps_equal_notional_no_compounding":
             continuous["net_pnl_per_unit"] / next(store.rows(
                 fixed_symbol, start_ms + spec.decision_delay_min * MINUTE, end_ms))["price"] * 10000,
         "max_drawdown_bps": continuous["max_drawdown_bps_of_initial_notional"],
         "trade_count": continuous["trade_count"]}
    policies = {"B_fixed_sessions": ("fixed", False),
                "C_rolling_d_one_coin": ("short", False),
                "D_coin_and_d": ("short", True)}
    ledger = {}
    summary = {"A_continuous_fixed": a}
    for name, (policy, coin_selection) in policies.items():
        rows = run_policy(store, symbols, start_ms, end_ms, spec, policy,
                          fixed_symbol, fixed_d_bps, coin_selection=coin_selection)
        ledger[name] = rows
        summary[name] = summarize_ledger(rows)
    return {"summary": summary, "ledger": ledger,
            "scope": "Equal decision clock and notional; tape reference, no funding/BBO."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data"))
    p.add_argument("--kind", choices=["trades", "aggTrades"], default="aggTrades")
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--dates", nargs="+", required=True)
    p.add_argument("--start", required=True, help="UTC ISO decision start")
    p.add_argument("--end", required=True, help="UTC ISO evaluation end")
    p.add_argument("--policy", choices=["fixed", "short", "prior"], default="short")
    p.add_argument("--fixed-symbol")
    p.add_argument("--fixed-d-bps", type=float)
    p.add_argument("--no-coin-selection", action="store_true")
    p.add_argument("--prior", type=Path)
    p.add_argument("--build-prior", action="store_true",
                   help="Fit prior regions on [start,end) only and write --out")
    p.add_argument("--benchmark-abcd", action="store_true")
    p.add_argument("--optimization-min", type=int, default=120)
    p.add_argument("--validation-min", type=int, default=60)
    p.add_argument("--session-min", type=int, choices=[30, 60], default=30)
    p.add_argument("--decision-delay-min", type=int, choices=[0, 1, 5, 10], default=0)
    p.add_argument("--execution-latency-ms", type=int, default=0)
    p.add_argument("--step-min", type=int, default=30)
    p.add_argument("--d-bps", nargs="+", type=float, default=[20, 50, 100])
    p.add_argument("--cost-bps", type=float, default=10)
    p.add_argument("--min-completed", type=int, default=30)
    p.add_argument("--min-validation-completed", type=int, default=3)
    p.add_argument("--stop-loss-bps", type=float)
    p.add_argument("--extension", choices=["none", "pnl", "market", "both"], default="none")
    p.add_argument("--max-extensions", type=int, default=0)
    p.add_argument("--market-range-min-bps", type=float, default=50)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    spec = SessionSpec(a.optimization_min, a.validation_min, a.session_min,
                       a.decision_delay_min, a.execution_latency_ms, a.step_min,
                       tuple(a.d_bps), a.cost_bps, a.min_completed,
                       a.min_validation_completed,
                       a.stop_loss_bps, a.extension, a.max_extensions,
                       a.market_range_min_bps)
    store = TapeStore.load(a.root, a.kind, a.symbols, a.dates)
    prior = json.loads(a.prior.read_text(encoding="utf-8")) if a.prior else None
    if a.build_prior:
        output = build_prior(store, a.symbols, utc_ms(a.start), utc_ms(a.end),
                             spec.d_grid, spec.cost_bps, spec.min_completed)
    elif a.benchmark_abcd:
        if not a.fixed_symbol or a.fixed_d_bps is None:
            p.error("--benchmark-abcd requires --fixed-symbol and --fixed-d-bps")
        output = benchmark_abcd(store, a.symbols, utc_ms(a.start), utc_ms(a.end),
                                spec, a.fixed_symbol, a.fixed_d_bps)
    else:
        ledger = run_policy(store, a.symbols, utc_ms(a.start), utc_ms(a.end), spec,
                            a.policy, a.fixed_symbol, a.fixed_d_bps, prior,
                            not a.no_coin_selection)
        output = {"summary": summarize_ledger(ledger), "ledger": ledger}
    output["spec"] = vars(a) | {"root": str(a.root), "out": str(a.out),
                                "prior": str(a.prior) if a.prior else None}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output.get("summary", output), indent=2))


if __name__ == "__main__":
    main()
