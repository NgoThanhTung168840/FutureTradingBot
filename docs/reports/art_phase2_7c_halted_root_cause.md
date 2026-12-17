# Phase 2.7C – HALTED Root Cause and Diagnostics Correction

## Evidence and conclusion

The observed `HALTED` state is an intentional fail-closed safety latch, not a
claim that the account is FLAT-ready. In `run_stream()` an unexpected stream
exception calls `engine.halt("stream disconnected; protective stop retained")`
and records an error. In `Engine.reconcile()`, any signed snapshot inconsistency
or REST failure calls `halt("reconciliation failed: ...")` and records a
`reconcile_failure` event. Fresh market data and heartbeats do not clear the
HALTED latch or re-arm entries automatically.

WinError 10061 is consistent with a refused local TCP connection during a
REST/WebSocket operation, but the sanitized journal does not identify the
endpoint or process owning the socket. It is therefore a symptom, not proof of
a specific network root cause. Recovery must be operator-supervised: perform a
fresh signed reconciliation, verify FLAT/no orders/no intents (or preserve
protection if exposed), then use the documented reset procedure and explicit
authorization. No recovery was executed.

## Diagnostics correction

The process matcher now accepts the actual CLI shape:

```text
python -m bottrading.art_demo --config <config> run
```

It excludes `status`, `verify-demo`, and other commands, matches process PID to
`runner_pid` in every corresponding journal snapshot, and requires stable
process start time and runner ID across all four snapshots. CIM failure remains
`INCONCLUSIVE`; it never becomes a liveness claim.

The report lists individual `safe_state_failures`. HALTED is always a failed
FLAT gate, even when `position_qty=0`; PASS also requires
`exchange_verified=true`, `position_qty=0`, `pending_id=null`, no orders,
commands or unresolved intents in every snapshot. SQLite remains read-only and
stream health remains sanitized.

## Validation

- Diagnostics bridge tests: 4 passed.
- Full pytest: 209 passed.
- No Binance calls, credentials access, runner control, journal writes or
  recovery actions were performed.
