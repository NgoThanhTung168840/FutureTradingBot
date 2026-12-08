# ART Phase 2.3.2 — supervised local exit result

Date: 06/12/2026 (Asia/Bangkok). Base commit `d2e593b`, branch `codex/art-phase2-3-1-stop-recovery`.

**Current status: PREFLIGHT INCOMPLETE; NO DEMO TRADE STARTED.** This is an interim result, not a claim that the local exit lifecycle passed. The user required a separate `START TEST` after preflight. No such confirmation has been received in this phase. The Agent process also lacks `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET`, so a fresh authenticated Demo account check and signed post-trade audit cannot be performed here. The Agent cannot supervise the Binance Demo UI.

## Preflight evidence

| Check | Result | Evidence boundary |
|---|---|---|
| Branch and base | `codex/art-phase2-3-1-stop-recovery` at `d2e593b` when preflight began; clean working tree | Local Git |
| Full pytest | `131 passed` using `.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp\pytest-phase232` | Local mock/offline tests only |
| Old journal | `data/art_demo/supervised_001.sqlite3`: `HALTED`, quantity 0, side 0, stop ID null, entry and protective stop intents both `FILLED`, no unresolved intent, no Emergency Stop latch set | SQLite read-only inspection; old journal not modified |
| Old command queue | Two historical `stop_new_entries` commands remain `PENDING` in the old journal | This is why the new test uses a separate journal; do not run the old runner |
| New test config and journal | Created private, Git-ignored `data/art_demo/supervised_002.json` and `data/art_demo/supervised_002.sqlite3`; `DEMO_TRADING`, AIAUSDT, E=200/D=100 bps, max_notional=6 USDT, max_orders=2 | Local files only; no key/secret field in copied config |
| New journal initial state | Empty command/intent tables, no emergency latch, no unresolved intent; no order history | Locally created, not connected to exchange |
| Fresh Demo account | **NOT VERIFIED**; credentials absent in Agent process | User must run fresh read-only `verify-demo` in credentialed PowerShell and inspect Demo UI |
| Exchange filters and ~6 USDT validity | **NOT VERIFIED for this run**; prior reported filters were step 1, minQty 1, minNotional 5 | Recheck current exchangeInfo and price before `START TEST` |
| Operator confirmation | **PENDING** `START TEST` after all preflight checks | Required before enabling Entry |

## Lifecycle results

| Step | Status |
|---|---|
| Entry submitted / FILLED | NOT RUN |
| Signed position and protective STOP_MARKET active | NOT RUN |
| Entry disabled after fill | NOT RUN |
| Bot local reduce-only exit / FILLED | NOT RUN |
| Protective Algo cancellation | NOT RUN |
| Exchange and SQLite FLAT / no orphan orders | NOT RUN |
| Fee, gross/net PnL, duplicate/reconciliation audit | NOT RUN |

## Next action and Phase 2.4 decision

Follow the [Phase 2.3.2 operator runbook](../guides/art_phase2_3_2_local_exit_run.md). The credentialed local operator must complete the fresh read-only Demo checks and confirm the UI is supervised. The Agent must receive explicit `START TEST` before any entry activation. Since the Agent has no credentials or UI control, the operator will execute the gated commands locally and provide sanitized command output for audit. If the protective stop triggers before local exit, record this attempt as **PARTIAL** and do not submit a second exit or begin another cycle.

**Phase 2.4: NO-GO pending completion and audit of the local reduce-only exit → stop cancellation → FLAT branch.** No ART V2 parameter changed; no V3, production endpoint or unattended trading was used.

## 06/12/2026 — stale market event diagnosis and fix

