# ART Phase 2.4 – Demo 014 INVALID_QUOTE Root Cause Analysis

## Conclusion

Demo 014 was **BLOCKED_SIGNAL**, not `ZERO_SIGNAL`. The guard was invoked 920 times, which can only happen after the ART strategy returns an entry side from `Strategy.observe()`. No Entry intent or order was created.

The historical journal does **not** contain enough fields to identify whether each rejection was caused by a missing quote, missing price anchor, crossed/non-positive quote, or a quote race. All 920 records use the legacy aggregate reason `ENTRY_BLOCKED_INVALID_QUOTE`. Therefore the exact market-data subreason for the historical run is **UNKNOWN**, and it would be incorrect to claim that Binance data was invalid or that the guard itself was incorrect.

The code path is nevertheless precise: `entry_market_quality` is emitted with this aggregate reason only by the asynchronous worker's pre-depth check when `last_price` is missing or either quote side is missing. Later checks emit stale-data, spread, depth or impact reasons instead. Since all 920 historical records are the aggregate reason, all 920 reached that pre-depth branch. The journal did not persist the worker's quote snapshot or receive/event timestamp, so the underlying condition cannot be reconstructed.

## Evidence from Demo 014

- Journal: 920 `entry_market_quality` events; every payload was `{"passed": false, "reason_codes": ["ENTRY_BLOCKED_INVALID_QUOTE"]}`.
- ART `signal` events: 0 persisted. This is an instrumentation limitation: the old implementation recorded the `signal` event only after the guarded path had passed, so rejected candidates were invisible as signals.
- Quote ingestion evidence: 368 `quote_batch` events and 327 processed quote events in the persisted pipeline snapshots. This proves quote traffic existed, but not that a valid quote was present at each worker snapshot.
- Market telemetry: 1,583 market buckets, 3,548 market events. Pipeline snapshots show quote queue wait at 0 ms in the final persisted sample and no queue backlog.
- Depth/quote snapshots, quote age at rejection, worker start/end timestamps and quote revisions were not persisted: **UNKNOWN**.
- Signed reconciliation transitions did not create an Entry intent and are not the source of the aggregate invalid-quote code. They temporarily made `exchange_verified=false`, which is a separate safety gate.

## Decision path

`aggTrade` is consumed FIFO and updates `last_price`; `bookTicker` updates `quote_bid`, `quote_ask` and `quote_event_ms`. When ART observes an entry candidate, the guard submits one bounded depth worker. Before REST depth, the worker snapshots `last_price` and the quote. A missing price or quote returns the legacy aggregate invalid-quote code. If that passes, the worker re-reads the quote after depth I/O and applies freshness, spread, depth coverage and impact checks. The consumer then rechecks session, HALT, exchange verification, exposure and one-entry state before creating an intent.

The asynchronous design means a quote can legitimately be absent at the exact worker snapshot even though quote batches exist elsewhere in the session. A quote revision during depth is also a valid fail-closed rejection. The old journal cannot tell these cases apart.

## Changes made

The smallest safe diagnostics fix was applied:

- `QUOTE_MISSING`, `QUOTE_NONPOSITIVE`, `QUOTE_CROSSED`, `QUOTE_TIMESTAMP_INVALID` and `QUOTE_PRICE_MISSING` are now attached to the existing aggregate invalid-quote reason.
- ART `signal` is journaled before asynchronous guard evaluation, so future reports distinguish `ZERO_SIGNAL` from `BLOCKED_SIGNAL`.
- Existing spread (2 ticks), freshness (2,000 ms), depth and impact limits are unchanged. No safety gate was weakened.

No historical journal was modified.

## Offline validation

Full pytest: **197 passed**.

Added regression coverage for missing, crossed, non-positive and timestamp-invalid quotes. Existing tests for stale quotes, depth, impact, deadline cancellation, queue behavior, protective stops and reduce-only exits continue to pass.

The tests confirm:

- no Entry intent is created before a valid guard result;
- a changed/stale quote remains fail-closed;
- REST depth work does not block the market consumer;
- deadline, HALT, reconciliation and emergency protections remain active;
- exits and protective stops do not use the Entry guard.

## Remaining unknowns and recommendation

The historical run cannot prove whether the dominant cause was quote availability/race, an unrecorded price anchor, or a data-quality condition. It also cannot reconstruct quote age or quote/depth consistency at each rejection. The next supervised execution should use a fresh journal with the new signal and subreason telemetry, and should first perform a short DISARMED observation. Only with a fresh operator authorization and fresh signed preflight should another Demo session be considered. Do not reuse journal 014, loosen thresholds, or infer trading edge from this ZERO_TRADE result.

