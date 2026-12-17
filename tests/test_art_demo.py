import json
import sqlite3
import io
import os
from contextlib import redirect_stdout
from decimal import Decimal as D
from pathlib import Path
import tempfile
import unittest
from urllib.error import URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import asyncio
import time
from dataclasses import replace
from unittest.mock import patch
from urllib.parse import parse_qs

from bottrading.art_demo import (DEMO_REST, DemoClient, ReadOnlyDemoClient, Engine, Journal, Settings,
                                 Strategy, UncertainOrder, floor_step, symbol_rules,
                                 stop_trigger, process_control, run_stream,
                                 demo_account_safety_gate, stream_heartbeat_stale)
from bottrading.art_demo import entry_market_quality_reasons
from bottrading.art_demo_recovery import audit_stop
from bottrading.art_demo_expiry_recovery import audit_expired_stop
from bottrading import art_demo_test_harness
from bottrading.art_demo_session_report import summarize_session
from bottrading.art_demo import runtime_status, publish_runtime, now_ms, test_market_quantity as size_test_market_quantity
from bottrading.art_demo import complete_test_preflights, collect_test_preflight, next_stream_item, process_market_message, latency_summary
from bottrading.art_demo import PeriodicReconciliation
from tools_live_market_diagnostic import process_aggtrade, classify_completion
import tools_live_market_diagnostic as live_diagnostic


class EntryMarketQualityTests(unittest.TestCase):
    def setUp(self):
        self.depth = {"asks": [["100.00", "0.03"], ["100.10", "0.05"]],
                      "bids": [["99.99", "0.03"], ["99.98", "0.05"]]}

    def test_read_only_demo_client_rejects_state_changes(self):
        client = ReadOnlyDemoClient("k", "s", transport=lambda *args: {})
        with self.assertRaises(PermissionError):
            client.call("POST", "/fapi/v1/order")
        with self.assertRaises(PermissionError):
            client.call("GET", "/fapi/v1/leverage")

    def check(self, **overrides):
        args = dict(bid=D("99.99"), ask=D("100.01"), quote_age_ms=100,
                    tick_size=D("0.01"), side="LONG", quantity=D("0.05"), depth=self.depth,
                    max_spread_ticks=D("3"), max_spread_bps=None,
                    min_depth_coverage=D("1"), max_impact_bps=D("5"), quote_max_age_ms=5000)
        args.update(overrides)
        return entry_market_quality_reasons(**args)

    def test_spread_and_stale_quotes(self):
        self.assertEqual(self.check(), [])
        self.assertIn("ENTRY_SKIPPED_MARKET_QUALITY", self.check(ask=D("100.05"), max_spread_ticks=D("3")))
        self.assertIn("ENTRY_BLOCKED_STALE_DATA", self.check(quote_age_ms=5001))
        self.assertIn("ENTRY_BLOCKED_INVALID_QUOTE", self.check(bid=None))
        self.assertIn("QUOTE_MISSING", self.check(bid=None))
        self.assertIn("QUOTE_CROSSED", self.check(ask=D("99.98")))
        self.assertIn("QUOTE_NONPOSITIVE", self.check(bid=D("0")))
        self.assertIn("QUOTE_TIMESTAMP_INVALID", self.check(quote_age_ms=None))

    def test_depth_and_vwap_impact(self):
        self.assertIn("ENTRY_BLOCKED_INSUFFICIENT_DEPTH", self.check(quantity=D("1")))
        self.assertIn("ENTRY_SKIPPED_MARKET_QUALITY", self.check(max_impact_bps=D("0.1")))
        self.assertIn("ENTRY_BLOCKED_INSUFFICIENT_DEPTH", self.check(depth={"asks": [], "bids": []}))

    def test_short_uses_bids_and_four_tick_rejected(self):
        self.assertEqual(self.check(side="SHORT"), [])
        self.assertIn("ENTRY_SKIPPED_MARKET_QUALITY", self.check(side="SHORT", bid=D("99.95"), max_spread_ticks=D("3")))


def config(path, mode="DEMO_TRADING"):
    return Settings(mode, "AIAUSDT", D("50"), D("10"), 10, D("2"), db_path=str(path))


