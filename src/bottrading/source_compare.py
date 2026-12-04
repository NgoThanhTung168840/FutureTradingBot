"""Compare official trades and aggTrades for one symbol and UTC day."""
import argparse
import csv
import gzip
import json
from decimal import Decimal
from pathlib import Path

from .backtest import partitions
from .grid import backtest_grid


def _rows(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def _missing_ids(rows, first_name, last_name):
    previous_last = None
    gaps = set()
    count = 0
    for row in rows:
        first, last = int(row[first_name]), int(row[last_name])
        count += 1
        if previous_last is not None and first > previous_last + 1:
            gaps.update(range(previous_last + 1, first))
        previous_last = last
    return count, gaps


def compare(agg_root, trades_root, symbol, day, d_bps=50, cost_bps=10):
    agg_path = agg_root / "normalized" / "aggTrades" / symbol / f"{day}.csv.gz"
    trade_path = trades_root / "normalized" / "trades" / symbol / f"{day}.csv.gz"
    agg_count, agg_gaps = _missing_ids(_rows(agg_path), "first_trade_id", "last_trade_id")
    trade_count, trade_gaps = _missing_ids(_rows(trade_path), "event_id", "event_id")
    metrics = {}
    comparison = {}
    d_grid = sorted(set((10, 20, 50, 100, d_bps)))
    for kind, root in (("aggTrades", agg_root), ("trades", trades_root)):
        grid = backtest_grid(partitions(root, kind, symbol, [day]),
                             d_grid, ["entry_pct"], [cost_bps])
        result = grid[("entry_pct", d_bps, cost_bps)]
        metrics[kind] = {key: result[key] for key in (
            "observations", "trade_count", "completed_trades", "net_expectancy_bps",
            "net_pnl_per_unit", "max_drawdown_bps_of_initial_notional")}
        comparison[kind] = {str(d): {key: grid[("entry_pct", d, cost_bps)][key]
                                     for key in ("completed_trades", "net_expectancy_bps",
                                                 "net_pnl_per_unit")}
                            for d in d_grid}
    universe = json.loads((agg_root / "universe_current.json").read_text(encoding="utf-8"))
    metadata = next(s for s in universe["symbols"] if s["symbol"] == symbol)
    tick = Decimal(next(f["tickSize"] for f in metadata["filters"]
                        if f["filterType"] == "PRICE_FILTER"))
    off_tick = 0
    first_price = None
    for row in _rows(agg_path):
        price = Decimal(row["price"])
        if first_price is None:
            first_price = price
        if price % tick:
            off_tick += 1
    return {"symbol": symbol, "day": day, "d_bps": d_bps, "cost_bps": cost_bps,
            "agg_rows": agg_count, "trade_rows": trade_count,
            "agg_gap_ids": len(agg_gaps), "trade_gap_ids": len(trade_gaps),
            "gap_ids_in_both": len(agg_gaps & trade_gaps),
            "agg_gap_ids_with_trade_record": len(agg_gaps - trade_gaps),
            "trade_gap_ids_inside_agg_ranges": len(trade_gaps - agg_gaps),
            "sample_agg_only_gap_ids": sorted(agg_gaps - trade_gaps)[:10],
            "sample_both_gap_ids": sorted(agg_gaps & trade_gaps)[:10],
            "current_tick_size": str(tick),
            "agg_prices_off_current_tick": off_tick,
            "d_at_first_price": str(first_price * Decimal(str(d_bps)) / 10000),
            "d_below_current_tick": first_price * Decimal(str(d_bps)) / 10000 < tick,
            "tick_note": "Current exchangeInfo metadata, not proven point-in-time for the archive day.",
            "metrics": metrics,
            "d_comparison": comparison,
            "note": "An ID gap is an archive-content finding, not proof of missing market events."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agg-root", type=Path, default=Path("data"))
    p.add_argument("--trades-root", type=Path, default=Path("data/verification"))
    p.add_argument("--symbol", required=True)
    p.add_argument("--day", required=True)
    p.add_argument("--d-bps", type=float, default=50)
    p.add_argument("--cost-bps", type=float, default=10)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    result = compare(a.agg_root, a.trades_root, a.symbol, a.day, a.d_bps, a.cost_bps)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
