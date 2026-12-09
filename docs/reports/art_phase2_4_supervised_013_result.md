# ART Phase 2.4 — Supervised Demo 013 result

**Outcome: ZERO_TRADE after a completed 30-minute authorized Entry window.** The runner accepted one `start`, remained supervised and FLAT through the deadline, automatically DISARMED Entry, then shut down safely. No natural ART signal, Entry, protective Stop or Exit occurred. The automatic trading lifecycle therefore remains **NOT VERIFIED**; zero trades are not evidence for or against trading edge.

## Scope, authorization and preflight

- Branch `codex/art-phase2-3-1-stop-recovery`, baseline commit `4709d3b`; Python 3.13.16. Private Git-ignored config/journal: `data/art_demo/supervised_013.json` / `data/art_demo/supervised_013.sqlite3`. Both were absent before creation. The config copied `supervised_012` and changed only `db_path`: Binance Futures Demo, HOMEUSDT, ART V2 E=200/D=100 bps, 6 USDT reference notional, `max_orders=2`, 1 USDT loss limit, 0.10 USDT fee budget, `stale_ms=5000`.
- The operator's instruction explicitly confirmed direct Demo UI supervision and authorized **one** session. No other ART runner was active. Local `.env` credentials were loaded into processes without displaying or committing them.
- Fresh public Demo market check: HOMEUSDT USDT PERPETUAL/TRADING; MARKET and STOP_MARKET supported; LOT_SIZE/MARKET_LOT_SIZE step and minimum quantity 1; MIN_NOTIONAL 5 USDT, tick 0.0000010 USDT. Eight depth snapshots showed spread p50 **4.02 bps**, p95/max **8.05 bps**, minimum five-level bid/ask displayed depth **659,492 / 482,806 USDT**. At ask 0.0037310 USDT, buffered reference sizing was 1,592 HOME, **5.9397520 USDT**. The latest aggTrade was 794 ms old, with maximum 2,488 ms gap among the latest 100 trades. These are point-in-time Demo observations, not fill guarantees.
- Signed read-only `verify-demo` passed before the runner: account readable, one-way mode, HOME ISOLATED 1x, no nonzero positions or Regular/Algo open orders, account safety gate passed, and private WebSocket connectivity ping passed. Ping is not proof of execution-event delivery. `verify-demo` was not run concurrently with the runner.

## Timeline — 10 Dec 2026, Asia/Bangkok

| Time | Event | Evidence |
| --- | --- | --- |
| 01:54:27.347 | Runner started once in a managed terminal, initially FLAT/DISARMED. | SQLite `run_metadata`, OS-verified live status; runner PID **27016**. |
| Before 01:55:26 | DISARMED checks passed: FLAT, `exchange_verified=true`, fresh anchor, no orders/intents/deadline; first periodic reconciliation verified. | Live `status`, `periodic_reconcile_timing`. |
| 01:55:26.658 | One `start` command completed; `operator_armed=true`, Entry eligible, session deadline durably set to **02:25:26.658**. | Command **#1 DONE**; SQLite session start/deadline. No retry. |
| 01:55:26–02:25:26 | Runner monitored throughout the Entry window. No natural signal or order request. Periodic signed reconciliation continued; no safety HALT. | SQLite events, market telemetry, repeated OS-verified status. |
| 02:25:26.705 | Deadline enforced; `session_expired=true`, `operator_armed=false`, `entry_eligible=false`, position FLAT, orders 0. | SQLite `session_expired` reason `deadline`; live status. Expiry was **47 ms** after persisted deadline. |
| 02:26:23.068 | Runner stopped via Ctrl+C after confirming no exposure. | SQLite FLAT → HALTED transition, reason `graceful shutdown; protective stop retained`; process exit confirmed. |

No session extension, second `start`, `resume`, Test-only Entry, `close-position`, manual order or DELETE occurred. The final HALTED state is the intentional shutdown state, not a market/reconciliation safety incident. The journal remains preserved and must not be silently reused.

## Technical and execution measurements

| Measure | Result |
| --- | ---: |
| Periodic reconciliations | **63/63 verified**; duration min **798 ms**, median **1,059 ms**, max **2,053 ms** |
| Market telemetry events | **3,074** recorded |
| Market queue wait | Highest 30-second bucket p95 **11 ms**, highest bucket p99/max **864 ms**; maximum queue depth **4** |
| Market processing latency | Maximum **337 ms**; one `slow_event_processing` event |
| Stream health | **63** reports, all `failed=[]` |
| Stale market / queue backlog / reconciliation failure / discarded snapshot / error | **0 / 0 / 0 / 0 / 0** |
| Natural signals / Entry requests / Exit requests / protective Stop requests / fills | **0 / 0 / 0 / 0 / 0** |
| Commands / unresolved intents | One `start` command DONE / **0** unresolved intents |

The 864 ms queue-wait outlier was in the bucket immediately after `start`, which performs a mandatory synchronous signed reconciliation. Its bucket median was 0 ms and p95 2 ms; it did **not** cross `stale_ms=5000`. Another bucket showed 337 ms market processing alongside slower SQLite telemetry/state writes (up to about 337/216 ms in that bucket). These observations do not identify the exact OS or disk cause; no backlog safety event resulted. The longest **periodic** reconciliation was 2,053 ms and did not block the consumer as Demo 010's earlier 5,044 ms periodic call had done.

The journal persists 30-second pipeline summaries, not raw queue samples. Exact **full-session** market queue p50/p95/p99, dropped-event count and source-to-consumer aggTrade ID completeness are **UNAVAILABLE**; bucket percentiles must not be combined into a session percentile. No user-stream execution event was generated, so fill-event integration was **NOT TESTED**. Market telemetry count reflects processed events, not an independently audited exchange trade count.

## Final signed audit and trading metrics

After runner exit, signed read-only GETs confirmed **zero nonzero account positions, zero Regular Open Orders and zero Algo Open Orders**. Signed HOME order history and user-trade history both contained **zero** entries in the 013 observation interval. This independently supports the journal's zero order/fill counts. Final CLI status reported runner stopped, HALTED/DISARMED, `exchange_verified=false` after process exit, `session_expired=true`, position zero, orders zero and no unresolved intent.

The read-only session report returned `classification=ZERO_TRADE`, with zero Entry/Exit/protective Stop requests, zero journal fees and zero gross/net realized PnL. Order IDs, executed quantity, average fill price, signal-to-request/ACK/FILLED latency, slippage, stop terminal status, holding time, win rate and execution quality are **UNAVAILABLE** because no order occurred. Funding paid and continuous drawdown are also unavailable from this journal; no PnL or trading-edge inference is made.

## Assessment and next gate

| Gate | Assessment |
| --- | --- |
| Technical readiness | **PASS for this session:** signed preflight, managed runner, healthy streams, 63 verified periodic reconciliations and automatic deadline DISARM. |
| Execution lifecycle | **INCONCLUSIVE / NOT VERIFIED:** no natural ART Entry, protective Stop or automatic Exit occurred. |
| Risk/safety | **PASS for observed constraints:** one `start`, no order/exposure/orphan, no stale-price trading and signed final FLAT audit. Protective Stop behavior was not exercised. |
| Strategy performance | **INCONCLUSIVE:** a zero-trade 30-minute window cannot establish expectancy or edge. |
| Next session | **Conditional GO only to propose another separately authorized supervised evaluation** after review and fresh market/account checks. **NO-GO** for unattended or production trading. Do not change E/D, symbol or limits merely to obtain a signal. Explicit protective Stop DELETE → CANCELED remains separately unverified. |