class FakeClient:
    def __init__(self):
        self.orders = {}
        self.stops = {}
        self.sent = []
        self.fail_entry = False
        self.fail_stop = False
        self.fail_cancel = False
        self.partial = False
        self.market_timeout = False
        self.actual_positions = []
        self.depth_delay = 0

    def sync_time(self): pass
    def exchange_info(self):
        return {"symbols": [{"symbol": "AIAUSDT", "contractType": "PERPETUAL", "status": "TRADING",
           "orderTypes": ["MARKET", "STOP_MARKET"],
           "filters": [{"filterType": "LOT_SIZE", "stepSize": "0.1", "minQty": "0.1"},
                       {"filterType": "MARKET_LOT_SIZE", "stepSize": "0.1", "minQty": "0.1", "maxQty": "1000"},
                       {"filterType": "MIN_NOTIONAL", "notional": "5"},
                       {"filterType": "PRICE_FILTER", "tickSize": "0.01"}]}]}
    def position_mode(self): return {"dualSidePosition": False}
    def symbol_config(self, symbol): return [{"symbol": symbol, "marginType": "ISOLATED", "leverage": 1}]
    def positions(self): return self.actual_positions
    def open_orders(self, symbol=None):
        return [{"clientOrderId": cid} for cid, o in self.orders.items() if o["status"] in {"NEW", "PARTIALLY_FILLED"}]
    def open_algo_orders(self, symbol=None):
        return [dict(o, clientAlgoId=cid) for cid, o in self.stops.items() if o["algoStatus"] in {"NEW", "WORKING"}]
    def depth(self, symbol, limit=100):
        if self.depth_delay:
            time.sleep(self.depth_delay)
        return {"asks": [["100", "1000"]], "bids": [["99.9", "1000"]]}
    def account(self): return {"totalMarginBalance": "100"}
    def market_order(self, symbol, side, quantity, cid, reduce_only=False):
        self.sent.append((side, quantity, cid, reduce_only))
        if self.fail_entry or self.market_timeout:
            raise UncertainOrder("timeout")
        filled = quantity / 2 if self.partial else quantity
        self.orders[cid] = {"status": "PARTIALLY_FILLED" if self.partial else "FILLED",
                            "executedQty": str(filled),
                            "avgPrice": "100", "side": side, "clientOrderId": cid,
                            "orderId": len(self.sent), "symbol": symbol, "reduceOnly": reduce_only}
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
        if self.fail_stop:
            raise UncertainOrder("protective stop rejected")
        self.stops[cid] = {"algoStatus": "NEW", "side": side, "orderType": "STOP_MARKET",
                           "closePosition": True, "triggerPrice": str(stop_price), "algoId": 42}
        return {"algoId": 42}
    def algo_order(self, cid): return dict(self.stops[cid], clientAlgoId=cid, symbol="AIAUSDT")
    def all_orders(self, symbol, start_ms, end_ms): return list(self.orders.values())
    def user_trades(self, symbol, start_ms, end_ms): return self.history_trades
    def cancel_algo(self, cid):
        if self.fail_cancel:
            raise UncertainOrder("cancel outcome unknown")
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

    def test_flat_entry_candidate_repeats_until_state_changes(self):
        s = Strategy()
        self.assertIsNone(s.observe(D("100")))
        self.assertIsNone(s.observe(D("99")))
        self.assertEqual(s.observe(D("101")), "LONG")
        # A rejected guard leaves the strategy FLAT by design; subsequent
        # trades above the same threshold are retry candidates, not fills.
        self.assertEqual(s.side, 0)
        self.assertEqual(s.observe(D("101")), "LONG")
        s.filled_entry(1, D("100"))
        self.assertIsNone(s.observe(D("100")))

    def test_filters_and_floor(self):
        f = symbol_rules(FakeClient().exchange_info(), "AIAUSDT")
        self.assertEqual(floor_step(D("1.259"), f["step"]), D("1.2"))
        self.assertEqual(size_test_market_quantity(f, D("50"), D("6")), D("0.1"))
        self.assertLessEqual(size_test_market_quantity(f, D("50"), D("6")) * D("50") * D("1.01"), D("6"))
        with self.assertRaisesRegex(ValueError, "No quantity"):
            size_test_market_quantity(f, D("100"), D("6"))
        with self.assertRaises(ValueError):
            symbol_rules(FakeClient().exchange_info(), "EVAAUSDT")
        without_stop = FakeClient().exchange_info()
        without_stop["symbols"][0]["orderTypes"] = ["MARKET"]
        with self.assertRaisesRegex(ValueError, "STOP_MARKET capability"):
            symbol_rules(without_stop, "AIAUSDT")

    def test_first_demo_session_allows_one_entry_and_reduce_only_exit_with_two_order_cap(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_orders=2)
        e.on_market(D("100"), 1000, 1000)
        e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.orders, 2)  # Entry MARKET + protective Algo.
        self.assertEqual(e.journal.entry_attempts(), 1)
        self.assertTrue(e.close_position(manual=True))
        self.assertEqual(e.orders, 3)  # Reduce-only Exit is permitted beyond the Entry cap.
        self.assertEqual(e.state, "FLAT")
        self.assertEqual(len(e.client.sent), 2)
        summary = summarize_session(e.journal)
        self.assertEqual((summary["entry_requests"], summary["exit_requests"], summary["protective_stop_requests"]), (1, 1, 1))
        self.assertEqual(summary["drawdown_usdt"], "UNAVAILABLE")
        self.assertEqual(summary["queue_wait_session_p95_p99_ms"], "UNAVAILABLE")
        with self.assertRaisesRegex(RuntimeError, "one Entry already attempted"):
            e.start()
        e.on_market(D("103"), 4000, 4000)
        self.assertEqual(len(e.client.sent), 2)

    def test_entry_requires_capacity_for_protective_stop_order(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_orders=1)
        e.on_market(D("100"), 1000, 1000)
        e.start()
        self.assertIn("protective_stop_order_slot_missing", e.entry_blocking_reasons())
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.client.sent, [])
        self.assertEqual(e.journal.entry_attempts(), 0)

    def test_session_report_zero_trade_uses_read_only_journal(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        e.start()
        read_only = Journal.open_read_only(str(self.path))
        self.addCleanup(read_only.db.close)
        report = summarize_session(read_only)
        self.assertEqual(report["classification"], "ZERO_TRADE")
        self.assertEqual(report["entry_requests"], 0)
        self.assertEqual(report["orders"], [])
        self.assertEqual(report["journal_net_realized_usdt"], "0")

    def test_slow_account_read_cannot_dispatch_from_stale_market_anchor(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        e.start()
        def slow_account():
            e.last_market_mono = time.monotonic() - 6
            return {"totalMarginBalance": "100"}
        e.client.account = slow_account
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.client.sent, [])
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.journal.entry_attempts(), 1)
        self.assertEqual(e.journal.unresolved(), [])

    def test_stop_requested_during_natural_entry_preflight_blocks_market(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        e.start()
        e.on_market(D("99"), 2000, 2000)
        def account_with_stop():
            e.journal.enqueue_command("stop_new_entries")
            return {"totalMarginBalance": "100"}
        e.client.account = account_with_stop
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.client.sent, [])
        self.assertEqual(e.state, "HALTED")
        self.assertFalse(e.journal.get("operator_armed"))

    def test_queued_stop_blocks_natural_signal_before_creating_intent(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        e.start()
        e.on_market(D("99"), 2000, 2000)
        e.journal.enqueue_command("stop_new_entries")
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "FLAT")
        self.assertEqual(e.journal.entry_attempts(), 0)
        self.assertEqual(e.client.sent, [])

    def test_later_stop_invalidates_queued_start_and_processing_start(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000)
        start_id = e.journal.enqueue_command("start")
        e.journal.enqueue_command("stop_new_entries")
        self.assertEqual(e.journal.command_status(2)[1][2], "REJECTED")
        with self.assertRaisesRegex(RuntimeError, "later stop"):
            e.start(start_id)
        self.assertFalse(e.operator_armed)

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

    def test_local_exit_uses_placement_side_for_late_algo_event(self):
        e = self.entered()
        stop_id = e.stop_id
        e.close_position(manual=True)
        self.assertEqual(e.state, "FLAT")
        self.assertEqual(e.expected_stop_side(stop_id), "SELL")
        late = {"e": "ALGO_UPDATE", "o": {"caid": stop_id, "aid": 42, "s": "AIAUSDT",
                "o": "STOP_MARKET", "cp": True, "S": "SELL", "X": "CANCELED"}}
        e.on_user_event(late)
        e.on_user_event(late)
        self.assertEqual(e.state, "FLAT")
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "CANCELED"))

    def test_unknown_stop_cancel_rejects_close_command_without_retry(self):
        e = self.entered()
        stop_id = e.stop_id
        calls = []
        def unknown(cid):
            calls.append(cid)
            raise UncertainOrder("unknown cancel outcome")
        e.client.cancel_algo = unknown
        command_id = e.journal.enqueue_command("close_position")
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(calls, [stop_id])
        self.assertEqual(e.journal.command_status(1)[0][2], "REJECTED")
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0"))
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))
        self.assertEqual(e.expected_stop_side(stop_id), "SELL")
        e.on_user_event({"e": "ALGO_UPDATE", "o": {"caid": stop_id, "aid": 42,
                        "s": "AIAUSDT", "o": "STOP_MARKET", "cp": True,
                        "S": "SELL", "X": "EXPIRED"}})
        self.assertEqual(calls, [stop_id])
        self.assertNotEqual(e.journal.last_event("transition")["reason"],
                            "protective Algo identity/side mismatch")
        restarted = Engine(e.cfg, self.journal(), e.client)
        self.assertEqual(restarted.expected_stop_side(stop_id), "SELL")
        restarted.on_user_event({"e": "ALGO_UPDATE", "o": {"caid": stop_id, "aid": 42,
                                 "s": "AIAUSDT", "o": "STOP_MARKET", "cp": True,
                                 "S": "SELL", "X": "EXPIRED"}})
        self.assertEqual(restarted.state, "HALTED")
        self.assertEqual(calls, [stop_id])

    def test_stop_cancel_requires_matching_terminal_proof(self):
        e = self.entered()
        stop_id = e.stop_id
        original = e.client.algo_order
        def wrong_terminal(cid):
            reply = original(cid)
            if reply["algoStatus"] == "CANCELED":
                reply["side"] = "BUY"
            return reply
        e.client.algo_order = wrong_terminal
        command_id = e.journal.enqueue_command("close_position")
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(e.journal.command_status(1)[0][2], "REJECTED")
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))

    def test_cancel_success_requires_flat_before_delete_and_signed_canceled(self):
        e = self.entered()
        stop_id = e.stop_id
        cancel = e.client.cancel_algo
        observations = []
        def checked_cancel(cid):
            observations.append((cid, list(e.client.actual_positions)))
            return cancel(cid)
        e.client.cancel_algo = checked_cancel
        self.assertTrue(e.close_position(manual=True))
        self.assertEqual(observations, [(stop_id, [])])
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "CANCELED"))
        self.assertEqual(e.journal.last_event("stop_cancel_query")["algo"]["algoStatus"], "CANCELED")
        self.assertIsNone(e.stop_id)
        self.assertEqual(e.state, "FLAT")

    def test_exchange_expiry_race_never_claims_explicit_cancel(self):
        e = self.entered()
        stop_id = e.stop_id
        calls = []
        def expires_before_delete(cid):
            calls.append(cid)
            e.client.stops[cid]["algoStatus"] = "EXPIRED"
            return {"algoId": 42, "clientAlgoId": cid, "code": 200}
        e.client.cancel_algo = expires_before_delete
        command_id = e.journal.enqueue_command("close_position")
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(calls, [stop_id])
        self.assertEqual(e.journal.last_event("stop_cancel_query")["algo"]["algoStatus"], "EXPIRED")
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))
        self.assertEqual(e.journal.command_status(1)[0][2], "REJECTED")
        self.assertEqual(e.state, "HALTED")

    def test_expired_stop_with_exchange_exposure_stays_halted_for_recovery(self):
        e = self.entered()
        stop_id = e.stop_id
        e.client.stops[stop_id]["algoStatus"] = "EXPIRED"
        e.on_user_event({"e": "ALGO_UPDATE", "o": {"caid": stop_id, "aid": 42,
                         "s": "AIAUSDT", "S": "SELL", "o": "STOP_MARKET", "cp": True,
                         "X": "EXPIRED"}})
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, e.client.sent[0][1])
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))
        self.assertEqual(len(e.client.sent), 1)

    def expiry_case(self):
        e = self.entered()
        entry_id, entry_qty = e.client.sent[0][2], e.client.sent[0][1]
        stop_id = e.stop_id
        def unknown(cid):
            raise UncertainOrder("Unknown outcome for /fapi/v1/algoOrder; reconcile before any new request")
        e.client.cancel_algo = unknown
        e.close_position(manual=True)
        exit_id = e.client.sent[-1][2]
        e.client.stops[stop_id]["algoStatus"] = "EXPIRED"
        for cid, order_id, trade_id, fee, pnl in ((entry_id, 1, 101, "0.01", "0"),
                                                   (exit_id, 2, 102, "0.01", "0")):
            e.on_user_event({"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "X": "FILLED",
                             "s": "AIAUSDT", "c": cid, "i": order_id, "t": trade_id,
                             "l": str(entry_qty), "L": "100", "n": fee, "rp": pnl}})
        e.on_user_event({"e": "ALGO_UPDATE", "o": {"caid": stop_id, "aid": 42,
                         "s": "AIAUSDT", "S": "SELL", "o": "STOP_MARKET", "cp": True,
                         "X": "EXPIRED"}})
        e.client.history_trades = [
            {"orderId": order_id, "id": trade_id, "qty": str(entry_qty),
             "commissionAsset": "USDT", "commission": "0.01", "realizedPnl": "0"}
            for order_id, trade_id in ((1, 101), (2, 102))]
        return e, stop_id

    def test_verified_expiry_recovery_is_atomic_and_idempotent(self):
        e, stop_id = self.expiry_case()
        read_only = Journal.open_read_only(str(self.path))
        self.addCleanup(read_only.db.close)
        result = audit_expired_stop(read_only, e.client, e.cfg)
        self.assertTrue(result["passed"], result)
        self.assertEqual(read_only.intent_record(stop_id), ("protective_stop", "ACTIVE"))
        e.journal.finish_verified_stop_expiry(stop_id, result["evidence"])
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "EXPIRED_AFTER_FLAT_VERIFIED"))
        self.assertIsNone(e.journal.get("stop_id"))
        self.assertEqual(e.journal.get("state"), "HALTED")
        self.assertFalse(e.journal.get("operator_armed", False))
        self.assertEqual(e.journal.unresolved(), [])
        self.assertFalse(audit_expired_stop(read_only, e.client, e.cfg)["passed"])
        with self.assertRaises(RuntimeError):
            e.journal.finish_verified_stop_expiry(stop_id, result["evidence"])
        restarted = Engine(e.cfg, self.journal(), e.client)
        restarted.on_user_event({"e": "ALGO_UPDATE", "o": {"caid": stop_id, "X": "EXPIRED"}})
        self.assertEqual(restarted.state, "HALTED")
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='stop_expiry_recovered'").fetchone()[0], 1)

    def test_expiry_recovery_fails_closed_on_exchange_and_history_mismatch(self):
        e, stop_id = self.expiry_case()
        def check(): return audit_expired_stop(e.journal, e.client, e.cfg)
        self.assertTrue(check()["passed"])
        e.client.actual_positions = [{"symbol": "AIAUSDT", "positionAmt": "1"}]
        self.assertIn("exchange_exposure_or_open_orders", check()["reasons"])
        e.client.actual_positions = []
        e.client.stops[stop_id]["algoStatus"] = "NEW"
        self.assertIn("exchange_exposure_or_open_orders", check()["reasons"])
        e.client.stops[stop_id]["algoStatus"] = "EXPIRED"
        e.client.stops[stop_id]["actualOrderId"] = "99"
        self.assertIn("algo_identity_terminal_or_trigger_mismatch", check()["reasons"])
        e.client.stops[stop_id]["actualOrderId"] = ""
        e.client.history_trades.append({"orderId": 99, "id": 103, "qty": "1",
                                        "commissionAsset": "USDT", "commission": "0", "realizedPnl": "0"})
        self.assertIn("unexpected_or_missing_trade_history", check()["reasons"])
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))

    def test_expiry_recovery_rejects_wrong_algo_and_missing_order_history(self):
        e, stop_id = self.expiry_case()
        self.assertTrue(audit_expired_stop(e.journal, e.client, e.cfg)["passed"])
        e.client.stops[stop_id]["algoId"] = 999
        self.assertIn("algo_identity_terminal_or_trigger_mismatch",
                      audit_expired_stop(e.journal, e.client, e.cfg)["reasons"])
        e.client.stops[stop_id]["algoId"] = 42
        original = e.client.all_orders
        e.client.all_orders = lambda *args: original(*args)[:1]
        self.assertIn("unexpected_or_missing_order_history",
                      audit_expired_stop(e.journal, e.client, e.cfg)["reasons"])
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))

    def test_expiry_recovery_rejects_pending_command_and_wrong_symbol(self):
        e, stop_id = self.expiry_case()
        evidence = audit_expired_stop(e.journal, e.client, e.cfg)["evidence"]
        e.journal.enqueue_command("reconcile")
        self.assertIn("unresolved_control_command", audit_expired_stop(e.journal, e.client, e.cfg)["reasons"])
        with self.assertRaises(RuntimeError):
            e.journal.finish_verified_stop_expiry(stop_id, evidence)
        self.assertEqual(e.journal.intent_record(stop_id), ("protective_stop", "ACTIVE"))
        e.journal.db.execute("UPDATE commands SET status='REJECTED' WHERE status='PENDING'")
        e.journal.db.commit()
        wrong = replace(e.cfg, symbol="OTHERUSDT")
        self.assertIn("journal_environment_or_symbol_mismatch",
                      audit_expired_stop(e.journal, e.client, wrong)["reasons"])

    def _stop_event(self, e, status):
        return {"e": "ALGO_UPDATE", "o": {"caid": e.stop_id, "aid": 42, "s": "AIAUSDT",
                 "o": "STOP_MARKET", "cp": True, "S": "SELL" if e.position_side == 1 else "BUY",
                 "X": status}}

    def _trigger_stop(self, e, *, fraction=D("1")):
        cid = e.stop_id
        qty = e.position_qty * fraction
        side = "SELL" if e.position_side == 1 else "BUY"
        e.client.stops[cid]["algoStatus"] = "FINISHED" if fraction == 1 else "TRIGGERING"
        e.client.orders[cid] = {"clientOrderId": cid, "orderId": 99, "symbol": "AIAUSDT",
                                "status": "FILLED" if fraction == 1 else "PARTIALLY_FILLED",
                                "side": side, "executedQty": str(qty), "avgPrice": "101",
                                "reduceOnly": True}
        signed = e.position_side * (e.position_qty - qty)
        e.client.actual_positions = ([{"symbol": "AIAUSDT", "positionAmt": str(signed),
                                     "positionSide": "BOTH"}] if signed else [])
        return {"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "X": e.client.orders[cid]["status"],
                "s": "AIAUSDT", "c": cid, "i": 99, "t": 999, "S": side,
                "R": True, "cp": True, "l": str(qty),
                "L": "101", "n": "0.01", "rp": "-0.02"}}

    def test_valid_algo_new_and_working_do_not_halt(self):
        e = self.entered()
        for status in ("NEW", "WORKING", "NEW"):
            e.on_user_event(self._stop_event(e, status))
        self.assertEqual(e.state, "LONG")
        self.assertTrue(e.exchange_verified)

    def test_algo_identity_mismatch_or_cancel_halts_without_flat_mutation(self):
        e = self.entered()
        event = self._stop_event(e, "NEW")
        event["o"]["aid"] = 999
        e.on_user_event(event)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0.4"))
        e.on_user_event(self._stop_event(e, "CANCELED"))
        self.assertEqual(e.position_qty, D("0.4"))
        self.assertIsNotNone(e.stop_id)

    def test_trigger_sequence_settles_once_and_keeps_entries_disabled(self):
        e = self.entered()
        cid = e.stop_id
        fill = self._trigger_stop(e)
        for status in ("TRIGGERING", "TRIGGERED"):
            e.client.stops[cid]["algoStatus"] = status
            e.on_user_event(self._stop_event(e, status))
            self.assertEqual(e.position_qty, D("0.4"))
            self.assertEqual(e.state, "HALTED")
        e.client.stops[cid]["algoStatus"] = "FINISHED"
        e.on_user_event(fill)
        self.assertEqual(e.position_qty, D("0"))
        self.assertIsNone(e.stop_id)
        self.assertEqual(e.journal.intent_record(cid), ("protective_stop", "FILLED"))
        self.assertEqual(e.state, "HALTED")
        self.assertFalse(e.new_entries)
        self.assertEqual(len(e.client.sent), 1)
        before = (e.fees, e.realized, e.orders)
        e.on_user_event(fill)
        e.on_user_event({"e": "ALGO_UPDATE", "o": {"caid": cid, "X": "FINISHED"}})
        self.assertEqual((e.fees, e.realized, e.orders), before)
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='stop_settled'").fetchone()[0], 1)
        restarted = Engine(config(self.path), self.journal(), e.client)
        restarted.on_user_event(fill)
        self.assertEqual(restarted.fees, before[0])
        self.assertEqual(restarted.realized, before[1])
        self.assertEqual(restarted.orders, before[2])

    def test_account_flat_before_stop_fill_and_restart(self):
        e = self.entered()
        cid = e.stop_id
        fill = self._trigger_stop(e)
        e.client.stops[cid]["algoStatus"] = "TRIGGERED"
        e.on_user_event({"e": "ACCOUNT_UPDATE", "a": {"P": [{"s": "AIAUSDT", "pa": "0"}]}})
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0.4"))
        restarted = Engine(config(self.path), self.journal(), e.client)
        restarted.initialize()
        self.assertEqual(restarted.state, "HALTED")
        e.client.stops[cid]["algoStatus"] = "FINISHED"
        restarted.on_user_event(fill)
        self.assertEqual(restarted.position_qty, D("0.4"))
        self.assertEqual(restarted.state, "HALTED")
        self.assertTrue(restarted.journal.get("stop_requires_review"))
        self.assertTrue(restarted.settle_protective_stop(allow_review=True))
        self.assertEqual(restarted.position_qty, D("0"))
        self.assertEqual(restarted.journal.intent_record(cid), ("protective_stop", "FILLED"))

    def test_finished_algo_before_fill_waits_for_correlated_execution(self):
        e = self.entered()
        cid = e.stop_id
        fill = self._trigger_stop(e)
        e.on_user_event(self._stop_event(e, "FINISHED"))
        self.assertEqual(e.position_qty, D("0.4"))
        self.assertEqual(e.state, "HALTED")
        e.on_user_event(fill)
        self.assertEqual(e.position_qty, D("0"))
        self.assertEqual(e.journal.intent_record(cid), ("protective_stop", "FILLED"))

    def test_wrong_stop_execution_identity_cannot_book_fee_or_flat(self):
        e = self.entered()
        fill = self._trigger_stop(e)
        fill["o"]["S"] = "BUY"
        e.on_user_event(fill)
        self.assertEqual(e.position_qty, D("0.4"))
        self.assertEqual(e.fees, D("0"))
        self.assertTrue(e.journal.get("stop_requires_review"))

    def test_partial_stop_fill_and_pending_local_exit_never_auto_settle(self):
        e = self.entered()
        partial = self._trigger_stop(e, fraction=D("0.5"))
        e.on_user_event(partial)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0.4"))
        self.assertIsNotNone(e.stop_id)
        e.set_pending(e.journal.intent("exit"), "exit")
        full = self._trigger_stop(e)
        e.on_user_event(full)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.position_qty, D("0.4"))
        self.assertEqual(len(e.client.sent), 1)

    def test_read_only_recovery_audit_requires_full_history(self):
        e = self.entered()
        entry_id = e.client.sent[0][2]
        e.on_user_event({"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "s": "AIAUSDT",
                         "i": 1, "t": 10, "c": entry_id, "l": "0.4", "L": "100",
                         "n": "0.01", "rp": "0"}})
        stop_id = e.stop_id
        stop_fill = self._trigger_stop(e)
        e.on_user_event(stop_fill)
        e.client.history_trades = [
            {"id": 10, "orderId": 1, "qty": "0.4", "commission": "0.01", "commissionAsset": "USDT", "realizedPnl": "0"},
            {"id": 999, "orderId": 99, "qty": "0.4", "commission": "0.01", "commissionAsset": "USDT", "realizedPnl": "-0.02"}]
        readonly = Journal.open_read_only(str(self.path))
        self.addCleanup(readonly.db.close)
        self.assertTrue(audit_stop(readonly, e.client, "AIAUSDT")["passed"])
        e.client.history_trades.pop()
        bad = audit_stop(readonly, e.client, "AIAUSDT")
        self.assertFalse(bad["passed"])
        self.assertIn("trade_history_incomplete_or_unexpected_trade", bad["reasons"])
        self.assertEqual(readonly.intent_record(stop_id), ("protective_stop", "FILLED"))

    def test_legacy_stale_journal_can_settle_only_after_external_audit(self):
        e = self.entered()
        entry_id = e.client.sent[0][2]
        e.on_user_event({"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "s": "AIAUSDT",
                         "i": 1, "t": 10, "c": entry_id, "l": "0.4", "L": "100",
                         "n": "0.01", "rp": "0"}})
        stop_id = e.stop_id
        stop_fill = self._trigger_stop(e)
        e.on_user_event({"e": "ACCOUNT_UPDATE", "a": {"P": [{"s": "AIAUSDT", "pa": "0"}]}})
        e.on_user_event(stop_fill)
        self.assertEqual(e.position_qty, D("0.4"))
        e.client.history_trades = [
            {"id": 10, "orderId": 1, "qty": "0.4", "commission": "0.01", "commissionAsset": "USDT", "realizedPnl": "0"},
            {"id": 999, "orderId": 99, "qty": "0.4", "commission": "0.01", "commissionAsset": "USDT", "realizedPnl": "-0.02"}]
        readonly = Journal.open_read_only(str(self.path))
        self.addCleanup(readonly.db.close)
        self.assertTrue(audit_stop(readonly, e.client, "AIAUSDT")["passed"])
        fresh = Engine(config(self.path), self.journal(), e.client)
        fresh.initialize()
        self.assertEqual(fresh.state, "HALTED")
        self.assertTrue(fresh.settle_protective_stop(allow_review=True))
        self.assertTrue(fresh.reconcile())
        self.assertEqual(fresh.position_qty, D("0"))
        self.assertFalse(fresh.new_entries)
        self.assertEqual(fresh.journal.intent_record(stop_id), ("protective_stop", "FILLED"))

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

    def test_trailing_exit_returns_flat_but_first_session_blocks_second_entry(self):
        e = self.engine()
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000)
        e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "LONG")
        e.on_market(D("103"), 4000, 4000)
        e.on_market(D("101.9"), 5000, 5000)
        self.assertEqual(e.state, "FLAT")
        self.assertTrue(e.new_entries)
        self.assertIn("session_entry_limit_reached", e.entry_blocking_reasons())
        e.on_market(D("100"), 6000, 6000)
        e.on_market(D("104"), 7000, 7000)
        self.assertEqual(len(e.client.sent), 2)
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
        self.assertTrue(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])
        self.assertEqual(e.state, "FLAT")
        self.assertTrue(e.needs_fresh_anchor)
        with self.assertRaises(RuntimeError): e.update_config(config(self.path, "LIVE_SHADOW"))

    def test_single_5544ms_tick_is_discarded_without_disconnected_inference(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 1000, 1000)
        e.start()
        e.on_market(D("110"), 2000, 2100, dequeued_ms=4000,
                    queue_wait_ms=1900, queue_size=7, processed_ms=7544)
        self.assertEqual(e.state, "FLAT")
        self.assertTrue(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])
        self.assertTrue(e.needs_fresh_anchor)
        self.assertIsNone(e.shadow_pending)
        issue = e.journal.db.execute("SELECT payload FROM events WHERE kind='stale_market'").fetchone()[0]
        details = json.loads(issue)
        self.assertEqual((details["reason"], details["total_age_ms"]), ("event_too_old", 5544))
        self.assertEqual(details["exchange_to_receive_ms"], 100)
        self.assertEqual(details["queue_wait_ms"], 1900)
        self.assertEqual(details["dequeue_to_process_ms"], 3544)

    def test_stale_then_fresh_reanchors_without_losing_operator_arm(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("110"), 2000, 7544)
        self.assertTrue(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])
        with self.assertRaisesRegex(RuntimeError, "fresh market anchor missing"):
            e.start()
        e.on_market(D("101"), 8000, 8000)
        self.assertEqual(e.strategy.flat_anchor, D("101"))
        self.assertTrue(e.operator_armed)
        self.assertTrue(e.status()["entry_eligible"])
        self.assertEqual(e.state, "FLAT")
        self.assertIsNone(e.shadow_pending)

    def test_market_inactivity_blocks_entries_but_pong_keeps_stream_connected(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 1000, 1000); e.start()
        e.market_inactive(6001)
        self.assertEqual(e.state, "FLAT")
        self.assertTrue(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])
        self.assertTrue(e.needs_fresh_anchor)
        self.assertFalse(stream_heartbeat_stale(10.0, 20.0))
        self.assertTrue(stream_heartbeat_stale(10.0, 25.1))
        e.on_market(D("100"), 6002, 6002)
        self.assertTrue(e.operator_armed)
        self.assertTrue(e.status()["entry_eligible"])
        e.stop_new_entries()
        self.assertFalse(e.status()["entry_eligible"])
        e.on_market(D("103"), 6003, 6003)
        self.assertEqual(e.state, "FLAT")

    def test_queue_backlog_halts_and_cannot_open_from_delayed_price(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("110"), 2000, 2100, dequeued_ms=7200,
                    queue_wait_ms=5100, queue_size=8000, processed_ms=8000)
        self.assertEqual(e.state, "HALTED")
        self.assertFalse(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])
        self.assertIsNone(e.shadow_pending)
        self.assertEqual(e.journal.get("last_market_issue")["reason"], "queue_backlog")
        e.on_market(D("100"), 8001, 8001)
        self.assertFalse(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])

    def test_test_only_entry_uses_order_and_stop_path_once(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        self.assertFalse(e.operator_armed)
        e.journal.enqueue_command("test_entry_long")
        e.journal.claim_command()
        e.test_entry("LONG")
        self.assertEqual(e.state, "LONG")
        self.assertEqual(e.position_qty, D("0.1"))
        self.assertIsNotNone(e.stop_id)
        self.assertEqual(e.client.sent[0][0], "BUY")
        self.assertEqual(e.client.sent[0][1] * D("50"), D("5"))
        self.assertFalse(e.operator_armed)
        self.assertTrue(e.journal.get("test_only_cycle"))
        with self.assertRaisesRegex(RuntimeError, "second cycle"):
            e.test_entry("SHORT")
        e.close_position(manual=True)
        self.assertEqual(e.state, "FLAT")
        self.assertIsNone(e.stop_id)
        self.assertEqual(len(e.client.sent), 2)
        self.assertTrue(e.client.sent[-1][3])

    def test_test_only_entry_rejects_over_cap_and_shadow(self):
        e = self.engine()
        e.on_market(D("50"), 1000, 1000)
        with self.assertRaisesRegex(RuntimeError, "<=6 USDT"):
            e.test_entry("LONG")
        self.assertEqual(len(e.client.sent), 0)
        shadow = self.engine("LIVE_SHADOW")
        with self.assertRaisesRegex(RuntimeError, "Demo"):
            shadow.test_entry("LONG")

    def test_test_only_reservation_blocks_natural_entry_and_late_start(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        old_start = e.journal.enqueue_command("start")
        command = e.journal.enqueue_command("test_entry_long")
        self.assertEqual(e.journal.command_status()[1][2], "REJECTED")
        self.assertEqual(e.journal.command_status()[1][0], old_start)
        self.assertIn("test_only_entry_reserved", e.status()["entry_blocking_reasons"])
        e.on_market(D("49"), 2000, 2000)
        e.on_market(D("51"), 3000, 3000)
        self.assertEqual(e.state, "FLAT")
        self.assertEqual(e.client.sent, [])
        with self.assertRaisesRegex(RuntimeError, "Test-only cycle"):
            e.journal.enqueue_command("start")
        self.assertEqual(e.journal.claim_command(), (command, "test_entry_long"))
        e.test_entry("LONG")
        self.assertEqual(len(e.client.sent), 1)
        with self.assertRaisesRegex(RuntimeError, "test-only cycle reserved"):
            e.start()

    def test_test_only_reservation_wins_start_reconciliation_race(self):
        e = self.engine()
        e.on_market(D("50"), 1000, 1000)
        original = e.reconcile
        def reconcile_then_reserve():
            result = original()
            e.journal.enqueue_command("test_entry_long")
            return result
        e.reconcile = reconcile_then_reserve
        with self.assertRaisesRegex(RuntimeError, "arming blocked"):
            e.start()
        self.assertFalse(e.operator_armed)
        self.assertFalse(e.new_entries)
        self.assertTrue(e.journal.get("test_entry_reserved"))

    def test_test_only_duplicate_stale_and_restart_fail_closed(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        command = e.journal.enqueue_command("test_entry_long")
        with self.assertRaisesRegex(RuntimeError, "One test-only"):
            e.journal.enqueue_command("test_entry_short")
        with patch("bottrading.art_demo.time.monotonic", return_value=e.last_market_mono + 6):
            with self.assertRaisesRegex(RuntimeError, "market_price_not_fresh"):
                e.test_entry("LONG")
        self.assertEqual(e.client.sent, [])
        e.journal.recover_commands()
        self.assertEqual(e.journal.command_status()[0][0], command)
        self.assertEqual(e.journal.command_status()[0][2], "REJECTED")
        self.assertTrue(e.journal.get("test_entry_reserved"))
        restarted = Engine(e.cfg, self.journal(), FakeClient())
        restarted.initialize()
        with self.assertRaisesRegex(RuntimeError, "test-only cycle reserved"):
            restarted.start()

    def test_test_only_rejected_order_stays_halted_without_retry(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        e.journal.enqueue_command("test_entry_long")
        e.journal.claim_command()
        def rejected(*args, **kwargs):
            raise ValueError("exchange rejected market order")
        e.client.market_order = rejected
        with self.assertRaisesRegex(RuntimeError, "supervised reconciliation"):
            e.test_entry("LONG")
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.orders, 1)
        self.assertTrue(e.journal.get("test_only_cycle"))
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='order_request'").fetchone()[0], 1)
        with self.assertRaisesRegex(RuntimeError, "One test-only"):
            e.journal.enqueue_command("test_entry_long")

    def test_test_only_requires_current_market_lot_filter(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        e.journal.enqueue_command("test_entry_long")
        e.journal.claim_command()
        original = e.client.exchange_info
        def missing_market_filter():
            info = original()
            info["symbols"][0]["filters"] = [f for f in info["symbols"][0]["filters"] if f["filterType"] != "MARKET_LOT_SIZE"]
            return info
        e.client.exchange_info = missing_market_filter
        with self.assertRaisesRegex(RuntimeError, "sizing:ValueError"):
            e.test_entry("LONG")
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.client.sent, [])

    def test_slow_rest_preflight_does_not_block_market_consumer(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        stamp = now_ms(); e.on_market(D("50"), stamp, stamp)
        e.journal.enqueue_command("test_entry_long")
        original = e.client.exchange_info
        def slow_info():
            time.sleep(5.5)
            return original()
        e.client.exchange_info = slow_info
        async def scenario():
            jobs = []; market = asyncio.Queue(); user = asyncio.Queue()
            started = time.monotonic()
            await process_control(e, "unused.json", jobs)
            schedule_ms = (time.monotonic() - started) * 1000
            async def producer():
                for _ in range(18):
                    stamp = now_ms()
                    market.put_nowait(({"p": "50", "E": stamp}, stamp, time.monotonic()))
                    await asyncio.sleep(.3)
            produce = asyncio.create_task(producer())
            observed, waits = 0, []
            while not jobs[0][2].done() or not produce.done() or not market.empty():
                item = await next_stream_item(user, market)
                if item:
                    msg, received, enqueued = item
                    wait_ms = (time.monotonic() - enqueued) * 1000
                    waits.append(wait_ms)
                    process_market_message(e, msg, received, now_ms(), round(wait_ms), market.qsize())
                    observed += 1
            await complete_test_preflights(e, jobs, market, user)
            return schedule_ms, observed, latency_summary(waits)
        schedule_ms, observed, waits = asyncio.run(scenario())
        self.assertLess(schedule_ms, 500)
        self.assertEqual(observed, 18)
        self.assertLess(waits["max_ms"], 500)
        self.assertEqual(e.journal.command_status()[0][2], "DONE")
        self.assertEqual(len(e.client.sent), 1)
        self.assertEqual(e.state, "LONG")
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='stale_market'").fetchone()[0], 0)
        steps = {json.loads(row[0])["step"] for row in e.journal.db.execute("SELECT payload FROM events WHERE kind='test_preflight_step'")}
        if os.environ.get("ART_PREFLIGHT_BENCH_VERBOSE"):
            print(json.dumps({"schedule_ms": round(schedule_ms, 2), "market_events": observed,
                              "market_queue_wait_ms": waits, "stale_market_events": 0}))
        self.assertIn("exchange_info", steps)
        self.assertIn("reconciliation", steps)
        self.assertIn("safety_gate", steps)

    def test_preflight_rejects_stale_price_and_exchange_mismatch(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        stamp = now_ms(); e.on_market(D("50"), stamp, stamp)
        e.journal.enqueue_command("test_entry_long"); e.journal.claim_command()
        snapshot = collect_test_preflight(e.client, e.cfg.symbol)
        with patch("bottrading.art_demo.time.monotonic", return_value=e.last_market_mono + 6):
            with self.assertRaisesRegex(RuntimeError, "market_price_not_fresh"):
                e.test_entry("LONG", snapshot)
        self.assertEqual(e.client.sent, [])
        reasons = [json.loads(row[0])["reason_codes"] for row in e.journal.db.execute("SELECT payload FROM events WHERE kind='test_preflight_gate'")]
        self.assertTrue(any("market_price_not_fresh" in codes for codes in reasons))

        self.path = self.path.with_name("mismatch.sqlite3")
        other = self.engine()
        other.cfg = replace(other.cfg, max_notional=D("6"), max_orders=2)
        stamp = now_ms(); other.on_market(D("50"), stamp, stamp)
        other.journal.enqueue_command("test_entry_long"); other.journal.claim_command()
        other.client.actual_positions = [{"symbol": "AIAUSDT", "positionAmt": "1", "positionSide": "BOTH"}]
        mismatch = collect_test_preflight(other.client, other.cfg.symbol)
        with self.assertRaisesRegex(RuntimeError, "exchange_reconciliation_failed"):
            other.test_entry("LONG", mismatch)
        self.assertEqual(other.state, "HALTED")
        self.assertEqual(other.client.sent, [])

    def test_stop_during_background_preflight_prevents_dispatch(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        stamp = now_ms(); e.on_market(D("50"), stamp, stamp)
        e.journal.enqueue_command("test_entry_long")
        original = e.client.exchange_info
        def delayed():
            time.sleep(.2)
            return original()
        e.client.exchange_info = delayed
        async def scenario():
            jobs = []; market = asyncio.Queue(); user = asyncio.Queue()
            await process_control(e, "unused.json", jobs)
            e.journal.enqueue_command("stop_new_entries")
            await process_control(e, "unused.json", jobs)
            await jobs[0][2]
            await complete_test_preflights(e, jobs, market, user)
        asyncio.run(scenario())
        self.assertEqual(e.client.sent, [])
        statuses = {row[1]: row[2] for row in e.journal.command_status()}
        self.assertEqual(statuses["stop_new_entries"], "DONE")
        self.assertEqual(statuses["test_entry_long"], "REJECTED")

    def test_preflight_reports_equity_risk_reason_without_order(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        stamp = now_ms(); e.on_market(D("50"), stamp, stamp)
        e.journal.enqueue_command("test_entry_long"); e.journal.claim_command()
        e.client.account = lambda: {"totalMarginBalance": "4"}
        with self.assertRaisesRegex(RuntimeError, "insufficient_equity"):
            e.test_entry("LONG")
        self.assertEqual(e.client.sent, [])
        failures = [json.loads(row[0]) for row in e.journal.db.execute("SELECT payload FROM events WHERE kind='test_preflight_gate'")]
        self.assertTrue(any("insufficient_equity" in row.get("reason_codes", []) for row in failures))

    def test_harness_dry_run_and_confirm_without_strategy_start(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        current = now_ms()
        e.on_market(D("50"), current, current)
        publish_runtime(e, "test-runner")
        config_path = self.path.with_suffix(".json")
        config_path.write_text(json.dumps({"mode": "DEMO_TRADING", "symbol": "AIAUSDT",
                                           "max_notional": "6", "max_session_loss": "10",
                                           "max_orders": 2, "max_fee_budget": "2",
                                           "db_path": str(self.path)}), encoding="utf-8")
        arguments = ["harness", "--config", str(config_path), "--side", "LONG"]
        with patch("sys.argv", arguments), redirect_stdout(io.StringIO()) as output:
            art_demo_test_harness.main()
        plan = json.loads(output.getvalue())
        self.assertTrue(plan["dry_run"])
        self.assertTrue(plan["test_entry_ready"])
        self.assertFalse(e.operator_armed)
        self.assertEqual(e.journal.command_status(), [])
        with patch("sys.argv", arguments + ["--confirm-demo-test-entry", art_demo_test_harness.CONFIRM_PHRASE]), redirect_stdout(io.StringIO()):
            art_demo_test_harness.main()
        self.assertEqual(e.journal.command_status()[0][1:3], ("test_entry_long", "PENDING"))
        self.assertTrue(e.journal.get("test_entry_reserved"))
        self.assertEqual(e.client.sent, [])

    def test_stop_cancels_pending_test_entry_before_confirmed_done(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        entry_id = e.journal.enqueue_command("test_entry_long")
        stop_id = e.journal.enqueue_command("stop_new_entries")
        rows = {row[0]: row for row in e.journal.command_status()}
        self.assertEqual(rows[entry_id][2], "REJECTED")
        self.assertTrue(e.journal.get("test_entry_cancelled"))
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual({row[0]: row[2] for row in e.journal.command_status()}[stop_id], "DONE")
        self.assertEqual(e.client.sent, [])
        self.assertIsNone(e.journal.claim_command())
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            e.journal.enqueue_command("test_entry_short")

    def test_stop_race_before_dispatch_cancels_without_market_call(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        e.journal.enqueue_command("test_entry_long")
        e.journal.claim_command()
        begin = e.journal.begin_test_order_submission
        def stop_then_begin(cid):
            e.journal.enqueue_command("stop_new_entries")
            return begin(cid)
        e.journal.begin_test_order_submission = stop_then_begin
        with self.assertRaisesRegex(RuntimeError, "test_only_cancelled"):
            e.test_entry("LONG")
        self.assertEqual(e.client.sent, [])
        self.assertEqual(e.orders, 0)
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='order_request'").fetchone()[0], 0)
        self.assertEqual(e.journal.intents()[0][2], "CANCELED")

    def test_stop_after_dispatch_requires_supervised_recovery(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        e.journal.enqueue_command("test_entry_long")
        e.journal.claim_command()
        market = e.client.market_order
        def stop_during_market(*args, **kwargs):
            e.journal.enqueue_command("stop_new_entries")
            return market(*args, **kwargs)
        e.client.market_order = stop_during_market
        with self.assertRaisesRegex(RuntimeError, "supervised recovery"):
            e.test_entry("LONG")
        self.assertEqual(len(e.client.sent), 1)
        self.assertEqual(e.state, "HALTED")
        self.assertIsNotNone(e.stop_id)
        self.assertTrue(e.journal.get("test_stop_after_dispatch"))
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(e.journal.command_status()[0][2], "REJECTED")
        self.assertEqual(len(e.client.sent), 1)

    def test_stop_during_unknown_market_outcome_keeps_intent_for_audit(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        e.journal.enqueue_command("test_entry_long")
        e.journal.claim_command()
        e.client.fail_entry = True
        market = e.client.market_order
        def stop_then_timeout(*args, **kwargs):
            e.journal.enqueue_command("stop_new_entries")
            return market(*args, **kwargs)
        e.client.market_order = stop_then_timeout
        with self.assertRaisesRegex(RuntimeError, "supervised recovery"):
            e.test_entry("LONG")
        self.assertEqual(e.state, "HALTED")
        self.assertEqual(len(e.client.sent), 1)
        self.assertIsNotNone(e.pending_id)
        self.assertEqual(e.journal.unresolved()[0][0], e.pending_id)
        self.assertEqual(e.journal.db.execute("SELECT COUNT(*) FROM events WHERE kind='order_request'").fetchone()[0], 1)
        self.assertTrue(e.journal.get("test_stop_after_dispatch"))
        asyncio.run(process_control(e, "unused.json"))
        self.assertEqual(e.journal.command_status()[0][2], "REJECTED")
        self.assertEqual(len(e.client.sent), 1)

    def test_cancelled_test_entry_stays_cancelled_after_restart_and_emergency(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        e.on_market(D("50"), 1000, 1000)
        e.journal.enqueue_command("test_entry_long")
        e.journal.enqueue_command("stop_new_entries")
        emergency_id = e.journal.enqueue_command("emergency_stop")
        self.assertEqual(e.journal.claim_command(), (emergency_id, "emergency_stop"))
        self.assertTrue(e.journal.get("emergency_latched"))
        e.journal.recover_commands()
        restarted = Engine(e.cfg, self.journal(), FakeClient())
        restarted.initialize()
        self.assertTrue(restarted.journal.get("test_entry_cancelled"))
        self.assertTrue(restarted.journal.get("emergency_latched"))
        statuses = {row[1]: row[2] for row in restarted.journal.command_status()}
        self.assertEqual(statuses["test_entry_long"], "REJECTED")
        self.assertEqual(restarted.client.sent, [])

    def test_runtime_status_requires_fresh_heartbeat_and_process_evidence(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("50"), current, current); e.start()
        publish_runtime(e, "test-runner")
        snapshot = e.journal.get("runtime_snapshot")
        status = runtime_status(e.journal, e.cfg, checked_ms=snapshot["runner_heartbeat_ms"], process_probe=lambda pid: True)
        self.assertTrue(status["runner_alive"])
        self.assertTrue(status["entry_eligible"])
        self.assertFalse(runtime_status(e.journal, e.cfg, checked_ms=snapshot["runner_heartbeat_ms"], process_probe=lambda pid: False)["entry_eligible"])
        late = runtime_status(e.journal, e.cfg, checked_ms=snapshot["runner_heartbeat_ms"] + 4000, process_probe=lambda pid: True)
        self.assertFalse(late["runner_alive"])
        self.assertIn("runner_not_confirmed", late["entry_blocking_reasons"])

    def test_demo_session_deadline_disarms_flat_and_survives_restart(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        started = e.journal.get("session_started_ms")
        deadline = e.journal.get("session_deadline_ms")
        self.assertEqual(deadline - started, 30 * 60 * 1000)
        publish_runtime(e, "session-runner")
        snapshot = e.journal.get("runtime_snapshot")
        snapshot["runner_heartbeat_ms"] = deadline
        e.journal.set("runtime_snapshot", snapshot)
        reported = runtime_status(e.journal, e.cfg, checked_ms=deadline,
                                  process_probe=lambda pid: True)
        self.assertTrue(reported["runner_alive"])
        self.assertFalse(reported["entry_eligible"])
        self.assertFalse(reported["operator_armed"])
        self.assertTrue(reported["session_expired"])
        with patch("bottrading.art_demo.now_ms", return_value=deadline):
            e.session_tick()
            self.assertFalse(e.status()["entry_eligible"])
            self.assertIn("session_expired", e.status()["entry_blocking_reasons"])
        self.assertFalse(e.operator_armed)
        self.assertFalse(e.journal.get("operator_armed"))
        self.assertEqual(e.state, "FLAT")
        restarted = Engine(e.cfg, self.journal(), FakeClient())
        restarted.initialize()
        self.assertEqual(restarted.journal.get("session_deadline_ms"), deadline)
        self.assertTrue(restarted.journal.get("session_expired"))
        self.assertIn("session_expired", restarted.entry_blocking_reasons())

    def test_deadline_blocks_market_dispatch_after_slow_preflight(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        deadline = e.journal.get("session_deadline_ms")
        original_request = e.journal.event
        def expire_after_request(kind, **payload):
            original_request(kind, **payload)
            if kind == "order_request":
                e.journal.set("session_deadline_ms", now_ms() - 1)
        with patch.object(e.journal, "event", side_effect=expire_after_request):
            e.submit_entry("LONG", D("100"), current)
        self.assertEqual(e.client.sent, [])
        self.assertFalse(e.journal.unresolved())

    def test_runtime_entry_guard_rejects_without_intent_and_does_not_consume_order(self):
        e = self.engine()
        e.cfg = replace(e.cfg, entry_max_spread_ticks=D("2"), entry_quote_max_age_ms=5000)
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        e.on_quote(D("99.99"), D("100.02"), current, current)
        self.assertFalse(e.submit_entry("LONG", D("100"), current))
        e._entry_quality_future.result(timeout=2)
        self.assertFalse(e.submit_entry("LONG", D("100"), current))
        self.assertEqual(e.client.sent, [])
        self.assertIsNone(e.pending_id)
        self.assertEqual(e.journal.unresolved(), [])

    def test_valid_synchronized_snapshot_reaches_depth_stage(self):
        e = self.engine()
        e.cfg = replace(e.cfg, entry_max_spread_ticks=D("2"), entry_quote_max_age_ms=5000)
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.on_quote(D("99.99"), D("100.00"), current, current)
        result = e._quality_worker("LONG", current, current)
        self.assertEqual(result[0], [])
        self.assertTrue(result[3]["last_price_present"])
        self.assertTrue(result[3]["quote_bid_present"])
        self.assertTrue(result[3]["quote_ask_present"])
        self.assertTrue(result[3]["depth_attempted"])

    def test_quote_snapshot_is_atomic_for_worker_visibility(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.on_quote(D("99.99"), D("100.00"), current, current)
        entered = threading.Event()
        release = threading.Event()
        original = e._entry_guard_lock

        # Holding the same lock used by on_quote proves the writer cannot
        # publish a half-updated snapshot while a worker is reading it.
        original.acquire()
        done = threading.Event()
        def writer():
            e.on_quote(D("99.98"), D("100.01"), current + 1, current + 1)
            done.set()
        thread = threading.Thread(target=writer)
        thread.start()
        self.assertFalse(done.wait(0.05))
        original.release()
        self.assertTrue(done.wait(1))
        thread.join()
        self.assertEqual((e.quote_bid, e.quote_ask, e.quote_event_ms), (D("99.98"), D("100.01"), current + 1))

    def test_diagnostic_aggtrade_path_reaches_engine_strategy(self):
        cfg = replace(config(self.path, "LIVE_SHADOW"), db_path=str(self.path))
        e = Engine(cfg, self.journal(), None)
        e.initialize()
        e.operator_armed = True; e.new_entries = True; e.exchange_verified = True
        counters = {"market_received": 0, "market_parsed": 0, "market_processed": 0,
                    "market_rejected": 0, "strategy_observe": 0, "candidates": 0}
        t = now_ms()
        self.assertIsNone(process_aggtrade(e, {"e":"aggTrade", "p":"100", "E":t}, t, counters))
        self.assertIsNone(process_aggtrade(e, {"e":"aggTrade", "p":"99", "E":t+1}, t+1, counters))
        self.assertEqual(process_aggtrade(e, {"e":"aggTrade", "p":"101", "E":t+2}, t+2, counters), "LONG")
        self.assertEqual(counters["market_received"], 3)
        self.assertEqual(counters["market_parsed"], counters["market_processed"])
        self.assertEqual(counters["strategy_observe"], 3)
        self.assertEqual(counters["candidates"], 1)

    def test_diagnostic_completion_classification_fails_closed(self):
        base = {"market_parsed": 2, "market_processed": 2, "strategy_observe": 2,
                "quote_received": 3, "quote_processed": 3}
        self.assertEqual(classify_completion(base, []), "ZERO_SIGNAL")
        self.assertEqual(classify_completion(base, [{"depth_attempted": False}]), "BLOCKED_SIGNAL")
        self.assertEqual(classify_completion(base, [{"depth_attempted": True}]), "GUARD_REACHED_DEPTH")
        self.assertEqual(classify_completion({**base, "market_processed": 1}, []), "DATA_INCOMPLETE")
        self.assertEqual(classify_completion(base, [], errors=["reader:error"]), "DATA_INCOMPLETE")

    def test_diagnostic_run_cancels_blocked_readers_and_persists_completion(self):
        class BlockedSocket:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def recv(self):
                await asyncio.Event().wait()

        old_connect = live_diagnostic.websockets.connect
        live_diagnostic.websockets.connect = lambda *args, **kwargs: BlockedSocket()
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "diag.sqlite3"
            engine = Path(td) / "engine.sqlite3"
            try:
                asyncio.run(live_diagnostic.run(0.05, out_path=str(out), engine_path=str(engine)))
            finally:
                live_diagnostic.websockets.connect = old_connect
            db = sqlite3.connect(out)
            row = db.execute("select classification,payload from completion").fetchone()
            db.close()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], "ZERO_SIGNAL")

    def test_slow_depth_does_not_block_market_consumer_and_deadline_rejects(self):
        e = self.engine()
        e.cfg = replace(e.cfg, entry_max_spread_ticks=D("2"), entry_quote_max_age_ms=5000)
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        e.client.depth_delay = 5.5
        e.on_quote(D("99.99"), D("100.00"), current, current)
        started = time.monotonic()
        self.assertFalse(e.submit_entry("LONG", D("100"), current))
        e.on_market(D("101"), current + 1, current + 1)
        self.assertLess(time.monotonic() - started, 1.0)
        e.journal.set("session_deadline_ms", now_ms() - 1)
        e._entry_quality_future.result(timeout=7)
        self.assertFalse(e.submit_entry("LONG", D("100"), current))
        self.assertEqual(e.client.sent, [])
        self.assertEqual(e.journal.unresolved(), [])

    def test_shutdown_cancels_pending_quality_without_dispatch(self):
        e = self.engine()
        e.cfg = replace(e.cfg, entry_max_spread_ticks=D("2"), entry_quote_max_age_ms=5000)
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        e.client.depth_delay = 1.0
        e.on_quote(D("99.99"), D("100.00"), current, current)
        e.submit_entry("LONG", D("100"), current)
        future = e._entry_quality_future
        e.shutdown_entry_quality()
        future.result(timeout=3)
        self.assertEqual(e.client.sent, [])
        self.assertEqual(e.journal.unresolved(), [])

    def test_deadline_does_not_block_exit_or_protective_stop(self):
        e = self.entered()
        stop_id = e.stop_id
        e.journal.set("session_deadline_ms", now_ms() - 1)
        e.session_tick()
        self.assertEqual(e.state, "LONG")
        self.assertEqual(e.stop_id, stop_id)
        self.assertFalse(e.operator_armed)
        self.assertTrue(e.close_position(manual=True))
        self.assertEqual(e.state, "FLAT")

    def test_extension_requires_disarmed_signed_flat_and_caps_at_sixty_minutes(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        with self.assertRaisesRegex(RuntimeError, "DISARMED"):
            e.extend_session()
        e.stop_new_entries()
        e.extend_session()
        self.assertEqual(e.journal.get("session_deadline_ms") - e.journal.get("session_started_ms"), 60 * 60 * 1000)
        self.assertFalse(e.operator_armed)
        with self.assertRaisesRegex(RuntimeError, "extension requires"):
            e.extend_session()

    def test_clock_rollback_and_emergency_remain_fail_closed(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        observed = e.journal.get("session_last_observed_ms")
        with patch("bottrading.art_demo.now_ms", return_value=observed - 2000):
            e.session_tick()
        self.assertTrue(e.journal.get("session_expired"))
        self.assertFalse(e.operator_armed)
        e.emergency_stop()
        with self.assertRaises(RuntimeError):
            e.extend_session()

    def test_test_only_reservation_has_same_deadline_and_fresh_tick_cannot_rearm(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_notional=D("6"), max_orders=2)
        current = now_ms()
        e.on_market(D("50"), current, current)
        e.journal.enqueue_command("test_entry_long")
        deadline = e.journal.get("session_deadline_ms")
        self.assertEqual(deadline - e.journal.get("session_started_ms"), 30 * 60 * 1000)
        with patch("bottrading.art_demo.now_ms", return_value=deadline):
            e.session_tick()
        e.on_market(D("51"), current + 1, current + 1)
        self.assertIn("session_expired", e.entry_blocking_reasons(for_test=True))
        self.assertEqual(e.client.sent, [])
        restarted = Engine(e.cfg, self.journal(), FakeClient())
        restarted.initialize()
        self.assertEqual(restarted.journal.get("session_deadline_ms"), deadline)
        self.assertFalse(restarted.operator_armed)

    def test_extension_refuses_exchange_exposure(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("100"), current, current)
        e.start()
        e.stop_new_entries()
        e.client.actual_positions = [{"symbol": "AIAUSDT", "positionAmt": "1", "positionSide": "BOTH"}]
        with self.assertRaisesRegex(RuntimeError, "signed exchange FLAT"):
            e.extend_session()
        self.assertFalse(e.journal.get("session_extended"))

    def test_stopped_status_uses_persisted_expiry_recovery_not_stale_snapshot(self):
        e, stop_id = self.expiry_case()
        publish_runtime(e, "old-runner")
        old_snapshot = e.journal.get("runtime_snapshot")
        self.assertEqual(old_snapshot["protective_stop_id"], stop_id)
        evidence = audit_expired_stop(e.journal, e.client, e.cfg)["evidence"]
        e.journal.finish_verified_stop_expiry(stop_id, evidence)
        stopped = runtime_status(e.journal, e.cfg,
                                 checked_ms=old_snapshot["runner_heartbeat_ms"],
                                 process_probe=lambda pid: False)
        self.assertFalse(stopped["runner_alive"])
        self.assertEqual(stopped["state"], "HALTED")
        self.assertEqual((stopped["position_qty"], stopped["position_side"]), ("0", 0))
        self.assertIsNone(stopped["protective_stop_id"])
        self.assertEqual(stopped["protective_stop_status"], "EXPIRED")
        self.assertEqual(stopped["protective_stop_terminal_reason"], "EXPIRED_AFTER_FLAT_VERIFIED")
        self.assertFalse(stopped["exchange_verified"])
        self.assertFalse(stopped["operator_armed"])
        self.assertFalse(stopped["entry_eligible"])
        self.assertEqual(stopped["entry_blocking_reasons"], ["runner_not_confirmed"])
        self.assertEqual(e.journal.get("runtime_snapshot"), old_snapshot)

    def test_active_status_retains_runtime_snapshot_fields(self):
        e = self.engine()
        current = now_ms()
        e.on_market(D("50"), current, current)
        e.start()
        publish_runtime(e, "active-runner")
        snap = e.journal.get("runtime_snapshot")
        active = runtime_status(e.journal, e.cfg,
                                checked_ms=snap["runner_heartbeat_ms"],
                                process_probe=lambda pid: True)
        self.assertTrue(active["runner_alive"])
        self.assertTrue(active["entry_eligible"])
        self.assertEqual(active["state"], snap["state"])
        self.assertEqual(active["protective_stop_id"], snap["protective_stop_id"])

    def test_out_of_order_market_event_cannot_change_anchor_or_open(self):
        e = self.engine("LIVE_SHADOW")
        e.on_market(D("100"), 2000, 2000); e.start()
        e.on_market(D("110"), 1500, 2100)
        self.assertTrue(e.operator_armed)
        self.assertFalse(e.status()["entry_eligible"])
        self.assertTrue(e.needs_fresh_anchor)
        self.assertIsNone(e.shadow_pending)
        self.assertEqual(e.journal.get("last_market_issue")["reason"], "out_of_order")

    def test_start_rejection_reasons_are_specific(self):
        e = self.engine()
        with self.assertRaisesRegex(RuntimeError, "fresh market anchor missing"):
            e.start()
        e.on_market(D("100"), 1000, 1000)
        with patch("bottrading.art_demo.time.monotonic", return_value=e.last_market_mono + 6):
            with self.assertRaisesRegex(RuntimeError, "latest valid market price is not fresh"):
                e.start()
        e.client.orders["orphan"] = {"status": "NEW"}
        with self.assertRaisesRegex(RuntimeError, "exchange reconciliation failed"):
            e.start()
        e.client.orders.clear()
        e.halt("operator review")
        with self.assertRaisesRegex(RuntimeError, "state=HALTED"):
            e.start()

    def test_fill_event_deduplicates_fee_and_protective_update_halts(self):
        e = self.engine()
        cid = e.journal.intent("entry")
        msg = {"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "s": "AIAUSDT", "i": 7,
               "t": 9, "n": "0.02", "rp": "0.1", "c": cid, "l": "1", "L": "100"}}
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

    def test_max_orders_two_is_entry_plus_stop_not_full_lifecycle_cap(self):
        e = self.engine()
        e.cfg = replace(e.cfg, max_orders=2)
        e.on_market(D("100"), 1000, 1000); e.start()
        e.on_market(D("99"), 2000, 2000); e.on_market(D("101"), 3000, 3000)
        self.assertEqual(e.state, "LONG")
        self.assertTrue(e.close_position(manual=True))
        self.assertEqual(e.orders, 3)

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
            e.on_market(D("10") if i % 2 else D("9.9"), 1000 + i, 1000 + i)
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

    def test_periodic_slow_rest_keeps_market_fifo_and_blocks_entry(self):
        e = self.engine()
        original = e.client.positions
        def slow_positions():
            time.sleep(5.5)
            return original()
        e.client.positions = slow_positions
        async def scenario():
            periodic = PeriodicReconciliation(e)
            market = asyncio.Queue()
            seen = []
            waits = []
            self.assertTrue(periodic.start())
            self.assertFalse(periodic.start())  # no overlapping GETs
            index = 0
            until = time.monotonic() + 8
            while not periodic.task.done() and time.monotonic() < until:
                event_ms = now_ms()
                market.put_nowait((index, event_ms, time.monotonic()))
                await asyncio.sleep(0.01)
                number, event_ms, enqueued = market.get_nowait()
                waits.append((time.monotonic() - enqueued) * 1000)
                e.on_market(D("100"), event_ms, event_ms, processed_ms=now_ms())
                seen.append(number)
                self.assertEqual(e.state, "FLAT")
                self.assertFalse(e.exchange_verified)
                index += 1
            self.assertGreater(len(seen), 300)
            self.assertEqual(seen, list(range(len(seen))))
            self.assertLess(max(waits), 5000)
            print("periodic_stress", {"events": len(seen),
                                      "queue_wait_ms": latency_summary(waits),
                                      "rest_delay_ms": 5500})
            await periodic.task
            periodic.poll()
            self.assertTrue(e.exchange_verified)
            self.assertFalse(periodic.engine.periodic_reconcile_pending)
        asyncio.run(scenario())
        self.assertFalse(e.client.sent)

    def test_periodic_discards_snapshot_after_lifecycle_change(self):
        e = self.engine()
        gate = threading.Event()
        began = threading.Event()
        original = e.client.positions
        def held_positions():
            began.set()
            gate.wait(2)
            return original()
        e.client.positions = held_positions
        async def scenario():
            periodic = PeriodicReconciliation(e)
            periodic.start()
            await asyncio.to_thread(began.wait, 1)
            e.journal.event("order_request", action="entry", client_id="fake")
            gate.set()
            await periodic.task
            periodic.poll()
            self.assertFalse(e.exchange_verified)
            self.assertTrue(periodic.needs_retry)
            self.assertFalse(e.client.sent)
        asyncio.run(scenario())

    def test_periodic_failure_halts_and_shutdown_drains_worker(self):
        e = self.engine()
        def failed_positions():
            raise TimeoutError("signed GET timeout")
        e.client.positions = failed_positions
        async def scenario():
            periodic = PeriodicReconciliation(e)
            periodic.start()
            await asyncio.sleep(0.02)
            periodic.poll()
            self.assertEqual(e.state, "HALTED")
            self.assertFalse(e.exchange_verified)
            self.assertFalse(periodic.needs_retry)
            await periodic.shutdown()
        asyncio.run(scenario())


if __name__ == "__main__": unittest.main()
