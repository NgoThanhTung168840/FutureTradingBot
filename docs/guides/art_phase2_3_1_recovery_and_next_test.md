# ART Phase 2.3.1 — old journal recovery and next supervised cycle

## Old journal: no exchange writes

1. Stop the Demo bot runner. Check the Demo UI for AIAUSDT position, regular orders and Algo orders. Do not use `start`, `resume`, `emergency-stop`, `reset-emergency`, cancel, or an order command during this audit.
2. In the credentialed local PowerShell session, run the read-only command below. It requires `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET` in the process environment; do not paste them into chat or commit them.

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_recovery --config "$env:USERPROFILE\.art-demo\demo.json"
```

3. Require `passed=true`. Review any reason if false; do not edit SQLite manually. This check compares current position and open orders plus historical entry order, triggered stop order, Algo terminal status and trades/fees against the journal. It is read-only for SQLite and exchange.
4. If `passed=true`, keep the runner stopped and make a private backup copy of the SQLite journal and its WAL/SHM files if present. The optional repair command below changes **only local SQLite state** after repeating all signed GET checks. It leaves the bot HALTED and entries disabled. It was not run by the Agent.

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_recovery --config "$env:USERPROFILE\.art-demo\demo.json" --apply-local-recovery --confirm-runner-stopped
```

5. Require `local_recovery=FLAT_verified_HALTED_entries_disabled`; run the default read-only audit again and inspect local `status`. If any call fails, keep the runner stopped and request supervised review. Do not reset an Emergency Stop latch automatically.

## Next supervised Demo cycle: separate authorization required

- [ ] Explicit user authorization for one small virtual-money cycle and operator present at Demo UI.
- [ ] Fresh `verify-demo`: One-way, ISOLATED 1x, AIAUSDT TRADING PERPETUAL, flat, zero regular/Algo orders, safety gate passed.
- [ ] Full pytest passes; journal is reconciled and HALTED/entries disabled before a deliberate resume/start.
- [ ] Entry request, exchange FILLED, signed quantity and fee observed.
- [ ] Protective STOP_MARKET active with matching client Algo ID/Algo ID and correct trigger.
- [ ] Operator issues **one local `close-position`** while stop remains active; observe reduce-only request, FILLED order and no stop-trigger race.
- [ ] Bot cancels the protective Algo order only after exchange position is flat. Confirm cancellation status, no open orders, SQLite FLAT, correct fee/PnL and no duplicate exit.
- [ ] On partial fill, timeout, unknown outcome or stop/local-exit race: halt, preserve protection while exposed, inspect Demo UI and follow manual recovery. Do not use unattended trading.

See [the Phase 2.3.1 root-cause report](../reports/art_phase2_3_1_stop_recovery.md) for evidence and limitations.
