"""Read-only summary of one supervised Demo journal; never calls exchange APIs."""

import argparse
import json
from decimal import Decimal

from .art_demo import Journal, Settings


UNAVAILABLE = "UNAVAILABLE"


def summarize_session(journal: Journal) -> dict:
    events = [(ts, kind, json.loads(raw)) for ts, kind, raw in journal.db.execute(
        "SELECT ts_ms,kind,payload FROM events ORDER BY id")]
    by_kind = {}
    for ts, kind, payload in events:
        by_kind.setdefault(kind, []).append((ts, payload))
    requests = {p["client_id"]: (ts, p) for ts, p in by_kind.get("order_request", [])
                if p.get("client_id")}
    acks = {p["client_id"]: ts for ts, p in by_kind.get("order_ack", [])
            if p.get("client_id")}
    fills = {}
    for ts, p in by_kind.get("fill", []):
        fills.setdefault(p["client_id"], []).append((ts, p))
    signals = [(ts, p) for ts, p in by_kind.get("signal", [])]
    test_reference = {p.get("side"): Decimal(str(p["price_reference"]))
                      for _, p in by_kind.get("test_only_entry", []) if p.get("price_reference")}
    orders = []
    for cid, (request_ts, request) in requests.items():
        order_fills = fills.get(cid, [])
        qty = sum((Decimal(str(p["quantity"])) for _, p in order_fills), Decimal(0))
        fee = sum((Decimal(str(p["fee"])) for _, p in order_fills), Decimal(0))
        gross = sum((Decimal(str(p["realized"])) for _, p in order_fills), Decimal(0))
        side = request.get("side")
        reference = None
        signal_ts = None
        if request.get("action") == "entry":
            if request.get("origin") == "test_only":
                reference = test_reference.get("LONG" if side == "BUY" else "SHORT")
            else:
                match = next(((ts, p) for ts, p in reversed(signals)
                              if ts <= request_ts and p.get("event_ms") == request.get("signal_event_ms")), None)
                if match:
                    signal_ts = match[0]
                    reference = Decimal(str(match[1]["price"]))
        average = (sum((Decimal(str(p["quantity"])) * Decimal(str(p["price"]))
                        for _, p in order_fills), Decimal(0)) / qty) if qty else None
        slippage = ((average / reference - 1) * Decimal(10000) * (1 if side == "BUY" else -1)
                    if average is not None and reference is not None and reference > 0 else None)
        orders.append({"client_id": cid, "action": request.get("action"), "origin": request.get("origin"),
                       "requested_quantity": str(request.get("quantity")), "filled_quantity": str(qty),
                       "fill_count": len(order_fills), "first_fill_latency_ms": order_fills[0][0] - request_ts if order_fills else UNAVAILABLE,
                       "last_fill_latency_ms": order_fills[-1][0] - request_ts if order_fills else UNAVAILABLE,
                       "signal_to_request_ms": request_ts - signal_ts if signal_ts is not None else UNAVAILABLE,
                       "request_to_ack_ms": acks[cid] - request_ts if cid in acks else UNAVAILABLE,
                       "ack_to_first_fill_ms": order_fills[0][0] - acks[cid] if order_fills and cid in acks else UNAVAILABLE,
                       "journal_partial_fill": bool(qty and qty < Decimal(str(request.get("quantity", "0")))),
                       "average_fill_price": str(average) if average is not None else UNAVAILABLE,
                       "reference_price": str(reference) if reference is not None else UNAVAILABLE,
                       "reference_slippage_bps": str(slippage) if slippage is not None else UNAVAILABLE,
                       "fee_usdt": str(fee), "gross_realized_usdt": str(gross),
                       "net_realized_usdt": str(gross - fee)})
    entry_orders = [o for o in orders if o["action"] == "entry"]
    exit_orders = [o for o in orders if o["action"] == "exit"]
    all_fills = [p for _, p in by_kind.get("fill", [])]
    gross = sum((Decimal(str(p["realized"])) for p in all_fills), Decimal(0))
    fees = sum((Decimal(str(p["fee"])) for p in all_fills), Decimal(0))
    funding_events = by_kind.get("funding", [])
    first_entry_fill = fills.get(next((cid for cid, (_, p) in requests.items() if p.get("action") == "entry"), None), [])
    first_exit_fill = fills.get(next((cid for cid, (_, p) in requests.items() if p.get("action") == "exit"), None), [])
    completed_cycle = (len(entry_orders) == len(exit_orders) == 1 and first_entry_fill and first_exit_fill and
                       journal.get("state") == "FLAT" and not journal.unresolved())
    return {
        "session_started_ms": journal.get("session_started_ms"),
        "session_deadline_ms": journal.get("session_deadline_ms"),
        "session_expired": journal.get("session_expired", False),
        "test_only_cycle": journal.get("test_only_cycle", False),
        "classification": "ZERO_TRADE" if not entry_orders else "TRADE_OBSERVED",
        "entry_requests": len(entry_orders), "exit_requests": len(exit_orders),
        "protective_stop_requests": len(by_kind.get("stop_request", [])),
        "journal_rejected_intents": sum(status == "REJECTED" for _, _, status in journal.intents()),
        "orders": orders,
        "journal_fees_usdt": str(fees), "journal_gross_realized_usdt": str(gross),
        "journal_net_realized_usdt": str(gross - fees),
        "funding_events": len(funding_events), "funding_paid_usdt": UNAVAILABLE,
        "reconciliation_failures": len(by_kind.get("reconcile_failure", [])),
        "algo_update_statuses": [p.get("message", {}).get("o", {}).get("X")
                                 for _, p in by_kind.get("user_stream", [])
                                 if p.get("message", {}).get("e") == "ALGO_UPDATE"],
        "signed_stop_cancel_query_statuses": [p.get("algo", {}).get("algoStatus") for _, p in by_kind.get("stop_cancel_query", [])],
        "stop_expiry_recoveries": len(by_kind.get("stop_expiry_recovered", [])),
        "protective_stop_terminal_reason": journal.get("protective_stop_terminal_reason"),
        "queue_wait_session_p95_p99_ms": UNAVAILABLE,
        "drawdown_usdt": UNAVAILABLE,
        "single_completed_cycle_journal_win_rate": int(gross - fees > 0) if completed_cycle else UNAVAILABLE,
        "single_completed_cycle_journal_holding_ms": (first_exit_fill[-1][0] - first_entry_fill[0][0]
                                                       if completed_cycle and first_entry_fill and first_exit_fill else UNAVAILABLE),
        "limitations": ["Journal timestamps are local observations; exchange event times are a separate clock.",
                        "Periodic pipeline p95/p99 cannot be combined into an exact session percentile.",
                        "No continuous mark-to-market equity series for drawdown.",
                        "Funding amount and trade-level win rate require signed history reconciliation.",
                        "This report does not verify exchange state or prove order fills independently."]}


def main():
    parser = argparse.ArgumentParser(description="Read-only supervised Demo journal summary")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    cfg = Settings.load(args.config)
    journal = Journal.open_read_only(cfg.db_path)
    try:
        print(json.dumps(summarize_session(journal), indent=2))
    finally:
        journal.db.close()


if __name__ == "__main__":
    main()
