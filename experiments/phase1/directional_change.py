"""Directional-change research tools. Standard-library only; no trading API.

Input CSV: timestamp,price[,bid,ask]. timestamp is UTC epoch milliseconds.
The fixed absolute D for a file is first_price * d_bps / 10000.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median, stdev


@dataclass
class Event:
    side: int
    entry_t: int
    exit_t: int
    entry: float
    extreme: float
    exit: float
    overshoot: float
    gross: float
    cost: float
    net: float
    terminal: bool = False


def load_csv(path: Path):
    out = []
    with path.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            t = int(row['timestamp'])
            price = float(row['price'])
            if not math.isfinite(price) or price <= 0:
                raise ValueError('Non-positive or non-finite price')
            bid = float(row['bid']) if row.get('bid') else None
            ask = float(row['ask']) if row.get('ask') else None
            if bid is not None and ask is not None and not (0 < bid <= ask):
                raise ValueError('Invalid bid/ask')
            if out and t < out[-1][0]:
                raise ValueError('Input must be timestamp sorted')
            out.append((t, price, bid, ask))
    if len(out) < 2:
        raise ValueError('At least two rows required')
    return out


def extract(rows, d, fee_bps_per_leg=0.0, slip_bps_per_leg=0.0,
            spread_bps_roundtrip=0.0):
    """Discrete ticks. Crossings fill at observed price; no interpolation.

    Gross uses observed reference price. Cost uses each event's entry/exit
    notional for fees, plus optional spread and slippage proxies. If true
    bid/ask fills are modeled elsewhere, set spread proxy to zero.
    """
    p0 = rows[0][1]
    side = 0
    entry = extreme = p0
    entry_t = rows[0][0]
    events = []
    for t, price, _, _ in rows[1:]:
        if side == 0:
            if price >= p0 + d:
                side = 1
            elif price <= p0 - d:
                side = -1
            else:
                continue
            entry = extreme = price
            entry_t = t
            continue
        if side == 1:
            if price > extreme:
                extreme = price
            if price <= extreme - d:
                old_side = side
            else:
                continue
        else:
            if price < extreme:
                extreme = price
            if price >= extreme + d:
                old_side = side
            else:
                continue
        overshoot = old_side * (extreme - entry)
        gross = old_side * (price - entry)
        notional = (entry + price) / 2
        cost = (entry + price) * (fee_bps_per_leg + slip_bps_per_leg) / 10000
        cost += notional * spread_bps_roundtrip / 10000
        events.append(Event(old_side, entry_t, t, entry, extreme, price,
                            overshoot, gross, cost, gross - cost))
        side = -old_side
        entry = extreme = price
        entry_t = t
    terminal = None
    if side:
        t, price, _, _ = rows[-1]
        gross = side * (price - entry)
        cost = (entry + price) * (fee_bps_per_leg + slip_bps_per_leg) / 10000
        cost += (entry + price) / 2 * spread_bps_roundtrip / 10000
        terminal = Event(side, entry_t, t, entry, extreme, price,
                         side * (extreme - entry), gross, cost, gross - cost, True)
    return events, terminal


def percentile(xs, p):
    if not xs:
        return None
    ys = sorted(xs)
    x = (len(ys) - 1) * p
    lo = math.floor(x)
    hi = math.ceil(x)
    return ys[lo] + (ys[hi] - ys[lo]) * (x - lo)


def summarize(events, terminal, d, start_t, end_t):
    # Overshoot stats use completed events only; terminal MTM is counted in PnL.
    all_trades = events + ([terminal] if terminal else [])
    os = [e.overshoot for e in events]
    gross = [e.gross for e in all_trades]
    net = [e.net for e in all_trades]
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    losing_streak = max_streak = 0
    for x in net:
        equity += x
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
        losing_streak = losing_streak + 1 if x < 0 else 0
        max_streak = max(max_streak, losing_streak)
    wins = sum(x > 0 for x in net)
    losses = -sum(x for x in net if x < 0)
    positive = sum(x for x in net if x > 0)
    total_cost = sum(e.cost for e in all_trades)
    return {
        'completed': len(events), 'terminal_open': bool(terminal),
        'count_with_terminal': len(all_trades), 'd': d,
        'mean_overshoot': mean(os) if os else None,
        'median_overshoot': median(os) if os else None,
        'sd_overshoot': stdev(os) if len(os) > 1 else None,
        'overshoot_ratio': mean(os) / d if os else None,
        'p10_overshoot': percentile(os, .10), 'p90_overshoot': percentile(os, .90),
        'p99_overshoot': percentile(os, .99),
        'p_os_gt_d': sum(x > d for x in os) / len(os) if os else None,
        'p_os_gt_d_plus_mean_cost': sum(x > d + total_cost / len(all_trades)
                                         for x in os) / len(os) if os and all_trades else None,
        'gross_pnl': sum(gross), 'net_pnl': sum(net), 'total_cost': total_cost,
        'gross_expectancy': mean(gross) if gross else None,
        'net_expectancy': mean(net) if net else None,
        'win_rate_net': wins / len(net) if net else None,
        'profit_factor_net': positive / losses if losses else None,
        'max_drawdown_realized': max_dd,
        'max_consecutive_losses': max_streak,
        'mean_holding_ms': mean(e.exit_t - e.entry_t for e in events) if events else None,
        'dc_per_day': len(events) * 86400000 / (end_t - start_t) if end_t > start_t else None,
        'break_even_cost_per_trade': sum(gross) / len(all_trades) if all_trades else None,
        'long': side_summary(events, 1, d), 'short': side_summary(events, -1, d),
    }


def side_summary(events, side, d):
    xs = [e.overshoot for e in events if e.side == side]
    return {'n': len(xs), 'mean_overshoot': mean(xs) if xs else None,
            'overshoot_ratio': mean(xs) / d if xs else None,
            'p_os_gt_d': sum(x > d for x in xs) / len(xs) if xs else None}


def draw_svg(path: Path, series, title, xlabel, ylabel):
    w, h, pad = 760, 460, 62
    xvals = [x for x, y in series]
    yvals = [y for x, y in series]
    if not series:
        return
    xmin, xmax = min(xvals), max(xvals)
    ymin, ymax = min(0, min(yvals)), max(yvals)
    if xmax == xmin:
        xmax += 1
    if ymax == ymin:
        ymax += 1
    xx = lambda x: pad + (x - xmin) / (xmax - xmin) * (w - 2 * pad)
    yy = lambda y: h - pad - (y - ymin) / (ymax - ymin) * (h - 2 * pad)
    points = ' '.join(f'{xx(x):.1f},{yy(y):.1f}' for x, y in series)
    zero = yy(0)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<rect width="100%" height="100%" fill="white"/>
<text x="{pad}" y="30" font-size="19" font-family="sans-serif">{title}</text>
<path d="M {pad} {pad} V {h-pad} H {w-pad}" fill="none" stroke="#333"/>
<path d="M {pad} {zero:.1f} H {w-pad}" stroke="#aaa" stroke-dasharray="4,4"/>
<polyline points="{points}" fill="none" stroke="#1565c0" stroke-width="2"/>
<text x="{w/2}" y="{h-14}" text-anchor="middle" font-family="sans-serif">{xlabel}</text>
<text x="20" y="{h/2}" transform="rotate(-90 20 {h/2})" text-anchor="middle" font-family="sans-serif">{ylabel}</text>
<text x="{pad}" y="{h-pad+18}" font-family="sans-serif" font-size="12">{xmin:.3g}</text>
<text x="{w-pad}" y="{h-pad+18}" text-anchor="end" font-family="sans-serif" font-size="12">{xmax:.3g}</text>
<text x="{pad-8}" y="{pad}" text-anchor="end" font-family="sans-serif" font-size="12">{ymax:.3g}</text>
<text x="{pad-8}" y="{h-pad}" text-anchor="end" font-family="sans-serif" font-size="12">{ymin:.3g}</text>
</svg>'''
    path.write_text(svg, encoding='utf-8')


def run_file(args):
    rows = load_csv(Path(args.csv))
    first = rows[0][1]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summaries = []
    all_events = {}
    for d_bps in args.d_bps:
        d = first * d_bps / 10000
        events, terminal = extract(rows, d, args.fee_bps_leg, args.slip_bps_leg,
                                   args.spread_bps_roundtrip)
        s = summarize(events, terminal, d, rows[0][0], rows[-1][0])
        s['d_bps_at_start'] = d_bps
        summaries.append(s)
        all_events[str(d_bps)] = events
    (out / 'summary.json').write_text(json.dumps(summaries, indent=2), encoding='utf-8')
    with (out / 'events.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['d_bps', 'side', 'entry_t', 'exit_t', 'entry', 'extreme',
                         'exit', 'overshoot', 'gross', 'cost', 'net'])
        for d_bps, events in all_events.items():
            for e in events:
                writer.writerow([d_bps, 'LONG' if e.side == 1 else 'SHORT',
                                 e.entry_t, e.exit_t, e.entry, e.extreme,
                                 e.exit, e.overshoot, e.gross, e.cost, e.net])
    draw_svg(out / 'net_expectancy.svg', [(x['d_bps_at_start'], x['net_expectancy'])
                                        for x in summaries if x['net_expectancy'] is not None],
             'Net expectancy by D', 'D (bps at first price)', 'Net per position, quote currency per unit')
    if all_events:
        key = str(args.d_bps[0])
        values = [e.overshoot / (first * args.d_bps[0] / 10000) for e in all_events[key]]
        bins = 30
        cap = max(3.0, percentile(values, .99) or 3.0)
        counts = [0] * bins
        for v in values:
            counts[min(bins - 1, int(min(v, cap) / cap * bins))] += 1
        draw_svg(out / 'overshoot_distribution.svg',
                 [((i + .5) * cap / bins, n / len(values)) for i, n in enumerate(counts)] if values else [],
                 'Overshoot / D distribution (last bin includes tail)',
                 'Overshoot / D', 'Fraction of completed events')
    print(json.dumps({'rows': len(rows), 'first_t': rows[0][0], 'last_t': rows[-1][0],
                      'summaries': summaries}, indent=2))


def monte_carlo(paths=200, steps=10000, step_sd=.1, d=1.0, cost=.12, seed=20261204):
    rng = random.Random(seed)
    ratios = []
    wins = []
    gross_end = []
    net_end = []
    completed_counts = []
    terminal_gross = []
    for j in range(paths):
        price = 100.0
        rows = [(0, price, None, None)]
        for i in range(steps):
            price += rng.gauss(0, step_sd)
            rows.append((i + 1, price, None, None))
        events, terminal = extract(rows, d)
        # Fixed per-position cost in price units; separate from the bps cost API.
        os = [e.overshoot for e in events]
        if os:
            ratios.append(mean(os) / d)
            wins.append(sum(x > d for x in os) / len(os))
        g = sum(e.gross for e in events) + (terminal.gross if terminal else 0)
        n = len(events) + int(terminal is not None)
        gross_end.append(g)
        net_end.append(g - n * cost)
        completed_counts.append(len(events))
        terminal_gross.append(terminal.gross if terminal else 0)
    def ci(xs):
        return [mean(xs) - 1.96 * stdev(xs) / math.sqrt(len(xs)),
                mean(xs) + 1.96 * stdev(xs) / math.sqrt(len(xs))]
    return {'paths': paths, 'steps': steps, 'step_sd': step_sd, 'd': d,
            'cost_per_position': cost, 'seed': seed,
            'mean_overshoot_ratio_path_average': mean(ratios),
            'ci95_overshoot_ratio_path_average': ci(ratios),
            'mean_p_os_gt_d_path_average': mean(wins),
            'ci95_p_os_gt_d_path_average': ci(wins),
            'mean_gross_terminal_included': mean(gross_end),
            'ci95_gross_terminal_included': ci(gross_end),
            'mean_net_terminal_included': mean(net_end),
            'ci95_net_terminal_included': ci(net_end),
            'mean_completed_events': mean(completed_counts),
            'mean_terminal_gross': mean(terminal_gross),
            'theory_ratio': 1.0, 'theory_p_os_gt_d': math.exp(-1)}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('mc')
    m.add_argument('--paths', type=int, default=200)
    m.add_argument('--steps', type=int, default=10000)
    m.add_argument('--step-sd', type=float, default=.1)
    m.add_argument('--d', type=float, default=1.0)
    m.add_argument('--cost', type=float, default=.12)
    m.add_argument('--seed', type=int, default=20261204)
    f = sub.add_parser('file')
    f.add_argument('--csv', required=True)
    f.add_argument('--out', required=True)
    f.add_argument('--d-bps', type=float, nargs='+', required=True)
    f.add_argument('--fee-bps-leg', type=float, default=0)
    f.add_argument('--slip-bps-leg', type=float, default=0)
    f.add_argument('--spread-bps-roundtrip', type=float, default=0)
    sample = sub.add_parser('sample')
    sample.add_argument('--out', required=True)
    sample.add_argument('--steps', type=int, default=100000)
    sample.add_argument('--step-sd', type=float, default=.1)
    sample.add_argument('--seed', type=int, default=20261204)
    a = p.parse_args()
    if a.cmd == 'mc':
        if min(a.paths, a.steps) < 2 or a.d <= 0 or a.step_sd <= 0 or a.cost < 0:
            p.error('Invalid Monte Carlo parameters')
        print(json.dumps(monte_carlo(a.paths, a.steps, a.step_sd, a.d, a.cost, a.seed), indent=2))
    elif a.cmd == 'sample':
        rng = random.Random(a.seed)
        price = 100.0
        with Path(a.out).open('w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['timestamp', 'price'])
            writer.writerow([0, price])
            for i in range(a.steps):
                price += rng.gauss(0, a.step_sd)
                writer.writerow([i + 1, price])
        print(f'Wrote {a.steps + 1} synthetic random-walk rows to {a.out}')
    else:
        if not a.d_bps or min(a.d_bps) <= 0:
            p.error('D values must be positive')
        run_file(a)


if __name__ == '__main__':
    main()
