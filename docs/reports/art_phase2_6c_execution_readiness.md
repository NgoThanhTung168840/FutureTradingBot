# ART Phase 2.6C – Final Execution Readiness Gate

## Scope

Repository branch `codex/art-phase2-3-1-stop-recovery`, reviewed from operator-reported preflight context at baseline `8574deb`. No runner was started, no Engine was armed and no Demo/Live request was sent by this review.

## Readiness matrix

| Gate | Evidence | Result |
|---|---|---|
| Offline deterministic lifecycle | 205 pytest tests pass after this review | PASS |
| Startup safety | `run_stream()` initializes then keeps entries disabled; `start()` requires FLAT, fresh anchor, fresh price and reconciliation | PASS |
| Restart safety | `initialize()` reconciles; non-flat/uncertain state is HALTED; `recover_commands()` does not auto-resume | PASS |
| Entry Guard/deadline/HALT | Covered by existing production-path tests | PASS |
| Partial/unknown Entry and Exit | Covered; unknown outcome HALTs and reconciles | PASS |
| Protective stop safety | Placement confirmation and cancellation proof required; uncertainty HALTs | PASS offline |
| Private user stream | Production creates listen key, keepalive and reconnects with REST reconciliation fallback; execution-event delivery on this account is not independently verified here | NOT_VERIFIED |
| Operator-provided Demo preflight | Reported PASS by operator, not replayed by Codex because credentials unavailable | NOT_VERIFIED by Codex |
| `max_orders=2` full lifecycle semantics | Entry + protective stop increments `orders` to 2; normal reduce-only Exit increments to 3 | CONFIGURATION BLOCKER |

## max_orders semantics

The code treats `max_orders` as a cumulative journal counter for risk gating, while the Entry gate reserves two slots (`orders + 2`) for MARKET Entry plus protective Algo stop. `close_position()` increments the same counter but has no equivalent max check. A deterministic test with `max_orders=2` proves a complete Entry → Stop → reduce-only Exit lifecycle ends with `orders=3`.

Therefore `max_orders=2` is sufficient as an active Entry/stop slot reservation, but it is not a cap on all requests in a complete lifecycle. This ambiguity must be explicitly accepted or corrected before trading. No silent interpretation is made here.

## Safety review

The reviewed implementation fail-closes on Entry ACK without fill, partial fill, protective-stop rejection/timeout, unknown Algo outcome, exit timeout, position mismatch, stale/missing stop, deadline exposure and emergency-stop recovery. It does not auto-resume after restart and requires explicit CLI control.

## Verified CLI commands

These commands match the current parser; they are documented only and were not executed for trading:

```powershell
python -m bottrading.art_demo --config config/art_demo.local.json verify-demo
python -m bottrading.art_demo --config config/art_demo.local.json run
python -m bottrading.art_demo --config config/art_demo.local.json status
python -m bottrading.art_demo --config config/art_demo.local.json start
python -m bottrading.art_demo --config config/art_demo.local.json stop-new-entries
python -m bottrading.art_demo --config config/art_demo.local.json emergency-stop
python -m bottrading.art_demo --config config/art_demo.local.json reconcile
```

`run` starts the process disarmed after reconciliation. `start` is a separate operator command and requires a fresh anchor/price and verified FLAT exchange. `stop-new-entries` disarms without cancelling protection. `emergency-stop` latches and requires supervised recovery. `status` is the monitoring command; `reconcile` is read-only exchange reconciliation but still requires a running journal context.

## Test result

Full pytest: **205 passed**. Added deterministic coverage documenting the `max_orders=2` semantics. No strategy E/D, guard threshold, private config or journal was changed.

## Final classification

**NO-GO – CONFIGURATION/READINESS BLOCKED.**

The operator-reported account preflight is favorable, but Codex cannot independently verify it without credentials, and `max_orders=2` does not cap a complete three-request lifecycle as its name may imply. Resolve and explicitly approve the order-budget semantics, then repeat a fresh read-only preflight before considering `GO_FOR_OPERATOR_AUTHORIZATION`. That classification would not itself authorize trading.