The supervised journal `supervised_002.sqlite3` was opened **read-only** (`PRAGMA quick_check=ok`). No order was submitted. It contains 0 order requests, 0 intents/fills, 98 exchange snapshots, 4,201 persisted market telemetry events and 11,693 quote events. The exchange snapshots recorded flat with no regular/Algo orders. At 21:46:17 Bangkok time the runner entered FLAT after reconciliation. At 22:06:25 it transitioned `FLAT → HALTED` because one `aggTrade` had `event_ms=1796569579483` and the value called `received_ms=1796569585027`, a difference of 5,544 ms over the unchanged 5,000 ms limit. The subsequent `start` command was rejected because state was HALTED. Historical `signal` rows immediately before the tick show increasing event-time-to-journal-time differences (last ten median 3,683 ms, maximum 5,439 ms). Market telemetry continued after HALT. These observations establish **processing lag and the old unconditional HALT rule**, not a proven network failure.

The old `received_ms` was generated inside `on_market()` **after** WebSocket receive, queue wait, control/REST work and thread dispatch. It is a strategy processing timestamp, not a WebSocket receive timestamp. The old journal did not record receive, enqueue, dequeue or per-call REST/SQLite durations. Clock offset was checked at startup but not journaled. Thus the 5,544 ms cannot be split among network delivery, queue backlog, REST/SQLite work, scheduling and local clock skew. The single consumer awaited each market, quote and user event; it also performed periodic reconciliation and wrote 959 durable signal records while entries were disabled. This structure can accumulate delay, but the journal does not prove which component dominated this incident. Quote/market telemetry after HALT shows the process continued consuming events; it does not independently prove WebSocket health at the stale tick.

### Implementation changes

- WebSocket receive and queue timestamps are now captured separately. Stale-event records include receive, dequeue and processing times, adjusted exchange-event age, clock offset, queue wait, dequeue-to-process delay and queue size. Periodic stream health records separate message inactivity from successful ping/heartbeat; slow event processing and reconciliation durations are logged.
- A single too-old market tick is discarded before strategy observation and disables entries/invalidates the anchor. While FLAT it does not by itself HALT or imply disconnect. The next valid tick reanchors at its own price, with entries still disabled until explicit `start`. If a position is open, or the tick is invalid/future-dated, queue wait exceeds the existing 5-second limit, or three consecutive stale ticks occur, the bot HALTs. Out-of-order market timestamps are rejected.
- No market trade for more than 5 seconds invalidates the anchor and blocks entries; a successful WebSocket ping can keep the connection alive. Failed heartbeat, reader disconnect or queue overflow remain fail-closed. This does not use an old price to open a position.
- `start` now reports distinct failures for HALTED/wrong state, missing anchor, nonfresh market price, or exchange reconciliation failure. A HALTED runner still needs a fresh tick, explicit `resume` and reconciliation; nothing automatically resumes or starts.
- The Strategy still processes every valid full-resolution event. Durable `signal` records are emitted for an actionable entry or exit, avoiding repeated SQLite writes for entry signals while entries are disabled. ART V2 E/D, risk limits and Emergency Stop are unchanged.

### Tests and decision

Regression tests cover an exact 5,544 ms late tick with timing breakdown, stale then fresh reanchor, several seconds without trades while ping remains healthy, queue backlog, out-of-order ticks, specific start rejection reasons, and the existing true-disconnect test. Full local `pytest -q --basetemp=.tmp\pytest-stale`: **137 passed**. The existing journal is unchanged; no `start`, `resume` or Demo order was run. **Phase 2.3.2 remains NOT RUN for local reduce-only exit. Phase 2.4 remains NO-GO.** A separately supervised retry needs read-only Demo preflight, an explicit recovery/resume of the HALTED runner, and a new `START TEST` gate before entry activation.

## 07/12/2026 — operational hardening after operator stopped the runner

The operator confirmed the runner was stopped. Before editing code, the Agent verified no Python runner process was visible and the last journal event ID stayed at 1585 across a 12-second read-only check. The existing `supervised_002.sqlite3` was not modified. No credentials were read and no Demo or Live request/order was sent.

