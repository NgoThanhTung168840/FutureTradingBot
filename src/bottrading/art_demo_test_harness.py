"""One-cycle Demo test-entry control. Default invocation only prints a dry-run plan."""
import argparse
import json
from decimal import Decimal

from .art_demo import Journal, Settings, runtime_status

CONFIRM_PHRASE = "I_AUTHORIZE_ONE_VIRTUAL_DEMO_ENTRY"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--side", required=True, choices=["LONG", "SHORT"])
    parser.add_argument("--confirm-demo-test-entry")
    args = parser.parse_args()
    cfg = Settings.load(args.config)
    if cfg.mode != "DEMO_TRADING" or cfg.max_notional > Decimal("6") or cfg.max_orders > 2:
        raise SystemExit("Demo-only test requires max_notional <= 6 USDT and max_orders <= 2")
    read_only = Journal.open_read_only(cfg.db_path)
    try:
        runtime = runtime_status(read_only, cfg)
        blocking = [reason for reason in runtime.get("entry_blocking_reasons", []) if reason != "operator_disarmed"]
        test_ready = bool(runtime["runner_alive"] and runtime.get("state") == "FLAT" and
                          runtime.get("operator_armed") is False and not read_only.get("operator_armed", False) and
                          runtime.get("exchange_verified") and not blocking)
        if read_only.get("emergency_latched", False) or read_only.get("orders", 0) or read_only.intents():
            raise SystemExit("Test journal is not empty or Emergency Stop is latched")
        if any(row[1] in {"test_entry_long", "test_entry_short"} for row in read_only.command_status(10000)):
            raise SystemExit("A test-only Entry command already exists in this journal")
    finally:
        read_only.db.close()
    if args.confirm_demo_test_entry is None:
        print(json.dumps({"dry_run": True, "symbol": cfg.symbol, "side": args.side,
                          "max_notional_usdt": str(cfg.max_notional), "max_orders": cfg.max_orders,
                          "runner_alive": runtime["runner_alive"],
                          "strategy_operator_armed": runtime.get("operator_armed"),
                          "test_entry_ready": test_ready,
                          "test_entry_blocking_reasons": blocking,
                          "action": "No command queued; no order submitted. Requires separate operator authorization."}, indent=2))
        return
    if args.confirm_demo_test_entry != CONFIRM_PHRASE:
        raise SystemExit("Explicit Demo test-entry confirmation phrase did not match")
    if not test_ready:
        raise SystemExit("Runner is not confirmed FLAT, fresh, reconciled and strategy DISARMED; no test command queued")
    journal = Journal(cfg.db_path)
    try:
        cid = journal.enqueue_command("test_entry_" + args.side.lower())
    finally:
        journal.db.close()
    print(json.dumps({"queued_command_id": cid, "side": args.side,
                      "status": "PENDING; inspect runner and journal for actual outcome"}, indent=2))


if __name__ == "__main__":
    main()
