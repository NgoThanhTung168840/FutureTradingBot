# ART Phase 2.4 – Differential Replay & Signal Lifecycle Audit

## Conclusion

The discrepancy is explained primarily by sampling and by the production guard lifecycle, not by two different ART formulas:

- Demo 014 ran for about 30 minutes and recorded 920 guard evaluations.
- The public diagnostic ran for only 5 minutes and produced no ART candidate.
- The old Demo 014 journal did not record candidate side/price before the guard, so it cannot prove that all 920 evaluations were independent opportunities.

The deterministic replay confirms that production `Strategy` and the diagnostic `Strategy` generate identical outputs for identical ordered prices and initial state.

## Strategy lifecycle

`Strategy` starts with no anchor. The first market price establishes `flat_anchor`, `flat_high` and `flat_low`. While FLAT, a 2% move from the observed extreme produces LONG or SHORT. The strategy remains `side=0` until `filled_entry()` is called.

Therefore, if a candidate is rejected by the Entry Guard, the strategy remains FLAT. A subsequent price still beyond the same threshold produces another candidate. This is retry behavior, not duplicate intent creation: `entry_quality_pending` suppresses concurrent workers, and the final state/risk gates prevent an intent until a quality result succeeds.

This behavior can produce repeated evaluations of one persistent opportunity and explains how a long Demo window can accumulate many guard records. It is not possible to classify those records as independent opportunities from the old journal.

## Demo 014 evidence

- 920 `entry_market_quality` records, all `ENTRY_BLOCKED_INVALID_QUOTE`.
- Candidate side, candidate price and explicit signal timestamps were not persisted in the old implementation.
- Quality-event inter-arrival times ranged from 4 ms to 182,051 ms; median was approximately 1,048 ms. These are rejection-event times, not independently verified signal times.
- The old journal cannot reveal threshold crossings, repeated prices or strategy reset boundaries. Those fields are **UNKNOWN**.
- No Entry intent, order or fill existed, so no duplicate order was sent.

## Differential replay

`tools_signal_lifecycle_replay.py` feeds the same ordered price sequence into two independent `Strategy` instances. The resulting state, anchor, side and candidate sequence are byte-for-byte equal. The replay also demonstrates repeated LONG outputs while FLAT and above the same threshold; after `filled_entry()`, the same prices no longer create Entry candidates.

This is a deterministic lifecycle property, not a claim that the synthetic sequence reproduces historical Demo 014 prices.

## Tests and changes

Added a regression test documenting persistent-threshold retry behavior and the transition to a position after `filled_entry()`. No ART E/D, guard threshold, risk limit or execution path was changed. The differential replay is orderless and has no client or journal order methods.

Full pytest: **199 passed**.

No live observation, runner, start/resume command or Demo order was used.

## Assessment

- Production and diagnostic strategy logic agree for identical inputs: **PASS**.
- Repeated candidate evaluations are confirmed as a consequence of remaining FLAT after guard rejection: **CONFIRMED**.
- Whether the 920 records were all independent opportunities: **NOT DETERMINABLE** from the historical journal.
- Duplicate Entry intent/order risk: **NOT OBSERVED**; bounded pending evaluation and final gates prevent it in tested paths.
- A strategy-level latch/cooldown was not added because its semantics were not pre-specified and could suppress legitimate later opportunities.

## Recommendation

Do not start another supervised trading session from this evidence alone. The next technical step is a fresh isolated diagnostic/replay journal using the new candidate telemetry (side, price, anchor, threshold, candidate ID and worker outcome). That will distinguish persistent-threshold retries from independent crossings without modifying ART behavior. A new Demo trading session requires separate operator authorization and fresh signed preflight.

