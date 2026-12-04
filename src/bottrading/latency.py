"""Trade-price reference replay with explicit signal-to-fill latency.

This is not a model of order book execution. A signal is filled at the first
observed trade at or after its due time; spread/depth remain unavailable.
"""
from .backtest import summarize


class Replay:
    def __init__(self, d_bps, cost_bps, mode="entry_pct", latency_ms=0):
        if d_bps <= 0 or cost_bps < 0 or latency_ms < 0 or mode not in ("entry_pct", "absolute"):
            raise ValueError("Invalid replay parameters")
        self.d_bps, self.cost_bps, self.mode, self.latency_ms = d_bps, cost_bps, mode, latency_ms
        self.p0 = self.first_t = self.last_t = self.last_price = None
        self.d_abs = self.d_current = None
        self.side = 0
        self.entry = self.extreme = self.entry_t = None
        self.pending = None
        self.trades = []
        self.signals = []
        self.realized = self.peak = self.drawdown = self.equity = 0.0
        self.observations = 0

    def _open(self, price, t, side):
        self.side = side
        self.entry = self.extreme = price
        self.entry_t = t
        self.d_current = self.d_abs if self.mode == "absolute" else price * self.d_bps / 10000

    def _close(self, price, t, terminal, reason):
        gross = self.side * (price - self.entry)
        cost = (self.entry + price) / 2 * self.cost_bps / 10000
        trade = {"side": self.side, "entry": self.entry, "exit": price,
                 "entry_t": self.entry_t, "exit_t": t,
                 "overshoot": self.side * (self.extreme - self.entry),
                 "d": self.d_current, "gross": gross, "cost": cost,
                 "net": gross - cost, "terminal": terminal, "reason": reason}
        self.trades.append(trade)
        self.realized += trade["net"]

    def _fill_pending(self, price, t):
        kind, due, new_side = self.pending
        self.pending = None
        if kind == "entry":
            self._open(price, t, new_side)
        elif kind == "reverse":
            self._close(price, t, False, "reverse")
            self._open(price, t, new_side)
        elif kind == "stop":
            if self.side:
                self._close(price, t, True, "stop_loss")
            self.side = 0
            return "stopped"
        return None

    def step(self, price, t):
        price, t = float(price), int(t)
        if self.last_t is not None and t < self.last_t:
            raise ValueError("Nonmonotone timestamps")
        if self.p0 is None:
            self.p0, self.first_t = price, t
            self.d_abs = price * self.d_bps / 10000
        self.last_price, self.last_t = price, t
        self.observations += 1
        if self.pending is not None:
            if t >= self.pending[1]:
                status = self._fill_pending(price, t)
                if status == "stopped":
                    self._mark(price)
                    return status
        elif self.side == 0:
            new_side = 1 if price >= self.p0 + self.d_abs else -1 if price <= self.p0 - self.d_abs else 0
            if new_side:
                self.signals.append({"kind": "entry", "signal_t": t, "due_t": t + self.latency_ms})
                self.pending = ("entry", t + self.latency_ms, new_side)
                if self.latency_ms == 0:
                    self._fill_pending(price, t)
        else:
            self.extreme = max(self.extreme, price) if self.side == 1 else min(self.extreme, price)
            trigger = self.extreme - self.d_current if self.side == 1 else self.extreme + self.d_current
            crossed = price <= trigger if self.side == 1 else price >= trigger
            if crossed:
                self.signals.append({"kind": "reverse", "signal_t": t, "due_t": t + self.latency_ms})
                self.pending = ("reverse", t + self.latency_ms, -self.side)
                if self.latency_ms == 0:
                    self._fill_pending(price, t)
        self._mark(price)
        return None

    def _mark(self, price):
        estimated_cost = (self.entry + price) / 2 * self.cost_bps / 10000 if self.side else 0.0
        self.equity = self.realized + (self.side * (price - self.entry) if self.side else 0.0) - estimated_cost
        self.peak = max(self.peak, self.equity)
        self.drawdown = max(self.drawdown, self.peak - self.equity)

    def schedule_stop(self, t):
        if self.side and (self.pending is None or self.pending[0] != "stop"):
            self.signals.append({"kind": "stop", "signal_t": t, "due_t": t + self.latency_ms})
            self.pending = ("stop", t + self.latency_ms, 0)
            if self.latency_ms == 0:
                self._fill_pending(self.last_price, t)
                self._mark(self.last_price)
                return "stopped"
        return None

    def finish(self, price=None, t=None, reason="session_end"):
        if self.p0 is None:
            raise ValueError("Empty input")
        price = self.last_price if price is None else float(price)
        t = self.last_t if t is None else int(t)
        if self.side:
            self._close(price, t, True, reason)
        self.pending = None
        self.side = 0
        self.last_price, self.last_t = price, t
        self._mark(price)
        metrics = summarize(self.trades, self.p0, self.first_t, self.last_t,
                            self.drawdown, self.observations,
                            any(trade["terminal"] for trade in self.trades),
                            self.d_bps, self.mode, self.cost_bps)
        return metrics


def backtest_latency(rows, d_bps, mode, cost_bps, latency_ms=0, return_trades=False):
    replay = Replay(d_bps, cost_bps, mode, latency_ms)
    for row in rows:
        replay.step(row["price"], row["timestamp_ms"])
    metrics = replay.finish()
    return (metrics, replay.trades, replay.signals) if return_trades else metrics


def latency_grid(rows, d_values, costs, latencies, mode="entry_pct"):
    """Evaluate all execution-delay and cost scenarios in one tape traversal."""
    states = {(d, cost, latency): Replay(d, cost, mode, latency)
              for d in d_values for cost in costs for latency in latencies}
    seen = False
    for row in rows:
        seen = True
        price, stamp = row["price"], row["timestamp_ms"]
        for state in states.values():
            state.step(price, stamp)
    if not seen:
        raise ValueError("Empty input")
    return {key: state.finish() for key, state in states.items()}