The `market_inactive` case now separates operator authorization from data readiness. While FLAT and with a healthy stream, one inactivity interval or one stale trade discards the old price and makes `entry_eligible=false` without clearing `operator_armed`. The first valid new trade establishes a fresh anchor; the session can become eligible again only if it is still ARMED and every local safety gate passes. The actual order submission rechecks account equity/risk, quantity filters and the exchange state. DISARMED, HALTED or Emergency Stop cannot auto rearm. Queue backlog, invalid clock/price, repeated stale events and disconnect still fail closed. An open position with stale market data remains protected by its exchange stop and HALTs for supervised review.

`status` now reports ARMED, eligibility and blocking reasons, market age/issue, exchange verification, pending and protective IDs/statuses, last transition/reconciliation failure, and runner heartbeat. A live runner is claimed only when its heartbeat is recent and its PID is still active; old SQLite snapshots cannot claim entry eligibility. Status is an observation, not an order authorization or a fresh signed exchange query. During a long blocking REST call, the heartbeat may expire and status conservatively reports runner unconfirmed.

The separate `art_demo_test_harness` defaults to a read-only dry run. A confirmed command is limited to Demo mode, at most 6 USDT and one Entry/cycle in a new journal. Reserving that Entry blocks natural strategy entry signals and invalidates pending start/resume commands, closing the race before the test command is processed. It enters through the engine's existing intent, market order, fill, protective stop, reconciliation and risk path, then disarms further entries. The journal marks `test_only_cycle` and the CLI performance view separates it from strategy performance. This harness has been tested only with FakeClient; no authenticated Demo lifecycle has been executed. A separate operator authorization is still required before any virtual-money order. The runbook no longer calls `verify-demo` while a runner is active.

Regression tests cover inactive→fresh, ARMED/DISARMED behavior, stale/backlog/disconnect, missing fresh anchor, runtime heartbeat/process evidence, test-only quantity cap and duplicate cycle, shared entry/protective stop path, reduce-only close and stop cancellation. The old tests remain in the full suite. The test-only path has no evidence yet for real Binance order acceptance, user-stream fills or concurrent local exit/stop trigger.

Full offline `pytest -q --basetemp=.tmp\pytest-hardening-final`: **141 passed in 24.91 s**. The Windows sandbox blocked creation of asyncio's local socket pair; the full suite was therefore rerun with loopback access. No Binance credentials or network request were involved in these tests.

**Phase 2.3.2 local reduce-only exit: NOT RUN. Phase 2.4: NO-GO** until a separately authorized supervised Demo cycle is completed and audited against signed exchange history. ART V2 E=200/D=100 bps and the old journal are unchanged.

## 07/12/2026 — Independent Review fix to test-only authorization

Review of `501db9a` found that the test harness required `entry_eligible=true`, which required `start` and temporarily armed ART. The harness now accepts only a confirmed, fresh, reconciled, **DISARMED** FLAT runner. SQLite reserves exactly one test Entry and invalidates pending `start/resume` in one transaction; strategy arming uses a competing transaction. Natural ART entries are blocked after reservation. Restart invalidates an unprocessed test command while retaining the reservation, so it cannot silently retry or arm the journal.

At execution, the runner independently checks the reservation, strategy DISARMED, fresh market anchor, FLAT and exchange reconciliation, account mode, filters, risk and balance. It reloads exchangeInfo and validates both LOT_SIZE and MARKET_LOT_SIZE, MIN_NOTIONAL and quantity. A 1% reference-price buffer sizes below 6 USDT at the observed price. Actual MARKET fill notional may exceed 6 USDT through slippage; no absolute cap is claimed. A rejected/unknown order remains journaled and HALTED without automatic retry. Test-only fills, fees and PnL remain outside the ART strategy performance view.

Offline regression tests use FakeClient and cover DISARMED Entry, reservation/start race, duplicate command, stale price, restart, rejected order, missing MARKET_LOT_SIZE, protective stop and reduce-only exit. No authenticated Demo order was sent, and the previous supervised journal remains untouched. The real Entry → Local Reduce-only Exit → Stop Cancellation → FLAT branch is still **NOT RUN**; Phase 2.4 remains **NO-GO** pending separately authorized supervised execution and exchange audit.

