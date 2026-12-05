# ART Phase 2.1 — Final Demo readiness fixes

Date: 05/12/2026. Base: commit `4960c98`. ART V2 E=200/D=100 bps is unchanged. No Demo order or authenticated call was made.

## Fixes

1. **Durable controls.** `commands` has an integer command ID, priority, timestamps, and `PENDING` → `PROCESSING` → `DONE`/`REJECTED` status. `emergency_stop` is claimed before other pending commands. The command and its request event are committed atomically. On runner restart, an interrupted emergency command is requeued; other interrupted commands become `UNCERTAIN` for review. Existing single-slot commands are migrated once. `status` shows recent command rows. A currently executing REST call cannot be preempted; priority applies to pending commands.
2. **Market telemetry.** Every `aggTrade` and quote still reaches Strategy/Shadow in source order. Routine market and quote events are aggregated into one-second SQLite telemetry summaries and flushed after at most 1,000 events or one wall-clock second. Order intents, fills, reconciliation snapshots, errors, commands and transitions still commit durably. Market telemetry can lose the final buffered interval on abrupt power loss; strategy state after restart remains HALTED and an open position cannot resume local trailing from a missing high/low.
3. **Verification language.** `verify-demo` performs private WebSocket **connectivity and ping** verification with a Demo listen key. Its output explicitly reports `user_stream_execution_event_integration: not_tested_no_order`. Receiving an `ORDER_TRADE_UPDATE`, fee, stop trigger or account update requires the later authorized supervised order lifecycle test.

## Empirical checks

Full `python -m pytest -q` (workspace-local TMP/TEMP on Windows): **118 passed**. Command queue tests cover consecutive requests, emergency priority, command IDs/status and restart recovery. Telemetry test confirms 2,000 processed market events, 2,000 aggregated counts and zero per-event durable market rows. A separate reopen test confirms order intent, fill, reconciliation and transition records remain durable when the telemetry buffer has not flushed. Existing safety tests remain green.

Offline benchmark: [machine-readable results](../../results/art_phase2_1/demo_telemetry_stress.json), reproducible with:

```powershell
python -m bottrading.art_demo_benchmark --seconds 5 --rates 68 680 --output results/art_phase2_1/demo_telemetry_stress.json
```

FIGHTUSDT's previous 35,111,990 aggTrades over 144 hours imply 67.73 events/s average. The benchmark uses synthetic prices at 68/s and a 10× rate of 680/s; it uses the same `Engine.on_market` and bounded asyncio queue, without network or orders.

| Input | Processed | Dropped | Peak backlog | Event-to-decision p99 | Max |
|---:|---:|---:|---:|---:|---:|
| 340 at 68/s | 340 | 0 | 1 | 2.543 ms | 10.969 ms |
| 3,400 at 680/s | 3,400 | 0 | 15 | 4.428 ms | 16.693 ms |

In a separate 2,000-event local persistence microbenchmark, the prior per-event commit pattern took 18.467 s versus 0.015 s for batched telemetry (3 summary rows), a 1,231× wall-clock ratio **for this disk and synthetic workload only**. It does not measure network latency, live bursts, order execution or system uptime. CPU and elapsed details are in JSON.

## Readiness decision

The three review issues are addressed locally. The next permitted step is **authenticated read-only Demo verification** using `verify-demo`. The private WebSocket ping must be reported as connectivity only. A supervised, small virtual-money Entry → Fill → Stop → Exit → Reconciliation test remains a separate gate requiring Demo credentials and explicit user authorization. No unattended forward trading or profitability claim follows from these tests.

Remaining limits: no authenticated Demo endpoint evidence; no execution-event integration evidence; synthetic stress does not represent Binance network delay or FIGHT's peak burst distribution; one telemetry buffer interval can be lost on abrupt termination; a command already processing cannot be interrupted by emergency priority. See the [runbook](../guides/art_phase2_1_supervised_demo.md) for operator recovery.
