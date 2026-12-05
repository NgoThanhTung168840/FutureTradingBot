# ART Phase 2.1 — Demo supervised test runbook

ART V2 remains fixed at E=200 bps and D=100 bps. This runbook uses Binance USD-M **Demo** credentials and virtual funds only. The code has no production trading REST host. Authenticated read-only verification was reported in Phase 2.2; no Demo order has been run.

## Demo key setup

1. Create a Demo API key in [Binance Demo API management](https://demo.binance.com/en/my/settings/api-management). Do not reuse a live account key. Give this key only the Demo permissions needed for the supervised test.
2. Store the Demo key and secret in local process environment variables `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET`. Do not put them in JSON, Git, screenshots, shell history or chat. Keep `data/art_demo/` private; the journal contains account and order events.
3. Copy `config/art_demo.sample.json` to a private local file, set `mode` to `DEMO_TRADING`, select a Demo-supported symbol, and choose conservative limits. Keep E=200/D=100. Configure One-way, isolated margin and 1x on the Demo account. Avoid unrelated positions and orders on the account.
4. Run the read-only gate:

```powershell
python -m bottrading.art_demo --config path/to/private-demo.json verify-demo
python -m bottrading.art_demo --config path/to/private-demo.json --algo-client-id EXISTING_DEMO_ALGO_ID verify-demo
```

`verify-demo` reads exchangeInfo, account, position mode, symbol configuration, positions, regular and Algo open orders. It creates/keeps alive/closes a user-stream listen key and pings the private Demo WebSocket. The optional Algo ID queries an **existing** Algo order. It never creates or cancels a trading order. Its private WebSocket result proves **connectivity only**; execution events (`ORDER_TRADE_UPDATE`, account updates, stop trigger) remain untested until the separately authorized supervised order test. Inspect the output and Demo UI. A failed read-only gate blocks order testing.

Check `demo_account_safety_gate.passed` and `blocking_reasons` in the output. This is a read-only prerequisite check, not permission to submit an order. A later 06/12/2026 user-run AIAUSDT check reported ISOLATED 1x and a passing gate; repeat it immediately before any order test. See [Phase 2.2 verification](../reports/art_phase2_2_demo_authenticated_verification.md) and [Phase 2.3 lifecycle protocol](art_phase2_3_supervised_lifecycle.md).

## Acceptance before the first virtual order

- [ ] `.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp\pytest-local` passes; this uses a Git-ignored workspace-local temp directory if the Windows system temp folder has an ACL error.
- [ ] `verify-demo` succeeds on the intended Demo account and symbol; exchangeInfo says TRADING PERPETUAL; quantity/tick/min-notional filters are recorded.
- [ ] One-way, isolated 1x, account balance and risk caps are checked. No unrelated position, regular order or Algo order exists.
- [ ] User explicitly authorizes a supervised virtual-money test and agrees on the smallest valid notional, time window and operator present at the Demo UI.
- [ ] Operator knows the Demo UI close-position and cancel-order controls and has this runbook open.

For that separate supervised test, run the bot with entries disabled, inspect `status` and `positions`, then issue `start` once. Observe Entry → confirmed Fill → active Algo stop → local or manual Exit → flat position and no open stop. Check journal order IDs, cumulative fills, fee/funding events and signed position after each step. Stop immediately on any mismatch. Do not run unattended forward trading during Phase 2.1.

## Controls and recovery

```powershell
python -m bottrading.art_demo --config path/to/private-demo.json status
python -m bottrading.art_demo --config path/to/private-demo.json positions
python -m bottrading.art_demo --config path/to/private-demo.json stop-new-entries
python -m bottrading.art_demo --config path/to/private-demo.json close-position
python -m bottrading.art_demo --config path/to/private-demo.json emergency-stop
python -m bottrading.art_demo --config path/to/private-demo.json reconcile
python -m bottrading.art_demo --config path/to/private-demo.json resume
python -m bottrading.art_demo --config path/to/private-demo.json --confirm-emergency-reset reset-emergency
```

Controls enter a durable SQLite queue with a command ID and status. `emergency-stop` latches immediately when queued, invalidates pending `start`/`resume`, and is claimed first; an already executing REST call cannot be interrupted. While latched, new `start`/`resume` are rejected, including after restart. The CLI acknowledgement only means the command was queued. Inspect `status` for `DONE`, `REJECTED` or `UNCERTAIN` and verify Demo position and open orders. Reset requires an operator's explicit `--confirm-emergency-reset`, HALTED state, and successful exchange reconciliation showing flat with no orphan orders; reset leaves entries disabled. On restart, interrupted emergency commands are retried; other interrupted commands require operator review. A disconnected bot can process queued controls during reconnect backoff if REST is reachable. If the process is dead or the exchange is unreachable, use the Demo UI: check signed position and both regular/Algo orders; cancel any unfilled entry/exit remainder, keep the protective stop while exposure exists, close the position in the UI using reduce-only/close-position, confirm flat, then cancel any leftover Algo stop. Do not cancel a stop while a position remains. Do not restart into active trading until the snapshot is consistent.

After a disconnect or restart the bot remains HALTED. A flat account requires a fresh market tick, successful reconciliation and explicit `resume`, then `start`. An open position remains HALTED with its protective stop; the local trailing high/low may have missed prices, so use supervised close rather than resuming the trailing engine. Pending orders, orphan orders, stale stops and mismatched signed positions block resume.

## Limitations

- The bot uses REST queries for confirmed exchange state and user-stream events for fill/fee notification. Demo read-only REST and private WebSocket ping were reported as passed; order and execution-event behavior remain unverified.
- A close-position Algo stop covers partial exposure, but cancellation/trigger races can still require operator intervention. A stop is never silently removed while exposure remains.
- Strategy processes every market/quote event, while SQLite stores one-second telemetry summaries. An abrupt process/power failure can lose the last buffered interval. Durable order, fill, error and transition records remain separate. Disk-full behavior has not been stress-tested.
- Shadow bid/ask PnL and Demo fills do not imply live-account execution quality or profitability.