Full offline `pytest -q --basetemp=.tmp\pytest-test-harness-full`: **146 passed in 29.35 s**. The test-only CLI dry-run and confirmed reservation were exercised against a temporary FakeClient journal; the confirmed CLI path queued a command but sent no order. No Demo/Live request, `start` or `resume` was run in the user journal.

## 07/12/2026 — Test-only stop cancellation safety fix

Review of `b3f37ad` found that `stop-new-entries` outranked but did not invalidate a pending test-only Entry. The queue now commits a durable test cancellation latch and marks pending or pre-dispatch processing test commands `REJECTED` in the same SQLite transaction as `stop-new-entries`. A second gate immediately before the MARKET call verifies the test command is still processing and neither Stop nor Emergency has cancelled it. If cancellation wins, no MARKET call occurs; the unsent intent is marked CANCELED and the runner HALTs. Emergency Stop retains highest priority and its persistent latch.

If dispatch wins first, a later Stop records `test_stop_after_dispatch`. The runner does not claim the order was cancelled, reconciles available exchange evidence and HALTs for supervised recovery; a timeout leaves the pending intent unresolved for audit. Tests cover pending cancellation, the processing/dispatch race, known fill after dispatch, unknown order outcome, restart and Emergency priority. No Demo/Live order was sent and the prior journal was not modified. Phase 2.3.2 execution remains unverified and Phase 2.4 remains NO-GO.

Full offline `pytest -q --basetemp=.tmp\pytest-stop-full`: **151 passed in 27.03 s**.

## 08/12/2026 — supervised_004 Test-only preflight rejection

`supervised_004.sqlite3` was opened read-only (`PRAGMA quick_check=ok`); the Agent did not write to it. Its file size increased during the audit, consistent with an external runner continuing telemetry for part of the work. At the final read no Python runner was visible; SQLite remained HALTED with zero orders/intents. Test command #1 ran from `1796668965823` to `1796668971428` ms (**5,605 ms**) and was REJECTED with the old generic text `Test entry rejected by quantity or risk gate`. During the command, reconciliation recorded **898 ms**. There is no `test_only_entry`, dispatch gate, order request or order acknowledgement, so sizing and order submission were never reached. The SQLite snapshot has zero position/orders and no unresolved intent.

The first valid market event preceding the command was at exchange time `1796668964320` ms. The single consumer awaited the preflight REST work and could not process the incoming aggTrades. At rejection, more than five seconds had passed since that market anchor; immediately afterward `market_inactive` fired, followed by queue waits of **5,003** and **5,783 ms** and a `FLAT → HALTED` transition. Given the source's short-circuit order, the earliest `submit_entry()` rejection was `entry_blocking_reasons()` for `market_price_not_fresh`; `_risk_ok()` would not be evaluated after that result. **The old journal did not log the gate's actual reason list or monotonic timestamp at the decision**, so this is a code-and-timing diagnosis, not a direct recorded reason code. It does not establish whether the account/equity gate would also have failed. Sizing cannot explain this attempt because its marker is absent.

The nearby `pipeline_stats` recorded 36 market events with queue wait p95 **5,003 ms** and p99 **5,783 ms**, market processing p99 **14 ms**, and quote parse p99 **0.07 ms**. SQLite state writes had p99 **11.84 ms** and telemetry flush p99 **11.55 ms**. These observations identify the awaited multi-call preflight as the dominant consumer pause in this attempt; they do not attribute the whole 5,605 ms to the 898 ms reconciliation alone.

### Fix and offline comparison

