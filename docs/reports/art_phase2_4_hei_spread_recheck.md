# ART Phase 2.4 — HEIUSDT spread recheck before Demo 014

**Decision: `MARKET_QUALITY_CAUTION`.** The prior ~60 bps quote did not recur in this four-minute sample, but two-tick (~42 bps) widening occurred repeatedly. Quote validity, visible depth, trade freshness and public WebSocket health passed the observed checks. There is no approved spread acceptance threshold, so this report does not convert the diagnostic levels into a new risk policy or authorize Demo 014. Runner, Entry and journal 014 remain untouched.

## Read-only observation, 10 December 2026

Binance Futures Demo public data were sampled from **10:10:04 to 10:14:01 UTC** (17:10:04–17:14:01 Asia/Bangkok): 80 bookTicker/last-aggTrade observations at nominal 3-second intervals, 9 five-level depth snapshots, and concurrent public aggTrade and bookTicker WebSocket subscriptions. Raw samples and stream counters are retained locally in Git-ignored `data/art_demo/hei_spread_recheck_014.json`. No private credential or signed endpoint was used in this measurement. There was no ART runner.

| Measure | Observation |
| --- | ---: |
| Valid quote samples | 80/80; bid > 0, ask > bid, positive displayed quantities |
| Spread p50 / p95 / p99 / max | **20.86 / 21.92 / 41.75 / 41.75 bps** |
| Spread >30 bps | **4/80 samples**, 3 observed episodes; longest run 2 consecutive samples |
| Spread >40 bps | **4/80 samples**, 3 observed episodes; longest run 2 consecutive samples |
| Spread >50 bps | **0/80 samples** |
| Approximate sampled time >30 or >40 bps | 12 seconds total; longest run about 6 seconds |
| Minimum displayed top bid / ask notional | 80,031.58 / 277.08 USDT |
| Minimum displayed five-level bid / ask depth | 3.33m / 3.50m USDT |
| Last-trade age p95 / max | 2,456 / 2,927 ms |
| Sampled trade price range | 0.0478–0.0484 USDT, approximately 1.26% of minimum price |
| Public aggTrade WS | Connected and ping passed; 417 messages, 0 observed aggregate-ID discontinuities, maximum event age 1,111 ms |
| Public bookTicker WS | Connected and ping passed; 1,637 messages, 0 invalid message types |
| Reference MARKET sizing | 123.7 HEI at 0.0480 ask ≈ 5.9376 USDT; MARKET_LOT_SIZE 0.1, MIN_NOTIONAL 5 USDT, tick 0.0001 |

Durations above are **sampled approximations**, not exact continuous intervals: a spread excursion between 3-second polls could be shorter or missed entirely. The market WebSocket had consecutive aggregate IDs during its connected observation; it cannot prove the REST tape or future stream will remain complete. The bookTicker stream remained connected and passed ping, but this public test does not validate the private user execution stream.

Previous 18-snapshot checks measured p50/p95/max **19.76/39.14/39.14 bps** and then **20.16/20.43/59.94 bps**. This longer sample shows a typical one-tick spread near 21 bps and recurring two-tick widening near 42 bps. The one three-tick ~60 bps reading has not been reproduced here; it cannot be declared impossible or a bad quote. Its earlier timestamped bid/ask response was valid under the same basic checks.

## Execution implications

HEIUSDT remained a TRADING USDT PERPETUAL with MARKET and STOP_MARKET supported. Current LOT_SIZE/MARKET_LOT_SIZE step and minimum are 0.1 HEI, MIN_NOTIONAL is 5 USDT, and the buffered repository sizing function yields a valid ~5.94 USDT reference order at the sampled ask. Displayed top-of-book liquidity exceeded 6 USDT on both sides throughout the polls, but displayed quantity can vanish and does not establish fill price or historical execution quality.

A MARKET Entry buys at or beyond ask or sells at or beyond bid; a reduce-only MARKET Exit crosses the opposite side. Relative to mid, each cross costs roughly half the contemporaneous spread before fees and additional slippage. If both legs occurred at the observed median spread, that simple two-cross illustration is about **21 bps ≈ 0.0126 USDT** on 6 USDT; if both occurred near the observed 42 bps tail, about **42 bps ≈ 0.0252 USDT**. These are **quote-based illustrations**, not realized slippage or a PnL forecast. They exceed the historical 13 bps primary round-trip cost assumption before exchange fees and possible order-book movement. The stop trigger and actual fill could have different prices. The 2% Entry and 1% trailing thresholds remain unchanged; wider spreads reduce execution quality and can interact with the protective stop, but this sample does not quantify fill or stop-trigger probabilities.

## Gate and next checkpoint

- **`MARKET_QUALITY_CAUTION`**: no invalid quote, stale trade, thin displayed depth or public stream failure was observed; however >40 bps widening appeared in three separate sampled episodes. The user-provided 30/40/50 bps levels are diagnostic only. No approved rule establishes whether this pattern is acceptable for a supervised execution test.
- Fresh signed `verify-demo` was **not run in this task** because the request conditioned it on stable market quality. The previous task signed-verified HEI ISOLATED 1x, one-way, FLAT and zero open orders, but that snapshot is not a current account guarantee.
- **Demo 014 remains PAUSED / NO-GO for activation** pending operator review of this market-quality evidence. If the operator separately decides to continue, repeat current quote/depth checks and signed read-only preflight with no runner, then require separate authorization before `run` or `start`. Do not change pair, E/D, risk limits or account settings to force a PASS.
- `RUNNER_STARTED=NO`, `SESSION_ARMED=NO`, `ORDERS_SENT_BY_AGENT=0`; `supervised_014.sqlite3` does not exist.

