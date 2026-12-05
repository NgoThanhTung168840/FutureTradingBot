# ART Phase 2.3 — supervised Demo trade audit

Audit date: 06/12/2026 (Asia/Bangkok). Source: local read-only SQLite `data/art_demo/supervised_001.sqlite3`, private config metadata (`DEMO_TRADING`, `AIAUSDT`), and `src/bottrading/art_demo.py` at branch `codex/art-phase2-1-demo-hardening`. SQLite `PRAGMA quick_check` returned `ok`. **No Binance API call was made:** `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET` were absent from the Agent process. No order, cancellation, reset, or configuration change was sent. The journal and config remain outside Git; this report omits account data and full client/trade IDs.

## Finding

The bot submitted **one SHORT entry** and Binance Demo confirmed it filled. The bot placed a protective `STOP_MARKET` Algo Order, which Binance reported active. Approximately 8 minutes 34 seconds later, **that protective stop triggered and closed the position**. The journal contains **no bot-submitted local reduce-only exit**, no stop cancellation, and no successful transition to SQLite `FLAT`. Exchange snapshots recorded by the running bot showed zero positions and zero open regular/Algo orders after the trigger, while SQLite retained `SHORT −266`, an active stop intent and `HALTED`. Thus the supervised cycle proves entry and protective-stop execution, **not** the intended local-exit/cancel-stop lifecycle.

Times below are journal receipt times in Bangkok (UTC+7); exchange event timestamps can precede receipt.

| Step | Time (06/12/2026) | Journal evidence | Rating |
|---|---|---|---|
| Preflight and start | 02:01:33–02:02:46 | Initial exchange snapshot flat with no orders. Start command #1 `DONE`. | PASS, journal snapshot |
| Entry request and fill | 02:08:46 | One `SELL MARKET` request for 266 AIA. ACK included exchange order ID ending `15827997`; REST order query returned `FILLED`, `executedQty=266`, `avgPrice=0.0224900`, `reduceOnly=false`. | PASS, REST response recorded in journal |
| Position | 02:08:48 | Exchange snapshot `positionAmt=-266`, `positionSide=BOTH`; regular orders 0. SQLite transitioned to `SHORT`. | PASS, journal snapshot |
| Protective stop | 02:08:47–02:08:51 | `BUY STOP_MARKET`, `closePosition=true`, trigger `0.0227200`; Algo ID ending `16619347`, status `NEW`. Subsequent exchange snapshot listed the same stop as active; `ALGO_UPDATE NEW` arrived. | PASS, Demo response and snapshot recorded in journal |
| Entry execution event | 02:08:50–02:08:51 | `ORDER_TRADE_UPDATE TRADE/FILLED`, 266 @ `0.02249`, commission `0.00299117` USDT, realized `0`. Fill and fee were journaled once. | PASS |
| Stop exit execution | 02:17:20–02:17:23 | `BUY` execution for 266 @ `0.02272`, exchange order ID ending `15831208`, commission `0.00302176` USDT, realized `−0.06118` USDT. Algo progressed `TRIGGERING → TRIGGERED → FINISHED`; exchange snapshots showed no position or open orders. | PASS for protective-stop fill; **FAIL for planned local reduce-only exit** |
| Bot state after exit | 02:17:21 onward | SQLite remained `HALTED`, `position_qty=266`, `position_side=-1`, stop intent `ACTIVE`; six reconciliation errors reported `exchange=0, journal=-266`. Start command #2 was `REJECTED`. Two `stop_new_entries` commands remained `PENDING` when journaling stopped. | FAIL |

Client IDs in the journal are distinct: entry ends `2f0663b1`; protective Algo ends `f6663399`. The protective stop's triggered regular execution used that Algo client ID in the user stream; there was no third `exit` intent. Full IDs remain in the private SQLite journal for operator review. The `fills` deduplication table has exactly two distinct order/trade pairs, and the `fill` event count is two.

## PnL and order count

The short's gross realized PnL is `266 × (0.02249 − 0.02272) = −0.06118` USDT. Recorded entry and stop commissions total `0.00601293` USDT. SQLite `realized` after fees is `−0.06719293` USDT, consistent with the two execution events. There is one entry intent and one protective-stop intent, one `order_request`, one `order_ack`, one `stop_request`, and one `stop_ack`. The journal shows **one entry and one stop-triggered exit**, with no second bot order request. This does not prove that no other manual/API activity occurred outside this journal or after its final snapshot; an authenticated read-only trade/order-history query would be needed for account-wide confirmation.

## Error and evidence boundaries

- `ALGO_UPDATE NEW` caused `on_user_event()` to HALT despite the stop being active. Subsequent reconciliation succeeded while the short remained open, but the bot stayed HALTED. This is a runtime behavior issue, not a timeout.
- At stop trigger, `ACCOUNT_UPDATE` and exchange snapshots showed flat before the bot updated its persisted signed position. `on_user_event()` records the stop fill and fee but does not clear `position_qty`, strategy side, or stop intent. `reconcile()` correctly rejected the mismatch and preserved HALTED. Six reconciliation errors were journaled; no REST timeout or unknown-order-outcome event was found.
- No `cancel_algo` event exists. The protective stop was **triggered and finished**, not canceled by the bot. Zero open Algo orders in the final recorded snapshot is consistent with a filled conditional order, not evidence of cancellation.
- The final recorded exchange snapshot at 02:17:40 showed zero positions, regular orders and Algo orders. This is a **historical REST response stored in SQLite**, not a fresh API check at audit time. Current Binance Demo state is **unverified** because credentials were unavailable to the Agent.
- The journal's `state=HALTED`, local position `−266` and active stop intent conflict with the final recorded flat exchange snapshot. Do not issue `start`/`resume`, run automated trading, or assume the SQLite state can be safely reset without a read-only exchange audit and a reviewed recovery procedure.

## Phase 2.3 decision and Phase 2.4 gate

**Phase 2.3: PARTIAL.** Demo entry, fill, fee accounting, stop activation and stop-triggered exit are evidenced. Local reduce-only exit, explicit stop cancellation, final SQLite/exchange reconciliation, and current account-wide absence of other activity are unverified or failed. This is **No-Go for automated Demo forward testing now**.

Before Phase 2.4, implement and test a stop-trigger reconciliation path that consumes `ORDER_TRADE_UPDATE`/`ALGO_UPDATE` without treating a normal stop `NEW` event as failure, verifies flat exchange state and both order lists, closes the protective intent, and persists `FLAT` without creating a duplicate exit. Keep ambiguous/partial cases HALTED. Add regression tests for event-order permutations, duplicate fills, restart, and stop/local-exit races; rerun full pytest. Perform a fresh read-only Demo query for current positions, regular/Algo open orders, and historical order/Algo/trade records corresponding to this cycle. Then perform a **separately authorized** supervised cycle that actually exercises the local reduce-only exit and Algo cancellation, and verify journal/exchange agreement before considering unattended Demo testing. Define fixed runtime limits, alerting, emergency/manual recovery, and an observation period with explicit stop criteria. ART V2 E=200/D=100 bps remains unchanged.
