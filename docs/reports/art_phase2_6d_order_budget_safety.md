# ART Phase 2.6D – Order Budget Semantics and Safety

## Scope

This change resolves the ambiguity found in Phase 2.6C without connecting to
Binance or changing ART V2 (`E=200`, `D=100`) or any risk limit. No runner was
started and no exchange state-changing request was made.

## Root cause

The legacy `orders` journal field is cumulative request telemetry, while the
Demo gate also used it as an active Entry-plus-protective-stop capacity check.
Consequently a normal reduce-only exit made a complete lifecycle report three
orders when `max_orders=2`, even though the two order slots reserved before
entry were Entry and its protective stop. Treating that cumulative value as a
complete-lifecycle cap was ambiguous and could incorrectly suggest that the
normal exit was unsafe.

## Explicit semantics

| Control | Meaning | Default / behavior |
|---|---|---|
| `entry_request_budget` | Maximum Entry request opportunities in a session; counted before dispatch, including rejected/unknown outcomes | `1` |
| `max_orders` | Legacy Demo active-slot guard: Entry plus its protective stop must fit before Entry dispatch; retained for backward compatibility | Existing configured value (normally `2`) |
| `request_attempts` | Durable observability count of every request attempt: Entry, protective stop, reduce-only Exit, stop cancellation and future recovery requests | Journaled before the request |
| `max_total_request_attempts` | Explicit operational ceiling for total attempts/monitoring; configuration is backward-compatible and validated positive | `8` |
| `orders` | Legacy cumulative request telemetry, retained for reports and compatibility; not used to deny a reduce-only Exit solely because Entry budget is exhausted | Existing journal value |

An Entry reservation is never retried after rejection, timeout or unknown
outcome. Protective-stop placement and reduce-only recovery remain available
under their own state/reconciliation gates; they are not blocked merely because
the Entry budget is exhausted. Existing HALT, exposure, reconciliation,
session-deadline, fee and notional limits remain authoritative.

The current dispatch gate allows the already-reserved Entry request and rejects
only a request beyond `entry_request_budget`. Request counters are written
before HTTP calls, so an uncertain outcome cannot silently create an unlimited
retry path.

## Code and compatibility

`Settings.load()` accepts the two new optional fields. Existing private configs
remain valid without edits; omitted fields use the defaults above. Operators
may explicitly add:

```json
"entry_request_budget": 1,
"max_total_request_attempts": 8
```

Do not edit private configuration automatically. `max_orders: 2` continues to
reserve the Entry and protective-stop slots; it is not reinterpreted as a
three-request lifecycle cap. The legacy `protective_stop_order_slot_missing`
reason is retained for compatibility.

## Request accounting

- Entry: reserve intent, increment `entry_requests`, `request_attempts` and
  legacy `orders`, then dispatch. Timeout/unknown remains counted and enters
  existing supervised recovery/HALT behavior.
- Protective STOP_MARKET: increment `request_attempts` and `orders` before
  dispatch; rejection/unknown remains fail-closed with exposure protected or
  requiring recovery.
- Reduce-only Exit/Emergency Exit: increment `request_attempts` and `orders`
  before dispatch. These exposure-reducing requests are not denied by an
  exhausted Entry budget.
- Stop cancellation: increment `request_attempts` before DELETE. Existing
  cancellation-latch and unknown-outcome handling remain unchanged.
- Reconciliation reads do not consume an order budget. Any future
  state-changing recovery request must use the same pre-request accounting.

## Verification

The deterministic suite completed successfully:

```text
205 passed in 55.04s
```

Coverage includes the existing stateful fake-exchange lifecycle and failure
tests, plus a regression demonstrating that `max_orders=2` permits Entry +
protective stop + normal reduce-only Exit while still allowing only one Entry
opportunity.

## Remaining risks and classification

This is an offline semantic and regression result. It does not verify current
Binance Demo filters, account state, or exchange-specific Algo-order behavior.
An operator must perform a fresh signed read-only preflight before any future
supervised session. Therefore the implementation is **GO for offline semantic
acceptance; NO-GO for exchange execution until fresh preflight and explicit
operator authorization**. No production or unattended trading is authorized.
