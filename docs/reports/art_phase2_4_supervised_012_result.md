# ART Phase 2.4 — Supervised Demo 012 result

**Outcome: PRE-FLIGHT ONLY / TRADING NOT STARTED.** The user authorized one supervised Demo 012 session, conditional on an operator directly monitoring the Binance Demo UI and being ready to manage exposure. That current-session supervision condition was not confirmed during the observation window. The runner was started **DISARMED** for safety verification, then stopped; `start` was never called. The session-report helper labels this journal `ZERO_TRADE`, but no 30-minute Entry session began. It is not a completed zero-trade trading session.

## Scope and timeline

- Branch `codex/art-phase2-3-1-stop-recovery`, baseline commit `d1ec4af`; private config/journal `data/art_demo/supervised_012.json` and `data/art_demo/supervised_012.sqlite3`. HOMEUSDT, Binance Futures Demo, ART V2 E=200/D=100 bps; reference notional 6 USDT and unchanged safety limits.
- On **10 Dec 2026 (Asia/Bangkok)**, fresh public depth samples showed spread p50 **2.64 bps**, p95/max **5.28 bps** across eight snapshots. HOMEUSDT remained USDT PERPETUAL/TRADING with MARKET/STOP_MARKET, quantity steps 1 and MIN_NOTIONAL 5 USDT. Buffered sizing gave **1,568 HOME** at reference notional **5.9395840 USDT**. Recent trade age was 1,879 ms and maximum gap among the latest 100 aggTrades was 2,197 ms. The short sample passed the reviewed market check; it does not guarantee future spread or fill quality.
- Signed read-only `verify-demo` passed before the runner: account readable, one-way mode, HOME ISOLATED 1x, no nonzero position, no Regular/Algo open orders, account safety gate passed, private WebSocket ping passed. No account setting was changed.
- **01:00:01.706:** first runner metadata written. Runner was started once with `run`, DISARMED. Live OS-verified status was FLAT, `operator_armed=false`, `entry_eligible=false`, fresh market anchor, zero orders/intents and no session deadline. During one periodic GET, `exchange_verified=false` correctly blocked Entry; after its verified completion, status returned `exchange_verified=true`.
- Six periodic signed reconciliations completed and verified in **1,052, 1,121, 932, 981, 1,047 and 1,004 ms**. Six stream-health reports had no failed source. The journal recorded 344 market telemetry events; maximum market queue depth was **1**, and maximum recorded market queue wait across six 30-second buckets was **9 ms**. There were **zero** stale-market, queue-backlog, reconciliation-failure, discarded-snapshot or error events. Full-session queue percentiles are unavailable because only bucket summaries are persisted.
- **01:03:37.667:** Ctrl+C initiated graceful shutdown; the only post-start transition was FLAT → HALTED with reason `graceful shutdown; protective stop retained`. The exact runner process exited. The journal remains HALTED/DISARMED, position zero, orders zero and no unresolved intent. No `start`, `resume`, Test-only Entry, `close-position`, extension, MARKET or DELETE was sent.

## Trading lifecycle and final signed audit

| Step or metric | Result and evidence |
| --- | --- |
| Operator `start` / session deadline | **NOT STARTED**; no command or persisted session start/deadline. |
| Natural signal, Entry, protective Stop, trailing Exit | **NOT OBSERVED**; journal signal, order request, ACK, fill and intent counts are all zero. |
| Order IDs, quantity, execution prices, signal/request/ACK/FILLED latency | **UNAVAILABLE**; no order occurred. |
| Slippage, actual fee, gross/net PnL, drawdown | No trade; journal fees and realized PnL are zero. Trading metrics are **UNAVAILABLE**, not evidence of strategy quality. |
| Final exchange account | **SIGNED_CONFIRMED** after runner exit: zero nonzero positions, zero Regular/Algo open orders; zero HOME order-history and trade-history entries in the 012 observation interval. |
| Final journal | **JOURNAL_CONFIRMED**: HALTED after deliberate shutdown, DISARMED, position zero, zero orders/commands/intents and no unresolved intent. Runtime exchange verification is false after process exit. |

The read-only `art_demo_session_report` returned `classification=ZERO_TRADE`, `entry_requests=0`, `exit_requests=0`, `protective_stop_requests=0`, `reconciliation_failures=0`, journal fees and net realized PnL 0. Its classification must be read together with `session_started_ms=null`: the Entry window never opened. No execution-event integration or protective Stop lifecycle was tested in this run.

## Assessment and next gate

| Gate | Assessment |
| --- | --- |
| Technical preflight | **PASS** for signed account checks and DISARMED runner operation. |
| Execution lifecycle | **NOT TESTED**; no Entry authorization or order. |
| Risk/safety | **PASS for observed fail-closed decision**: no trading without confirmed current operator supervision; final signed account FLAT and no orphan orders. |
| Strategy performance | **INCONCLUSIVE**; no activated trading session. |
| Another supervised attempt | **NO-GO from the current 012 journal without recovery review**. The journal is HALTED after shutdown; do not silently restart/resume or reuse prior authorization. A future attempt needs current operator confirmation, fresh signed/market checks, and an explicit supervised recovery or new-journal decision. No Demo 013 was created here. |

Explicit Protective Stop DELETE → CANCELED remains unverified. No trading-edge conclusion follows from this preparation-only run.
