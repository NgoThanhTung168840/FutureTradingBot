# ART Phase 2.4 – Lifecycle Acceptance & Public Validation

## Offline lifecycle acceptance

An integration test now invokes the actual diagnostic `run()` with two fake WebSocket readers whose `recv()` blocks indefinitely. The independent deadline sets the stop event; readers are cancelled, task results are collected, telemetry is flushed, a completion row is committed, and SQLite is reopened from a new connection.

The test verifies:

- bounded return despite blocked readers;
- reader cancellation and no orphan task after `asyncio.run()` returns;
- durable `completion` row and classification;
- counter mismatch/error classification as `DATA_INCOMPLETE`;
- valid completion classification remains readable after reopening SQLite.

The completion write bug found during this acceptance pass (closing the diagnostic connection before inserting the completion row) was fixed and covered.

## Durable classification

Completion rows contain run ID, start/end time, counters, candidate summary, errors, classification and journal path. Classification is derived from reconciled counters and persisted candidate rows, not stdout or process exit:

- `DATA_INCOMPLETE` for missing/mismatched counters, errors or flush failure;
- `ZERO_SIGNAL` for complete processing with no candidates;
- `BLOCKED_SIGNAL` for complete processing with candidates but no depth attempt;
- `GUARD_REACHED_DEPTH` when a candidate reaches REST depth.

## Public observation

No new public observation was run during this task. The prior run remains `DATA_INCOMPLETE` because it ended before its final summary. A future bounded run can now be classified from its durable completion record.

## Safety and validation

The harness remains public-only, `LIVE_SHADOW` with `client=None`, and has no credentials, signed endpoint, intent or order path. ART E/D and all Entry Guard thresholds are unchanged; historical journals are untouched.

Full pytest: **203 passed**.

## Readiness

The diagnostic lifecycle is ready for one future bounded public observation. Trading-session readiness is not implied. Any future Demo execution requires separate operator authorization and fresh signed preflight.

