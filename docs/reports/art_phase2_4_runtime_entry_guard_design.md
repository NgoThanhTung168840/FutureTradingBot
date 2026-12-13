# ART Phase 2.4 — Runtime Entry Execution Guard

## Status

Implemented and verified offline at baseline `f248562` plus the current changes. Demo 014 remains **PAUSED**. No config or journal 014 was changed, no runner was started, and no Demo/Live order was sent.

## What changed

`Settings` now accepts optional, fail-closed Entry quality parameters:

- `entry_max_spread_ticks`
- `entry_max_spread_bps`
- `entry_min_depth_coverage`
- `entry_max_estimated_impact_bps`
- `entry_quote_max_age_ms`

They default to unset/disabled so existing configurations preserve behavior. The private 014 config was not edited and therefore does not enable a new policy without operator approval.

`DemoClient.depth()` reads the public `/fapi/v1/depth` endpoint. `Engine.on_quote()` retains the latest bid, ask, exchange event timestamp and local receive timestamp. Immediately before a strategy MARKET Entry intent is created, `submit_entry()` rechecks the latest quote age and validity, computes spread in ticks/bps, fetches a fresh depth snapshot, computes the requested side's displayed multi-level VWAP and price impact, and rejects before `journal.intent("entry")` when a configured gate fails. The guard is only on new strategy Entries. Protective Stops and reduce-only Exits do not call it.

The implementation does not treat a connected WebSocket as fresh data. Missing/invalid quote, stale quote, missing/insufficient depth, spread or impact breach produce explicit Entry quality reasons. Existing reconciliation, session deadline, Emergency Stop and unknown-order behavior remain separate safety gates; a serious existing HALT is not downgraded to a quality skip.

## Decision flow

```text
ART signal
  -> existing entry eligibility / risk / session gates
  -> fresh quote + valid bid/ask
  -> configured spread ticks/bps
  -> fresh multi-level depth
  -> quantity fully covered and estimated VWAP impact within limit
  -> create intent and dispatch MARKET Entry
```

Any failure before intent creation returns without consuming the one-Entry allowance. A quote or depth response can change after the check and before exchange matching; this remains an execution-model limitation.

## Proposed operator parameters

The repository does not choose or enable production values. For the current HEI Demo discussion, a possible session-only policy could use a maximum of **2 ticks**, quote age no greater than the existing **5,000 ms** stale limit, full displayed quantity coverage (`1.0`), and an explicitly reviewed VWAP impact cap. A bps cap may be redundant with a tick cap for HEI, but both are supported for symbols with different tick sizes. The operator must approve the exact values and add them to a future private config; no 3–4 tick acceptance was inferred from the implementation.

## Test evidence

Full offline pytest: **195 passed**. The added tests cover:

- one-, two-, three- and four-tick spread behavior;
- invalid and stale quotes;
- missing and insufficient depth;
- depth beyond a thin top level;
- side-specific VWAP and estimated impact;
- no Entry intent/order when the guard rejects;
- guard rejection without consuming the one-Entry allowance.

Existing tests continue to cover deadline, reconciliation, Emergency Stop, partial fills, protective Stop lifecycle and reduce-only Exit behavior. The first full-suite attempt had 191 passes and three Windows pytest temp-directory permission errors; rerunning with a workspace temp directory completed with 195 passes. The errors were test-environment setup failures, not code failures.

## Remaining risks

- The depth snapshot is not an executable order-book reservation. Levels can disappear before matching; estimated VWAP is not actual slippage.
- REST depth fetch adds latency. The quote is revalidated at the decision point, but no atomic exchange-side quote/depth guarantee exists.
- The guard currently records a quality rejection but does not implement a configurable policy for spread in the existing 014 config.
- BookTicker telemetry is not a private execution-event test. A connected stream is not proof of user-stream fill delivery.
- Current Demo evidence includes recurring three-tick widening and occasional freshness degradation. The implementation alone does not make HEI acceptable for a new session.

## Compatibility and Demo 014 readiness

The new Settings fields are optional and backward compatible. Existing ART V2 E=200/D=100 behavior, one-entry limit, 6 USDT reference sizing, deadline, Stop and Exit paths are unchanged. Demo 014's private config remains unchanged, its journal is absent, and no runner is active.

The guard is **offline-tested but not operator-approved or enabled for Demo 014**. Before activation, the operator would need to approve exact guard values, run a fresh signed safety preflight and market check, confirm direct Demo UI supervision, and separately authorize the session. This work does not change the earlier `MARKET_QUALITY_CAUTION` decision or authorize spread above two ticks.
