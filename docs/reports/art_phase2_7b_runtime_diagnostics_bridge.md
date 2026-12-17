# Phase 2.7B – Local Runtime Diagnostics Bridge

## Purpose

`scripts/collect_art_demo_runtime.ps1` is a native Windows PowerShell,
read-only bridge for collecting evidence from the operator's runner. It does
not load credentials, call Binance, enqueue commands, or modify the SQLite
journal. SQLite extraction is delegated to the explicit
`scripts/read_art_demo_journal.py` path; this avoids PowerShell/Python quoting
ambiguity and turns reader failures into an explicit `NO_GO` report.

## Operator procedure

Run from the repository root in the same PowerShell session that owns the
runner:

```powershell
.\scripts\collect_art_demo_runtime.ps1 `
  -Journal data/art_demo/phase2_6a_preflight.sqlite3 `
  -Output data/art_demo/diagnostics/latest_runtime_report.json
```

The script takes four snapshots 20 seconds apart (about 60 seconds total).
Override `-IntervalSeconds` only for offline testing. It detects
`bottrading.art_demo` processes, records only PID/start time/observation data,
opens SQLite through Python's `mode=ro`, and writes the sanitized report under
the Git-ignored diagnostics directory.

Copy only the resulting JSON to Codex. Do not copy `.env`, API responses,
listen keys, authentication headers, raw account identifiers or private
journals.

## Report semantics

- `PASS_READ_ONLY`: a runner process was visible in all collected evidence and
  the final persisted state was FLAT, disarmed, entry-ineligible, with zero
  orders/intents/pending commands.
- `INCONCLUSIVE`: evidence exists but process visibility or required fields are
  incomplete/stale.
- `NO_GO`: journal is missing/unreadable or an explicit read-only safety failure
  is present.

Heartbeat and market/quote ages are evidence only. A private WebSocket
heartbeat is not reported as execution-event integration or fill verification;
that requires actual sanitized execution-event evidence.

## Offline validation

The test suite includes deterministic temporary SQLite journals for missing PID,
stale/incomplete evidence and read-only preservation, plus a source-level check
that credentials are not referenced by the bridge. Generated reports and
diagnostic artifacts are excluded from Git.
