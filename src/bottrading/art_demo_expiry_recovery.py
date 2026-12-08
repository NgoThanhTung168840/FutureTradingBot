"""Verified local recovery for an expired Demo protective stop; never writes exchange state."""

import argparse
import hashlib
import json
import os
import sqlite3
from decimal import Decimal
from pathlib import Path

from .art_demo import DEMO_REST, DemoClient, Journal, Settings, now_ms, runtime_status


def _event(journal, kind, cid=None):
    for ts, raw in journal.db.execute("SELECT ts_ms,payload FROM events WHERE kind=? ORDER BY id DESC", (kind,)):
        value = json.loads(raw)
        if cid is None or value.get("client_id") == cid:
            return ts, value
    return None, None


def audit_expired_stop(journal, client, cfg):
    """Fail closed unless journal and signed GET results describe one complete flat cycle."""
    reasons = []
    if cfg.mode != "DEMO_TRADING" or DEMO_REST != "https://demo-fapi.binance.com":
        return {"passed": False, "reasons": ["demo_endpoint_required"]}
    intents = journal.intents()
    entries = [cid for cid, kind, status in intents if kind == "entry" and status == "FILLED"]
    exits = [cid for cid, kind, status in intents if kind == "exit" and status == "FILLED"]
    stops = [cid for cid, kind, status in intents if kind == "protective_stop" and status == "ACTIVE"]
    if len(intents) != 3 or len(entries) != 1 or len(exits) != 1 or len(stops) != 1:
        return {"passed": False, "reasons": ["expected_one_filled_entry_exit_and_active_stop"]}
    entry_id, exit_id, stop_id = entries[0], exits[0], stops[0]
    if (journal.get("state") != "HALTED" or journal.get("stop_id") != stop_id or
            Decimal(str(journal.get("position_qty", "0"))) != 0 or journal.get("pending_id") or
            journal.get("operator_armed", False) or journal.get("emergency_latched", False)):
        reasons.append("local_state_not_recoverable")
    if journal.db.execute("SELECT 1 FROM commands WHERE status IN ('PENDING','PROCESSING','UNCERTAIN') LIMIT 1").fetchone():
        reasons.append("unresolved_control_command")
    _, metadata = _event(journal, "run_metadata")
    if not metadata or metadata.get("environment") != "DEMO_TRADING" or metadata.get("symbol") != cfg.symbol:
        reasons.append("journal_environment_or_symbol_mismatch")
    entry_ts, entry_request = _event(journal, "order_request", entry_id)
    exit_ts, exit_request = _event(journal, "order_request", exit_id)
    stop_ts, stop_request = _event(journal, "stop_request", stop_id)
    _, stop_ack = _event(journal, "stop_ack", stop_id)
    if not all((entry_ts, exit_ts, stop_ts, entry_request, exit_request, stop_request, stop_ack)):
        reasons.append("placement_or_exit_journal_evidence_missing")
    elif (entry_request.get("action") != "entry" or stop_request.get("close_position") is not True or
          stop_ack.get("response", {}).get("clientAlgoId", stop_id) != stop_id):
        reasons.append("journal_order_or_stop_identity_mismatch")
    if not journal.db.execute("SELECT 1 FROM events WHERE kind='error' AND payload LIKE '%Unknown outcome for /fapi/v1/algoOrder%' LIMIT 1").fetchone():
        reasons.append("delete_unknown_evidence_missing")
    expired_events = [json.loads(raw).get("message", {}).get("o", {}) for (raw,) in journal.db.execute(
        "SELECT payload FROM events WHERE kind='user_stream' ORDER BY id")]
    if not any(o.get("caid") == stop_id and o.get("X") == "EXPIRED" for o in expired_events):
        reasons.append("algo_expired_event_missing")
    if reasons:
        return {"passed": False, "reasons": reasons}
    start_ms, end_ms = min(entry_ts, stop_ts) - 60_000, now_ms()
    if end_ms - start_ms > 3 * 24 * 3600_000:
        return {"passed": False, "reasons": ["audit_window_too_large"]}
    client.sync_time()
    positions = client.positions()
    regular = client.open_orders()
    algos = client.open_algo_orders()
    entry = client.order(cfg.symbol, entry_id)
    exit_order = client.order(cfg.symbol, exit_id)
    stop = client.algo_order(stop_id)
    history = client.all_orders(cfg.symbol, start_ms, end_ms)
    trades = client.user_trades(cfg.symbol, start_ms, end_ms)
    if not isinstance(history, list) or not isinstance(trades, list) or len(history) >= 1000 or len(trades) >= 1000:
        return {"passed": False, "reasons": ["history_incomplete_or_unpaged"]}
    if any(Decimal(str(p.get("positionAmt", "0"))) != 0 for p in positions) or regular or algos:
        reasons.append("exchange_exposure_or_open_orders")
    expected_side = stop_request["side"]
    algo_id = stop_ack.get("response", {}).get("algoId")
    if (not algo_id or stop.get("clientAlgoId") != stop_id or str(stop.get("algoId")) != str(algo_id) or
            stop.get("symbol") != cfg.symbol or stop.get("algoStatus") != "EXPIRED" or
            stop.get("side") != expected_side or stop.get("orderType") != "STOP_MARKET" or
            stop.get("closePosition") is not True or
            str(stop.get("actualOrderId") or "") != "" or
            Decimal(str(stop.get("actualQty") or "0")) != 0 or
            Decimal(str(stop.get("triggerTime") or "0")) != 0):
        reasons.append("algo_identity_terminal_or_trigger_mismatch")
    qty = Decimal(str(entry.get("executedQty", "0")))
    entry_side = "BUY" if expected_side == "SELL" else "SELL"
    if (expected_side not in {"SELL", "BUY"} or entry_request.get("side") != entry_side or
            entry.get("clientOrderId") != entry_id or entry.get("symbol") != cfg.symbol or
            entry.get("status") != "FILLED" or entry.get("side") != entry_side or qty <= 0):
        reasons.append("entry_order_mismatch")
    if (exit_request.get("action") != "exit" or exit_request.get("reduce_only") is not True or
            exit_request.get("side") != expected_side or
            Decimal(str(exit_request.get("quantity", "0"))) != qty or
            exit_order.get("clientOrderId") != exit_id or exit_order.get("symbol") != cfg.symbol or
            exit_order.get("status") != "FILLED" or exit_order.get("side") != expected_side or
            exit_order.get("reduceOnly") is not True or
            Decimal(str(exit_order.get("executedQty", "0"))) != qty or
            Decimal(str(exit_order.get("avgPrice", "0"))) <= 0):
        reasons.append("exit_order_mismatch")
    order_ids = {str(entry.get("orderId")), str(exit_order.get("orderId"))}
    if (len(history) != 2 or {str(o.get("clientOrderId")) for o in history} != {entry_id, exit_id} or
            {str(o.get("orderId")) for o in history} != order_ids or
            any(o.get("status") != "FILLED" for o in history)):
        reasons.append("unexpected_or_missing_order_history")
    if not trades or {str(t.get("orderId")) for t in trades} != order_ids:
        reasons.append("unexpected_or_missing_trade_history")
    journal_fills = {(str(order_id), str(trade_id)) for order_id, trade_id in journal.db.execute(
        "SELECT order_id,trade_id FROM fills WHERE symbol=?", (cfg.symbol,))}
    trade_keys = {(str(t.get("orderId")), str(t.get("id"))) for t in trades}
    if len(trade_keys) != len(trades) or trade_keys != journal_fills:
        reasons.append("trade_ids_mismatch_or_duplicate")
    for order_id in order_ids:
        if sum((Decimal(str(t.get("qty", "0"))) for t in trades if str(t.get("orderId")) == order_id), Decimal(0)) != qty:
            reasons.append("trade_quantity_mismatch")
            break
    if any(t.get("commissionAsset") != "USDT" for t in trades):
        reasons.append("trade_commission_asset_mismatch")
    fee = sum((Decimal(str(t.get("commission", "0"))) for t in trades), Decimal(0))
    gross = sum((Decimal(str(t.get("realizedPnl", "0"))) for t in trades), Decimal(0))
    if fee != Decimal(str(journal.get("fees", "0"))) or gross - fee != Decimal(str(journal.get("realized", "0"))):
        reasons.append("fee_or_pnl_mismatch")
    if reasons:
        return {"passed": False, "reasons": sorted(set(reasons))}
    evidence = {"audited_ms": now_ms(), "symbol": cfg.symbol, "entry_client_id": entry_id,
                "exit_client_id": exit_id, "stop_client_id": stop_id, "algo_id": str(algo_id),
                "entry_order_id": str(entry.get("orderId")), "exit_order_id": str(exit_order.get("orderId")),
                "quantity": str(qty), "exit_avg_price": str(exit_order.get("avgPrice")),
                "algo_status": "EXPIRED", "delete_outcome": "UNKNOWN",
                "position_nonzero_count": 0, "open_regular_count": 0, "open_algo_count": 0,
                "trade_count": len(trades), "trade_keys": sorted([list(x) for x in trade_keys]),
                "fees_usdt": str(fee), "gross_realized_usdt": str(gross)}
    evidence["digest_sha256"] = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    return {"passed": True, "reasons": [], "terminal_reason": "EXPIRED_AFTER_FLAT_VERIFIED",
            "evidence": evidence}


