# ART Phase 2.4 — Just-in-time preparation for Supervised Demo 012

**Decision: READY_FOR_OPERATOR_HANDOFF, not ready to arm.** This task created a fresh private config and completed public market checks and signed read-only preflight. No runner was started, no session deadline began, and no trading command or order was sent. The prior operator authorization for Demo 010 was not reused.

## State reviewed

- Branch `codex/art-phase2-3-1-stop-recovery`, baseline HEAD `603dfd2`; Python 3.13.16. The periodic reconciliation fix from `f5fda56` remains in source. No source or tests changed; the last full offline pytest result remains **191 passed**.
- Demo 010 HALTED after periodic reconciliation blocked market consumption. The fix subsequently passed a 5.5-second offline REST stress test and a DISARMED Binance Demo smoke with 7/7 periodic reconciliations and no backlog. Demo 011 then passed signed preflight and three DISARMED periodic cycles, with no orders; its runner was stopped and journal remains HALTED. A read-only check found zero 011 order requests. No 011 resume or journal write occurred.
- OS process inventory before 012 preflight found no active `bottrading.art_demo` runner. Local Demo credentials were available in `.env`; values were loaded only into the signed verification process and never printed or committed.

## Config 012

New Git-ignored config `data/art_demo/supervised_012.json` points to new journal path `data/art_demo/supervised_012.sqlite3`. Both paths were confirmed absent before config creation; the journal **still does not exist**, because `run` was intentionally not called. The config copied the reviewed 011 settings, changing only the journal path: Binance Futures Demo, HOMEUSDT, ART V2 E=200/D=100 bps, 6 USDT reference notional, `max_orders=2`, 1 USDT session loss limit, 0.10 USDT fee budget, `stale_ms=5000`. One-way/ISOLATED 1x are exchange settings verified read-only, not changed by this task. A future first `start` would create the persisted 30-minute Entry deadline and the journal permits only one Entry attempt; neither was invoked here.

## Fresh public Demo market check

Between **10 Dec 2026 00:25:05 and 00:27:13 Asia/Bangkok**, 25 public 20-level depth snapshots were sampled over about 129 seconds. HOMEUSDT remained USDT PERPETUAL/TRADING and advertised MARKET and STOP_MARKET. Filters: LOT_SIZE and MARKET_LOT_SIZE step/minimum quantity 1, MIN_NOTIONAL 5 USDT, PRICE_FILTER tick 0.0000010 USDT.

| Measure | Result |
| --- | ---: |
| Spread p50 / p95 / max | **2.58 / 7.75 / 10.33 bps** |
| Spread samples above 20 / 30 bps | **0 / 0** of 25 |
| Minimum displayed five-level bid / ask depth | **628,262 / 236,808 USDT** |
| Latest sampled ask; buffered quantity | **0.0038750 USDT; 1,533 HOME** |
| Quantity × reference ask | **5.9403750 USDT** (within 6 USDT reference cap, above 5 USDT minimum) |
| 24-hour Demo quote volume / reported trades | About **2.542 billion USDT / 365,223** |
| Latest 100 aggTrades: last trade age / max gap / p95 gap | **476 / 2,009 / 1,771 ms** at query time |

Compared with the 011 preparation, the current spread was narrow and stable. In 011, six initial samples reached 35.78–46.02 bps before 15 later samples returned to a 5.14 bps median (max 18.01). No new risk threshold was declared here: the 012 window supports short-term market quality, but spread can widen again before any later trading session. Displayed Demo book depth and reference sizing do not guarantee MARKET fill price/notional or protective stop acceptance. Market freshness and liquidity must be checked again just before operator authorization.

## Signed read-only preflight

`verify-demo` ran with no ART runner active. Signed account read succeeded; account safety gate returned `passed=true` with no blocking reason. Position mode was one-way; HOMEUSDT margin was ISOLATED at 1x; nonzero account positions, Regular Open Orders and Algo Open Orders were each **zero**. Private WebSocket connectivity ping passed. This is ping-only, not proof of execution-event delivery. No order, DELETE or account configuration endpoint was called.

## Just-in-time handoff

At handoff, **no 012 runner exists**. Do not label the runner live or exchange verified after this point-in-time preflight. A separately authorized, operator-supervised 012 session should follow this sequence:

1. Confirm the operator is present at the Binance Demo UI and can manage exposure for the full session. Confirm no other ART runner, no 012 journal/config collision, and no account exposure/open Regular/Algo orders.
2. Repeat fresh public spread/depth/tape and signed `verify-demo` checks **before** starting a runner; never run `verify-demo` concurrently with it. Abort on any safety mismatch or materially degraded market quality and request a decision rather than changing risk limits or symbol.
3. Start exactly one `run` process with `supervised_012.json` in a managed interactive terminal, loading the existing local `.env` into that process without printing secrets. Inspect `status` until OS-verified `runner_alive=true`, `FLAT`, `exchange_verified=true`, fresh market anchor, healthy market/quote/user streams, no abnormal queue, `operator_armed=false`, `entry_eligible=false`, no intents/orders/commands and no session deadline. Preserve the terminal for active observation.
4. Only after a **separate explicit authorization for Demo 012**, consider `start` while those gates still pass. That starts the 30-minute Entry deadline. Monitor the lifecycle and stop-new-entries after the first Entry; do not assume this preparation authorizes trading.
5. If the runner must stop before activation, retain its journal. Its persisted state becomes HALTED and requires a supervised recovery/reconciliation review; do not claim `RUNNER_DISARMED_READY=PASS` after process exit or reuse the journal by silently resuming.

The exact process commands and operator action should be issued just in time with the new authorization, so a runner is not left unattended while waiting. Explicit Protective Stop `DELETE → CANCELED` remains a separate unverified acceptance gate; no trading-edge or PnL claim follows from this preparation.

| Gate | Result at handoff |
| --- | --- |
| CONFIG_READY | **PASS** — private 012 config created, journal path reserved but not initialized. |
| MARKET_QUALITY | **PASS for observed 129-second sample**; repeat before any trading session. |
| SIGNED_PREFLIGHT | **PASS at check time**; repeat just in time. |
| RUNNER_DISARMED_READY | **NO — runner not started.** |
| SESSION_ARMED | **NO.** |
| ORDERS_SENT | **0.** |
