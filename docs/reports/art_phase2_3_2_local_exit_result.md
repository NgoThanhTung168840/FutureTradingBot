# ART Phase 2.3.2 — supervised local exit result

Date: 06/12/2026 (Asia/Bangkok). Base commit `d2e593b`, branch `codex/art-phase2-3-1-stop-recovery`.

**Current status: PREFLIGHT INCOMPLETE; NO DEMO TRADE STARTED.** This is an interim result, not a claim that the local exit lifecycle passed. The user required a separate `START TEST` after preflight. No such confirmation has been received in this phase. The Agent process also lacks `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET`, so a fresh authenticated Demo account check and signed post-trade audit cannot be performed here. The Agent cannot supervise the Binance Demo UI.

## Preflight evidence

| Check | Result | Evidence boundary |
|---|---|---|
| Branch and base | `codex/art-phase2-3-1-stop-recovery` at `d2e593b` when preflight began; clean working tree | Local Git |
| Full pytest | `131 passed` using `.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp\pytest-phase232` | Local mock/offline tests only |
| Old journal | `data/art_demo/supervised_001.sqlite3`: `HALTED`, quantity 0, side 0, stop ID null, entry and protective stop intents both `FILLED`, no unresolved intent, no Emergency Stop latch set | SQLite read-only inspection; old journal not modified |
| Old command queue | Two historical `stop_new_entries` commands remain `PENDING` in the old journal | This is why the new test uses a separate journal; do not run the old runner |
| New test config and journal | Created private, Git-ignored `data/art_demo/supervised_002.json` and `data/art_demo/supervised_002.sqlite3`; `DEMO_TRADING`, AIAUSDT, E=200/D=100 bps, max_notional=6 USDT, max_orders=2 | Local files only; no key/secret field in copied config |
| New journal initial state | Empty command/intent tables, no emergency latch, no unresolved intent; no order history | Locally created, not connected to exchange |
| Fresh Demo account | **NOT VERIFIED**; credentials absent in Agent process | User must run fresh read-only `verify-demo` in credentialed PowerShell and inspect Demo UI |
| Exchange filters and ~6 USDT validity | **NOT VERIFIED for this run**; prior reported filters were step 1, minQty 1, minNotional 5 | Recheck current exchangeInfo and price before `START TEST` |
| Operator confirmation | **PENDING** `START TEST` after all preflight checks | Required before enabling Entry |

## Lifecycle results

| Step | Status |
|---|---|
| Entry submitted / FILLED | NOT RUN |
| Signed position and protective STOP_MARKET active | NOT RUN |
| Entry disabled after fill | NOT RUN |
| Bot local reduce-only exit / FILLED | NOT RUN |
| Protective Algo cancellation | NOT RUN |
| Exchange and SQLite FLAT / no orphan orders | NOT RUN |
| Fee, gross/net PnL, duplicate/reconciliation audit | NOT RUN |

## Next action and Phase 2.4 decision

Follow the [Phase 2.3.2 operator runbook](../guides/art_phase2_3_2_local_exit_run.md). The credentialed local operator must complete the fresh read-only Demo checks and confirm the UI is supervised. The Agent must receive explicit `START TEST` before any entry activation. Since the Agent has no credentials or UI control, the operator will execute the gated commands locally and provide sanitized command output for audit. If the protective stop triggers before local exit, record this attempt as **PARTIAL** and do not submit a second exit or begin another cycle.

**Phase 2.4: NO-GO pending completion and audit of the local reduce-only exit → stop cancellation → FLAT branch.** No ART V2 parameter changed; no V3, production endpoint or unattended trading was used.
