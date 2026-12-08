# Verified EXPIRED protective stop recovery

This procedure is for an already stopped Binance USDⓈ-M **Demo** runner with a local Exit FILLED, position FLAT and a protective stop that the exchange reports as `EXPIRED`. It makes no exchange write. Preserve the original journal and its WAL/SHM files in a private backup before any local recovery. Do not use it for `NEW`, `TRIGGERING`, `TRIGGERED`, `FINISHED`, a partial fill or uncertain identity.

The CLI defaults to **dry run**. It opens SQLite read-only and uses only signed GET calls: position, regular/Algo open orders, entry/exit order queries, Algo query, order history and trade history. It requires exactly one Entry, Exit and protective stop in the journal and rejects incomplete or paginated history. No credentials belong in the config or command line; the existing `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET` environment variables are used without printing them.

With the runner stopped, use the private config that points at the journal being recovered:

```powershell
$demoConfig = "$env:USERPROFILE\.art-demo\supervised_006.json" # replace with the actual private path
.\.venv\Scripts\python.exe -m bottrading.art_demo_expiry_recovery --config $demoConfig
```

Require `passed=true`, `terminal_reason=EXPIRED_AFTER_FLAT_VERIFIED` and inspect the reduced evidence. If the audit fails, leave the journal untouched and review the reason. An Algo GET that no longer finds a three-day-old unfilled expired order is **not** proof of expiry. Do not retry DELETE or MARKET.

The following is an **optional local-only repair** after the dry-run evidence is reviewed and the operator has separately confirmed the runner is stopped. It repeats the signed audit immediately before an atomic SQLite update. It never sends an exchange order or cancellation:

```powershell
.\.venv\Scripts\python.exe -m bottrading.art_demo_expiry_recovery --config $demoConfig --apply-local-recovery --confirm-runner-stopped --confirm-expired-recovery
```

The update records `EXPIRED_AFTER_FLAT_VERIFIED` and an evidence digest, clears the stop ID and unresolved intent, sets the strategy FLAT, and leaves the engine `HALTED` with entries disarmed. It preserves the prior DELETE timeout, original `EXPIRED` event and historical command status. Running it again cannot write another recovery event. A late duplicate `EXPIRED` update is ignored only for the same completed stop identity; an unexpected execution still requires review. Do not run `start` or `resume` in this journal. A result of `passed=true` in a dry run does **not** authorize an exchange action.