Test-only signed REST preflight now runs in a read-only background worker while the market consumer continues to process every aggTrade and priority user-stream event. The worker returns exchangeInfo, mode/config, account equity, signed positions and open regular/Algo orders with per-stage timings. It does not mutate Engine or SQLite. Once the market/user queues are drained, the consumer serially validates a recent snapshot (account/position/orders at most 2,000 ms old), reconciles signed FLAT and no competing orders/intents from that snapshot, evaluates the safety and risk gates, and uses the **latest** valid market price. The shared order path rechecks freshness, local exposure, cancellation/Emergency latches and intent identity immediately before its durable dispatch gate. This does not increase `stale_ms` or weaken the one-Entry rule. Snapshot freshness is a bounded proxy; external exchange changes after the last signed read cannot be ruled out without another read at order time.

New `test_preflight_step` and `test_preflight_gate` records include stage durations and explicit reason codes for exchangeInfo, reconciliation, safety, account/risk, sizing, final eligibility and dispatch. A rejected command retains the reason; no generic quantity/risk message remains for this path. A stopped/cancelled or unknown order remains fail-closed under the existing recovery rules.

| Evidence | Before | After offline stress test |
|---|---:|---:|
| REST preflight duration | 5,605 ms command; 898 ms reconciliation | 5.5 s injected exchangeInfo delay, background worker |
| Market events processed during preflight | Consumer blocked | **18/18** at 0.3 s intervals, in FIFO order |
| Market queue wait | Observed p95 5,003 ms; p99 5,783 ms near rejection | p95/p99 **0.33 ms**, max 0.33 ms |
| Stale market events | Two immediately after rejection | **0** |
| Entry outcome | REJECTED, zero orders | FakeClient one Entry plus protective stop only when every final gate passed |

The before column is authenticated Demo journal evidence; the after column is an offline FakeClient stress test and **does not prove Demo readiness**. Other regressions simulate stale price, signed position mismatch, insufficient equity, stop during background preflight, stop before dispatch and unknown MARKET outcome. Full offline `pytest -q --basetemp=.tmp\pytest-preflight-final2`: **162 passed in 34.05 s**. No Demo/Live order, `start` or `resume` was run by the Agent, and the Agent did not modify any supervised journal. Phase 2.3.2 local exit is still NOT RUN, and Phase 2.4 remains NO-GO.

## 08/12/2026 — supervised_006 Local Exit and protective stop investigation

The journal was opened with SQLite `mode=ro`; `PRAGMA quick_check=ok`. All times below are **UTC** (Bangkok = UTC+7). No credentials are available in this Agent environment, so the exchange state below is historical signed REST/user-stream evidence recorded by the runner, **not a fresh Agent query**.

| UTC time; event ID | Evidence |
|---|---|
| 04:33:49.572–50.194; 477–479 | Test-only BUY MARKET 212 AIA, exchange order `516949663`, queried `FILLED` at 0.0279300. |
| 04:33:50.540–51.125; 481–483 | Protective SELL STOP_MARKET, `clientAlgoId` suffix `...87187a`, `algoId=1000000320035640`, `closePosition=true`, trigger 0.02765; Algo query `NEW`, intent `ACTIVE`. |
| 04:33:52.144–54.026; 485–500 | Signed snapshot: +212 AIA and active matching Algo; `exchange_verified=true`, transition LONG. User-stream entry TRADE records fee 0.00296058 USDT. Test command #1 DONE. |
| 04:35:05.532–06.873; 527–534 | Command #2 `close_position`; signed pre-exit snapshot still +212 with active SELL stop. Bot sends SELL MARKET 212, `reduceOnly=true`; ACK returns `NEW`, order `516950069`. |
| 04:35:07.284–08.265; 535–540 | Signed order query returns `FILLED`, 212 at 0.0278800. `reconcile_pending()` records exit intent FILLED and sets local position to zero. `cancel_algo()` raises `Unknown outcome for /fapi/v1/algoOrder`; no cancellation response is recorded. Bot HALTs, but command #2 is incorrectly marked DONE because control checks only `position_qty`. |
| 04:35:08.271–08.298; 541–550 | Queued ORDER_TRADE_UPDATE NEW, ACCOUNT_UPDATE `pa=0`, then exit TRADE (fee 0.00295528, realized -0.0106). ALGO_UPDATE event 549 says `EXPIRED`, `S=SELL`, matching `caid`, `aid`, symbol, STOP_MARKET and `cp=true`. Event 550 HALTs with `protective Algo identity/side mismatch`. |
| 04:35:26.405–04:39:04.115; 554–645 | Repeated **historical signed snapshots** show no nonzero positions, regular orders or open Algo orders. SQLite keeps stop intent ACTIVE/stop ID, so reconciliation repeatedly fails `stale or missing protective stop`. |

