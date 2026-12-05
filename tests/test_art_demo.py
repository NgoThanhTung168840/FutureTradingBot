import json
from decimal import Decimal as D
from pathlib import Path
import tempfile
import unittest
from urllib.error import URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from unittest.mock import patch
from urllib.parse import parse_qs

from bottrading.art_demo import (DEMO_REST, DemoClient, Engine, Journal, Settings,
                                 Strategy, UncertainOrder, floor_step, symbol_rules)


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
    def account(self): return {"totalMarginBalance": "100"}
    def market_order(self, symbol, side, quantity, cid, reduce_only=False):
        self.sent.append((side, quantity, cid, reduce_only))
        if self.fail_entry:
            raise UncertainOrder("timeout")
        self.orders[cid] = {"status": "PARTIALLY_FILLED" if self.partial else "FILLED",
                            "executedQty": "1" if self.partial else str(quantity),
                            "avgPrice": "100", "side": side}
        return {"orderId": len(self.sent), "status": "NEW"}
    def order(self, symbol, cid): return self.orders[cid]
    def cancel_order(self, symbol, cid):
        self.orders[cid]["status"] = "CANCELED"
        return self.orders[cid]
    def stop_order(self, symbol, side, stop_price, cid):
        self.stops[cid] = {"algoStatus": "NEW"}
        return {"algoId": 42}
    def algo_order(self, cid): return self.stops[cid]
    def cancel_algo(self, cid): return {"algoStatus": "CANCELED"}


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

    def test_ack_is_not_fill_and_confirmed_fill_installs_stop(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "LONG")
        self.assertIsNotNone(e.stop_id)
        self.assertEqual(len(e.client.sent), 1)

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
        self.assertEqual(e.position_qty, D("1"))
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
        e.position_qty = D("0.5")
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
        e2.pending_id = "x"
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
        e.update_config(config(self.path, "LIVE_SHADOW"))
        e.transition("LONG", "test")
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


if __name__ == "__main__": unittest.main()
