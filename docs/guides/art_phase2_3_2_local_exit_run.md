# ART Phase 2.3.2 — one-cycle supervised local exit (operator runbook)

**Do not run `start` until the user has explicitly sent `START TEST` after the fresh preflight. The test-only route below never uses `start`.** The Agent process has no Demo credentials or UI supervision. These commands are for the credentialed local PowerShell operator. Use only Binance USDⓈ-M **Demo**, virtual funds, AIAUSDT, ART V2 E=200/D=100 bps. Do not run the old `supervised_001` journal. Keep the Binance Demo UI open throughout.

**Current `supervised_002` journal:** the operator stopped the earlier runner; it contains no order or position but has prior start commands and market issues. Preserve it for audit. Do not treat it as an empty one-cycle test journal. Use a separately reviewed Demo config and new journal for any future test. Run credentialed read-only `verify-demo` only while the runner is stopped. A HALTED runner needs a fresh tick, explicit reconciliation/resume and separate `START TEST` authorization. Do not force state or increase `stale_ms`.

The later `supervised_003` runner HALTED from a local queue backlog before any order. Preserve that journal too. Use a **new** journal for any supervised retry, after review of the [WebSocket backlog report](../reports/art_phase2_3_2_ws_backlog_diagnostics.md) and this code. Demo bookTicker is now coalesced for telemetry; aggTrades and user execution events remain complete. Inspect `pipeline_stats` (per-source count, processing and queue-wait p95/p99, queue depth, SQLite write durations), `quote_batch`, `reconcile_timing`, `stream_health`, and any `stale_market` or `queue_backlog` during preflight. `total_age_ms` now includes local queue and worker delay. An empty/healthy status snapshot alone does not prove sustained throughput. If queue wait approaches the unchanged 5-second limit, heartbeat fails, or any event is dropped/overflowed, stop the test and review; do not increase `stale_ms` just to proceed.

Preserve `supervised_004` as well. Its Test-only command was rejected after a 5.6-second REST preflight while the market consumer waited, and the queued aggTrades then HALTED the runner. The [Phase 2.3.2 result](../reports/art_phase2_3_2_local_exit_result.md) records the diagnosis and offline fix. With updated code, a Test-only command may remain `PROCESSING` while read-only preflight runs in the background; market/user events must continue to drain. Inspect `test_preflight_step` and `test_preflight_gate` for stage duration and reason codes. Require a fresh price, recent signed FLAT/no-order snapshot, passing risk/sizing gates and a `DONE` command before treating Entry as successful. A `REJECTED` command, stale snapshot, backlog or mismatch means **no retry in that journal** and supervised review. The offline 5.5-second stress test is not a substitute for new Demo observations.

`operator_armed` records operator authorization. `entry_eligible` also requires a fresh market anchor, confirmed exchange reconciliation and all local gates. A brief period without trades blocks entry while retaining ARMED if the stream heartbeat is healthy; the next valid trade can restore eligibility. Disconnect, backlog, bad clock/data, repeated stale ticks, HALTED and Emergency Stop disarm and require supervised recovery. The runtime `status` reports `runner_alive=true` only with a recent heartbeat and an OS process check; `runner_alive=false` means the snapshot cannot authorize entry.

## Terminal A and B setup

Open two PowerShell windows in `C:\Users\LENOVO\Documents\Project\BotTradingFuture`. Use the already configured local `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET` environment variables; never paste them into chat, source or JSON. Both windows need access to those variables. Create a separate private Demo config pointing to a new, unused journal path. In both terminals set `$demoConfig` to its absolute path (for example `$demoConfig = "$env:USERPROFILE\.art-demo\supervised_next.json"`). Set `max_notional=6` USDT and `max_orders=2`; a manual reduce-only exit remains allowed. No credential is stored in that config. If the config is missing or the journal path has prior order activity, stop and request review; do not recreate it over existing evidence.

## Preflight: read-only, before `START TEST`