The first failure is the **unknown DELETE outcome**. The journal cannot prove whether Binance received the DELETE. The ALGO_UPDATE payload reports `EXPIRED`, not `CANCELED`; therefore stop cancellation is **not verified**. Binance may have expired the close-position Algo after the position went flat, but the journal does not establish the precise cause. The later signed snapshots prove the account was flat and had no open orders **at those historical query times**. A current signed audit remains required.

The side-mismatch root cause is directly confirmed: source `reconcile_pending()` called `set_position(0)` before the late ALGO_UPDATE, turning `position_side` into 0. The old ALGO handler inferred expected side as BUY whenever `position_side != 1`, while event 549 and the durable `stop_request` both say SELL. Client Algo ID, Algo ID, symbol, type and closePosition agree; side inference alone caused event 550. The same fragile comparison existed for stop execution events. Entry/Exit fills are distinct by `(symbol, orderId, tradeId)` in SQLite; the recorded total fees are 0.00591586 USDT and realized net is -0.01651586 USDT. No second entry or exit order appears in this journal.

### Minimal code correction and limits

Stop-side validation now reads the immutable `stop_request` for that client ID, including after restart. `cancel_stop()` records the DELETE acknowledgement when available, then requires a matching signed Algo query with terminal `CANCELED` plus no open Algo; absent or contradictory proof leaves the intent unresolved and HALTs without retrying DELETE. `close_position` returns success only after Exit FILLED, stop cleared, no pending/unresolved intent and a verified FLAT reconciliation; otherwise the command is REJECTED for supervised recovery. Late or duplicate Algo updates after a verified cancellation remain idempotent. A late `EXPIRED` after an unknown cancel remains HALTED and is **not relabeled CANCELED**. New regressions cover the late matching Algo event, duplicate event, cancellation timeout, restart with unresolved stop and contradictory terminal proof; existing tests cover partial fills and SQLite/exchange mismatch. Full offline `pytest -q --basetemp=.tmp\pytest-local-exit-full`: **165 passed in 32.84 s**. Tests use a fake exchange only; they cannot establish the current Demo account state or prove the old DELETE outcome.

### Required current read-only Demo check

The Agent process has neither `BINANCE_DEMO_API_KEY` nor `BINANCE_DEMO_API_SECRET`. With the runner stopped, the operator should run the following in the credentialed local PowerShell session; it performs signed **GET** calls only and prints a reduced audit, without keys or raw account data:

