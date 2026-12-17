# Phase 2.7 – Codex vs PowerShell Execution Environment RCA

Date: 2026-12-18  
Repository: `C:\Users\LENOVO\Documents\Project\BotTradingFuture`  
Observed Git HEAD: `0913b157da33d140111f9e85edd47836e3848e5b`

## Finding

The evidence is consistent with **different process/environment visibility**,
not a bot defect. Codex and the operator can read the same repository and
SQLite file, but Codex's process namespace and environment do not expose the
operator's runner PID or Demo credentials. The exact Desktop isolation boundary
(sandbox, helper process, or separate namespace) cannot be proven from the
available read-only APIs.

## Codex environment observed

- Hostname: `LAPTOP-RTBVHMU4`
- User: `LENOVO`
- Working directory: `C:\Users\LENOVO\Documents\Project\BotTradingFuture`
- PowerShell: `7.7.0`
- Python: `3.13.16`
- Interpreter: repository `.venv\Scripts\python.exe`
- Native Windows PowerShell was available. CIM OS query was denied by the
  execution environment, so the Windows OS build was not independently read.
- Git HEAD matched the repository checkout used by Codex.

## Environment variables (presence only)

```text
BINANCE_DEMO_API_KEY    False
BINANCE_DEMO_API_SECRET False
```

No value, length, hash or prefix was inspected. Therefore Codex did not inherit
the interactive PowerShell credential environment in this execution.

## Process and filesystem evidence

At `2026-12-18T04:06:13+07:00`, Codex could not see PID `23872`, and no
matching Python runner was visible. This does not establish termination because
the journal was still being updated afterward. The shared absolute journal was
read-only accessible:

`C:\Users\LENOVO\Documents\Project\BotTradingFuture\data\art_demo\phase2_6a_preflight.sqlite3`

Its modification time was `2026-12-18 04:04:14` at the first check and its
latest events reached `1797541586412` ms. The persisted runtime snapshot later
reported `runner_pid=23872`, `runner_stopped=false`, `exchange_verified=true`,
`FLAT`, `operator_armed=false`, `entry_eligible=false`, `orders=0`, and a fresh
heartbeat. This proves shared filesystem visibility but conflicts with Codex's
process listing, which is strong evidence of process-namespace isolation (or an
equivalent restricted process view).

## Journal timeline (read-only)

- `1797540886632`: `run_metadata` (runner startup record).
- `1797540890090`: initial `exchange_snapshot`.
- `1797540890096`: transition to `FLAT` with entries disabled.
- Subsequent `quote_batch`, `stream_health`, `pipeline_stats`, and periodic
  reconciliation events continued through `1797541586412`.
- Latest snapshot had zero position/open intent and a current heartbeat, but its
  PID could not be correlated to Codex's process namespace.

The journal supports the operator's statement that the runner was alive and
DISARMED, but Codex cannot independently observe that process directly.

## Root cause and limits

Confirmed:

1. Credentials were not inherited into Codex's process environment.
2. Shared files are visible to Codex.
3. The operator runner process is not visible in Codex's process namespace.

Not confirmed:

- Whether Desktop uses a container, restricted Windows job, helper VM, or a
  separate user/session.
- Whether a future process started by Codex would share the operator's network
  route or credentials.

## Recommended remediation

1. **Preferred:** run signed verification and supervised runner commands in the
   operator's own PowerShell. Provide Codex only sanitized stdout/journal
   exports for analysis. This keeps secrets and process control local.
2. If Codex local execution is required, explicitly configure a controlled
   environment injection for the Codex-launched process and verify process
   visibility before relying on PID/heartbeat claims. Never put secrets in the
   repository or chat.
3. Use a local PowerShell wrapper that performs approved read-only checks,
   writes a redacted JSON/Markdown report, and exits. Codex can review that
   artifact without credentials or direct runner control.

## Exact verification procedure

In the operator PowerShell, run the approved read-only checks in the same
terminal that owns the runner:

```powershell
$env:BINANCE_DEMO_API_KEY = ... # inject through the operator's secret manager
$env:BINANCE_DEMO_API_SECRET = ...
Get-Process -Id 23872
.\.venv\Scripts\python.exe -m bottrading.art_demo --config config/art_demo.local.json verify-demo
```

Do not paste secrets or raw account responses into chat. Export only redacted
state, counters, timestamps, and order counts. For Codex-side diagnostics,
continue to use SQLite `mode=ro` and treat persisted `runner_alive`/heartbeat
as stale unless the process is visible in the same namespace. No trading action
is implied by this procedure.
