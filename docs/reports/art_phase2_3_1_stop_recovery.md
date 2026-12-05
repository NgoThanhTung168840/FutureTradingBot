# ART Phase 2.3.1 — protective-stop lifecycle recovery

Date: 06/12/2026 (Asia/Bangkok). Base commit `347633b`. Scope: Binance USDⓈ-M **Demo**, ART V2 E=200/D=100 bps unchanged. No Demo order, cancellation, Emergency Stop reset, or local legacy-journal recovery was executed in this phase.

## Root cause from the preserved SQLite event tape

The supervised journal at `data/art_demo/supervised_001.sqlite3` contains `ALGO_UPDATE` with `o.caid` equal to the protective client Algo ID and `o.aid` equal to the Algo ID. The stop's triggered MARKET order used the same client ID in `ORDER_TRADE_UPDATE.o.c`, with a distinct regular order ID. The observed order was `NEW → TRADE/FILLED`; the Algo was `NEW → TRIGGERING → TRIGGERED → FINISHED`.

The old `on_user_event()` halted on **every** `ALGO_UPDATE`, including valid `NEW`. It recorded the stop fill's fee and realized PnL, then attempted reconciliation without first updating local position/strategy/stop intent. Binance had already reported flat, so six REST snapshot comparisons failed on `exchange=0, journal=-266`. This is an implementation defect in stop settlement, not a missing fill event. The stop was triggered and finished; it was never canceled by the bot. The previous audit's net PnL `−0.06719293` USDT remains unchanged.

## Implemented safeguards

- Correlate `ALGO_UPDATE` using `caid`, `aid`, symbol, side, `STOP_MARKET` and `closePosition`; correlate the triggered execution by the same client ID, symbol, opposite side, `reduceOnly` and `closePosition`.
- Valid `NEW`/`WORKING` no longer halt the bot. Trigger phases halt new entries while waiting for proof. Reject/cancel/expire/unknown or mismatched events remain HALTED for operator review.
- Fill/trade IDs use the existing unique SQLite key. The fill ID, commission, realized PnL and fill event are persisted in one transaction, so replay cannot double-book or silently skip the fee after a crash between writes. Unknown execution IDs do not get booked as bot fills.
- Automatic stop settlement requires the correlated fill event and signed REST evidence: Algo `FINISHED`, triggered order `FILLED` for the exact local quantity, flat position, and zero regular/Algo open orders. The local stop intent becomes `FILLED`, never `CANCELED`; the local state remains `HALTED` with entries disabled. A single transaction updates intent, position, stop ID, strategy and state.
- Partial fill, ACCOUNT_UPDATE flat before stop fill, pending local exit, mismatched identity and incomplete REST proof remain HALTED. A later event cannot silently override `stop_requires_review`; an operator must use the separate audit/recovery procedure.

These rules are based on the observed Demo payload and the [Binance USDⓈ-M user stream event documentation](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams). They do not establish that all Demo event permutations have been observed live.

## Legacy SQLite recovery: read-only first

The Agent process did not have `BINANCE_DEMO_API_KEY` or `BINANCE_DEMO_API_SECRET`; authenticated GETs were **not run**. The old journal remains unchanged. On the credentialed local PowerShell session, stop the bot runner first, then run:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_recovery --config "$env:USERPROFILE\.art-demo\demo.json"
```

This default command opens SQLite in read-only mode and calls only fixed-host `https://demo-fapi.binance.com` signed **GET** endpoints: positionRisk, openOrders, openAlgoOrders, the specific entry and stop regular orders, the specific Algo order, allOrders and userTrades within the journal window. It prints only counts, status and pass/fail reasons; it does not print credentials, signatures, listen keys, account balances, full IDs or raw responses. History pagination reaching the 1000-row limit fails closed. A missing endpoint/schema also fails the audit. The [Binance USDⓈ-M REST documentation](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api) defines the order and trade read paths; the Demo schema still needs an actual authenticated read-only check.

| Evidence | Journal expected for the supervised cycle | Signed Demo GET required |
|---|---|---|
| Entry | One entry intent `FILLED`, 266 SELL @ 0.0224900 | Same client/order ID, symbol, side, 266 FILLED |
| Protective Algo | One stop intent `ACTIVE`, BUY STOP_MARKET trigger 0.0227200, stored Algo ID | Same client Algo ID/Algo ID, `FINISHED`, closePosition=true |
| Triggered order | User stream BUY 266 @ 0.02272, reduceOnly, unique trade ID | Same client/order ID, 266 FILLED, reduceOnly=true |
| Trades/fees | Two fill records; fee 0.00601293, net PnL −0.06719293 USDT | Matching two trade IDs, quantities, commission and realized PnL; no extra orders/trades in audit window |
| Current exposure | Last historical snapshot flat; SQLite still SHORT −266 | Current positions, regular orders and Algo orders all empty |

If and only if the read-only output says `"passed": true`, the operator has confirmed the runner is stopped, and a backup of the private SQLite journal exists, the **separate optional local-only** repair command is:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_recovery --config "$env:USERPROFILE\.art-demo\demo.json" --apply-local-recovery --confirm-runner-stopped
```

This command repeats the full signed GET audit immediately before changing SQLite; it never submits or cancels an exchange order. It repairs local state only after proof, leaves `HALTED` and entries disabled, and requires a successful reconciliation. If anything differs, it reports a reason and makes no intended state transition. **This command was not run by the Agent.** Do not delete or manually edit the SQLite database. Do not reset Emergency Stop. Any pending entry/exit, partial fill, additional order/trade, nonflat exposure or missing history is a manual-review blocker.

## Verification and next supervised lifecycle

Offline regression tests cover valid `NEW`/`WORKING`, trigger sequence, order/Algo identifier mismatch, stop fill before or after account update, duplicate fills, partial stop fill, pending local exit race, restart with stale journal, full proof before recovery, and missing trade history. Full local `pytest -q --basetemp=.tmp\pytest-phase231`: **131 passed**. The read-only CLI was also invoked without credentials and exited before any API request with an explicit missing-credentials message. Live Demo schema compatibility and recovery against the old journal remain unverified.

The next **separately authorized** one-cycle Demo test must exercise Entry → confirmed Fill → protective stop active → **manual local reduce-only Exit** → confirmed Algo cancellation → FLAT. Stop after one cycle. Compare exchange order IDs, signed quantity, fees/PnL, all open order lists and SQLite state. The protective stop may race the local exit; any partial/unknown outcome must remain HALTED and use supervised recovery. No unattended Demo forward trading or production connection is authorized by this report.
