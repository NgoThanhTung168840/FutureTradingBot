# ART Phase 2.4 — Entry Guard latency and race validation

## Decision

`READY_FOR_SUPERVISED_PREFLIGHT` for offline implementation and configuration preparation only. Demo 014 remains unarmed and paused: no runner, journal or order was created. This result is not authorization to trade and does not establish execution quality or Trading Edge.

## Architecture review

Before this hardening, `Engine.on_market()` called `submit_entry()` on the market-consumer path. When an Entry guard was configured, `submit_entry()` performed a synchronous REST `/fapi/v1/depth` call before creating an intent. A slow depth response could therefore hold the consumer path for the full network duration, repeating the type of queue risk previously seen with slow reconciliation.

The guard now uses a single-worker bounded executor. The market consumer submits at most one quality evaluation and returns immediately. The worker performs only public depth I/O and pure quote/depth calculations. It does not write SQLite, create an intent or dispatch an order. On a later market-consumer turn, the completed result is consumed; the consumer rechecks current strategy state, session/deadline, operator authorization, exchange verification, pending exposure and one-entry history before creating an intent. The latest quote is read again after depth I/O. A cancellation event prevents a completed background result from dispatching after shutdown or safety cancellation.

The state model is fail-closed: a pending evaluation suppresses duplicate strategy evaluations; a stale/invalid/missing quote or depth failure rejects; a changed quote, deadline, reconciliation state, HALT or emergency latch rejects before intent creation. Protective Stop, reduce-only Exit, Emergency Stop and reconciliation do not use the Entry guard.

## Deterministic tests

Full offline pytest: **197 passed**.

The added tests cover:

- spread and tick limits, including three/four-tick rejection;
- invalid and stale quote;
- missing, thin top-level and multi-level depth;
- side-specific executable VWAP and impact;
- no Entry intent/order on quality rejection;
- duplicate evaluation suppression and one-entry allowance preservation;
- 5,500 ms mocked depth latency: market processing returned in under 1 second while depth was pending;
- deadline expiry during the slow depth request: the result was rejected and no order was sent.
- runner shutdown while depth was pending: the evaluation was cancelled and could not dispatch an order.

The slow-depth test is deterministic and proves the consumer does not wait 5,500 ms for the REST call. It does not claim a production percentile for a live queue; the repository still records bucketed pipeline telemetry rather than every queue sample.

## Prepared private configuration

The Git-ignored `data/art_demo/supervised_014.json` was backed up to `data/art_demo/supervised_014.pre_guard.json` and now contains the proposed, operator-review-only fields:

```json
{
  "entry_max_spread_ticks": 2,
  "entry_min_depth_coverage": "1.0",
  "entry_max_estimated_impact_bps": 20,
  "entry_quote_max_age_ms": 2000
}
```

`Settings.load()` parsed the file successfully. HEIUSDT, ART E=200/D=100, 6 USDT reference notional, 1 USDT session-loss cap, 0.10 USDT fee budget, `stale_ms=5000` and all existing risk fields are unchanged. `supervised_014.sqlite3` does not exist. Neither private config nor backup is committed.

These values are prepared for review; the code does not invent a broader three/four-tick acceptance policy. A 2-tick cap and 2,000 ms quote age are stricter than the existing 5,000 ms stale gate. The 20 bps impact cap applies to estimated displayed VWAP, not actual fill slippage.

## Safety and compatibility

Optional Settings fields default unset, preserving existing configurations. The asynchronous worker has one slot, so depth requests cannot grow without bound. Worker output is consumed by the market path before any intent; SQLite writes and exchange order calls remain serialized on the consumer path. Existing unknown-order, reconciliation and HALT behavior is preserved. A depth timeout or HTTP error produces a fail-closed quality rejection and does not retry an order.

Remaining risks include depth changing between snapshot and matching, top-of-book quantity disappearing, private user-stream execution events remaining untested by this offline work, and stale data arriving after the last public quote. The runtime guard reduces these risks but cannot make a MARKET order atomic with the order book.

## Demo 014 status

`CONFIG_PREPARED=YES`, `OFFLINE_VALIDATION=PASS`, `RUNNER_STARTED=NO`, `SESSION_ARMED=NO`, `ORDERS_SENT=0`. Before any separately authorized session, repeat signed Demo preflight and fresh market checks, confirm direct operator supervision, start one DISARMED runner, and verify reconciliation/stream health. The guard thresholds must be explicitly accepted for that session. No `run`, `start`, `resume`, Test-only Entry, account configuration change or order was performed here.
