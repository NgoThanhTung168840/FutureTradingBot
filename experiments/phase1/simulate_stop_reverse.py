"""Transparent toy paths for fixed-distance stop-and-reverse research.

Linear interpolation between quoted anchors is an explicit idealization, not a
reconstruction of exchange ticks or an executable backtest.
"""
from dataclasses import dataclass
import random

P0 = 100.0
Q = 10.0
D = 1.0
C = 0.12  # quote currency per coin, per completed round trip


@dataclass
class Trade:
    side: str
    entry: float
    exit: float
    gross: float
    net: float
    terminal: bool = False


def run(anchors, d=D, c=C):
    side = 0
    entry = extreme = anchors[0]
    trigger = None
    trades = []
    for a, b in zip(anchors, anchors[1:]):
        pos = a
        while True:
            if side == 0:
                target = anchors[0] + d if b > pos else anchors[0] - d
                if (b > pos and pos < target <= b) or (b < pos and b <= target < pos):
                    direction = 1 if b > pos else -1
                    pos = target
                    side = direction
                    entry = extreme = pos
                    trigger = pos - d if side == 1 else pos + d
                    continue
                break
            if side == 1:
                if b >= pos:
                    extreme = max(extreme, b)
                    trigger = extreme - d
                    break
                if b > trigger:
                    break
                pos = trigger
                gross = (pos - entry) * Q
                trades.append(Trade('LONG', entry, pos, gross, gross - c * Q))
                side = -1
                entry = extreme = pos
                trigger = pos + d
                if b == pos:
                    break
                continue
            if b <= pos:
                extreme = min(extreme, b)
                trigger = extreme + d
                break
            if b < trigger:
                break
            pos = trigger
            gross = (entry - pos) * Q
            trades.append(Trade('SHORT', entry, pos, gross, gross - c * Q))
            side = 1
            entry = extreme = pos
            trigger = pos - d
            if b == pos:
                break
    if side:
        exit_price = anchors[-1]
        gross = side * (exit_price - entry) * Q
        trades.append(Trade('LONG' if side == 1 else 'SHORT', entry, exit_price,
                            gross, gross - c * Q, terminal=True))
    return trades


def random_path():
    rng = random.Random(20261204)
    p = P0
    path = [p]
    for _ in range(120):
        p += rng.choice((-0.5, 0.5))
        path.append(p)
    return path


SCENARIOS = {
    '1. Uptrend clean': [100, 101, 103, 105, 104.6, 108, 109, 108],
    '2. Downtrend clean': [100, 99, 97, 95, 95.4, 92, 91, 92],
    '3. Narrow range': [100, 101, 100, 101, 100, 101, 100],
    '4. Wide range': [100, 101, 106, 105, 99, 100, 106, 105],
    '5. Noisy uptrend': [100, 101, 103, 102, 104, 103, 105, 104, 107, 106],
    '6. Volatile no direction': [100, 101, 102, 101, 102, 101, 99, 100, 99, 100, 99],
    '7. Quiet': [100, 100.2, 99.8, 100.3, 99.7, 100.1],
    '8. Random walk': random_path(),
    '9. Spike/gap idealized': [100, 101, 103, 97, 102, 98],
    '10. Regime switching': [100, 101, 105, 104, 105, 104, 105, 104, 99, 100, 100.2],
}


def fmt_trade(t):
    mark = '*' if t.terminal else ''
    return f'{t.side} {t.entry:g}->{t.exit:g}{mark} ({t.gross:+g}/{t.net:+g})'


if __name__ == '__main__':
    print(f'P0={P0:g} Q={Q:g} D={D:g} C={C:g}; * = terminal liquidation; PnL=gross/net')
    for name, path in SCENARIOS.items():
        ts = run(path)
        print(name, '| anchors=', ','.join(f'{p:g}' for p in path) if len(path) < 30 else 'seeded 120-step +/-0.5 walk',
              '| trades=', len(ts), '| gross=', round(sum(t.gross for t in ts), 2),
              '| net=', round(sum(t.net for t in ts), 2))
        print('  ', '; '.join(fmt_trade(t) for t in ts))
    print('D sensitivity on scenarios 3, 4, 5, 8:')
    for d in (0.5, 1, 2, 4):
        print('D=', d, [(key, len(ts := run(SCENARIOS[key], d=d)),
                         round(sum(t.gross for t in ts), 2), round(sum(t.net for t in ts), 2))
                        for key in ('3. Narrow range', '4. Wide range', '5. Noisy uptrend', '8. Random walk')])