```powershell
$env:ART_AUDIT_CONFIG = "$env:USERPROFILE\.art-demo\demo.json"  # use the private config for supervised_006
@'
import json, os
from bottrading.art_demo import Settings, DemoClient, DEMO_REST
cfg = Settings.load(os.environ['ART_AUDIT_CONFIG'])
assert cfg.mode == 'DEMO_TRADING' and cfg.symbol == 'AIAUSDT' and DEMO_REST == 'https://demo-fapi.binance.com'
assert os.environ.get('BINANCE_DEMO_API_KEY') and os.environ.get('BINANCE_DEMO_API_SECRET')
c = DemoClient(os.environ['BINANCE_DEMO_API_KEY'], os.environ['BINANCE_DEMO_API_SECRET'])
c.sync_time()
entry = 'art2_2b7dd23305314ff6a0d31dbbd72'
exit_id = 'art2_a05e3335f950485fa75c50aa2df'
stop = 'art2_36264f0c60d94fff89fc197187a'
positions = [p for p in c.positions() if p.get('symbol') == cfg.symbol]
regular = c.open_orders(cfg.symbol)
algos = c.open_algo_orders(cfg.symbol)
orders = {name: c.order(cfg.symbol, cid) for name, cid in [('entry', entry), ('exit', exit_id)]}
algo = c.algo_order(stop)
trades = c.user_trades(cfg.symbol, 1796704400000, 1796704600000)
print(json.dumps({'endpoint': DEMO_REST, 'positions': [{'side':p.get('positionSide'),'qty':p.get('positionAmt')} for p in positions],
  'regular_open_count':len(regular), 'algo_open_count':len(algos),
  'orders':{k:{'status':v.get('status'),'side':v.get('side'),'executedQty':v.get('executedQty'),'avgPrice':v.get('avgPrice'),'reduceOnly':v.get('reduceOnly')} for k,v in orders.items()},
  'stop':{'status':algo.get('algoStatus'),'side':algo.get('side'),'closePosition':algo.get('closePosition'),'algoId_matches':str(algo.get('algoId'))=='1000000320035640'},
  'trade_count':len(trades),'fees':[{'orderId':t.get('orderId'),'qty':t.get('qty'),'commission':t.get('commission'),'realizedPnl':t.get('realizedPnl')} for t in trades if str(t.get('orderId')) in ('516949663','516950069')]}, indent=2))
'@ | .\.venv\Scripts\python.exe -
```

Require position quantity zero, zero open regular/Algo orders, both orders FILLED and a matching terminal Algo status. If Algo status is EXPIRED, preserve that result; do not call it a successful cancellation. Do not run `verify-demo` concurrently with a runner. Do not repair `supervised_006` or send any order/cancel command as part of this audit. Phase 2.3.2 lifecycle is **PARTIAL**; Phase 2.4 remains **NO-GO**. A new supervised round should be considered only after current signed FLAT/no-orphan verification and offline regression checks, with separate authorization.

## 08/12/2026 — final supervised_006 status after operator recovery

The operator performed the signed Demo audit and explicitly applied Verified Expiry Recovery. The Agent read `supervised_006.sqlite3` **read-only** afterward: `state=HALTED`, `stop_id=null`, `position_qty=0`, `position_side=0`, `operator_armed=false`, protective intent `EXPIRED_AFTER_FLAT_VERIFIED`, and no unresolved intent. The one recovery event at **06:28:32.783 UTC** records exchange Algo `EXPIRED` and DELETE outcome `UNKNOWN`; its stored evidence digest recomputes correctly. The operator's signed audit reports AIAUSDT FLAT, zero regular/Algo open orders and both regular orders FILLED. Entry was BUY MARKET **212 AIA**; local Exit was SELL MARKET **212 AIA, reduceOnly=true**. Recorded fees are **0.00591586 USDT** and net realized PnL **−0.01651586 USDT**. No Demo order, DELETE or journal mutation was performed by the Agent in this cleanup.

**Verified Exchange-Terminal Completion: PASS** for the `EXPIRED_AFTER_FLAT_VERIFIED` branch: signed terminal `EXPIRED`, Exit FILLED, exchange FLAT without open orders and a consistent recovered journal. A separate `CANCELED` branch would require signed `CANCELED` evidence and must retain that distinct terminal reason. **Explicit Stop Cancellation: NOT PASS** for `supervised_006`: the DELETE outcome remains `UNKNOWN` and the Algo status is `EXPIRED`. Since the latter branch remains a required acceptance criterion, Phase 2.3.2 is **PARTIAL**, not FULL PASS; Phase 2.4 remains **NO-GO**. The stopped-runner CLI status correction now shows persisted SQLite business state instead of stale runtime fields, while exchange verification remains false after the runner stops. Full offline `pytest -q --basetemp=.tmp\pytest-status-final2`: **171 passed in 40.22 s**.
