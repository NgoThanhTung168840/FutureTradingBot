"""Offline pipeline regressions; no Binance credentials or network requests."""
import asyncio
import json
import time
from decimal import Decimal
from unittest.mock import patch

from bottrading.art_demo import (DemoQuoteBuffer, PipelineStats, latency_summary,
                                  next_stream_item, process_market_message)
import tests.test_art_demo as demo_tests


def test_demo_quote_coalescing_preserves_count_and_last_quote():
    buffer = DemoQuoteBuffer()
    for i in range(13):
        buffer.add(json.dumps({"e": "bookTicker", "E": 1000 + i, "b": "49", "a": str(50 + i)}))
    batch = buffer.drain()
    assert batch["count"] == 13
    assert batch["first_event_ms"] == 1000
    assert batch["last_event_ms"] == 1012
    assert batch["ask"] == Decimal("62")
    assert buffer.drain() is None


def test_user_priority_and_market_fifo_without_drops():
    async def scenario():
        market, user = asyncio.Queue(), asyncio.Queue()
        for value in ("M1", "M2", "M3"):
            market.put_nowait(value)
        user.put_nowait("U1")
        return [await next_stream_item(user, market) for _ in range(4)]
    assert asyncio.run(scenario()) == ["U1", "M1", "M2", "M3"]


def test_slow_rest_and_sqlite_do_not_drop_market_or_user_events():
    async def scenario():
        market, user = asyncio.Queue(maxsize=100), asyncio.Queue(maxsize=10)
        quotes = DemoQuoteBuffer()
        for i in range(35):
            quotes.add(json.dumps({"e": "bookTicker", "E": i, "b": "49", "a": "50"}))
        for i in range(9):
            market.put_nowait(f"M{i}")
        user.put_nowait("EXECUTION")
        await asyncio.to_thread(time.sleep, .08)  # slow REST/SQLite outside the event loop
        results = [await next_stream_item(user, market) for _ in range(10)]
        return results, quotes.drain()
    results, quote_batch = asyncio.run(scenario())
    assert results == ["EXECUTION"] + [f"M{i}" for i in range(9)]
    assert quote_batch["count"] == 35


def test_market_age_uses_processing_time_not_receive_time():
    fixture = demo_tests.ArtDemoTest("runTest")
    fixture.setUp()
    try:
        engine = fixture.engine("LIVE_SHADOW")
        engine.on_market(Decimal("100"), 1000, 1000)
        engine.start()
        with patch("bottrading.art_demo.now_ms", return_value=7600):
            process_market_message(engine, {"p": "110", "E": 2000}, 2100, 7000, 5500, 7)
        event = engine.journal.last_event("stale_market")
        assert event["total_age_ms"] == 5600
        assert event["exchange_to_receive_ms"] == 100
        assert event["dequeue_to_process_ms"] == 600
        assert engine.state == "HALTED"
    finally:
        fixture.doCleanups()


def test_pipeline_quantiles_and_no_user_loss():
    stats = PipelineStats()
    for i in range(100):
        stats.record("market", i, 2, i // 10)
    stats.record("user", 1, 3, 1)
    result = stats.drain()
    assert result["market"]["queue_wait_ms"]["p95_ms"] == 94
    assert result["market"]["queue_wait_ms"]["p99_ms"] == 98
    assert result["user"]["processing_ms"]["count"] == 1
    assert stats.drain()["market"]["queue_wait_ms"]["count"] == 0
    assert latency_summary([]) == {"count": 0}


def test_observed_rate_burst_model_quote_coalescing_removes_queue_pressure():
    # Stress model: observed peak 13 quotes/s and 3 aggTrades/s for 5 seconds.
    # Slow quote service (355 ms) reflects the smallest recorded slow quote.
    events = sorted([(sec + i / 13, "quote") for sec in range(5) for i in range(13)] +
                    [(sec + i / 3, "market") for sec in range(5) for i in range(3)] +
                    [(2.5, "user")])

    def replay(coalesce):
        available, waits, processed = 0.0, [], {"market": 0, "quote": 0, "user": 0}
        for arrival, source in events:
            if coalesce and source == "quote":
                continue
            wait = max(0.0, available - arrival)
            waits.append(wait * 1000)
            processed[source] += 1
            available = max(available, arrival) + (0.355 if source == "quote" else 0.005)
        return latency_summary(waits), processed

    before, before_count = replay(False)
    after, after_count = replay(True)
    assert before_count == {"market": 15, "quote": 65, "user": 1}
    assert after_count == {"market": 15, "quote": 0, "user": 1}
    assert before["p95_ms"] > 5000
    assert after["p99_ms"] < 100


def test_coalesced_model_with_rest_and_sqlite_pause_stays_below_stale_limit():
    events = sorted([(s + i / 3, "market") for s in range(5) for i in range(3)] + [(2.5, "user")])
    available, waits = 0.0, []
    for arrival, source in events:
        if arrival >= 2.5 and available < 3.7:
            available = 3.7  # 1.2 s REST reconciliation
        if arrival >= 4 and available < 4.35:
            available = 4.35  # 350 ms SQLite stall
        waits.append(max(0, available - arrival) * 1000)
        available = max(available, arrival) + .005
    result = latency_summary(waits)
    assert result["count"] == 16
    assert result["p99_ms"] < 5000
