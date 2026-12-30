# P0 – Processing a Pending Reconciliation After Runner Exit

## Finding

`reconcile` is a durable enqueue-only CLI command. It prints `Command N
queued` and cannot process the command because `claim_command()` is called by
the running `run_stream()` control loop. This is expected behavior, not an
HTTP/reconciliation defect.

On startup, `Journal.recover_commands()` preserves pending reconciliation and
`Engine.initialize()` performs signed reconciliation. Because the previous
journal state is HALTED, initialization does not clear HALTED or arm entries;
it remains fail-closed until an explicit supervised recovery command. No code
change was required.

## Operator procedure (no trading activation)

Use the same native PowerShell session where Demo credentials are already
loaded. Do not enqueue another `reconcile` command.

Terminal 1:

```powershell
Set-Location C:\Users\LENOVO\Documents\Project\BotTradingFuture
\.venv\Scripts\python.exe -m bottrading.art_demo `
  --config config/art_demo.local.json run
```

This starts the existing runner disarmed. It does not call `start`, `resume`,
or submit an order. The runner's control loop should claim command #1 and run
the signed read-only reconciliation.

Terminal 2, after the process has connected:

```powershell
\.venv\Scripts\python.exe -m bottrading.art_demo `
  --config config/art_demo.local.json status
```

Confirm command #1 is `DONE` (or `REJECTED` with a concrete error), and inspect
the journal/runtime status. A successful reconciliation must show exchange
verified, FLAT position, zero regular/Algo orders and no unresolved intents.
If command #1 remains PENDING, the runner is not processing its journal; stop
and report the runner/log error rather than enqueueing duplicates.

## Boundaries

Do not run `start`, `resume`, `reset-emergency`, `close-position`, or any test
Entry command. Do not edit SQLite or clear HALTED manually. Processing command
#1 only prepares evidence for a later, separately authorized supervised
recovery; it does not authorize trading.
