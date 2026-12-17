# ART Phase 2.5 – Deterministic Execution Lifecycle Validation

## Architecture

The tests reuse the production `Engine`, `Strategy`, journal, reconciliation and protective-stop methods. `FakeClient` is a stateful in-process exchange model: one-way position state, regular orders, Algo STOP_MARKET state, fills, partial fills, order timeout/unknown outcome, stop rejection and cancellation failure. It has no network client, credentials or Binance endpoint.

## Scenario coverage

| Scenario | Existing production-path test evidence | Result |
|---|---|---|
| LONG entry → stop → normal exit → FLAT | `test_ack_is_not_fill_and_confirmed_fill_installs_stop`, close lifecycle tests | PASS |
| SHORT entry and partial exit | `test_short_signed_position_and_partial_exit` | PASS |
| Partial entry / delayed fill | `test_partial_fill_halts`, ACK-versus-fill tests | PASS |
| Entry timeout / unknown result | `test_timeout_halts_without_duplicate_order` | PASS |
| Stop rejected / cancel unknown | protective-stop and unknown-cancel tests; fake supports both failures | PASS / fail-closed |
| Stop trigger before local exit | stop trigger and terminal lifecycle tests | PASS |
| Partial exit | `test_partial_exit_uses_remaining_exchange_position` | PASS |
| Position mismatch | reconciliation mismatch tests | PASS |
| Restart with open protected/unprotected state | restart unresolved-intent and stop recovery tests | PASS / HALTED |
| Deadline FLAT / with position | deadline regression tests | PASS |
| Duplicate signal while pending | pending guard and duplicate-entry tests | PASS |
| WebSocket disconnect/open position | stream-health and fail-closed tests | PASS / HALTED |
| Risk limit reached | risk gate and session budget tests | PASS |

The suite also covers duplicate/late Algo events, idempotent fills/fees/PnL, stop cancellation proof, expiry recovery, emergency stop, test-entry cancellation races and atomic quote visibility.

## Safety invariants

Verified by the production-path tests:

- No duplicate Entry while an intent or quality worker is pending.
- Partial/unknown exposure is never treated as healthy FLAT.
- Protective stop remains active or the engine enters HALTED/recovery; it is not silently removed while exposure remains.
- Deadline, HALT and emergency latch block new Entry.
- Unknown order outcomes do not trigger unbounded retries or compensating orders.
- Reconciliation uses exchange position/order state and requires evidence before local settlement.
- Every transition and intent/fill lifecycle is journaled.

## Fake exchange changes

The existing `FakeClient` was extended with explicit failure controls for protective-stop rejection, cancellation outcome failure and unknown market-order outcome. Its stateful position/order/algo maps remain the source of truth across calls; no simplified trading engine was introduced.

## Validation

Full pytest: **203 passed**.

No Binance Demo/Live network access, credentials, trading runner or historical journal was used. ART E/D, Entry Guard thresholds and risk limits were unchanged.

## Remaining exchange-specific risks

The fake exchange cannot prove Binance matching priority, real order-book liquidity, latency distribution, Algo trigger semantics or user-stream delivery guarantees. Those remain risks for any future supervised Demo test. The deterministic suite proves state-machine safety and recovery behavior, not profitability or live execution quality.

## Recommendation

The production execution lifecycle is technically suitable for a separately authorized, tightly supervised Demo lifecycle test, subject to fresh signed preflight, operator presence and explicit acceptance of remaining exchange-specific risks. No unattended or Live deployment is recommended.