def main():
    parser = argparse.ArgumentParser(description="Demo protective expiry audit; dry-run by default")
    parser.add_argument("--config", required=True)
    parser.add_argument("--apply-local-recovery", action="store_true")
    parser.add_argument("--confirm-runner-stopped", action="store_true")
    parser.add_argument("--confirm-expired-recovery", action="store_true")
    args = parser.parse_args()
    cfg = Settings.load(args.config)
    if args.apply_local_recovery and not (args.confirm_runner_stopped and args.confirm_expired_recovery):
        raise SystemExit("Local recovery requires both explicit confirmations")
    key, secret = os.environ.get("BINANCE_DEMO_API_KEY"), os.environ.get("BINANCE_DEMO_API_SECRET")
    if not key or not secret:
        raise SystemExit("Demo credentials absent; no API request or journal mutation performed")
    read_only = Journal.open_read_only(cfg.db_path)
    try:
        if runtime_status(read_only, cfg)["runner_alive"]:
            raise SystemExit("Runner is alive; stop it before recovery audit")
        client = DemoClient(key, secret)
        try:
            result = audit_expired_stop(read_only, client, cfg)
        except Exception as exc:
            result = {"passed": False, "reasons": ["signed_audit_failed"], "error_type": type(exc).__name__}
    finally:
        read_only.db.close()
    if args.apply_local_recovery and result["passed"]:
        journal = Journal.__new__(Journal)
        journal.db = sqlite3.connect(Path(cfg.db_path).resolve().as_uri() + "?mode=rw", uri=True)
        try:
            if runtime_status(journal, cfg)["runner_alive"]:
                raise RuntimeError("Runner became alive during audit")
            refreshed = audit_expired_stop(journal, client, cfg)
            if not refreshed["passed"]:
                raise RuntimeError("Signed re-audit failed before local recovery")
            journal.finish_verified_stop_expiry(refreshed["evidence"]["stop_client_id"], refreshed["evidence"])
            result = refreshed
            result["local_recovery"] = "HALTED_entries_disabled_EXPIRED_AFTER_FLAT_VERIFIED"
        except Exception as exc:
            result = {"passed": False, "reasons": ["local_recovery_failed"], "error_type": type(exc).__name__}
        finally:
            journal.db.close()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
