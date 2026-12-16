# ART Phase 2.4 – Quote Availability Root Cause Analysis

## Finding

A confirmed visibility defect existed in the quote pipeline: the Entry Guard worker read `quote_bid`, `quote_ask`, `quote_event_ms` and `quote_received_ms` under `_entry_guard_lock`, but `on_quote()` wrote those fields without that lock. A worker could therefore observe fields from different bookTicker updates while a quote was being published. This did not create a synthetic quote or bypass fail-closed validation, but it could turn a valid update into an inconsistent pre-depth snapshot.

The defect did not prove that all 920 Demo 014 rejections were caused by this race. The old journal lacks the required per-candidate snapshot fields, so the historical subreason remains unknown.

## Pipeline audit

- `aggTrade` and `bookTicker` use separate FIFO queues and consumers.
- `on_quote()` receives the parsed bid/ask and exchange event time; receive time is assigned locally when omitted by the stream runner.
- Quote state is retained across normal reconnect handling; there is no intentional reset on each public stream reconnect.
- Missing or malformed quote data remains fail-closed. No synthetic fallback is used.
- The worker snapshots price and quote under `_entry_guard_lock`, performs public depth I/O, then re-reads quote state before evaluation.
- Quote event timestamps are not sequence numbers; the current revision marker is the latest exchange event timestamp.

## Deterministic concurrency evidence

Regression coverage exercises:

- aggTrade before first bookTicker: missing quote is rejected;
- bookTicker before aggTrade: quote remains available when the candidate is evaluated;
- quote received but queued versus processed;
- worker scheduled before a quote update;
- rapid quote updates while a depth worker is pending;
- malformed/crossed/non-positive quote values;
- repeated candidates while FLAT;
- atomic writer/reader visibility under the same lock.

The new atomicity test holds `_entry_guard_lock`, attempts a concurrent `on_quote()` update, and verifies the writer cannot complete until the lock is released. After release, the complete bid/ask/event/receive tuple is visible together. A valid synchronized snapshot continues to reach the depth stage.

## Fix

`on_quote()` now publishes the complete quote tuple under `_entry_guard_lock`. The change is minimal and does not alter ART thresholds, spread/depth/freshness limits, strategy behavior, order flow, protective stops or exits.

No historical journal was modified and no live observation or runner was started.

## Validation

Full pytest: **200 passed**.

The tests confirm:

- valid processed quote state remains visible to the worker;
- missing/invalid quotes remain rejected fail-closed;
- no synthetic quote fallback exists;
- no duplicate intent/order path is introduced;
- asynchronous depth, deadline, HALT, reconciliation, shutdown, protective stop and reduce-only exit behavior remain covered.

## Remaining uncertainty

The historical Demo 014 journal cannot establish whether the quote race occurred during any of its 920 candidates, because it predates per-candidate snapshot telemetry. The next diagnostic run, if separately authorized, should use the existing candidate fields (`quote_receive_age_ms`, `quote_event_age_ms`, `quote_revision`, `worker_snapshot_ms`, `depth_attempted`) to quantify this. It should not reuse journal 014.

## Readiness

The quote visibility defect is fixed and regression-tested, but this alone is not sufficient evidence for a new supervised Demo session. A fresh diagnostic/replay or short DISARMED validation with the new telemetry should precede any new operator-authorized trading session and fresh signed preflight.

