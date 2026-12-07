# ART Phase 2.3.2 — WebSocket queue backlog diagnosis

Date: 08/12/2026 (Asia/Bangkok). Base: `e27c772`. No Demo/Live order, `start`, `resume`, credential access, or mutation of `supervised_003.sqlite3` occurred.

## Read-only evidence

The journal passes `PRAGMA quick_check=ok`. Its final state is HALTED with zero position and orders and no unresolved intent. The first `FLAT → HALTED` transition was at **2026-12-07 17:53:47.968 UTC** (00:53:47.968 Bangkok), reason `WebSocket queue item delayed`. The preceding `stream_health` at 17:53:36.491 UTC showed no failed stream and queue size zero. A quote burst then developed. Two nearby reconciliations completed in 1,152 and 1,197 ms; the last ended about 12.8 seconds before the first HALT. They may consume capacity periodically, but this journal does not establish a REST call as the direct trigger at HALT.

| Observation | Journal result | Interpretation |
|---|---:|---|
| Full run telemetry | 3,495 aggTrades; 11,231 bookTicker; 2,624 s | Mean 1.33 market and 4.28 quote events/s |
| 60 s around first HALT | 74 market events over 44 active seconds; 292 quote events over 53 active seconds | Mean 1.68 and 5.51 events/active second; maxima 3 and 13/s |
| Full run one-second maximum | 9 market, 35 quote | Bursts exceed the mean |
| Slow event records | 18 total: 17 quote, 1 market; median 402.5 ms, p99 617 ms | Quote handling dominated recorded slow consumer work |
| Backlog records | 25, all quote; queue depth up to 46; queue wait median 8,655 ms, p95 12,408 ms, p99 12,457 ms | These quantiles apply **only to logged delayed events**, not all messages |
| Stale market records | 10; queue wait median 8,882.5 ms, p95/p99 12,508 ms | aggTrades waited behind prior work; no aggTrade sampling was used |
| Periodic reconciliation | 86 calls; median 1,110 ms, p95 1,454 ms, p99 2,661 ms | A meaningful periodic consumer pause |
| Clock offset | −231 ms in stale records | Does not explain 5–12 s queue waits |

The old `total_age_ms` is wrong for this incident: `run_stream` passed the WebSocket **receive** timestamp as `processed_ms` to `on_market`. For the last recorded market event, `total_age_ms=467` and `exchange_to_receive_ms=467`, while `queue_wait_ms=5,350`. The dequeue wall timestamp and clock offset imply age of about **5,817 ms before strategy processing**. Negative `dequeue_to_process_ms` values expose the timestamp mix-up. The market message was received promptly, then waited inside the local queue. The journal cannot separate the remaining time among thread dispatch, SQLite commits, Python scheduling and other work; it lacks per-message processing and SQLite timing for non-slow events. User-stream execution latency cannot be estimated from this no-order run.

| Source | Available old processing samples | Available old queue-wait samples | Missing evidence |
|---|---:|---:|---|
| Market | 1 slow sample: 259 ms | 10 stale records, p95/p99 12,508 ms | Full processing and queue-wait distributions |
| Quote | 17 slow samples: median 415 ms, max 617 ms | 25 delayed records, p95 12,408 ms, p99 12,457 ms | Fast-event timings and full queue-wait distribution |
| User | 0 execution events | 0 | No user-stream processing/queue-wait estimate possible |

No historical per-call SQLite commit duration was captured. The new `pipeline_stats` measures it, while `reconcile_timing` already measures periodic signed REST reconciliation.

## Minimal pipeline change

- Every aggTrade remains in FIFO order and reaches ART V2 at full resolution. User-stream events use a separate bounded priority queue and are handled before periodic REST/command work; overflow or reader failure still HALTs. Neither source is sampled. A delayed user event is still processed after the runner HALTs.
- In DEMO_TRADING, bookTicker is not used for strategy signals or market-order pricing. The reader validates and counts every quote, retains the latest quote and emits one durable `quote_batch` record roughly every five seconds instead of enqueueing each quote for `asyncio.to_thread` and telemetry. LIVE_SHADOW still processes every quote because its fill proxy requires them. Quote WebSocket heartbeat remains independent.
- The market worker now stamps actual processing time. A genuinely stale aggTrade, uncontrolled market/user backlog, invalid data, failed heartbeat or disconnect remains fail-closed. The queue wait and age diagnostics now use compatible clocks.
- Idle command polling avoids a write transaction when no command is pending. Existing Emergency Stop and test-only command priorities remain intact.
- New 30-second `pipeline_stats` records per-source throughput, queue depth, queue-wait and processing p95/p99, plus measured SQLite event/state/telemetry write durations. Existing `reconcile_timing` records REST reconciliation. These metrics require a future supervised runner session; this task did not start one.

## Before/after offline measurements

On this local Python/SQLite environment, 1,000 synthetic quote messages took **228.42 ms** when each invoked `asyncio.to_thread(journal.telemetry)` and **13.09 ms** to parse/coalesce with one journal write: **17.45× faster** for quote telemetry. The two instrumented SQLite writes in that microbenchmark had median 14.05 ms and maximum 18.77 ms. This measures an isolated temporary database, not Binance traffic or the original journal's write latency.

An explicit five-second deterministic stress model used the observed near-HALT peaks (**13 quote and 3 market events/s**), one user event, and **355 ms** per quote (the smallest recorded slow quote duration). Results:

| Model | Market/user processed | Quote handling | Queue wait p95 | Queue wait p99 | Virtual drain time |
|---|---:|---|---:|---:|---:|
| Old single FIFO | 15 market + 1 user | 65 individual quote jobs | 17,042.69 ms | 17,876.92 ms | 23.155 s |
| Demo quote coalescing | 15 market + 1 user | 65 validated into a batch | 0 ms | 0 ms | 4.672 s |

An additional modeled **1.2 s REST pause plus 350 ms SQLite pause** kept the coalesced market/user queue below the unchanged 5 s stale threshold. These are deterministic stress scenarios using measured input rates and recorded slow durations, **not** a post-fix authenticated Demo observation. They demonstrate the capacity difference but cannot establish production stability. A future supervised session should compare `pipeline_stats` p95/p99, quote batch counts, user-event lag and reconciliation timing against this baseline before any trading authorization.

## Verification and limits

Offline regression tests cover quote coalescing/counts, market FIFO and user priority, actual processing-time age, burst traffic, injected REST/SQLite pauses, existing market inactivity, command/Emergency responsiveness and test-only Entry. No aggTrade is intentionally dropped. Cross-stream priority can change relative processing order between a market and a user event; each stream's internal order is preserved and exchange reconciliation remains authoritative. A sustained market burst or slow user/REST/SQLite operation can still exceed the stale threshold and correctly HALT. The previous journal was not changed. Phase 2.3.2 local exit remains unverified and Phase 2.4 remains NO-GO.

Full offline `pytest -q --basetemp=.tmp\pytest-backlog-final2`: **158 passed in 25.77 s**.
