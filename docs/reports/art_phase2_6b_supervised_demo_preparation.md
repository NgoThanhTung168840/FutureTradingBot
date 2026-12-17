# ART Phase 2.6B – Supervised Binance Futures Demo Preparation

## Status

Branch: `codex/art-phase2-3-1-stop-recovery`  
Baseline: `c03fb9d`  
Target: Binance Futures Demo, HEIUSDT

Final classification: **NO-GO – BLOCKED_CREDENTIALS**.

This phase performed preparation only. No runner was started, Engine was not armed, and no Demo/Live order or account-changing request was sent.

## Offline validation

Full pytest: **204 passed**. Phase 2.5 deterministic execution coverage, the read-only client allowlist, reconciliation fail-closed behavior and lifecycle safety tests remain passing.

The private local configuration was inspected and retains:

- ART V2 `entry_bps=200`, `trail_bps=100`;
- HEIUSDT, max notional 6 USDT;
- max session loss 1 USDT, fee budget 0.10 USDT, max orders 2;
- stale limit 5,000 ms and existing Entry Guard defaults.

No strategy or risk control was changed.

## Read-only preflight

The requested command/config path exists, but the Codex process environment does not contain `BINANCE_DEMO_API_KEY` or `BINANCE_DEMO_API_SECRET`. Presence checks were false for both; values were never printed or requested in chat. Consequently no signed REST request was attempted and the following cannot be claimed:

- Demo account authentication and server-time sync;
- One-way mode, ISOLATED margin and 1x leverage;
- current HEIUSDT position, regular orders or Algo orders;
- actual exchangeInfo filters and 6 USDT quantity validity;
- account safety gate and read-only reconciliation.

These items are **NOT_VERIFIED**. The separate `ReadOnlyDemoClient` prevents non-GET or unlisted endpoint calls when credentials are later injected through the approved local secret mechanism.

## Execution-safety review

The production code and deterministic tests cover Entry Guard, duplicate-entry prevention, ACK-versus-fill, partial/unknown fills, protective STOP_MARKET confirmation, stop rejection/unknown cancellation, reduce-only Exit, reconciliation, deadline, emergency stop, restart recovery and unresolved-intent handling. These are offline or fake-exchange proofs; they are not evidence that the live Demo account currently satisfies the gates.

## Operator runbook for a future attempt

1. Inject Demo credentials only into the local process environment; never paste or commit them.
2. Ensure no runner is active and use a new private journal/config.
3. Run `python -m bottrading.art_demo --config config/art_demo.local.json verify-demo`.
4. Require signed evidence: Demo endpoint, HEIUSDT TRADING, One-way, ISOLATED 1x, 6 USDT filters valid, FLAT position, zero regular/Algo orders and safety gate PASS.
5. Confirm operator presence and emergency-close procedure.
6. Start the runner DISARMED only after a separate operator authorization; arm at most one supervised natural Entry.
7. After Entry, verify FILLED and active protective stop before allowing lifecycle monitoring.
8. At deadline, disarm new entries; preserve protection while exposed. Never cancel protection before signed FLAT evidence.
9. After Exit/stop, verify signed FLAT, zero orders, no active Algo orders and resolved intents, then HALT without auto-resume.

## Remaining risks

Exchange-specific matching, Algo trigger timing, user-stream delivery, market liquidity and live latency remain unverified. `GO_FOR_OPERATOR_AUTHORIZATION` can only be reconsidered after a fresh signed read-only preflight passes all required checks. It is not granted by this report.

