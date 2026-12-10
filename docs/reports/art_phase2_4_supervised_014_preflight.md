# ART Phase 2.4 — Supervised Demo 014 preflight

## Environment and scope

Checked 10 December 2026 (Asia/Bangkok) on branch `codex/art-phase2-3-1-stop-recovery`, baseline `5f11faf`, Python 3.13.16. The existing private, Git-ignored `data/art_demo/supervised_014.json` is valid and points to a **nonexistent** `data/art_demo/supervised_014.sqlite3`. No ART runner was active. Existing unrelated working-tree changes and historical journals were left untouched. Demo credentials were available from local `.env`; their values were not displayed or recorded.

The 014 config retains `DEMO_TRADING`, HEIUSDT, ART V2 E=200/D=100 bps, 6 USDT reference notional, `max_orders=2`, session loss cap 1 USDT, fee budget 0.10 USDT and `stale_ms=5000`. The first authorized `start` would persist a 30-minute Entry deadline in the new journal; no session has started.

## Signed read-only check

The existing `verify-demo` command was run with no runner active. It returned HEIUSDT filters: quantity and MARKET quantity step/minimum 0.1, MIN_NOTIONAL 5 USDT, price tick 0.0001. Account read passed; one-way mode passed; nonzero positions, regular open orders and Algo open orders were all zero. Private WebSocket connectivity was `ping_only`, which does not verify execution-event delivery.

The first signed check found **CROSSED, leverage 20x** with `demo_account_safety_gate.passed=false` (`isolated_margin_required`, `one_x_leverage_required`). The operator then confirmed changing only HEIUSDT in Binance Demo UI. A second signed read-only check returned **ISOLATED, leverage 1x**, `demo_account_safety_gate.passed=true`, no blocking reasons, and again a FLAT account with zero regular/Algo open orders. The Agent did not change margin or leverage by API.

## Fresh HEI market quality

Public Demo observations from **09:31:52–09:33:22 UTC**: 18 bookTicker samples over 90 seconds gave spread **p50 19.76, p95/max 39.14 bps**. The previous exploratory screen had p50/p95 **19.67/19.70 bps**. At approximately 0.0506 USDT per HEI, one 0.0001 tick is about 19.8 bps; the new tail was about **two ticks**, at least twice within the 18-sample set. This is a meaningful spread widening relative to the previous screen. There is no approved numeric spread acceptance limit in the current protocol, so the Agent has not declared this spread acceptable by inventing one.

Minimum observed top-of-book bid/ask notional was **53.60 / 101,727.71 USDT**; one five-level depth snapshot showed about **5.00m / 2.46m USDT**. Displayed depth is not a market-fill guarantee. The last trade was **543 ms** old at the end of the check; the largest gap among the latest 1,000 aggTrades was **2,368 ms**. Public exchangeInfo showed HEIUSDT USDT PERPETUAL/TRADING with MARKET and STOP_MARKET, MARKET_LOT_SIZE step/minimum **0.1**, MIN_NOTIONAL **5 USDT** and tick **0.0001**. The repository's buffered `test_market_quantity` accepted **117.4 HEI** at ask 0.0506, reference notional **5.94044 USDT** under the 6 USDT cap. Actual MARKET fill notional can exceed the reference through slippage.

The 90-second quote sample suggests usable displayed liquidity but shows intermittent two-tick spread. The operator chose to **retain HEI and repeat the spread check immediately before a separately authorized session**. Market quality is therefore sufficient for a conditional preparation handoff, **not** an execution approval. No automatic rejection threshold or pair/strategy adjustment was introduced. A final signed read-only `verify-demo` after the public market check again returned ISOLATED 1x, FLAT, zero open regular/Algo orders and safety gate PASS.

| Gate | Result |
| --- | --- |
| CONFIG_READY | PASS |
| ACCOUNT_MODE | PASS — operator changed HEI from CROSSED 20x to signed-verified ISOLATED 1x |
| SIGNED_PREFLIGHT | PASS — safety gate true, FLAT, zero open orders, private WS ping only |
| MARKET_QUALITY | PASS for conditional preparation only — p95/max spread 39.14 bps versus previous 19.70 bps; repeat immediately before session |
| READY_FOR_OPERATOR_HANDOFF | PASS, conditional on a fresh market and signed safety check before any separately authorized session |
| RUNNER_STARTED | NO |
| SESSION_ARMED | NO |
| ORDERS_SENT_BY_AGENT | 0 |

