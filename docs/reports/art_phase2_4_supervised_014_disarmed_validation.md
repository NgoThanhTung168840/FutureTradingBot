# ART Phase 2.4 — Demo 014 fresh preflight and DISARMED validation

## Outcome

**`READY_FOR_SUPERVISED_PREFLIGHT` at the technical validation layer.** Demo 014 itself remains unused and unarmed. Because the runner's normal shutdown transitions its journal to HALTED, the validation used an isolated Git-ignored smoke config/journal rather than consuming `supervised_014.sqlite3`. No `start`, `resume`, Test-only Entry or trading order was issued.

## 014 inspection

At commit `1fe2fbe` on `codex/art-phase2-3-1-stop-recovery`, `data/art_demo/supervised_014.sqlite3` did not exist. The private config parsed successfully and retained HEIUSDT, ART V2 E=200/D=100, 6 USDT reference notional, 1 USDT session-loss limit, 0.10 USDT fee budget, `max_orders=2`, `stale_ms=5000`, and the operator-approved guard fields: 2 spread ticks, 1.0 depth coverage, 20 bps estimated impact and 2,000 ms quote age. No pending commands, intents or session deadline existed.

Source inspection showed `Engine.initialize()` writes run metadata and, on shutdown, `run_stream()` calls `halt("graceful shutdown; protective stop retained")`. Reusing 014 for a DISARMED smoke run would therefore leave its journal HALTED and violate the instruction not to reuse a HALTED journal for the intended trading session. A separate `supervised_014_disarmed_smoke_002` config/journal was used. The first smoke attempt was stopped after sandbox DNS caused repeated stream disconnects; its separate journal was not reused.

## Fresh public and signed preflight

Public HEIUSDT Demo check (14 December 2026, UTC) confirmed TRADING USDT PERPETUAL, MARKET and STOP_MARKET support, tick 0.0001, quantity step 0.1, MIN_NOTIONAL 5 USDT and valid reference sizing of 177.3 HEI ≈ 5.93955 USDT. Eighteen quote samples showed spread p50 **29.76 bps**, p95/max **58.48 bps** (approximately two ticks at the observed price), top-of-book minimum 5.00004 bid / 50,192.67 ask USDT, five-level depth 5.10m / 2.35m USDT, last trade age 773 ms and maximum recent 1,000-trade gap 2,381 ms.

Signed read-only `verify-demo` ran with no runner active and passed: one-way mode, HEIUSDT ISOLATED 1x, account readable, no nonzero positions, zero regular open orders, zero Algo open orders, symbol filters valid, and `demo_account_safety_gate.passed=true`. Private WebSocket result was `ping_only`; execution-event integration was not tested because no order was sent.

## Isolated DISARMED smoke observation

The managed smoke runner used `supervised_014_disarmed_smoke_002.sqlite3`, ran for a little over three minutes, and was stopped with Ctrl+C. PID was alive during observation and confirmed stopped afterward. It remained FLAT and DISARMED throughout:

| Measure | Evidence |
| --- | ---: |
| State at initialization | FLAT after signed reconciliation |
| Operator armed / Entry eligible | false / false |
| Session start/deadline | null / null |
| Orders, fills, fees, realized PnL | 0 / 0 / 0 / 0 |
| Pending/unresolved intents | none |
| Periodic reconciliations | 7 verified cycles; durations 926–1,248 ms |
| Exchange snapshots | 8; positions, regular orders and Algo orders empty |
| Pipeline summaries | 7; market queue depth 0 in all observed summaries |
| Market queue wait | Bucketed p95 1 ms, maximum bucket p99 6 ms / max 6 ms |
| Market processing | Bucketed p99 up to 22 ms |
| Quote queue wait | p99 0 ms in observed summaries |
| Stale, queue backlog, reconcile failure | 0 / 0 / 0 |
| Stream health | 7 reports, no failed stream; user execution events 0 |

These are the persisted bucket statistics available from the journal. They are not recomputed full-session percentiles; no full-session p50/p95/p99 is claimed. The initial CLI process probe did not recognize the wrapper process command line, so `runner_alive=false` from that probe was not used as health evidence; OS PID and fresh journal heartbeat were used instead. After Ctrl+C, the persisted smoke journal correctly showed HALTED, `runner_stopped=true`, zero position and no orders. A final signed read-only audit again confirmed HEI ISOLATED 1x, FLAT and zero regular/Algo open orders.

## Safety assessment

The DISARMED smoke validated startup reconciliation, stream handling, periodic REST reconciliation, market/quote processing and shutdown without trading. It did not validate MARKET fill, Protective Stop activation, reduce-only Exit, user execution events or the runtime Entry Guard against an actual order. The current engine does not create a session deadline until `start`; this smoke did not consume the 014 session.

The fresh market spread was within the operator-approved one-to-two-tick scope for this observation, but spread can widen later and the guard is only enabled in the private 014 config. A fresh market check and signed preflight remain required immediately before any future activation. No credentials, private config or SQLite journal was committed.

## Readiness

`CONFIG_014_READY=YES` · `SIGNED_PREFLIGHT=PASS` · `DISARMED_SMOKE=PASS` · `RUNNER_014_STARTED=NO` · `SESSION_014_ARMED=NO` · `ORDERS_SENT=0`.

The next action, if separately authorized, is a new just-in-time signed preflight and supervised runner handoff using the untouched 014 config/journal. The smoke journal must not be reused for trading. This report does not authorize `start` and does not establish strategy performance.
