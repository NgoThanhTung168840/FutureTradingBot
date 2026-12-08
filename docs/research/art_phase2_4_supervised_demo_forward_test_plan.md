# ART Phase 2.4 — supervised Demo forward test plan (design only)

**Status: NO-GO for activation.** This plan follows the [Phase 2.3.2 cancellation review](../guides/art_phase2_3_2_stop_cancellation_protocol.md). Explicit Stop Cancellation is still an acceptance blocker; no Demo forward session is authorized here. ART V2 remains E=200 bps, D=100 bps. A short Demo run can assess operations and execution, not establish a trading edge.

## Scope and preflight

Proposed first observation window: **30 minutes**, extend at most to **60 minutes** only through a new operator decision while flat. Use a new journal and Binance USDⓈ-M Demo, AIAUSDT or another symbol only after a separate locked protocol. One-way, ISOLATED 1x, current exchangeInfo filters, minimum valid size within the reviewed 6 USDT *reference* notional cap; a MARKET fill may slip above it. No real-money endpoint, unattended session, parameter optimization, V3, Scanner or Telegram. The first session should allow **at most one Entry and one simultaneous position**. Keep `max_orders=2` if the existing accounting still counts Entry and protective placement as two; a reduce-only Exit remains allowed. Verify this interpretation with a fresh offline test before activation. Stop-new-entries must be confirmed immediately after the first Entry. The implemented automatic deadline independently disarms Entry after 30 minutes; this change has offline test evidence only and does not authorize a Demo session.

Before a separate operator authorization: full pytest; read-only Demo account and symbol check; zero position and regular/Algo open orders; fresh signed reconciliation; valid market anchor, quote/user-stream heartbeat and bounded queue; no unresolved intent/command or Emergency latch; confirmed risk limits (max notional, session loss, order count and fee budget); operator available to inspect Demo UI and manually handle exposure if the process dies. A failed preflight blocks the session. The runner must not auto-resume after restart/disconnect. No new Entry after the deadline, regardless of later market recovery. Maintain the protective stop whenever exposure remains.

## Measurements and definitions

Use exchange timestamps where present and local monotonic receive/enqueue/dequeue/processing timestamps for pipeline delays. Label clocks and missing timestamps; do not subtract unsynchronized clocks as if they shared one time base. Persist order intent, request/ACK, signed query, fill, stop lifecycle and reconciliation durably. Record each metric per order and summarize the session, including zero-trade sessions.

| Area | Metric and calculation |
|---|---|
| Execution timing | Signal available → order request; REST request → ACK/exception; ACK → first and final FILLED, with timestamp source and clock offset noted. Report p50/p95/max and each timeout separately. |
| Execution outcome | Requested/filled quantity, fill rate, partial fills, rejects, unknown outcomes; slippage in bps against the last valid pre-request trade reference, by side. This is an observed reference comparison, not a quote-based implementation-shortfall estimate. |
| Pipeline | Market/user-stream queue wait p95/p99/max and depth; market FIFO and user-priority counts; dropped/overflowed events; stream heartbeat and stale intervals; reconciliation duration p95/p99, mismatch and failure count. Include inactive-market intervals separately from disconnects. |
| Trading activity | Natural ART signals, Entries, reduce-only Exits, protective triggers, EXPIRED/CANCELED, verified recovery and turnover (sum of traded notional); time in market. Test-only trades, if any, must be excluded from strategy PnL. |
| Costs/PnL | Maker/taker classification and actual commissions from user trades; funding if recorded, otherwise explicitly unknown/zero observed; gross realized PnL, net after fees and funding, net return on initial notional, intraday mark-to-market equity and maximum drawdown. Reconcile exchange trade history to journal. |
| Distribution | Per-trade win rate, gross/net expectancy and holding time; show counts and avoid statistical claims from one session or a handful of trades. |

## Session control and stop conditions

The operator starts only after a separate authorization, observes the full session, and verifies `stop-new-entries` completion at the deadline or after the first Entry. If no Entry occurs, report **NO TRADE** and stop after the window; do not extend just to obtain a trade. If an Entry remains open at the deadline, entries stay disabled while the operator supervises the existing protected position and uses the documented reduce-only/stop recovery procedure. No forced unsafe stop cancellation. On a market/user-stream disconnect, stale/backlogged events, wrong exchange state, missing active protection, partial/unknown fill, rejected order, loss/fee/order limit or operator absence: HALT new entries, retain protection where exposure exists, reconcile by signed read-only queries and follow supervised recovery. An Emergency Stop latch must persist; it is not an unattended substitute for operator handling.

The first authorized `start` (or confirmed test-only reservation) persists `session_started_ms` and `session_deadline_ms` in the journal. Restart, reconnect, fresh market events and repeated `start` never reset them. The control loop disarms at expiry; the final MARKET dispatch gate checks the persisted deadline again after preflight. `status` reports start, deadline, remaining milliseconds and `session_expired`. Clock rollback beyond one second from the persisted high-water mark fails closed. Expiry does not close exposure, cancel a protective stop or disable supervised recovery.

An extension is a separate operator decision, not a timer reset. With the strategy DISARMED, journal FLAT and signed exchange reconciliation FLAT, the operator may queue `python -m bottrading.art_demo --config <private-demo-config> --confirm-session-extension extend-session`. The runner verifies the gates and sets the single extended deadline to the original start plus 60 minutes; it does not arm Entry. Inspect `status` and the command result. An Emergency Stop latch, pending intent, position, open order or second extension blocks the command. Never extend merely to obtain a trade.

## GO/NO-GO gates

| Gate | Minimum evidence for GO to the **next supervised** session | Current status |
|---|---|---|
| Technical readiness | Phase 2.3.2 acceptance criteria resolved or explicitly reviewed; deadline-based entry disarm implemented/tested; full pytest; clean preflight/restart and journal reconciliation; complete metric timestamps. | **NO-GO:** explicit cancellation remains unverified. Deadline has offline implementation and tests, but no supervised session evidence. |
| Execution quality | No unknown order outcome or orphan; all fills and Algo terminals match signed GET/history; bounded queue with zero dropped aggTrades/user events; measured latency/slippage disclosed. No post-hoc numerical threshold is invented from one session. | Not evaluated in forward sessions. |
| Risk/safety | One-way/ISOLATED 1x, one position, working protective stop during exposure, loss/order/fee caps and deadline enforced, operator present, HALT/recovery tested; any unprotected exposure or irreversible mismatch is NO-GO. | Partially verified in supervised lifecycle; dedicated cancellation branch remains open. |
| Strategy performance | Report net results including zero-trade sessions and costs; predefine a longer independent sample and decision rule before any edge claim. Profit in 30–60 minutes does not satisfy this gate. | **Unknown**; no edge inference from Demo sessions. |

Completing one technical session would permit only another explicitly authorized supervised evaluation after review of all four gates. It would **not** authorize unattended Demo trading, production trading or a claim that ART V2 has a Trading Edge. Phase 2.4 remains NO-GO until the blockers above are resolved and separately approved.