## Remaining just-in-time checks

Before a separately authorized supervised session, confirm no runner, repeat read-only `verify-demo`, require ISOLATED 1x and safety gate PASS, and repeat public spread/depth/trade freshness checks. The operator must judge the contemporaneous two-tick spread against the intended execution-quality objective; the Agent should not silently accept it or select FIGHT. Preserve the unused 014 journal path. Only a separately authorized supervised session may start a DISARMED runner, inspect live reconciliation and market health, and then arm Entry. No authorization from prior sessions carries over. No order, DELETE, runner `run`, `start`, `resume`, `close-position` or Test-only Entry was issued in this task.

## 10 December 2026 readiness checkpoint

The operator explicitly accepted HEI spread of approximately one to two ticks (**20–42 bps**) **for the single Supervised Demo 014 execution-lifecycle test**. This does not accept a sustained three-tick spread near 60 bps, change ART V2 or risk limits, or create a Live Trading policy. The engine has **no newly added spread guard** at MARKET dispatch.

Fresh public sampling from 10:22:55–10:26:52 UTC found spread p50/p95/p99/max **20.94/41.93/41.93/41.93 bps**, with **21/80** samples above 40 bps in four episodes and **0/80** above 50 bps. The longest two-tick episode was approximately 36 seconds. All quotes were valid; public aggTrade and bookTicker WebSockets connected and pinged successfully. Latest trade age stayed below 3 seconds in sampled checks. Five-level depth exceeded 6 USDT on each side; one best-bid quote displayed only 5.04 USDT, so a MARKET Exit may cross another book level. Sizing was 124.8 HEI ≈ 5.94048 USDT at the final ask. See `art_phase2_4_hei_spread_recheck.md` for full evidence and measurement limits.

Signed read-only `verify-demo` **after** the market check again returned account readable, one-way mode, HEI ISOLATED 1x, FLAT, zero regular/Algo open orders, private WebSocket ping and `demo_account_safety_gate.passed=true`. The 014 config remains Git-ignored and unchanged; the 014 journal is absent and no runner is active.

| Gate | Latest result |
| --- | --- |
| CONFIG_READY | PASS |
| ACCOUNT_MODE | PASS — signed HEI ISOLATED 1x |
| SIGNED_PREFLIGHT | PASS — FLAT, no open orders, safety gate true |
| MARKET_QUALITY | PASS for the operator-approved two-tick Demo 014 scope; reassess at activation |
| READY_FOR_OPERATOR_HANDOFF | PASS for preparation; current operator presence must be confirmed before activation |
| RUNNER_STARTED | NO |
| SESSION_ARMED | NO |
| ORDERS_SENT_BY_AGENT | 0 |

The next checkpoint is to confirm the operator is actively watching Binance Futures Demo UI and can handle exposure, then repeat a just-in-time account/market check before any managed runner is started. A DISARMED runner must reach FLAT, signed reconciliation and healthy streams before a single `start`. No prior session authorization bypasses these gates. A favorable replay or this preflight does not establish a Trading Edge.

## 10 December 2026 activation attempt — paused before runner

The operator again confirmed direct Demo UI supervision. The 014 journal was still absent and no ART runner was active. A fresh public quote check from **11:05:35–11:07:06 UTC** returned HEIUSDT TRADING USDT PERPETUAL with MARKET/STOP_MARKET and valid sizing **117.1 HEI ≈ 5.93697 USDT** at the final ask. In 18 snapshots, spread p50/p95/max was **19.70/38.83/77.82 bps**. The maximum is roughly **four price ticks**, outside the operator's session-specific acceptance of one to two ticks. Five-level displayed depth and trade freshness were adequate in the sampled responses, but they do not override the spread blocker.

The Agent **paused before signed `verify-demo`, runner `run` or `start`**. The previous signed PASS is historical, not a fresh signed preflight for this activation attempt. `RUNNER_STARTED=NO`, `SESSION_ARMED=NO`, `ORDERS_SENT_BY_AGENT=0`, and no 014 journal was created. A decision on a further read-only observation or later retry is pending; no expanded spread acceptance was inferred.
