"""Single-pass, multi-D trade-tape engine. The old backtest is the reference."""
from __future__ import annotations

import math

from .backtest import summarize


class _State:
    def __init__(self, d_bps, mode, costs, tick_size):
        if d_bps <= 0 or mode not in ("absolute", "entry_pct"):
            raise ValueError("Invalid D or mode")
        self.d_bps, self.mode, self.costs, self.tick_size = d_bps, mode, costs, tick_size
        self.p0 = self.first_t = self.last_t = None
        self.side = 0
        self.entry = self.extreme = self.entry_t = self.d_current = None
        self.d_abs = None
        self.observations = 0
        self.realized = {cost: 0.0 for cost in costs}
        self.peak = {cost: 0.0 for cost in costs}
        self.drawdown = {cost: 0.0 for cost in costs}
        self.trades = {cost: [] for cost in costs}

    def step(self, price, t):
        if self.p0 is None:
            self.p0, self.first_t = price, t
            self.d_abs = self.p0 * self.d_bps / 10000
            if self.tick_size and self.d_abs < self.tick_size:
                raise ValueError("D below tick size")
        if self.last_t is not None and t < self.last_t:
            raise ValueError("Nonmonotone timestamps")
        self.last_t = t
        self.observations += 1
        if self.side == 0:
            if price >= self.p0 + self.d_abs:
                self.side = 1
            elif price <= self.p0 - self.d_abs:
                self.side = -1
            else:
                return
            self.entry = self.extreme = price
            self.entry_t = t
            self.d_current = self.d_abs if self.mode == "absolute" else self.entry * self.d_bps / 10000
            if self.tick_size and self.d_current < self.tick_size:
                raise ValueError("D below tick size")
        else:
            self.extreme = max(self.extreme, price) if self.side == 1 else min(self.extreme, price)
            trigger = self.extreme - self.d_current if self.side == 1 else self.extreme + self.d_current
            crossed = price <= trigger if self.side == 1 else price >= trigger
            if crossed:
                gross = self.side * (price - self.entry)
                notional = (self.entry + price) / 2
                overshoot = self.side * (self.extreme - self.entry)
                for cost_bps in self.costs:
                    cost = notional * cost_bps / 10000
                    net = gross - cost
                    self.trades[cost_bps].append({
                        "side": self.side, "entry": self.entry, "exit": price,
                        "entry_t": self.entry_t, "exit_t": t, "overshoot": overshoot,
                        "d": self.d_current, "gross": gross, "cost": cost,
                        "net": net, "terminal": False})
                    self.realized[cost_bps] += net
                self.side = -self.side
                self.entry = self.extreme = price
                self.entry_t = t
                self.d_current = self.d_abs if self.mode == "absolute" else self.entry * self.d_bps / 10000
        for cost_bps in self.costs:
            estimated_cost = (self.entry + price) / 2 * cost_bps / 10000
            equity = self.realized[cost_bps] + self.side * (price - self.entry) - estimated_cost
            self.peak[cost_bps] = max(self.peak[cost_bps], equity)
            self.drawdown[cost_bps] = max(self.drawdown[cost_bps], self.peak[cost_bps] - equity)

    def finish(self, last_price):
        if self.p0 is None:
            raise ValueError("Empty input")
        if self.side:
            gross = self.side * (last_price - self.entry)
            notional = (self.entry + last_price) / 2
            overshoot = self.side * (self.extreme - self.entry)
            for cost_bps in self.costs:
                cost = notional * cost_bps / 10000
                self.trades[cost_bps].append({
                    "side": self.side, "entry": self.entry, "exit": last_price,
                    "entry_t": self.entry_t, "exit_t": self.last_t,
                    "overshoot": overshoot, "d": self.d_current, "gross": gross,
                    "cost": cost, "net": gross - cost, "terminal": True})
        return {cost: summarize(self.trades[cost], self.p0, self.first_t, self.last_t,
                                self.drawdown[cost], self.observations, bool(self.side),
                                self.d_bps, self.mode, cost) for cost in self.costs}


def backtest_grid(rows, d_values, modes, costs, tick_size=0.0):
    """Read ``rows`` once; return {(mode, D, cost): metrics}.

    Trading decisions are cost-independent. Every cost still has its own
    realized-equity/high-water path, preserving drawdown and win statistics.
    """
    if tick_size < 0 or any(cost < 0 for cost in costs):
        raise ValueError("Negative tick size or cost")
    if not d_values or not modes or not costs:
        raise ValueError("Empty grid")
    states = {(mode, d): _State(d, mode, tuple(dict.fromkeys(costs)), tick_size)
              for mode in modes for d in d_values}
    last_price = None
    last_t = None
    for row in rows:
        price, t = float(row["price"]), int(row["timestamp_ms"])
        if not math.isfinite(price) or price <= 0:
            raise ValueError("Invalid price")
        if last_t is not None and t < last_t:
            raise ValueError("Nonmonotone timestamps")
        last_price, last_t = price, t
        for state in states.values():
            state.step(price, t)
    if last_price is None:
        raise ValueError("Empty input")
    return {(mode, d, cost): metrics
            for (mode, d), state in states.items()
            for cost, metrics in state.finish(last_price).items()}
