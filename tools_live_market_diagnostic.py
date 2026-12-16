"""Read-only HEIUSDT diagnostic. No authenticated client or order-capable path."""
import asyncio, json, sqlite3, sys, time
from decimal import Decimal
from pathlib import Path
import urllib.parse, urllib.request
import websockets

from bottrading.art_demo import Engine, Journal, Settings, entry_market_quality_reasons

REST = "https://demo-fapi.binance.com"
WS = "wss://demo-fstream.binance.com"
SYMBOL = "HEIUSDT"
OUT = Path("data/art_demo/live_diag_hei_postfix_001.sqlite3")
TICKS = Decimal("0.0001")

def now_ms(): return int(time.time() * 1000)

def depth():
    url = REST + "/fapi/v1/depth?" + urllib.parse.urlencode({"symbol": SYMBOL, "limit": 100})
    with urllib.request.urlopen(url, timeout=8) as r: return json.loads(r.read())

def init_db():
    c=sqlite3.connect(OUT); c.execute("create table if not exists candidates(ts_ms integer, side text, price text, price_present integer, bid_present integer, ask_present integer, quote_receive_age_ms integer, quote_event_age_ms integer, quote_revision integer, worker_delay_ms integer, snapshot_ms integer, reasons text, depth_attempted integer, depth_pass integer, full_pass integer)"); c.commit(); return c

def process_aggtrade(engine, msg, received_ms, counters):
    """Diagnostic market path: parse, validate, then invoke Engine.on_market."""
    counters["market_received"] += 1
    if not isinstance(msg, dict) or msg.get("e") != "aggTrade":
        counters["market_rejected"] += 1
        return None
    try:
        price, event_ms = Decimal(msg["p"]), int(msg["E"])
        if price <= 0:
            raise ValueError("non-positive price")
    except (KeyError, TypeError, ValueError):
        counters["market_rejected"] += 1
        return None
    counters["market_parsed"] += 1
    counters["strategy_observe"] += 1
    engine.on_market(price, event_ms, received_ms, processed_ms=received_ms)
    counters["market_processed"] += 1
    if engine.shadow_pending and engine.shadow_pending[0] in {"LONG", "SHORT"}:
        signal = engine.shadow_pending[0]
        engine.shadow_pending = None
        counters["candidates"] += 1
        return signal
    return None

async def run(seconds=300):
    c=init_db(); counters={"market_received":0,"market_parsed":0,"market_processed":0,"market_rejected":0,"strategy_observe":0,"quote_received":0,"quote_processed":0,"candidates":0}
    cfg=Settings("LIVE_SHADOW", SYMBOL, Decimal("6"), Decimal("1"), 2, Decimal("0.10"),
                 entry_max_spread_ticks=Decimal("2"), entry_min_depth_coverage=Decimal("1"),
                 entry_max_estimated_impact_bps=Decimal("20"), entry_quote_max_age_ms=2000,
                 db_path="data/art_demo/live_diag_hei_postfix_engine.sqlite3")
    engine=Engine(cfg, Journal(cfg.db_path), None); engine.initialize()
    # Diagnostic-only in-memory eligibility; LIVE_SHADOW has no client and
    # cannot dispatch orders. No persisted trading authorization is created.
    engine.operator_armed = True; engine.new_entries = True; engine.exchange_verified = True
    revision=0; candidates=0; started=time.monotonic()
    async def consume(url, kind):
        nonlocal revision,candidates
        async with websockets.connect(url, ping_interval=20) as ws:
            async for raw in ws:
                if time.monotonic()-started >= seconds: break
                msg=json.loads(raw); recv=now_ms()
                if kind=="q":
                    counters["quote_received"] += 1
                    engine.on_quote(Decimal(msg["b"]), Decimal(msg["a"]), int(msg["E"]), recv); counters["quote_processed"] += 1; revision+=1; continue
                signal=process_aggtrade(engine, msg, recv, counters)
                if signal not in {"LONG","SHORT"}: continue
                candidates+=1; snap=now_ms(); price=Decimal(msg["p"]); event=int(msg["E"])
                with engine._entry_guard_lock:
                    bid, ask, qevent, qrecv = engine.quote_bid, engine.quote_ask, engine.quote_event_ms, engine.quote_received_ms
                age_e=(snap-qevent) if qevent else None; age_r=(snap-qrecv) if qrecv else None
                reasons=[]; attempted=0; full=0; dpass=0
                if bid is None or ask is None or s.flat_anchor is None:
                    reasons=["QUOTE_MISSING" if bid is None or ask is None else "PRICE_ANCHOR_MISSING"]
                else:
                    try:
                        qty=Decimal("6")/price; d=await asyncio.to_thread(depth); attempted=1
                        reasons=entry_market_quality_reasons(bid=bid,ask=ask,quote_age_ms=age_e,tick_size=TICKS,side=signal,quantity=qty,depth=d,max_spread_ticks=Decimal("2"),max_spread_bps=None,min_depth_coverage=Decimal("1"),max_impact_bps=Decimal("20"),quote_max_age_ms=2000)
                        dpass=1 if not any(x in reasons for x in ("ENTRY_BLOCKED_INSUFFICIENT_DEPTH",)) else 0; full=1 if not reasons else 0
                    except Exception as exc: reasons=["DEPTH_ERROR_"+type(exc).__name__]
                c.execute("insert into candidates values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(event,signal,str(price),int(price is not None),int(bid is not None),int(ask is not None),age_r,age_e,revision,max(0,snap-recv),snap,json.dumps(reasons),attempted,dpass,full)); c.commit()
    try:
        await asyncio.wait_for(asyncio.gather(consume(f"{WS}/market/ws/{SYMBOL.lower()}@aggTrade","m"),consume(f"{WS}/public/ws/{SYMBOL.lower()}@bookTicker","q")), timeout=seconds + 5)
    except asyncio.TimeoutError:
        pass
    finally:
        engine.journal.flush_telemetry()
    rows=c.execute("select side,price_present,bid_present,ask_present,reasons,depth_attempted,depth_pass,full_pass,quote_receive_age_ms,quote_event_age_ms,worker_delay_ms from candidates").fetchall(); c.close(); engine.journal.db.close()
    from collections import Counter
    reason=Counter(x for r in rows for x in json.loads(r[4]))
    complete = counters["market_parsed"] == counters["market_processed"] and counters["strategy_observe"] == counters["market_processed"]
    print(json.dumps({"seconds":seconds,"telemetry_complete":complete,"counters":counters,"candidates":len(rows),"price_anchor":sum(r[1] for r in rows),"valid_bid_ask":sum(r[2] and r[3] for r in rows),"pre_depth_pass":sum(not json.loads(r[4]) and r[5] for r in rows),"depth_attempts":sum(r[5] for r in rows),"full_pass":sum(r[7] for r in rows),"rejections":dict(reason),"quote_age_ms":{"max_event":max((r[9] or 0 for r in rows),default=None),"max_receive":max((r[8] or 0 for r in rows),default=None)},"worker_delay_max_ms":max((r[10] or 0 for r in rows),default=None),"journal":str(OUT)},indent=2))

if __name__=="__main__": asyncio.run(run(int(sys.argv[1]) if len(sys.argv)>1 else 300))
