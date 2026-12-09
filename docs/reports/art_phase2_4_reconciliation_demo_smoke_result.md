# ART Phase 2.4 — Binance Demo reconciliation smoke

**Result: PASS for the observed DISARMED non-trading smoke; no trading authorization.** The run did not reproduce Demo 010's five-second REST delay, so the slow-REST case remains supported by offline stress testing rather than a same-load Demo replay.

## Scope and safety

- Branch `codex/art-phase2-3-1-stop-recovery`, commit `f5fda56`; Python 3.13.16.
- 9 Dec 2026, **23:43:42–23:47:49 Asia/Bangkok** (246.8 seconds, about 4 minutes 7 seconds).
- Private, Git-ignored config `data/art_demo/reconciliation_smoke_001.json` and new journal `data/art_demo/reconciliation_smoke_001.sqlite3`. Historical journals were read only. The config copied HOMEUSDT, `DEMO_TRADING`, ART V2 E=200/D=100 bps, 6 USDT reference notional, `max_orders=2`, `stale_ms=5000`, session loss limit 1 USDT and fee budget 0.10 USDT from `supervised_010`; its database path alone changed.
- No existing `bottrading.art_demo` runner was found before preflight. Credentials were read from local `.env` into process memory; no values, raw account response or listen key were stored in this report.

## Signed preflight

`verify-demo` completed before the runner started. Account read passed; one-way mode was enabled; HOMEUSDT was ISOLATED at 1x; nonzero positions, regular open orders and Algo open orders were all **zero**. The read-only account safety gate returned `passed=true`; private WebSocket connectivity was `ping_only` (no execution event was tested). Public Demo `exchangeInfo` confirmed HOMEUSDT USDT PERPETUAL/TRADING with MARKET and STOP_MARKET advertised. LOT_SIZE and MARKET_LOT_SIZE both had step/minimum quantity 1; MIN_NOTIONAL was 5 USDT. At a later read-only ask reference of 0.0038720 USDT, a 6 USDT buffered sizing check produced 1,534 HOME, reference notional 5.9396480 USDT. This is a filter check, not a fill or guaranteed MARKET cap.

## Observed runner and journal

The runner was started once using `run`, without `start`, `resume` or test-only Entry. A live OS-verified status sample showed `runner_alive=true`, `state=FLAT`, `operator_armed=false`, `entry_eligible=false`, `exchange_verified=true`, fresh market price and no unresolved intent. The journal recorded no session start or deadline: Entry was never ARMED.

| Observation | Demo smoke result |
| --- | ---: |
| Completed periodic reconciliation cycles | **7/7 verified** |
| Periodic end-to-end duration | 940–1,335 ms; samples: 1,335, 1,195, 1,147, 940, 1,182, 1,198, 1,175 ms |
| Snapshot application (`reconcile_timing` after initialization) | 3–39 ms across seven cycles |
| Signed `exchange_snapshot` records | 8 (initialization + seven periodic) |
| Recorded market telemetry | 393 events |
| Market queue wait, seven 30-second buckets | bucket medians 0 ms; highest bucket p95 16 ms, p99 105 ms, maximum **105 ms** |
| Maximum market queue depth | **2** |
| Market processing duration | highest bucket p95 56 ms, p99/max **103 ms** |
| `stale_market` / `queue_backlog` / `reconcile_failure` | **0 / 0 / 0** |
| `periodic_reconcile_discarded` | **0** |
| Stream health reports | 7, each `failed=[]` |
| Entry/order request/ACK/fill, intents and commands | **0** |

The journal stores bucket summaries, not raw per-event queue samples. **Full-session p50/p95/p99 are UNAVAILABLE**; the bucket figures must not be presented as full-session percentiles. Exact REST collection-only latency is also **UNAVAILABLE**: the persisted periodic duration includes worker collection, scheduling and serialized application. No explicit dropped-event counter or raw aggTrade ID sequence is retained, so exact source-to-consumer completeness and order cannot be independently audited from this journal. The FIFO consumer path and absence of queue overflow/error provide supporting operational evidence only. The user stream had a healthy heartbeat but no execution messages, as expected without orders.

`exchange_verified=true` was observed before and after completed periodic cycles. The code sets it false while a periodic worker is pending, and offline tests cover this gate; this short Demo run did not persist a historical status sample during each GET, so an observed in-flight value is **UNAVAILABLE**. The final Ctrl+C produced a `FLAT → HALTED` transition with reason `graceful shutdown; protective stop retained`. There was no safety HALT during observation. After exit, OS process inventory showed no runner and CLI status reported HALTED/DISARMED, `runner_alive=false`, position zero and no unresolved intents.

## Signed post-run audit

With the runner stopped, signed read-only GETs found HOMEUSDT nonzero position **0**, regular open orders **0**, Algo open orders **0**, HOME order-history entries **0** and HOME trade-history entries **0** in the smoke interval. The new SQLite journal was preserved. No Demo/Live order, DELETE or account configuration change was sent.

## Comparison and decision

Demo 010 had a 5,044 ms periodic reconciliation followed by market queue waits of 4,848–5,227 ms, queue depth 20 and a stale-event safety HALT. In this DISARMED smoke, seven periodic cycles completed in at most 1,335 ms, maximum observed bucket queue wait was 105 ms, maximum depth 2 and no stale/backlog event occurred. The offline 5.5-second REST stress test remains the evidence for the particular long-delay case; this Demo run confirms normal periodic operation on the actual exchange, not guaranteed behavior under every future REST delay.

**GO to propose** a separately authorized supervised session after code/report review and a fresh signed preflight. **NO-GO to start one automatically or unattended.** Mandatory Entry/Exit/Stop REST can still pause the market consumer; execution-event handling was not exercised; exact source trade completeness is not journal-auditable; Explicit Protective Stop `DELETE → CANCELED` remains unverified under its separate acceptance gate. This smoke says nothing about ART trading edge or PnL.
