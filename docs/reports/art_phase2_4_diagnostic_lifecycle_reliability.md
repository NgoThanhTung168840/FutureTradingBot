# ART Phase 2.4 – Diagnostic Lifecycle Reliability Fix

## Confirmed root cause

The previous observation did not emit a completion record because shutdown depended on `asyncio.gather()` returning from websocket readers. A reader blocked in `ws.recv()` could remain alive after the wall-clock condition was reached; the process was then interrupted before the final counter reconciliation, telemetry flush and JSON/journal write. This was a confirmed lifecycle defect. It was not evidence of a missing market signal.

## Shutdown sequence after the fix

The harness now uses an independent deadline task and an explicit stop event. Readers use bounded receive waits and exit when the event is set. In `finally`, the runner:

1. sets the stop event;
2. cancels all reader/deadline tasks;
3. awaits all task results with `return_exceptions=True`;
4. flushes the engine telemetry;
5. reconciles counters and candidate rows;
6. writes and commits a durable completion row;
7. closes the diagnostic and engine SQLite connections.

Reader/consumer exceptions are retained in the completion payload. Cancellation is not silently converted into success.

## Completion record and classification

The private diagnostic journal now has a `completion` table with `run_id`, start/end timestamps, deadline flag, classification and structured payload. Classification is deterministic:

- `DATA_INCOMPLETE`: missing required counters, mismatch, reader/consumer error, failed flush or unresolved shutdown.
- `ZERO_SIGNAL`: complete counters and no candidate.
- `BLOCKED_SIGNAL`: complete counters and candidate rows, all rejected before depth.
- `GUARD_REACHED_DEPTH`: complete counters and at least one candidate with a depth attempt.

Process exit alone never implies success. A missing completion row remains `DATA_INCOMPLETE`.

## Deterministic validation

The orderless test suite covers the classification function, malformed aggTrade rejection, engine-path candidate generation, atomic quote publication, deadline/guard behavior and existing depth cancellation/shutdown paths. The lifecycle code uses local task cancellation and does not connect to Binance in tests.

Full pytest: **202 passed**.

## Safety

No credentials, signed endpoints, trading runner, order method, Entry intent, ART parameter or risk threshold was changed. No live observation was run during this task. Private SQLite journals remain ignored and uncommitted.

## Remaining limitations

The harness still depends on public WebSocket availability and public depth REST. A network provider can fail before any meaningful market sample; that is correctly reported as `DATA_INCOMPLETE`. The completion payload is now durable, but it does not make a short observation representative of market opportunity or Trading Edge.

## Readiness

The harness is ready for one future bounded read-only observation. That observation should be classified only from the durable completion row. A future supervised trading session remains out of scope and requires separate authorization and fresh signed preflight.

