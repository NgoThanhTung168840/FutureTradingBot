"""Offline event-loop and telemetry stress probe; no Binance connections or orders."""
from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
import json
from pathlib import Path
import statistics
import tempfile
import time

from .art_demo import Engine, Journal, Settings, now_ms


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]


async def run_case(rate: int, seconds: float, queue_size: int, root: Path) -> dict:
    journal = Journal(str(root / f"art_{rate}.sqlite3"))
    cfg = Settings("LIVE_SHADOW", "FIGHTUSDT", Decimal("50"), Decimal("10"), 20,
                   Decimal("2"), db_path=str(root / f"art_{rate}.sqlite3"))
    engine = Engine(cfg, journal)
    engine.initialize()
    inbox: asyncio.Queue = asyncio.Queue(maxsize=queue_size)
    count = max(1, int(rate * seconds))
    dropped = 0
    max_backlog = 0
    latencies = []
    start = time.perf_counter()
    cpu_start = time.process_time()

    async def producer():
        nonlocal dropped, max_backlog
        for i in range(count):
            due = start + i / rate
            await asyncio.sleep(max(0, due - time.perf_counter()))
            created = time.perf_counter()
            stamp = now_ms()
            try:
                inbox.put_nowait((created, stamp, Decimal("0.002900") if i % 2 else Decimal("0.002901")))
                max_backlog = max(max_backlog, inbox.qsize())
            except asyncio.QueueFull:
                dropped += 1
        await inbox.put(None)

    async def consumer():
        while True:
            item = await inbox.get()
            if item is None:
                return
            created, stamp, price = item
            await asyncio.to_thread(engine.on_market, price, stamp, stamp)
            latencies.append((time.perf_counter() - created) * 1000)

    await asyncio.gather(producer(), consumer())
    journal.flush_telemetry()
    persisted = journal.db.execute("SELECT coalesce(sum(count),0) FROM telemetry WHERE source='market'").fetchone()[0]
    durable_raw = journal.db.execute("SELECT count(*) FROM events WHERE kind='market'").fetchone()[0]
    elapsed = time.perf_counter() - start
    result = {"rate_per_second": rate, "duration_target_s": seconds, "generated": count,
              "processed": len(latencies), "telemetry_count": persisted, "durable_raw_market_rows": durable_raw,
              "dropped": dropped, "max_queue_backlog": max_backlog,
              "elapsed_s": round(elapsed, 3), "cpu_s": round(time.process_time() - cpu_start, 3),
              "event_to_decision_ms": {"p50": round(statistics.median(latencies), 3),
                                       "p95": round(percentile(latencies, .95), 3),
                                       "p99": round(percentile(latencies, .99), 3),
                                       "max": round(max(latencies), 3)}}
    journal.db.close()
    return result


def compare_persistence(root: Path, count=2000) -> dict:
    """Same Strategy.observe calls; compare prior per-event commits with summaries."""
    output = {}
    for mode in ("prior_per_event", "batched_telemetry"):
        path = root / f"{mode}.sqlite3"
        cfg = Settings("LIVE_SHADOW", "FIGHTUSDT", Decimal("50"), Decimal("10"), 20,
                       Decimal("2"), db_path=str(path))
        journal = Journal(str(path))
        engine = Engine(cfg, journal)
        engine.initialize()
        t0 = time.perf_counter()
        stamp = now_ms()
        for i in range(count):
            price = Decimal("0.002900") if i % 2 else Decimal("0.002901")
            if mode == "prior_per_event":
                engine.strategy.observe(price)
                journal.event("market", price=price, event_ms=stamp + i)
                journal.set("strategy", {"side": engine.strategy.side})
            else:
                engine.on_market(price, stamp + i, stamp + i)
        journal.flush_telemetry()
        output[mode] = {"events": count, "wall_s": round(time.perf_counter() - t0, 3),
                        "raw_market_rows": journal.db.execute("SELECT count(*) FROM events WHERE kind='market'").fetchone()[0],
                        "telemetry_rows": journal.db.execute("SELECT count(*) FROM telemetry").fetchone()[0]}
        journal.db.close()
    output["speedup_wall_ratio"] = round(output["prior_per_event"]["wall_s"] / max(output["batched_telemetry"]["wall_s"], .001), 2)
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--rates", type=int, nargs="+", default=[68, 680])
    parser.add_argument("--queue-size", type=int, default=10000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    Path(".tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=".tmp") as directory:
        cases = [asyncio.run(run_case(rate, args.seconds, args.queue_size, Path(directory))) for rate in args.rates]
        persistence = compare_persistence(Path(directory))
    result = {"source_density": "FIGHTUSDT 35,111,990 aggTrades / 144h = 67.73 events/s average",
              "scope": "offline synthetic replay; strategy processes every event; no network/fills",
              "cases": cases, "persistence_comparison": persistence}
    output = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