In Terminal B:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp\pytest-phase232
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig verify-demo
```

Require all tests passing; `demo_account_safety_gate.passed=true`; AIAUSDT TRADING PERPETUAL; One-way, ISOLATED 1x; `nonzero_positions=[]`, regular/Algo open order counts 0; private WS ping; and a new, unused journal path in the config. `status` requires the journal to exist and is checked after the runner starts. Check the Demo UI independently. Confirm both LOT_SIZE and MARKET_LOT_SIZE step/min/max quantity and MIN_NOTIONAL using current exchangeInfo. The runner sizes `Q` down from `6/(P × 1.01)` to a step valid under both filters and rejects it unless `Q × P >= min_notional`. This leaves a reference-price slippage buffer, not a guaranteed 6 USDT fill cap. Verify sufficient virtual balance and risk limits. If the minimum notional cannot fit within 6 USDT at the reference price, stop rather than increasing the cap without a new review.

Start the process in Terminal A, with entries still disabled:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig run
```

In Terminal B, inspect status:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig status
```

Require `runner_alive=true`, `state=FLAT`, `operator_armed=false`, `entry_eligible=false` with `operator_disarmed` as the only entry blocker, `position_qty=0`, `emergency_latched=false`, no pending command/intents, and a fresh exchange reconciliation in the private journal. If the process errors or remains HALTED, stop. This run command by itself does not activate entry. Do not call `verify-demo` concurrently with the runner; it opens a separate private stream and may interfere with the supervised session.

## Gated single cycle: only after `START TEST`

After the user sends `START TEST` and the operator confirms preflight still passes, issue **one** start command in Terminal B:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig start
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig status
```

The CLI response means queued, not executed. Wait for that command to become `DONE`; otherwise stop. Wait for a natural ART V2 signal without changing E/D. If no signal occurs within the agreed supervised time window, queue `stop-new-entries`, confirm `DONE`, stop the process, and report **NO TRADE**. Do not leave it running unattended.

When the **first** entry is `FILLED` and the protective STOP_MARKET is confirmed active in the journal **and Demo UI**, immediately queue and confirm `stop-new-entries`:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig stop-new-entries
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig status
```

Require one signed exchange position matching the filled quantity, one active opposite-side close-position Algo stop, no other open orders, no error/timeout and `stop-new-entries` command `DONE`. If the protective stop has already triggered, **do not send `close-position`**; record this attempt as PARTIAL and audit the stop lifecycle.

While the position and protective stop are still active, issue **one** local exit through the bot:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig close-position
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig status
```

Require the close command `DONE`; `order_request` action `exit`, `reduce_only=true`, opposite side and exact remaining quantity; exchange exit order `FILLED`; final position zero; protective Algo **terminal CANCELED** confirmed by a signed query; no regular or Algo open orders; SQLite `FLAT`, stop ID null, no unresolved intent. Check fill events, commission, realized PnL and command statuses. The old `supervised_006` command was marked DONE despite an unknown cancel outcome, so its DONE alone is not proof. With updated code, an incomplete lifecycle rejects the command and requires supervised recovery; an `EXPIRED` Algo event is not a confirmed bot cancellation. Once flat, stop Terminal A with Ctrl+C and perform the final read-only verification again. The journal and Demo UI must agree. If any outcome is unknown, **do not retry** an order or DELETE.

## Test-only Entry route for a separately authorized future cycle

Use this only with a fresh, reviewed Demo journal and a runner already reconciled FLAT. **Keep the strategy DISARMED; do not call `start` or `resume` before the harness.** Wait for a fresh market anchor and require `runner_alive=true`, `state=FLAT`, `operator_armed=false`, `exchange_verified=true`, no Emergency Stop, no position/order/intent and a healthy stream. The harness has its own `test_entry_ready` check; normal strategy `entry_eligible=false` because `operator_disarmed` is expected. It does not change ART V2 parameters and marks the cycle `test_only_cycle`, excluding all test-only trades, fees and PnL from the strategy performance view. Its default mode is a read-only dry run. The confirmation phrase alone does not replace separate operator authorization for virtual-money trading.

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_test_harness --config <private-demo-config> --side LONG
# Only after separate authorization and a fresh test_entry_ready=true dry run:
.\.venv\Scripts\python.exe -m bottrading.art_demo_test_harness --config <private-demo-config> --side LONG --confirm-demo-test-entry I_AUTHORIZE_ONE_VIRTUAL_DEMO_ENTRY
```

The confirmed command atomically reserves one test Entry and blocks natural ART entries and later `start/resume` in that journal. The runner rechecks fresh price, FLAT, reconciliation, Demo account mode, live exchangeInfo filters, risk and balance before the order. It uses the engine's normal order intent, fill, stop and reconciliation path. Quantity is floored against both LOT_SIZE and MARKET_LOT_SIZE, with a 1% reference-price sizing buffer and a 6 USDT reference-notional limit. **A MARKET fill can slip above 6 USDT; this is not an absolute exchange-enforced cap.** If current minimum quantity/notional cannot fit, no order is sent. Inspect command `DONE`, exchange position and active protective stop before sending one `close-position`. If the protective stop triggers first or the outcome is uncertain, do not send another Exit. Stop and audit. After a rejected/uncertain attempt or restart, do not rearm this journal or retry the test command; use supervised recovery and preserve the evidence.

To withdraw authorization before MARKET dispatch, queue `stop-new-entries` and inspect both command statuses:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig stop-new-entries
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig status
```

