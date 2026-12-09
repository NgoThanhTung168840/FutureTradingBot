# ART Phase 2.4 — Supervised Demo 011 preparation

**Scope:** preparation and DISARMED observation only. No Entry authorization, order, DELETE or account change was made. At handoff the runner is **stopped**, so this report is not authorization to start a trading session.

## Environment and private config

- Branch `codex/art-phase2-3-1-stop-recovery`, HEAD before this report `af51074`; Python 3.13.16. The periodic reconciliation fix from `f5fda56` is present. Source and tests were unchanged since the 191-pass full pytest run; no new pytest run was required for this preparation.
- No existing `bottrading.art_demo` runner was active before signed preflight. Demo credentials were available in the local `.env` and loaded only into the verification and runner processes. Their values were neither printed nor committed.
- New Git-ignored config: `data/art_demo/supervised_011.json`; new journal: `data/art_demo/supervised_011.sqlite3`. Neither path existed before creation. The config copies the reviewed HOMEUSDT `DEMO_TRADING` settings from `supervised_010`, changing only `db_path`: ART V2 E=200/D=100 bps, reference notional 6 USDT, `max_orders=2`, max session loss 1 USDT, fee budget 0.10 USDT, `stale_ms=5000`, and 30-minute Entry deadline when armed. No historical journal was modified.

## Public market check

Binance Futures Demo `exchangeInfo` reported HOMEUSDT USDT PERPETUAL, `TRADING`, with MARKET and STOP_MARKET advertised. LOT_SIZE and MARKET_LOT_SIZE each had step/minimum quantity 1; MIN_NOTIONAL was 5 USDT and price tick 0.0000010 USDT. At ask 0.0039200 USDT, the repository's buffered 6-USDT sizing rule produced 1,515 HOME, reference notional 5.9388000 USDT. This does not guarantee actual MARKET fill notional.

Six depth snapshots over about 22 seconds initially showed spread **35.78–46.02 bps**. This warranted further checking: a subsequent 15 snapshots over about 61 seconds showed spread **2.57–18.01 bps**, median **5.14 bps**. The transient widening is a material execution-quality risk and should be checked again before a separately authorized trading session. Sampled five-level bid/ask depth was above 2 million/4 million USDT at the first snapshot; order-book quantity is a displayed Demo snapshot, not guaranteed executable liquidity. Public 24-hour quote volume was about 2.489 billion USDT, with 361,256 reported trades. The latest 100 aggTrades had a maximum intertrade gap of 2,613 ms and a p95 gap of 1,748 ms; the last trade was 2,638 ms old at query time. No unusual data gap was observed in this short sample, but future market freshness is not guaranteed.

## Signed preflight

`verify-demo` ran before the runner. Signed account read and account safety gate passed; position mode was one-way, HOMEUSDT margin ISOLATED at 1x, nonzero position count zero, regular open orders zero and Algo open orders zero. Private WebSocket connectivity ping passed. This is **ping-only**, not execution-event integration. No account setting was changed. `verify-demo` was not run while the runner was active.

## DISARMED runner observation

One runner started at **10 Dec 2026 00:03:20.977 Asia/Bangkok** and was stopped by Ctrl+C at **00:05:47.537** (about 2 minutes 27 seconds). OS-verified live status after three completed periodic cycles was `runner_alive=true`, `FLAT`, `operator_armed=false`, `entry_eligible=false` with `operator_disarmed` as the blocking reason, `exchange_verified=true`, fresh market price, zero orders/intents/commands, and no session start or deadline.

| Journal observation | Result |
| --- | ---: |
| Periodic signed reconciliation | **3/3 verified**; 982, 1,070 and 1,500 ms end-to-end |
| Exchange snapshots | Initial snapshot plus three periodic snapshots |
| Market telemetry events | 218 |
| Market queue wait | Four bucket medians 0 ms; highest bucket p95 **4 ms**, p99/max **11 ms** |
| Maximum market queue depth | **2** |
| Market processing latency | Highest bucket p95 **15 ms**, p99/max **28 ms** |
| Stream health | Four reports with `failed=[]` |
| Stale market / queue backlog / reconciliation failure / discarded snapshot / error | **0 / 0 / 0 / 0 / 0** |
| Order request / fill / intent / command | **0 / 0 / 0 / 0** |

The journal stores 30-second bucket summaries, not raw queue samples, so full-session queue percentiles and exact source-to-consumer aggTrade sequence completeness are **UNAVAILABLE**. The three periodic intervals in this short observation were 0.982–1.500 seconds; the five-second REST delay seen in Demo 010 did not recur. The separate offline stress test covers that condition. No user-stream execution event occurred because no order was submitted.

After Ctrl+C, the exact runner process exited. SQLite recorded `FLAT → HALTED` with reason `graceful shutdown; protective stop retained`; this was not a market or reconciliation safety HALT. CLI status then reported `runner_alive=false`, `operator_armed=false`, `entry_eligible=false`, `exchange_verified=false`, position quantity zero and no unresolved intent. A post-run signed read-only audit confirmed **zero nonzero account positions, zero Regular/Algo open orders, and zero HOME orders/trades during the 011 run**. The 011 journal is preserved.

## Gates and handoff

| Gate | Result |
| --- | --- |
| CONFIG_READY | **PASS** — private 011 config and separate journal created, fixed limits checked. |
| SIGNED_PREFLIGHT | **PASS at test time** — account and user-stream connectivity checks passed. Recheck before any later activation. |
| MARKET_QUALITY | **PASS for short observation with caution** — filters/sizing, depth and tape continuity acceptable; transient 35–46 bps spread requires fresh review. |
| RUNNER_DISARMED_READY | **BLOCKED at handoff** — the DISARMED runner was verified live for three cycles, then intentionally stopped to avoid leaving an unattended process. Persisted state is now HALTED. Do not infer it can accept `start` without a separate supervised recovery/reconciliation decision. |
| SESSION_ARMED | **NO**. No session deadline was started. |
| ORDERS_SENT_BY_AGENT | **0**. |

The technical DISARMED observation succeeded, but **Demo 011 is not an active ready-to-arm runner at handoff**. Starting a new supervised trading session requires separate operator authorization, a fresh signed account and market preflight, and an explicit review of how to recover the HALTED journal safely; this task did not call `resume`. Explicit Protective Stop `DELETE → CANCELED` remains unverified under its separate acceptance gate. No trading edge or PnL conclusion follows from this preparation.
