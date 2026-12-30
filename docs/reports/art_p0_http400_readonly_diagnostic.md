# ART P0 – Demo HTTP 400 Read-only Diagnostic

The current client signs signed GET requests with `timestamp=now_ms()+clock_offset`
and `recvWindow=5000`. `sync_time()` first calls `/fapi/v1/time` and computes
clock offset. Reconciliation then reads `/fapi/v3/positionRisk`,
`/fapi/v1/openOrders` and `/fapi/v1/openAlgoOrders`. A 400 can therefore come
from timestamp/recvWindow skew, an invalid endpoint/parameter, symbol state or
the account response itself; it must be identified from Binance's sanitized
error code/message rather than inferred from local HALTED state.

Run this read-only command in the operator PowerShell where Demo credentials are
already loaded:

```powershell
Set-Location C:\Users\LENOVO\Documents\Project\BotTradingFuture
.\.venv\Scripts\python.exe scripts\diagnose_demo_readonly.py
```

The tool calls only signed/public GET endpoints and reports endpoint name,
HTTP status, Binance error code/message, position count, open regular/algo
order counts and clock offset. It never prints credentials, signatures or
headers, and never writes SQLite or sends an order.

Current Codex result: credentials are unavailable in this environment, so the
HTTP 400 cannot be reproduced here. The operator output is required to identify
the exact failing endpoint and Binance error code before changing reconciliation
code. HALTED must not be cleared until a fresh signed snapshot proves the
account state.

## Next supervised steps (not executed by Codex)

After reviewing the diagnostic output, the operator may use the existing CLI
only in this order:

```powershell
python -m bottrading.art_demo --config config/art_demo.local.json reconcile
python -m bottrading.art_demo --config config/art_demo.local.json status
```

If reconciliation proves FLAT, zero regular/Algo orders, no unresolved intents
and the operator has independently provisioned a one-shot permit, the operator
must perform the documented supervised HALTED reset/recovery procedure. Codex
does not clear HALTED or create the permit. Only after fresh signed preflight,
permit validation and explicit operator authorization may the existing runner
be started disarmed and later armed once.