The SQLite transaction immediately marks any PENDING or pre-dispatch PROCESSING test Entry `REJECTED`, persists a cancellation latch and prevents another test Entry in that journal. Confirm `stop-new-entries=DONE`, test Entry `REJECTED`, no `test_entry_dispatch_gate`/`order_request` and no exchange exposure before calling it cancelled. The runner also checks the latch at its final dispatch gate. If the dispatch gate already committed, `stop-new-entries` is **not** proof of cancellation: the command reports an error, the runner reconciles and HALTs for supervised recovery. An unknown MARKET outcome requires exchange order/position review; do not retry Entry or cancel a protective stop while exposure may remain. Emergency Stop has higher priority and its latch persists across restart.

## Failure path

### Future supervised session deadline

The 30-minute Demo Entry deadline is persisted once at the first authorized `start` or confirmed test-only reservation in a new journal. Inspect `session_started_ms`, `session_deadline_ms`, `session_remaining_ms` and `session_expired` in `status`. At expiry, `operator_armed=false` and `entry_blocking_reasons` includes `session_expired`; no fresh tick or reconnect can rearm Entry. An open position keeps its protective stop, and reduce-only Exit and reconciliation remain available. A stopped runner's `status` reads persisted deadline state; it never claims live exchange verification.

Only after a **new, separate operator decision**, with the strategy DISARMED and journal and signed exchange both FLAT, a future supervised operator may request one extension to the original start plus 60 minutes:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig --confirm-session-extension extend-session
.\.venv\Scripts\python.exe -m bottrading.art_demo --config $demoConfig status
```

Confirm the extension command is `DONE` and inspect the new deadline. It never starts or resumes trading. This documented command is not authorization to run a Demo session now; Phase 2.4 remains NO-GO while Explicit Stop Cancellation is unverified.

For a future natural-signal session, use a **new journal** and `max_orders=2`. Entry MARKET and protective Algo consume the two order-count slots; a reduce-only Exit remains permitted and increments the count afterward. A prior Entry attempt blocks another Entry in that journal regardless of the count. `stop-new-entries` immediately clears persisted operator authorization; inspect its command result and status before assuming it was processed. A stale market anchor, invalid exchange reconciliation, missing `STOP_MARKET` capability, Emergency Stop or unknown outcome prevents another Entry. After the observation window, generate a read-only summary (including a zero-trade session):

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_session_report --config $demoConfig
```

The summary is journal evidence, not a signed exchange audit. `UNAVAILABLE` metrics need separate data collection; do not infer drawdown, funding or a trading edge from them. Explicit Stop Cancellation remains **NOT VERIFIED**. An operator decision on the acceptance gate is required before any supervised Phase 2.4 session.

On partial fill, timeout, stop/local-exit race, reconciliation mismatch, missing fill event or orphan order, stop new entries and keep operator supervision. If the bot cannot reconcile, inspect signed position and both regular/Algo order lists in Demo UI. Keep a protective stop while exposure exists. Close any remaining exposure with the Demo UI's reduce-only/close-position control only under operator direction, then verify flat and handle orphan orders. Do not cancel protection before confirming flat. Preserve the journal and report the exact command IDs/statuses with credentials and account identifiers redacted. Do not begin a second cycle.

After the attempt, the Agent can inspect the local journal and compare a sanitized `verify-demo` result supplied by the operator. An authenticated historical-order/trade API audit must be performed in the credentialed local environment before calling the branch PASS. See [Phase 2.3.2 result](../reports/art_phase2_3_2_local_exit_result.md).
