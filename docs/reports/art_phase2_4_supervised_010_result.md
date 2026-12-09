# ART Phase 2.4 — Supervised Demo 010 result

**Outcome: PARTIAL / early safety HALT, ZERO_TRADE.** One authorized HOMEUSDT Demo session was activated, but the runner HALTED about 32 seconds later on an internally delayed market event. It did not complete the planned 30-minute Entry window. No order or trade occurred. The runner was stopped after signed read-only checks confirmed the exchange flat and free of open orders. No restart, `resume`, second `start`, new journal, or manual trade was attempted.

## Scope and timeline

- Branch `codex/art-phase2-3-1-stop-recovery`, baseline HEAD `ab5af21`; private config and journal: `data/art_demo/supervised_010.json` and `data/art_demo/supervised_010.sqlite3`.
- Binance USDⓈ-M Futures Demo, HOMEUSDT, ART V2 E=200/D=100 bps; reference notional limit 6 USDT, one Entry maximum, 30-minute deadline, no extension.
- Before activation: operator confirmed direct Binance Demo UI supervision. Runner PID 10796 (launcher 18028) was alive, FLAT, exchange verified, DISARMED, with fresh market data and zero orders/intents. Signed preflight had confirmed one-way, HOME ISOLATED 1x, account readable, zero position and zero open regular/Algo orders. `verify-demo` was not run concurrently with the runner.

| Time on 9 Dec 2026 (Asia/Bangkok) | Observation | Evidence |
| --- | --- | --- |
| 22:57:11.102 | `start` #1 accepted; 30-minute deadline persisted at 23:27:11.102. | SQLite `session_started`; command #1 `DONE`; status briefly FLAT/ARMED/entry eligible. |
| 22:57:22.721 | Signed periodic reconciliation completed after **5,044 ms**, verified FLAT. | `reconcile_timing`; next health report queue size **20**, stream readers still healthy. |
| 22:57:22.740 | First stale event refused, `reason=event_too_old`, total age 5,204 ms. | Market queue wait **4,848 ms**; exchange-to-receive component **344 ms**; queue size 20. |
| 22:57:41.923 | One market event took 728 ms to process. | `slow_event_processing`, queue size 7. |
| 22:57:43.305 | `FLAT → HALTED`, `reason=market event invalid/stale`. | Market event queue wait **5,167 ms**, exchange-to-receive **336 ms**, total age 5,728 ms. |
| 22:57:43.436 | Another queued event refused while HALTED. | Queue wait **5,227 ms**, total age 5,590 ms. |
| After HALT | Agent performed signed GET only: FLAT, no open regular/Algo orders, zero HOME orders and zero HOME trades in the session interval. | Binance Demo position/open-order/order-history/trade-history responses; sanitized counts only. |
| After signed audit | Exact runner child PID 10796 and launcher 18028 were stopped; journal retained. | Windows process checks. A Ctrl+Break attempt did not work, so the verified-FLAT processes were stopped by exact PID. |

The persisted deadline was **not reached**. The CLI session-report helper labels the journal `ZERO_TRADE` because it has zero order requests; that label must not be read as a completed 30-minute session.

## Failure analysis

The observed market delay was predominantly **inside the runner**: 5,167–5,227 ms of queue wait, compared with 336–362 ms from exchange event to WebSocket receive (after the recorded clock offset of −477 ms). The market and quote readers were still reporting healthy heartbeats; the stream-health record had `failed=[]`. The 5,044 ms reconciliation completed immediately before queue size reached 20. The `run_stream()` control loop awaits `asyncio.to_thread(engine.reconcile)` and does not drain its market inbox while that await is pending, although WebSocket reader tasks continue to enqueue. This is a concrete code path consistent with the timing evidence. A later 728 ms market-processing event also added delay. The precise upstream REST stage responsible for the long reconciliation was not isolated by endpoint timing, so attributing the full five seconds to network latency alone would be unsupported. The fail-closed HALT correctly prevented stale-price trading.

No `queue_backlog` event kind was required to identify the issue: the `stale_market` payloads record `reason=queue_backlog`, queue waits and depths. The latest pipeline bucket around HALT reported market queue-wait p95 **4,560 ms**, p99/max **5,227 ms**, and maximum queue depth **20**. These are bucket metrics, not full-session percentiles.

## Execution and final audit

| Item | Result | Evidence level |
| --- | --- | --- |
| ART Entry signal / order / fill | No order request, intent or fill recorded; no signed HOME order/trade in interval | Journal + signed history |
| Protective STOP_MARKET | None requested or open | Journal + signed open Algo list |
| Exchange position and orders after HALT | Position zero; regular orders zero; Algo orders zero | Signed GET after runner stopped |
| SQLite | HALTED, entries DISARMED, position quantity zero, orders zero, no pending/protective ID, no unresolved intent | Journal/status; runtime verification is false after stop |
| Fees, gross/net realized PnL | Journal zero; no trades in signed HOME history | Journal + signed trade count |
| Signal-to-request, ACK-to-fill, slippage, holding time, strategy return | UNAVAILABLE | No trade occurred |
| Private user-stream execution events | NOT TESTED in this session | No execution event was generated |

## Gates and next step

| Gate | Assessment |
| --- | --- |
| Technical readiness for another supervised run | **NO-GO** until the periodic-reconciliation queue blocking is investigated and verified offline. |
| Execution quality | **INCONCLUSIVE**: no order or fill. |
| Risk/safety | **PASS for observed fail-closed response**: no stale-price order, no exposure and no orphan order. |
| Trading strategy performance | **INCONCLUSIVE**: approximately 32 seconds of active session and zero trades cannot assess edge. |

The current journal must not be restarted or reused to force a trade. A future supervised session would require a separately reviewed fix and fresh operator authorization. No ART V2 parameter or risk setting was changed, and Explicit Stop Cancellation remains NOT VERIFIED.
