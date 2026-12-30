# ART V2 Native Demo and Worker Runtime Status

## P0 native runner

The existing production command is:

```powershell
python -m bottrading.art_demo --config config/art_demo.local.json run
```

It starts disarmed; `start` is a separate command and must not be called until
fresh signed preflight, independent permit validation, supervised HALTED
reconciliation and operator activation are complete. The Codex environment
currently has neither Demo credential variables nor an external permit, so no
signed preflight or Demo order was attempted. Current status is **BLOCKED**,
not `NO_SIGNAL` and not `DEMO_E2E_PASS`.

## P1 runtime correction

`deploy_art_worker.ps1` now requires an independent Python runtime at:

`C:\ProgramData\FutureTradingPython\python.exe`

The launcher uses that absolute interpreter path; it no longer uses the mutable
repository `.venv`. Provisioning grants the worker read/execute access to the
runtime, while keeping it immutable. The operator must install a complete Python
runtime (interpreter, DLLs and dependencies) there before running deployment;
copying only `python.exe` is insufficient.

## Validation

Focused ART/worker tests: **123 passed**. The full suite remains the release
gate. No credentials, Binance calls, permit creation, runner control or orders
were performed.