## Operator decision and fresh recheck, 10 December 2026

The operator subsequently accepted **one- and two-tick HEI spreads, about 20–42 bps, for the execution-lifecycle objective of Supervised Demo 014 only**. This is not a Live Trading policy, a PnL claim, an ART parameter change, or an engine spread guard. Three-tick widening near 60 bps was **not** accepted by default.

A second public read-only observation ran **10:22:55–10:26:52 UTC**, 80 quote/trade samples at nominal three-second intervals with concurrent public WebSockets. Spread p50/p95/p99/max was **20.94/41.93/41.93/41.93 bps**. There were **21/80** samples over 30 and 40 bps, in **four** observed episodes; the longest was 12 consecutive samples, roughly 36 seconds. **No** sample exceeded 50 bps, so the previous three-tick ~60 bps spike did not repeat. This observation demonstrates that two-tick spread can persist for tens of seconds, not merely one anomalous quote.

All 80 quotes were valid. Minimum displayed top bid/ask notional was **5.04/160,132.40 USDT**; the single low top-bid snapshot means a 6 USDT reduce-only Exit could sweep beyond the best bid. Minimum five-level bid/ask depth across nine snapshots was **4.06m/3.88m USDT**. Last-trade age p95/max was **2,397/2,969 ms**. Public aggTrade WS connected/ping passed with 440 messages and no observed aggregate-ID discontinuity; public bookTicker WS connected/ping passed with 1,678 messages and no invalid message type. The buffered sizing function accepted **124.8 HEI**, reference notional **5.94048 USDT** at the final ask. MARKET fills and slippage remain untested in 014.

After this market check, a fresh signed read-only `verify-demo` returned HEIUSDT **ISOLATED 1x**, one-way mode, account readable, FLAT, zero regular and Algo open orders, and `demo_account_safety_gate.passed=true`; private WS ping passed. Ping does not prove user execution events. Under the operator's **session-specific** two-tick acceptance, public market quality and signed preflight **PASS for preparation**. The engine does not enforce a new 42 bps dispatch guard; market quality must be reassessed at activation. No runner, journal 014, Entry, order or DELETE was created by this recheck.

## Final five-minute WebSocket investigation — 13 December 2026

**Decision: `MARKET_QUALITY_CAUTION`.** This requested final read-only observation used the public HEIUSDT bookTicker WebSocket for **1,926 quote messages from 14:34:43–14:39:42 UTC**, 53 read-only five-level depth snapshots, and a final public 1,000-trade freshness check. No runner, journal 014 or order was touched.

| Measure | Result |
| --- | ---: |
| Spread p50 / p90 / p95 / p99 / max | **24.24 / 48.54 / 48.54 / 72.73 / 72.73 bps** |
| 1-tick / 2-tick / 3-tick / ≥4-tick samples | **1,247 / 598 / 81 / 0** |
| Samples above two ticks | **81/1,926 (4.2%)** |
| Episodes above two ticks | **12**; one opening episode lasted about **11.3 s**; most others were brief single-message episodes |
| Minimum five-level bid / ask depth | **1.078m / 3.430m USDT** |
| Minimum displayed top-level bid / ask notional | **0.00412 / 0.00412 USDT** in one bookTicker update; top-level quantity alone was not sufficient for a 6 USDT Exit, while five levels were sufficient in sampled snapshots |
| Estimated 6 USDT buy VWAP range | **0.0412327–0.0416000 USDT** |
| Estimated 6 USDT sell VWAP range | **0.0411000–0.0415000 USDT** |
| Final trade age / maximum recent trade gap | **10,237 ms / 2,139 ms** |
| Public aggTrade WebSocket | Connected; ping passed; 1,926 messages; max event age **8,857 ms** |

The tick counts use HEI's 0.0001 price tick. The `≥4` bucket had no observations, but the 3-tick bucket reached 72.73 bps because the relative price was around 0.0411–0.0416 USDT. The 12 episodes show that three-tick widening recurred, including a materially longer first episode; it was not a single isolated quote. This window did not show four ticks, but cannot rule out a future one.

The book VWAPs are estimates from contemporaneous depth snapshots, assuming displayed levels remain available and the order consumes them in sequence. They are not actual fills or slippage. The top-level bid occasionally held less than the 6 USDT reference quantity, so a reduce-only sell would have to consume multiple levels; the five-level depth estimate covered the reference notional in every sampled snapshot. The final 10-second trade-age reading and 8.9-second WebSocket event-age maximum are warning signs for execution timing, even though the stream remained connected and delivered messages. This measurement does not prove a disconnect or a private user-stream failure.

The current engine records bookTicker telemetry but `submit_entry` has no spread or depth check; there is no runtime guard that rejects an Entry when spread widens immediately before MARKET dispatch. Preflight filters and sizing therefore do not protect against a later spread change. A future guard could require a fresh quote, a session-specific maximum tick spread and sufficient multi-level executable depth, but implementing that policy is outside this task and was not done.

This final sample does not meet `MARKET_QUALITY_STABLE`: spread above two ticks recurred and reached three ticks, while freshness degraded near the end. It is not a hard `FAIL` because quotes were syntactically valid, five-level depth was large, and the public stream remained connected. **Demo 014 should remain PAUSED.** A concrete next step is to stop repeating short observations and have the operator choose either (a) explicitly expand the session-specific acceptance to include three-tick widening and accept the lack of a runtime spread guard, or (b) defer the execution test until a pair/session with a pre-approved spread policy is selected. No new spread policy, pair, threshold, leverage, notional or risk limit was created here.
