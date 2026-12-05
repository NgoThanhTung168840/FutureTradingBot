# ART Phase 2.3 — supervised Demo preparation result

Date: 06/12/2026 (Asia/Bangkok). Base commit: `849f0dc`, branch `codex/art-phase2-1-demo-hardening`.

## Evidence and changes

- Phase 2.2 report now records the user's later authenticated AIAUSDT read-only result: One-way, ISOLATED, 1x, account read, no positions/orders, private WS connectivity, safety gate passed. The Agent did not rerun authenticated verification or receive credentials/raw account responses.
- Emergency Stop now sets a durable SQLite latch **when queued**, rejects pending `start`/`resume`, rejects new activation until reset, and survives process restart. Reset requires `--confirm-emergency-reset`, HALTED state and successful exchange reconciliation showing flat with no open/orphan orders. Entries remain disabled after reset. A REST request already executing when emergency is queued cannot be interrupted.
- A fake-exchange lifecycle test checks confirmed entry, signed position, active protective stop, reduce-only exit, flat exchange state, no orphan orders, and two fill/fee journal records. This does not validate Binance Demo order schemas or user-stream execution-event delivery.
- [Supervised lifecycle protocol](../guides/art_phase2_3_supervised_lifecycle.md) defines live preflight, dynamic minimum quantity, stepwise exchange/journal evidence, stop conditions and manual Demo UI recovery.

## Tests

`python -m pytest -q`: **122 passed in 12.96 s** with workspace-local Windows TMP/TEMP and localhost access for mock HTTP tests. No Binance order API was called.

## Acceptance checklist

- [x] Read-only Demo safety prerequisites reported passed by user; repeat immediately before order testing.
- [x] Emergency Stop invalidates queued activation and persists through restart in local tests.
- [x] Reset requires explicit operator flag and verified flat reconciliation in local tests.
- [x] Fake-exchange lifecycle and fee journal test passes.
- [x] Full pytest passes.
- [x] Runbook includes minimum valid quantity calculation, operator checkpoints and manual recovery.
- [ ] Separate explicit authorization for one small virtual-money order cycle.
- [ ] Actual Demo entry/FILLED event, signed position, active Algo stop, reduce-only exit, flat reconciliation and fee journal verified under supervision.

**Status: prepared for a separately authorized supervised Demo order test; no Demo order has been sent.** No unattended trading or real-money use is approved. The old Stop and Reverse holdout and ART V2 E/D are unchanged.
