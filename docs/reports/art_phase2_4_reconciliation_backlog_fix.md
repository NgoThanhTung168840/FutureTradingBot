# ART Phase 2.4 — Periodic reconciliation backlog fix

## Evidence and root cause

Read-only inspection of `supervised_010.sqlite3` confirms a periodic `reconcile_timing` of **5,044 ms** at 22:57:22.721 ICT. The next stale market event waited **4,848 ms** in the local queue; exchange-to-WebSocket receive was **344 ms**. At the safety HALT, two market events had queue waits **5,167/5,227 ms**, versus exchange-to-receive **336/362 ms**. Queue depth reached 20. The journal contains no `order_request`; the signed Demo audit in the session report confirmed no position, open order or trade. The session was interrupted after about 32 seconds, not a completed zero-trade 30-minute test.

In `run_stream`, `await asyncio.to_thread(engine.reconcile)` moved blocking REST off the event loop but still suspended its sole market consumer. WebSocket readers continued to enqueue trades. The precise slow REST endpoint remains unisolated; the measured local queue wait establishes that the five-second consumer pause was the immediate cause of stale processing. Synchronous lifecycle operations and control commands can also pause this consumer. They remain synchronous because changing their ordering without a separate proof would risk order/stop races.

## Change and concurrency model

Periodic reconciliation now starts one background worker that performs only signed read-only `positions`, regular open-order and Algo open-order GETs. It never touches `Engine` or SQLite. The consumer keeps processing every aggTrade in FIFO order and prioritizes user-stream events. At start, exchange verification becomes false, blocking new Entry. Market prices may refresh the flat anchor, but cannot generate an Entry until the snapshot is applied. An existing position can still take its required synchronous Exit path.

When the worker finishes, the consumer compares a captured revision covering state, position, pending/stop IDs, order count, Emergency latch and lifecycle journal events. A changed revision discards the old snapshot and schedules a fresh one; it cannot mark the exchange verified. Otherwise the consumer alone applies `Engine.reconcile(snapshot)` and writes its journal evidence. A GET error, reconciliation mismatch or snapshot collection longer than 10 seconds HALTs and keeps Entry disabled. One worker at a time is permitted. On stream teardown the worker is drained before reconnect to avoid overlapping requests. The 10-second limit is a snapshot validity guard, not a change to `stale_ms=5000` or market event freshness.

Mandatory Entry/Exit/Stop reconciliation is unchanged. Therefore this fix addresses the observed **periodic** pause; a slow mandatory lifecycle REST operation can still back up the market consumer and correctly trigger fail-closed handling. No aggTrade is dropped or coalesced; quote coalescing is unchanged.

## Offline verification

The new regression test holds periodic REST for **5.5 seconds** while producing market events continuously. It processed **347** ordered events, with queue wait median **15.45 ms**, p95 **16.52 ms**, p99 **22.52 ms**, max **24.15 ms** in this offline run; no false HALT or Entry occurred. The corresponding Demo 010 queue-wait bucket was p95 **4,560 ms**, p99/max **5,227 ms**, with max depth 20. The workloads differ, so these numbers demonstrate removal of the five-second periodic pause, not a production latency guarantee. Additional tests cover a lifecycle revision change during the GET (discard rather than apply), signed GET failure (HALTED), and worker shutdown. Existing tests cover genuine stale/backlog handling, Emergency Stop, session deadline and order lifecycle.

Full-suite result: **191 passed** with a fresh workspace-local pytest temp directory. An earlier run reached 188 passes and three setup errors because the host's shared pytest temp directory denied access; those three setup errors were environmental, not assertion failures. No Demo order or DELETE was sent, and historical journals were not modified.

## Remaining gate

**NO-GO for an automatic or unattended session.** This fix has offline evidence only. A fresh, separately authorized, operator-supervised Demo session may be considered after code review and a read-only preflight, with queue/reconciliation timings monitored. Explicit Protective Stop `DELETE → CANCELED` remains unverified and must retain its separate acceptance status. No evidence here establishes trading edge or execution quality on HOMEUSDT.
