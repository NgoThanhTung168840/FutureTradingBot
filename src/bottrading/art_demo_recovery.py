"""Explicit, read-only Demo stop audit and guarded local journal recovery.

No exchange mutation endpoint is called from this module.
"""
import argparse
import json
import os
from decimal import Decimal

from .art_demo import DemoClient, Engine, Journal, Settings


def audit_stop(journal: Journal, client: DemoClient, symbol: str) -> dict:
    """Require matching terminal Algo, regular order, trades, and flat account."""
    reasons = []
    stops = [(cid, status) for cid, kind, status in journal.intents() if kind == "protective_stop"]
    entries = [(cid, status) for cid, kind, status in journal.intents() if kind == "entry"]
    if len(stops) != 1 or len(entries) != 1:
        return {"passed": False, "reasons": ["expected_one_entry_and_one_protective_stop"]}
    stop_id, stop_status = stops[0]
    entry_id, entry_status = entries[0]
    events = journal.db.execute("SELECT MIN(ts_ms),MAX(ts_ms) FROM events").fetchone()
    if events[0] is None or events[1] - events[0] > 5 * 24 * 3600_000:
        return {"passed": False, "reasons": ["journal_time_window_invalid"]}
    start_ms, end_ms = max(0, events[0] - 3600_000), events[1] + 3600_000
    client.sync_time()
    positions = [p for p in client.positions() if Decimal(str(p["positionAmt"])) != 0]
    regular = client.open_orders()
    algos = client.open_algo_orders()
    stop = client.algo_order(stop_id)
    entry_order = client.order(symbol, entry_id)
    stop_order = client.order(symbol, stop_id)
    history = client.all_orders(symbol, start_ms, end_ms)
    trades = client.user_trades(symbol, start_ms, end_ms)
    if not isinstance(history, list) or not isinstance(trades, list) or len(history) >= 1000 or len(trades) >= 1000:
        reasons.append("history_schema_or_pagination_incomplete")
        history, trades = [], []
    if positions or regular or algos:
        reasons.append("account_not_flat_or_orders_open")
    if (stop.get("clientAlgoId") != stop_id or stop.get("symbol") != symbol or
            stop.get("algoStatus") != "FINISHED" or stop.get("orderType") != "STOP_MARKET" or
            stop.get("closePosition") is not True or
            (journal.expected_algo_id(stop_id) is not None and
             str(stop.get("algoId")) != str(journal.expected_algo_id(stop_id)))):
        reasons.append("protective_algo_not_verified_finished")
    expected_qty = Decimal(str(entry_order.get("executedQty", "0")))
    local_qty = Decimal(str(journal.get("position_qty", "0")))
    if expected_qty <= 0 or local_qty not in (Decimal("0"), expected_qty):
        reasons.append("journal_or_entry_quantity_mismatch")
    if (stop_order.get("clientOrderId") != stop_id or stop_order.get("symbol") != symbol or
            stop_order.get("status") != "FILLED" or stop_order.get("reduceOnly") is not True or
            stop_order.get("side") != stop.get("side") or
            Decimal(str(stop_order.get("executedQty", "0"))) != expected_qty or
            Decimal(str(stop_order.get("avgPrice", "0"))) <= 0):
        reasons.append("triggered_order_not_verified_full_fill")
    if (entry_order.get("clientOrderId") != entry_id or entry_order.get("status") != "FILLED" or
            entry_order.get("symbol") != symbol or
            entry_order.get("side") != ("BUY" if stop.get("side") == "SELL" else "SELL") or
            Decimal(str(entry_order.get("executedQty", "0"))) != expected_qty):
        reasons.append("entry_order_mismatch")
    matching = {str(o.get("clientOrderId")): o for o in history}
    if (set(matching) != {entry_id, stop_id} or
            any(o.get("status") != "FILLED" for o in matching.values()) or
            (entry_id in matching and str(matching[entry_id].get("orderId")) != str(entry_order.get("orderId"))) or
            (stop_id in matching and str(matching[stop_id].get("orderId")) != str(stop_order.get("orderId")))):
        reasons.append("order_history_incomplete_or_unexpected_order")
    expected_order_ids = {str(entry_order.get("orderId")), str(stop_order.get("orderId"))}
    if len(trades) != 2 or {str(t.get("orderId")) for t in trades} != expected_order_ids:
        reasons.append("trade_history_incomplete_or_unexpected_trade")
    journal_fills = {(str(a), str(b)) for a, b in journal.db.execute("SELECT order_id,trade_id FROM fills WHERE symbol=?", (symbol,))}
    if {(str(t.get("orderId")), str(t.get("id"))) for t in trades} != journal_fills:
        reasons.append("trade_ids_differ_from_journal")
    if trades:
        if any(t.get("commissionAsset") != "USDT" for t in trades):
            reasons.append("trade_commission_asset_unexpected")
        qty_by_order = {oid: sum((Decimal(str(t.get("qty", "0"))) for t in trades if str(t.get("orderId")) == oid), Decimal("0")) for oid in expected_order_ids}
        if any(qty_by_order.get(oid) != expected_qty for oid in expected_order_ids):
            reasons.append("trade_quantities_do_not_match")
        fee = sum((Decimal(str(t.get("commission", "0"))) for t in trades), Decimal("0"))
        pnl = sum((Decimal(str(t.get("realizedPnl", "0"))) for t in trades), Decimal("0"))
        if fee != Decimal(str(journal.get("fees", "0"))) or pnl - fee != Decimal(str(journal.get("realized", "0"))):
            reasons.append("fee_or_realized_pnl_differs_from_journal")
    return {"passed": not reasons, "reasons": reasons,
            "journal": {"state": journal.get("state"), "position_qty": str(local_qty),
                        "stop_intent_status": stop_status, "entry_intent_status": entry_status},
            "exchange": {"nonzero_positions": len(positions), "open_regular": len(regular),
                         "open_algo": len(algos), "algo_status": stop.get("algoStatus"),
                         "entry_status": entry_order.get("status"), "stop_order_status": stop_order.get("status"),
                         "history_orders": len(history), "history_trades": len(trades)}}


