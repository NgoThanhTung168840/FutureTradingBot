"""Small, reproducible Phase 2.1 sensitivity experiment on existing archives."""
import argparse
import json
from pathlib import Path

from .backtest import backtest, partitions
from .latency import backtest_latency
from .session import SessionSpec, TapeStore, run_policy, summarize_ledger, utc_ms


def run(root, symbol, day, session_start, session_end, d_bps=50, cost_bps=10):
    dates = [day]
    resolution = []
    for stride in (1, 2, 5):
        result = backtest(partitions(root, "aggTrades", symbol, dates, stride),
                          d_bps, "entry_pct", cost_bps)
        resolution.append({"stride": stride, "observations": result["observations"],
                           "completed_trades": result["completed_trades"],
                           "net_expectancy_bps": result["net_expectancy_bps"],
                           "net_pnl_per_unit": result["net_pnl_per_unit"]})
    execution = []
    for latency_ms in (0, 250, 1000, 5000):
        result = backtest_latency(partitions(root, "aggTrades", symbol, dates),
                                  d_bps, "entry_pct", cost_bps, latency_ms)
        execution.append({"execution_latency_ms": latency_ms,
                          "completed_trades": result["completed_trades"],
                          "net_expectancy_bps": result["net_expectancy_bps"],
                          "net_pnl_per_unit": result["net_pnl_per_unit"]})
    store = TapeStore.load(root, "aggTrades", [symbol], dates)
    decision = []
    for minutes in (0, 1, 5, 10):
        spec = SessionSpec(optimization_min=120, validation_min=60,
                           session_min=30, decision_delay_min=minutes,
                           execution_latency_ms=0, step_min=60,
                           d_grid=(d_bps,), cost_bps=cost_bps)
        ledger = run_policy(store, [symbol], utc_ms(session_start),
                            utc_ms(session_end), spec, "fixed", symbol, d_bps)
        decision.append({"decision_delay_min": minutes,
                         **summarize_ledger(ledger)})
    return {"symbol": symbol, "day": day, "d_bps": d_bps,
            "cost_bps": cost_bps, "resolution": resolution,
            "execution_latency": execution, "decision_delay": decision,
            "note": "Execution uses first trade at/after signal+latency, not actual order fill."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data"))
    p.add_argument("--symbol", default="SOLUSDT")
    p.add_argument("--day", default="2026-11-17")
    p.add_argument("--session-start", default="2026-11-17T03:00:00Z")
    p.add_argument("--session-end", default="2026-11-17T07:00:00Z")
    p.add_argument("--d-bps", type=float, default=50)
    p.add_argument("--cost-bps", type=float, default=10)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    output = run(a.root, a.symbol, a.day, a.session_start, a.session_end,
                 a.d_bps, a.cost_bps)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
