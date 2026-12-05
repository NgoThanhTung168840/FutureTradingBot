# ART Phase 2.3 — supervised Demo order lifecycle protocol

**Preparation only. No Demo order was submitted in Phase 2.3.** ART V2 E=200/D=100 bps is unchanged. A separate explicit authorization is required before executing any order step. One operator must remain at the Binance USDⓈ-M Demo UI throughout; stop after one entry/exit cycle. Do not run unattended.

## Preflight and size

1. Use only the private `DEMO_TRADING` config and Demo environment variables. Run `verify-demo` again immediately before the test. Require AIAUSDT TRADING PERPETUAL, One-way, ISOLATED 1x, `demo_account_safety_gate.passed=true`, no positions or open regular/Algo orders, and private WS ping. Ping does not verify execution events.
2. Record current exchangeInfo `step`, `min_qty`, `min_notional`, `tick` and current Demo quote. Compute the smallest valid quantity as the least step multiple meeting `min_qty` and `quantity × current price >= min_notional`, with a small buffer for price movement. With the **earlier observed** AIA filters (`step=1`, `min_qty=1`, `min_notional=5`, `tick=0.0000100`), quantity depends on the current price; do not hardcode it. Check balance at 1x, max notional, fee budget and a possible protective stop before authorization. Set the private config's max notional to permit only that quantity, and verify the bot's `floor_step(max_notional / signal_price, step)` still meets the exchange minimum. Preserve E/D.
3. Confirm the operator can see Positions, Open Orders, and Algo Orders in the Demo UI and knows the **Close Position** and cancel controls. Record the planned time window and permitted maximum virtual notional in the separate authorization.
4. Run `.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp\pytest-local` from the repository root. The workspace-local base temp avoids Windows ACL failures under `%LOCALAPPDATA%\Temp\pytest-of-LENOVO`; `.tmp/` is ignored by Git. Inspect `status`; require no emergency latch, unresolved intent, or queued activation. Launch `run` with entries disabled, wait for fresh market/quote/user streams and reconciliation. Inspect `status` and `positions` again before issuing one `start` command. The CLI acknowledgement means queued only; require command status `DONE`.

## Evidence for the separately authorized single cycle

| Step | Required observation | Stop condition |
|---|---|---|
| Entry | One `order_request` and `order_ack`; matching exchange order/client ID; order query `FILLED` | Unknown outcome, duplicate, partial fill, wrong side/quantity |
| Position | Signed exchange `positionAmt` equals confirmed filled quantity and strategy side | Any mismatch |
| Protection | `STOP_MARKET` Algo Order, correct opposite side, `closePosition=true`, active (`NEW`/`WORKING`), rounded trigger price | Missing, stale, wrong side/trigger or unconfirmed stop |
| Exit | Issue supervised `close-position` once; confirm reduce-only request, exchange `FILLED`, and cumulative exit fill matches prior exposure | Timeout, partial, stop trigger race, order unknown |
| Flat | Position zero; no regular or Algo order; protective stop cancellation confirmed; reconciliation succeeds | Residual exposure or orphan order |
| Journal | Durable intent, request, acknowledgement, order query/ID, user-stream fill/trade ID, fee, transitions, stop placement/cancellation, final exchange snapshot | Missing execution event or fee: mark integration **unverified**, inspect exchange records; do not infer zero fee |

An automatic strategy exit may happen before the supervised close command. If so, inspect its reduce-only order and stop cancellation; never send a second exit merely to satisfy the checklist. Do not intentionally trigger the protective stop in this first cycle. Its trigger/cancel race remains a separate test.

## Failure and manual recovery

- Immediately queue `stop-new-entries`. For ambiguous order or position state, queue `emergency-stop`; its latch prevents queued activation. Check command results and exchange state. An unknown REST outcome is not evidence that the order failed.
- If the process dies or the exchange is unreachable, use the **Demo UI**. Inspect signed position, regular orders and Algo Orders. Cancel unfilled entry/exit remainder. Keep the protective stop while exposure remains. Close the position with the UI's reduce-only/close-position control. Confirm zero position, then cancel any remaining Algo stop and verify no orphan order. Do not cancel the protective stop before exposure is closed.
- Restart only in HALTED state. Reconcile exchange position and both order lists against SQLite. If an emergency latch is present, after a verified flat account and operator review run `--confirm-emergency-reset reset-emergency`; wait for `DONE`, then reconcile and `resume` with a fresh market event. Reset leaves entries disabled. Any mismatch or uncertain command remains a blocker.

## Phase 2.3 acceptance

The local fake-exchange lifecycle test and full pytest suite establish code behavior only. The user-reported authenticated check establishes read-only Demo connectivity. Entry, fill-event delivery, protective Algo activation, reduce-only exit, fee journal completeness and orphan cleanup require the **separately authorized supervised Demo order test**. Passing that test would still not authorize unattended trading or real-money connectivity.
