# ART Phase 2.4 – Market Data / Entry Guard Diagnostic

## Result

No new Demo process or order was started. Demo 014 was not modified. The historical journal proves that 920 candidates reached the Entry Guard, but it cannot identify the exact quote subreason because the old implementation persisted only `ENTRY_BLOCKED_INVALID_QUOTE`.

The deterministic offline reproduction shows that a synchronized market price plus valid bid/ask reaches the REST depth stage. No defect was found in the basic pre-depth predicate for a valid snapshot.

## Actual lifecycle

1. `aggTrade` is consumed FIFO by `process_market_message()` and updates `last_price`, `last_market_event_ms` and the strategy anchor.
2. `bookTicker` is consumed separately and updates `quote_bid`, `quote_ask`, `quote_event_ms` and `quote_received_ms`.
3. When `Strategy.observe()` emits LONG/SHORT while the account is otherwise eligible, `submit_entry()` schedules one bounded worker. It does not create an intent or call the exchange.
4. The worker snapshots price and quote under `_entry_guard_lock`. Missing price or either quote side fails before REST depth. Otherwise it requests depth, then re-reads quote state and applies freshness, spread, coverage and impact checks.
5. The market consumer consumes the result and rechecks session, HALT, reconciliation, exposure and one-entry state before creating an intent.

The quote fields are assigned as a complete tuple in `on_quote()` while the worker reads them under the same lock; a partially written bid/ask pair is therefore not expected. Quote revisions during the depth request are fail-closed. A valid quote can still be unavailable at the exact worker snapshot when an aggTrade candidate arrives first; that is a legitimate asynchronous-data condition, not proof of a software bug.

## Demo 014 evidence

- 920 `entry_market_quality` records, all legacy `ENTRY_BLOCKED_INVALID_QUOTE`.
- 0 persisted `signal` records in the old journal because signal logging occurred only after the guarded path; this was an observability defect.
- 368 quote batches and 327 processed quote events were recorded, proving quote traffic existed during the run.
- 1,583 market telemetry buckets and 3,548 market events were recorded.
- Quote age, worker snapshot state, scheduling delay and depth-attempt status were not recorded: UNKNOWN.

Consequently the historical root cause is bounded to the pre-depth branch (missing price or missing quote side), but the precise subreason is not recoverable. A persistent subscription failure is not supported by the existence of quote batches, while a per-candidate timing race remains plausible.

## Diagnostics added

Each future guard rejection records bounded, sanitized fields: candidate time and side, presence of price/bid/ask, receive/event ages, event timestamp as quote revision, worker snapshot time, worker scheduling delay, depth-attempted flag and (where applicable) exception type. New subreasons include `QUOTE_MISSING`, `QUOTE_PRICE_MISSING`, `QUOTE_NONPOSITIVE`, `QUOTE_CROSSED` and `QUOTE_TIMESTAMP_INVALID`.

ART signal events are now recorded before asynchronous guard evaluation, so future journals distinguish `ZERO_SIGNAL` from `BLOCKED_SIGNAL`. Existing guard thresholds and fail-closed behavior are unchanged.

## Offline reproduction

Regression coverage includes:

- aggTrade before bookTicker and missing quote;
- bookTicker before aggTrade and valid synchronized snapshot;
- crossed/non-positive/stale/timestamp-invalid quote;
- depth reachability with valid quote and anchor;
- slow depth, deadline expiry and shutdown cancellation;
- no intent/order before guard approval.

The valid-snapshot test confirms `depth_attempted=true` and an empty pre-depth reason list. Full pytest: **198 passed**.

## DISARMED feasibility and observation

The normal DISARMED runner does not arm strategy Entry evaluation, so it is not a faithful reproduction of Demo 014's guarded candidate path. No additional process was started; the deterministic harness is sufficient for this change and avoids repeated market observation without a decision benefit. A future isolated diagnostic harness may replay candidate/quote timing, but it must remain Git-ignored and orderless.

## Recommendation

Do not start another supervised trading session solely from this result. The next useful step is a fresh, operator-authorized DISARMED diagnostic/replay journal using the new fields, followed by a fresh signed preflight. A new trading session remains unjustified until the telemetry shows whether valid candidates consistently reach depth and whether the resulting execution lifecycle can be observed. No thresholds, ART parameters or risk limits should be loosened.

