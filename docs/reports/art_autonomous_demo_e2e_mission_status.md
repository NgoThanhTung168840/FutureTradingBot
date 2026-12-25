# ART Autonomous Demo E2E Mission – Engineering Status

## Continuity and audit

The existing research chain is preserved: Stop and Reverse was closed after
negative/underpowered expectancy evidence; Conditional Trend Following did not
establish an edge; ART V2 remains the execution baseline. This work keeps
`E=200 bps`, `D=100 bps`, the one-entry rule, 6 USDT notional cap, isolated 1x,
one-way mode and existing Entry Guard/reconciliation/HALTED semantics.

Reused components: `art.py` causal replay, `art_demo.py` Engine/Strategy,
SQLite Journal, Binance Demo adapter, reconciliation and protective-stop state
machine, existing safety tests and diagnostics bridge. No replacement indicator
strategy was introduced.

## Worker implementation

Added `bottrading.art_worker` and `scripts/art_worker.py` with a structured job
schema and three policy modes:

- `VALIDATE`: validates fixed configuration only.
- `SIMULATE`: uses the existing ART V2 replay path; it has no exchange client.
- `DEMO_ONESHOT`: requires an external, expiring one-shot permit bound to Demo,
  HEIUSDT, one Entry and the reviewed code version. It remains blocked until a
  separate signed preflight and production-runner wiring are verified. The
  worker now accepts only sanitized external preflight evidence, rejects a
  HALTED journal, and returns the existing runner command for native handoff;
  it never executes that command itself from Codex.

Added `bottrading.art_execution_host` and `scripts/art_execution_host.py` for a
native no-order host self-test and protected-root enforcement. The provisioning
script now requires an explicit separate Windows service account and rejects the
interactive/Codex user. It is intentionally not executed here because account
creation, ACL changes and service installation require operator administration.

Self-test command (operator installation stage, no orders):

```powershell
\.\.venv\Scripts\python.exe scripts\art_execution_host.py `
  --protected-root "$env:ProgramData\FutureTradingBotWorker" --self-test
```

Unknown fields, symbols, endpoints, parameters, notional and expired/consumed
permits are rejected. No arbitrary shell or Python execution is accepted by the
worker. No credentials are stored or read by this implementation.

## Simulation evidence

Using the existing historical AIAUSDT aggTrades replay (`2026-12-02` and
`2026-12-03`) and the unchanged ART V2 logic (`D=100`, `E=200`), the replay
produced 328 completed trades. The first three autonomous cycles were:

| Cycle | Side | Entry | Exit | Entry ms | Exit ms |
|---:|---|---:|---:|---:|---:|
| 1 | LONG | 0.06091 | 0.06086 | 1796190104024 | 1796191649151 |
| 2 | LONG | 0.06201 | 0.06244 | 1796194064795 | 1796195422614 |
| 3 | SHORT | 0.06134 | 0.06186 | 1796196396904 | 1796199504091 |

These are replay fills, not exchange executions. The replay summary's net
expectancy was approximately **−43.77 bps**, reinforcing that simulation
validates lifecycle mechanics, not profitability.

## Tests

The worker policy and replay integration tests pass. The repository's complete
suite remains the acceptance authority; no production strategy or risk test was
relaxed.

## Demo E2E status

**BLOCKED – authorization and safety boundary.** A valid independent permit
outside the Codex-writable workspace has not been provisioned or verified. The
known runner/journal also has a fail-closed HALTED history from stream and
reconciliation failure. No recovery was executed, no credentials were accessed,
and no Demo order was submitted. Therefore this work is **ENGINEERING_PASS for
the new policy/simulation scaffolding only**, not `DEMO_E2E_PASS`.

Before any Demo attempt, the operator must provision the external permit, run a
fresh signed read-only preflight, resolve HALTED only through the documented
supervised reconciliation procedure, and verify runner ownership. If ART V2
produces no signal during the bounded session, the result must be `NO_SIGNAL`.
