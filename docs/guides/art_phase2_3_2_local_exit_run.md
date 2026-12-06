# ART Phase 2.3.2 — one-cycle supervised local exit (operator runbook)

**Do not run `start` until the user has explicitly sent `START TEST` after the fresh preflight.** The Agent process has no Demo credentials or UI supervision. These commands are for the credentialed local PowerShell operator. Use only Binance USDⓈ-M **Demo**, virtual funds, AIAUSDT, ART V2 E=200/D=100 bps. Do not run the old `supervised_001` journal. Keep the Binance Demo UI open throughout.

**Current `supervised_002` journal after the 06/12/2026 dry start:** no order or position, but state `HALTED` from one stale market event and `start` command #1 `REJECTED`. Do not treat the earlier empty-journal instructions below as the current state. The Agent did not change this journal, run `resume`, or retry `start`. For a future supervised attempt, first use a credentialed read-only `verify-demo`, restart the updated runner with entries disabled, wait for a fresh market tick, inspect journal/position and explicitly reconcile/resume under operator supervision. Require FLAT, fresh anchor and entries disabled before a new, separately confirmed `START TEST`. If the runner remains HALTED or the exchange differs, stop and review; do not force the state or increase `stale_ms`.

## Terminal A and B setup

Open two PowerShell windows in `C:\Users\LENOVO\Documents\Project\BotTradingFuture`. Use the already configured local `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET` environment variables; never paste them into chat, source or JSON. Both windows need access to those variables. The new private config is `data\art_demo\supervised_002.json` and points to the new empty journal `data\art_demo\supervised_002.sqlite3`. It has `max_notional=6` USDT and `max_orders=2` (entry plus protective stop; a manual reduce-only exit remains allowed). No credential is stored in that config. If either file is missing or has prior order activity, stop and request review; do not recreate it over existing evidence.

## Preflight: read-only, before `START TEST`

In Terminal B:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp\pytest-phase232
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json verify-demo
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json status
```

Require 131 passing tests; `demo_account_safety_gate.passed=true`; AIAUSDT TRADING PERPETUAL; One-way, ISOLATED 1x; `nonzero_positions=[]`, regular/Algo open order counts 0; private WS ping; and an empty new journal command/intent history. Check the Demo UI independently. At the current Demo price `P`, calculate `Q = floor((6/P)/step) × step`; require `Q >= min_qty`, `Q × P >= min_notional`, and `Q × P <= 6` USDT. Use **current** exchangeInfo filters from this run, not historical values. Verify sufficient virtual balance and risk limits. If the minimum notional cannot fit within 6 USDT, stop rather than increasing the cap without a new review.

Start the process in Terminal A, with entries still disabled:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json run
```

In Terminal B, inspect `status` again. Require `state=FLAT`, `new_entries=false`, `position_qty=0`, `emergency_latched=false`, no pending command/intents, and a fresh exchange reconciliation in the private journal. If the process errors or remains HALTED, stop. This run command by itself does not activate entry.

## Gated single cycle: only after `START TEST`

After the user sends `START TEST` and the operator confirms preflight still passes, issue **one** start command in Terminal B:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json start
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json status
```

The CLI response means queued, not executed. Wait for that command to become `DONE`; otherwise stop. Wait for a natural ART V2 signal without changing E/D. If no signal occurs within the agreed supervised time window, queue `stop-new-entries`, confirm `DONE`, stop the process, and report **NO TRADE**. Do not leave it running unattended.

When the **first** entry is `FILLED` and the protective STOP_MARKET is confirmed active in the journal **and Demo UI**, immediately queue and confirm `stop-new-entries`:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json stop-new-entries
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json status
```

Require one signed exchange position matching the filled quantity, one active opposite-side close-position Algo stop, no other open orders, no error/timeout and `stop-new-entries` command `DONE`. If the protective stop has already triggered, **do not send `close-position`**; record this attempt as PARTIAL and audit the stop lifecycle.

While the position and protective stop are still active, issue **one** local exit through the bot:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json close-position
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json status
.\.venv\Scripts\python.exe -m bottrading.art_demo --config data\art_demo\supervised_002.json verify-demo
```

Require the close command `DONE`; `order_request` action `exit`, `reduce_only=true`, opposite side and exact remaining quantity; exchange exit order `FILLED`; final position zero; protective Algo cancellation confirmed; no regular or Algo open orders; SQLite `FLAT`, stop ID null, no unresolved intent. Check fill events, commission, realized PnL and command statuses. Once flat, stop Terminal A with Ctrl+C and perform the final read-only `verify-demo` again. The journal and Demo UI must agree. If any outcome is unknown, **do not retry** an order.

## Failure path

On partial fill, timeout, stop/local-exit race, reconciliation mismatch, missing fill event or orphan order, stop new entries and keep operator supervision. If the bot cannot reconcile, inspect signed position and both regular/Algo order lists in Demo UI. Keep a protective stop while exposure exists. Close any remaining exposure with the Demo UI's reduce-only/close-position control only under operator direction, then verify flat and handle orphan orders. Do not cancel protection before confirming flat. Preserve the journal and report the exact command IDs/statuses with credentials and account identifiers redacted. Do not begin a second cycle.

After the attempt, the Agent can inspect the local journal and compare a sanitized `verify-demo` result supplied by the operator. An authenticated historical-order/trade API audit must be performed in the credentialed local environment before calling the branch PASS. See [Phase 2.3.2 result](../reports/art_phase2_3_2_local_exit_result.md).
