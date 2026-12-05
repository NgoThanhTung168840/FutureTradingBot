import json
from decimal import Decimal as D
from pathlib import Path
import tempfile
import unittest
from urllib.error import URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import asyncio
import time
from unittest.mock import patch
from urllib.parse import parse_qs

from bottrading.art_demo import (DEMO_REST, DemoClient, Engine, Journal, Settings,
                                 Strategy, UncertainOrder, floor_step, symbol_rules,
                                 stop_trigger, process_control, run_stream,
                                 demo_account_safety_gate)


def config(path, mode="DEMO_TRADING"):
    return Settings(mode, "AIAUSDT", D("50"), D("10"), 10, D("2"), db_path=str(path))


class FakeClient:
    def __init__(self):
        self.orders = {}
        self.stops = {}
        self.sent = []
        self.fail_entry = False
        self.partial = False
        self.actual_positions = []

    def sync_time(self): pass
    def exchange_info(self):
        return {"symbols": [{"symbol": "AIAUSDT", "contractType": "PERPETUAL", "status": "TRADING",
           "filters": [{"filterType": "LOT_SIZE", "stepSize": "0.1", "minQty": "0.1"},
                       {"filterType": "MIN_NOTIONAL", "notional": "5"},
                       {"filterType": "PRICE_FILTER", "tickSize": "0.01"}]}]}
    def position_mode(self): return {"dualSidePosition": False}
    def symbol_config(self, symbol): return [{"symbol": symbol, "marginType": "ISOLATED", "leverage": 1}]
    def positions(self): return self.actual_positions
    def open_orders(self, symbol=None):
        return [{"clientOrderId": cid} for cid, o in self.orders.items() if o["status"] in {"NEW", "PARTIALLY_FILLED"}]
    def open_algo_orders(self, symbol=None):
        return [dict(o, clientAlgoId=cid) for cid, o in self.stops.items() if o["algoStatus"] in {"NEW", "WORKING"}]
    def account(self): return {"totalMarginBalance": "100"}
    def market_order(self, symbol, side, quantity, cid, reduce_only=False):
        self.sent.append((side, quantity, cid, reduce_only))
        if self.fail_entry:
            raise UncertainOrder("timeout")
        filled = quantity / 2 if self.partial else quantity
        self.orders[cid] = {"status": "PARTIALLY_FILLED" if self.partial else "FILLED",
                            "executedQty": str(filled),
                            "avgPrice": "100", "side": side}
        signed = filled
        signed *= 1 if side == "BUY" else -1
        current = D(self.actual_positions[0]["positionAmt"]) if self.actual_positions else D("0")
        result = current + signed
        self.actual_positions = [{"symbol": symbol, "positionAmt": str(result), "positionSide": "BOTH"}] if result else []
        return {"orderId": len(self.sent), "status": "NEW"}
    def order(self, symbol, cid): return self.orders[cid]
    def cancel_order(self, symbol, cid):
        self.orders[cid]["status"] = "CANCELED"
        return self.orders[cid]
    def stop_order(self, symbol, side, stop_price, cid):
        self.stops[cid] = {"algoStatus": "NEW", "side": side, "orderType": "STOP_MARKET",
                           "closePosition": True, "triggerPrice": str(stop_price)}
        return {"algoId": 42}
    def algo_order(self, cid): return self.stops[cid]
    def cancel_algo(self, cid):
        self.stops[cid]["algoStatus"] = "CANCELED"
        return {"algoStatus": "CANCELED"}


class ArtDemoTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "journal.sqlite3"

    def journal(self):
        j = Journal(str(self.path))
        self.addCleanup(j.db.close)
        return j

    def engine(self, mode="DEMO_TRADING"):
        client = FakeClient() if mode == "DEMO_TRADING" else None
        e = Engine(config(self.path, mode), self.journal(), client)
        e.initialize()
        return e

    def test_strategy_locked_thresholds_and_no_immediate_reverse(self):
        s = Strategy()
        self.assertIsNone(s.observe(D("100")))
        self.assertIsNone(s.observe(D("99")))
        self.assertEqual(s.observe(D("101")), "LONG")
        s.filled_entry(1, D("100"))
        self.assertIsNone(s.observe(D("103")))
        self.assertEqual(s.observe(D("101.9")), "EXIT")
        s.flat(D("101.9"))
        self.assertIsNone(s.observe(D("101.9")))

    def test_filters_and_floor(self):
        f = symbol_rules(FakeClient().exchange_info(), "AIAUSDT")
        self.assertEqual(floor_step(D("1.259"), f["step"]), D("1.2"))
        with self.assertRaises(ValueError):
            symbol_rules(FakeClient().exchange_info(), "EVAAUSDT")

    def test_demo_read_only_safety_gate_flags_crossed_20x(self):
        result = demo_account_safety_gate(
            {"dualSidePosition": False},
            [{"symbol": "AIAUSDT", "marginType": "CROSSED", "leverage": 20}],
            [], [], [], "AIAUSDT")
        self.assertFalse(result["passed"])
        self.assertEqual(result["blocking_reasons"],
                         ["isolated_margin_required", "one_x_leverage_required"])
        self.assertTrue(demo_account_safety_gate(
            {"dualSidePosition": False},
            [{"symbol": "AIAUSDT", "marginType": "ISOLATED", "leverage": 1}],
            [], [], [], "AIAUSDT")["passed"])

    def test_ack_is_not_fill_and_confirmed_fill_installs_stop(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "LONG")
        self.assertIsNotNone(e.stop_id)
        self.assertEqual(len(e.client.sent), 1)

    def test_supervised_lifecycle_fake_exchange_and_fee_journal(self):
        e = self.entered()
        entry_side, entry_qty, entry_id, entry_reduce_only = e.client.sent[0]
        self.assertEqual((entry_side, entry_reduce_only), ("BUY", False))
        self.assertEqual(e.client.order("AIAUSDT", entry_id)["status"], "FILLED")
        self.assertEqual(D(e.client.actual_positions[0]["positionAmt"]), entry_qty)
        self.assertEqual(e.position_side, 1)
        self.assertEqual(e.client.algo_order(e.stop_id)["algoStatus"], "NEW")
        self.assertTrue(e.reconcile())
        e.on_user_event({"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "s": "AIAUSDT",
                         "i": 101, "t": 201, "c": entry_id, "l": str(entry_qty),
                         "L": "100", "n": "0.01", "rp": "0"}})
        e.close_position(manual=True)
        exit_side, exit_qty, exit_id, exit_reduce_only = e.client.sent[-1]
        self.assertEqual((exit_side, exit_qty, exit_reduce_only), ("SELL", entry_qty, True))
        self.assertEqual(e.client.order("AIAUSDT", exit_id)["status"], "FILLED")
        e.on_user_event({"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "s": "AIAUSDT",
                         "i": 102, "t": 202, "c": exit_id, "l": str(exit_qty),
                         "L": "100", "n": "0.01", "rp": "0"}})
        self.assertEqual(e.position_qty, D("0"))
        self.assertEqual(e.client.actual_positions, [])
        self.assertEqual(e.client.open_orders(), [])
        self.assertEqual(e.client.open_algo_orders(), [])
        self.assertEqual(e.fees, D("0.02"))
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='fill'").fetchone()[0], 2)
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM fills").fetchone()[0], 2)

    def test_timeout_halts_without_duplicate_order(self):
        e = self.engine()
        e.client.fail_entry = True
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(len(e.client.sent), 1)
        self.assertEqual(len(e.journal.unresolved()), 1)

    def test_partial_fill_halts(self):
        e = self.engine()
        e.client.partial = True
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0.2"))
        self.assertIsNotNone(e.stop_id)

    def test_restart_with_unresolved_intent_stays_halted(self):
        e = self.engine()
        e.journal.intent("entry")
        fresh = Engine(config(self.path), self.journal(), FakeClient())
        fresh.initialize()
        self.assertEqual(fresh.state, "HALTED")

    def test_emergency_stop_is_reduce_only(self):
        e = self.engine()
        e.strategy.filled_entry(1, D("100"))
        e.set_position(D("0.5"))
        e.client.actual_positions = [{"symbol": "AIAUSDT", "positionAmt": "0.5", "positionSide": "BOTH"}]
        e.transition("LONG", "test")
        e.emergency_stop()
        self.assertEqual(e.client.sent[-1][3], True)
        self.assertEqual(e.state, "HALTED")

    def test_trailing_exit_returns_flat_and_preserves_automatic_entries(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "LONG")
        e.on_market(D("103"), 4000, 4000)
        e.on_market(D("101.9"), 5000, 5000)
        self.assertEqual(e.state, "FLAT")
        self.assertTrue(e.new_entries)
        self.assertEqual(e.client.sent[-1][3], True)

    def test_rejected_order_and_position_mismatch_halt(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.client.partial = False
        e.on_market(D("101"), 3000, 3000)
        e.client.actual_positions = [{"symbol": "AIAUSDT", "positionAmt": "2"}]
        e.reconcile()
        self.assertEqual(e.state, "HALTED")
        self.assertFalse(e.new_entries)

        e2 = self.engine()
        e2.client.orders["x"] = {"status": "REJECTED", "executedQty": "0", "side": "BUY"}
        e2.set_pending("x", "entry")
        e2.transition("ENTRY_PENDING", "test")
        e2.reconcile_pending()
        self.assertEqual(e2.state, "HALTED")

    def test_shadow_has_no_authenticated_client_and_uses_quote_after_latency(self):
        e = self.engine("LIVE_SHADOW")
        with self.assertRaises(ValueError):
            Engine(config(self.path, "LIVE_SHADOW"), self.journal(), FakeClient())
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "ENTRY_PENDING")
        e.on_quote(D("99"), D("101"), 3500, 3500)
        self.assertEqual(e.state, "ENTRY_PENDING")
        e.on_quote(D("100"), D("102"), 4000, 4000)
        self.assertEqual(e.state, "LONG")
        self.assertEqual(e.strategy.entry, D("102"))

    def test_stale_feed_and_config_update_gate(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 10000)
        self.assertFalse(e.new_entries)
        self.assertEqual(e.state, "HALTED")
        with self.assertRaises(RuntimeError): e.update_config(config(self.path, "LIVE_SHADOW"))

    def test_fill_event_deduplicates_fee_and_protective_update_halts(self):
        e = self.engine()
        msg = {"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "s": "AIAUSDT", "i": 7,
               "t": 9, "n": "0.02", "rp": "0.1", "c": "other", "l": "1", "L": "100"}}
        e.on_user_event(msg); e.on_user_event(msg)
        self.assertEqual(e.fees, D("0.02"))
        self.assertEqual(e.realized, D("0.08"))
        e.on_user_event({"e": "ALGO_UPDATE"})
        self.assertEqual(e.state, "HALTED")
        self.assertFalse(e.new_entries)

    def test_rest_demo_only_and_unknown_outcome(self):
        seen = []
        def transport(method, path, encoded, headers):
            seen.append((method, path, encoded, headers))
            if method == "POST": raise URLError("timeout")
            return {"serverTime": 1000}
        c = DemoClient("key", "secret", transport=transport)
        with self.assertRaises(ValueError): c.call("POST", "https://fapi.binance.com/fapi/v1/order")
        with self.assertRaises(UncertainOrder): c.market_order("AIAUSDT", "BUY", D("1"), "cid")
        self.assertEqual(seen[0][1], "/fapi/v1/order")
        self.assertIn("signature=", seen[0][2])
        self.assertEqual(DEMO_REST, "https://demo-fapi.binance.com")

    def test_signed_rest_against_local_http_mock(self):
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length).decode()
                received.append((self.path, parse_qs(body), self.headers.get("X-MBX-APIKEY")))
                payload = b'{"orderId":123,"status":"NEW"}'
                self.send_response(200); self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            def log_message(self, *args): pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch("bottrading.art_demo.DEMO_REST", f"http://127.0.0.1:{server.server_port}"):
            reply = DemoClient("demo-key", "demo-secret").market_order("AIAUSDT", "BUY", D("1"), "fixed-id")
        self.assertEqual(reply["status"], "NEW")
        self.assertEqual(received[0][0], "/fapi/v1/order")
        self.assertEqual(received[0][1]["newClientOrderId"], ["fixed-id"])
        self.assertIn("signature", received[0][1])
        self.assertEqual(received[0][2], "demo-key")

    def entered(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "LONG")
        return e

    def test_partial_exit_uses_remaining_exchange_position(self):
        e = self.entered()
        entry = e.strategy.entry
        e.client.partial = True
        e.close_position(manual=True)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0.2"))
        self.assertEqual(e.position_side, 1)
        self.assertEqual(e.strategy.entry, entry)
        self.assertEqual(e.strategy.side, 1)
        self.assertIsNotNone(e.stop_id)
        self.assertEqual(len(e.client.sent), 2)

    def test_short_signed_position_and_partial_exit(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("98"), 2000, 2000)
        self.assertEqual(e.state, "SHORT")
        self.assertEqual(e.position_side, -1)
        self.assertEqual(D(e.client.actual_positions[0]["positionAmt"]), -e.position_qty)
        entry = e.strategy.entry
        e.client.partial = True
        e.close_position(manual=True)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_side, -1)
        self.assertEqual(e.strategy.entry, entry)

    def test_restart_open_position_requires_explicit_resume(self):
        e = self.entered()
        fresh = Engine(config(self.path), self.journal(), e.client)
        fresh.initialize()
        self.assertEqual(fresh.state, "HALTED")
        self.assertFalse(fresh.new_entries)
        with self.assertRaises(RuntimeError): fresh.resume()
        self.assertEqual(fresh.state, "HALTED")
        self.assertFalse(fresh.new_entries)
        self.assertEqual(fresh.strategy.entry, e.strategy.entry)

    def test_restart_pending_entry_and_exit_halt(self):
        e = self.engine()
        e.set_pending(e.journal.intent("entry"), "entry")
        fresh = Engine(config(self.path), self.journal(), e.client)
        fresh.initialize()
        self.assertEqual(fresh.state, "HALTED")
        with self.assertRaises(RuntimeError): fresh.resume()


    def test_restart_pending_exit_halts(self):
        e = self.entered()
        e.set_pending(e.journal.intent("exit"), "exit")
        fresh = Engine(config(self.path), self.journal(), e.client)
        fresh.initialize()
        self.assertEqual(fresh.state, "HALTED")
        with self.assertRaises(RuntimeError): fresh.resume()

    def test_orphan_and_stale_stop_block_resume(self):
        e = self.engine()
        e.client.stops["orphan"] = {"algoStatus": "NEW", "side": "SELL", "orderType": "STOP_MARKET",
                                     "closePosition": True, "triggerPrice": "99"}
        self.assertFalse(e.reconcile())
        self.assertEqual(e.state, "HALTED")

    def test_orphan_regular_order_and_stale_protective_stop(self):
        e = self.engine()
        e.client.orders["manual"] = {"status": "NEW", "executedQty": "0", "side": "BUY"}
        self.assertFalse(e.reconcile())
        e.client.orders.clear()
        e.set_stop("stale")
        self.assertFalse(e.reconcile())
        self.assertEqual(e.state, "HALTED")

    def test_exit_and_stop_cancel_race_stays_halted(self):
        e = self.entered()
        original = e.client.cancel_algo
        def race(cid):
            e.client.stops[cid]["algoStatus"] = "TRIGGERED"
            raise UncertainOrder("stop trigger raced with cancel")
        e.client.cancel_algo = race
        e.close_position()
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0"))
        self.assertIsNotNone(e.stop_id)
        e.client.cancel_algo = original

    def test_pending_unknown_outcome_cancels_same_id_after_timeout(self):
        e = self.engine()
        cid = e.journal.intent("entry")
        e.set_pending(cid, "entry")
        e.client.orders[cid] = {"status": "NEW", "executedQty": "0", "side": "BUY"}
        e.reconcile_pending(force_cancel=True)
        self.assertEqual(e.client.orders[cid]["status"], "CANCELED")
        self.assertEqual(e.state, "HALTED")
        self.assertIsNone(e.pending_id)
        self.assertEqual(len(e.client.sent), 0)

    def test_protective_stop_trigger_before_local_exit_sends_no_exit(self):
        e = self.entered()
        e.client.actual_positions = []
        e.client.stops[e.stop_id]["algoStatus"] = "TRIGGERED"
        before = len(e.client.sent)
        e.close_position()
        self.assertEqual(len(e.client.sent), before)
        self.assertEqual(e.state, "HALTED")
        self.assertIsNotNone(e.stop_id)

    def test_stop_tick_rounding_is_outward(self):
        self.assertEqual(stop_trigger(D("100.03"), D("0.05"), 1), D("99.00"))
        self.assertEqual(stop_trigger(D("100.03"), D("0.05"), -1), D("101.05"))

    def test_emergency_control_without_market_event(self):
        e = self.entered()
        e.journal.enqueue_command("emergency_stop")
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(e.state, "HALTED")
        self.assertTrue(e.client.sent[-1][3])
        self.assertEqual(e.position_qty, D("0"))

    def test_slow_rest_control_does_not_block_event_loop(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        original = e.client.positions
        def slow_positions():
            time.sleep(0.15)
            return original()
        e.client.positions = slow_positions
        e.journal.enqueue_command("start")
        async def scenario():
            ticks = 0
            async def ticker():
                nonlocal ticks
                for _ in range(5):
                    await asyncio.sleep(0.02)
                    ticks += 1
            await asyncio.gather(process_control(e, "unused.json"), ticker())
            return ticks
        self.assertEqual(asyncio.run(scenario()), 5)
        self.assertTrue(e.new_entries)

    def test_websocket_disconnect_halts_without_resuming_entries(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 1000, 1000); e.start()
        def disconnected(*args, **kwargs):
            raise ConnectionError("mock websocket disconnected")
        async def scenario():
            with patch("websockets.connect", side_effect=disconnected):
                try:
                    await asyncio.wait_for(run_stream(e, "unused.json"), timeout=0.35)
                except TimeoutError:
                    pass
        asyncio.run(scenario())
        self.assertEqual(e.state, "HALTED")
        self.assertFalse(e.new_entries)

    def test_command_queue_priority_and_restart_recovery(self):
        j = self.journal()
        first = j.enqueue_command("start")
        second = j.enqueue_command("stop_new_entries")
        emergency = j.enqueue_command("emergency_stop")
        self.assertEqual(j.claim_command(), (emergency, "emergency_stop"))
        fresh = self.journal()
        fresh.recover_commands()
        self.assertEqual(fresh.claim_command(), (emergency, "emergency_stop"))
        fresh.finish_command(emergency)
        self.assertEqual(fresh.claim_command(), (second, "stop_new_entries"))
        fresh.recover_commands()
        states = {row[0]: row[2] for row in fresh.command_status()}
        self.assertEqual(states[first], "REJECTED")
        self.assertEqual(states[second], "UNCERTAIN")

    def test_emergency_latch_invalidates_activation_and_requires_reset(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        old_start = e.journal.enqueue_command("start")
        old_resume = e.journal.enqueue_command("resume")
        emergency = e.journal.enqueue_command("emergency_stop")
        self.assertEqual(e.journal.claim_command(), (emergency, "emergency_stop"))
        e.journal.finish_command(emergency)
        e.emergency_stop()
        self.assertIsNone(e.journal.claim_command())
        states = {row[0]: row[2] for row in e.journal.command_status()}
        self.assertEqual(states[old_start], "REJECTED")
        self.assertEqual(states[old_resume], "REJECTED")
        with self.assertRaises(RuntimeError): e.journal.enqueue_command("start")
        with self.assertRaises(RuntimeError): e.start()
        with self.assertRaises(RuntimeError): e.resume()
        restarted = Engine(config(self.path), self.journal(), e.client)
        restarted.initialize()
        self.assertEqual(restarted.state, "HALTED")
        self.assertTrue(restarted.status()["emergency_latched"])
        with self.assertRaises(RuntimeError): restarted.start()
        reset = restarted.journal.enqueue_command("reset_emergency")
        asyncio.run(process_control(restarted, "unused.json"))
        self.assertEqual(dict((row[0], row[2]) for row in restarted.journal.command_status())[reset], "DONE")
        self.assertFalse(restarted.status()["emergency_latched"])
        self.assertFalse(restarted.new_entries)

    def test_emergency_reset_rejects_orphan_order(self):
        e = self.engine()
        e.emergency_stop()
        e.client.orders["orphan"] = {"status": "NEW"}
        reset = e.journal.enqueue_command("reset_emergency")
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(dict((row[0], row[2]) for row in e.journal.command_status())[reset], "REJECTED")
        self.assertTrue(e.status()["emergency_latched"])

    def test_telemetry_batches_without_dropping_strategy_events(self):
        e = self.engine("LIVE_SHADOW")
        for i in range(2000):
            e.on_market(D("10") if i % 2 else D("9.9"), 1000 + i % 1000, 1000 + i % 1000)
        e.journal.flush_telemetry()
        rows = e.journal.db.execute("SELECT sum(count),min_price,max_price FROM telemetry WHERE source='market'").fetchone()
        self.assertEqual(rows, (2000, "9.9", "10"))
        durable_market = e.journal.db.execute("SELECT count(*) FROM events WHERE kind='market'").fetchone()[0]
        self.assertEqual(durable_market, 0)

    def test_critical_journal_records_survive_reopen(self):
        j = self.journal()
        cid = j.intent("entry")
        j.event("fill", client_id=cid, price="100")
        j.event("exchange_snapshot", positions=[], open_orders=[], open_algos=[])
        j.event("transition", old="FLAT", new="ENTRY_PENDING")
        j.telemetry("market", 1000, price=D("100"))
        j.db.close()  # simulate abrupt end before telemetry flush
        reopened = self.journal()
        kinds = {row[0] for row in reopened.db.execute("SELECT kind FROM events")}
        self.assertTrue({"intent", "fill", "exchange_snapshot", "transition"} <= kinds)
        self.assertEqual(reopened.unresolved(), [(cid, "entry")])


if __name__ == "__main__": unittest.main()
