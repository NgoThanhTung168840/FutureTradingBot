# ART Phase 2.2 — Binance Demo authenticated verification

Date: 06/12/2026 (Asia/Bangkok). **Status: authenticated read-only check completed by the user on local Demo; account safety gate failed. No trading order was sent.**

## Environment

| Check | Observed result |
|---|---|
| Branch at start | `codex/art-phase2-1-demo-hardening` |
| Base commit | `f83545b` |
| Python | 3.13.16 |
| pytest | 9.2.0 |
| websockets | 15.0.1 |
| Full test suite | Initial: `118 passed`; after adding read-only safety-gate test: `119 passed` via `python -m pytest -q` (workspace-local `TMP`/`TEMP` on Windows) |
| Private Demo config | User has a private `DEMO_TRADING` config outside the repository at `%USERPROFILE%\.art-demo\demo.json`; inspected only nonsecret metadata. No credential-like field names were present. |
| Credentials in Agent command environment | `BINANCE_DEMO_API_KEY`: absent; `BINANCE_DEMO_API_SECRET`: absent. Values were never read or printed. The user's separate PowerShell session had access to them. |

The sample config contains no API key or secret. The private config retains E/D 200/100 bps. No private Demo config was created or modified by the Agent.

## Endpoint and command audit

Static review of `verify-demo` shows that signed REST calls use the fixed `https://demo-fapi.binance.com` base and private connectivity uses `wss://demo-fstream.binance.com/private/ws/<listenKey>`. The separate `LIVE_PUBLIC_WS` constant is used for public shadow market data only; it is not a trading endpoint. The `verify-demo` path is limited to time sync, exchangeInfo, account, position mode, symbol configuration, positions, regular/Algo open orders, optional existing Algo-order query, and listen-key create/keepalive/close plus private WebSocket ping. It does not call order placement/cancellation, leverage/margin changes, `run`, `start`, `resume` or `emergency-stop`.

The Agent's original check was a **code-path audit**. The Agent did not invoke `verify-demo` because its process lacked the required credentials. The user subsequently ran `verify-demo` locally and supplied its sanitized JSON output. The results below are **user-provided run evidence**, not independently replayed by the Agent.

## Authenticated verification matrix

| Required result | Status |
|---|---|
| Symbol is USDⓈ-M PERPETUAL and TRADING on Demo | `AIAUSDT` rules returned (`step=1`, `min_qty=1`, `min_notional=5`, `tick=0.0000100`); the command's exchangeInfo validation passed. |
| One-way position mode | Passed: `dualSidePosition=false`. |
| Isolated margin and 1x leverage | **Failed:** `marginType=CROSSED`, `leverage=20`. Both are startup blockers. |
| Account read/schema | Passed: `account_can_read=true`; no account details retained. |
| Open positions | None: `nonzero_positions=[]`. |
| Open regular orders | None: `open_order_count=0`. |
| Open Algo orders / optional Algo query | None open: `open_algo_order_count=0`; optional query not exercised (`queried_algo=null`). |
| Listen-key lifecycle | The command completed and reached private WebSocket ping; individual create/keepalive/close responses were not separately supplied. |
| Private WebSocket connect and ping | Passed connectivity only: `private_ws_connectivity=ping_only`. |
| User-stream execution-event integration | **Not tested:** `not_tested_no_order`; no fill or stop-trigger event was produced. |

The supplied output shows no endpoint error or schema incompatibility on the exercised read paths. It does not establish compatibility of execution-event payloads or the optional Algo query. No credentials, listen key, signature, account ID, or raw account response is stored in this report. The new `demo_account_safety_gate` output was added after the user's run, so that field was not present in the supplied JSON; the same observed values produce `isolated_margin_required` and `one_x_leverage_required` in its unit test.

## Decision and next gate

**No-Go for a supervised virtual-money order test now.** The Demo AIAUSDT account setting must be changed manually to ISOLATED margin and 1x leverage while flat and with no open orders. Then repeat the read-only check in the user's credentialed local session:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config "$env:USERPROFILE\.art-demo\demo.json" verify-demo
```

The refreshed output must show `demo_account_safety_gate.passed=true`, `marginType=ISOLATED`, `leverage=1`, and still no position or orders. This read-only verification does not authorize the Agent to change margin/leverage through the API or submit any order. A passing result would mean only **Ready for supervised Demo order test**, after separate explicit authorization. It would not establish execution-event integration or readiness for unattended forward trading.
