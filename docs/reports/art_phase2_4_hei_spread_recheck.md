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