def main():
    parser = argparse.ArgumentParser(description="Binance Demo read-only stop audit; optional local-only recovery")
    parser.add_argument("--config", required=True)
    parser.add_argument("--apply-local-recovery", action="store_true")
    parser.add_argument("--confirm-runner-stopped", action="store_true")
    args = parser.parse_args()
    cfg = Settings.load(args.config)
    if cfg.mode != "DEMO_TRADING":
        raise ValueError("Demo config required")
    if args.apply_local_recovery and not args.confirm_runner_stopped:
        raise ValueError("Local recovery requires explicit confirmation that the bot runner is stopped")
    key = os.environ.get("BINANCE_DEMO_API_KEY", "")
    secret = os.environ.get("BINANCE_DEMO_API_SECRET", "")
    if not key or not secret:
        raise SystemExit("Demo credentials absent in this process; no API request or local recovery performed")
    client = DemoClient(key, secret)
    journal = Journal(cfg.db_path) if args.apply_local_recovery else Journal.open_read_only(cfg.db_path)
    try:
        try:
            result = audit_stop(journal, client, cfg.symbol)
        except Exception as exc:
            result = {"passed": False, "reasons": ["demo_read_only_query_failed"],
                      "error_type": type(exc).__name__}
        if args.apply_local_recovery and result["passed"]:
            engine = Engine(cfg, journal, client)
            if engine.state != "HALTED" or journal.get("state") != "HALTED" or engine.pending_id:
                result["passed"] = False
                result["reasons"].append("local_state_not_halted_or_pending")
            elif not engine.settle_protective_stop(allow_review=True) or not engine.reconcile():
                result["passed"] = False
                result["reasons"].append("local_settlement_or_reconciliation_failed")
            else:
                result["local_recovery"] = "FLAT_verified_HALTED_entries_disabled"
        print(json.dumps(result, indent=2))
    finally:
        journal.db.close()


if __name__ == "__main__":
    main()
