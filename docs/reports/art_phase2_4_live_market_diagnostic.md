# ART Phase 2.4 – Read-Only Live Market Diagnostic

## Scope and safety

One bounded five-minute observation was run on Binance Futures Demo public streams for `HEIUSDT`. The harness used only public `aggTrade`, public `bookTicker` and public depth REST. It did not import `Engine`, `DemoClient`, credentials, signed endpoints, order methods or journal 014. Output was written to the separate ignored journal `data/art_demo/live_diag_hei_001.sqlite3`.

The harness reuses the ART `Strategy` and `entry_market_quality_reasons()` function, with E=200 bps, D=100 bps, two-tick maximum spread, 2,000 ms quote age, full depth coverage and 20 bps impact limit. It has no authorization or position-changing path.

## Observation result

| Metric | Result |
|---|---:|
| Observation duration | 300 seconds |
| ART candidates | 0 |
| Candidates with price anchor | 0 |
| Candidates with valid bid/ask | 0 |
| Pre-depth passes | 0 |
| Pre-depth rejections | 0 |
| REST depth attempts | 0 |
| Full Entry Guard passes | 0 |
| Orders/intents | 0 |

Result: **ZERO_SIGNAL** in this five-minute sample. There is no live evidence from this run about whether a candidate would pass pre-depth validation. This is not evidence that the guard is broken, and it is not evidence of trading edge.

## Diagnostic architecture

For each `aggTrade`, the harness advances the existing ART strategy. If LONG/SHORT is emitted, it snapshots price and the latest quote, records event/receive ages and quote revision, then (only for a candidate with a valid snapshot) calls public depth REST and applies the existing guard function. It stores candidate rows only; no order-capable object is instantiated.

The harness is intentionally separate from the normal runner. A DISARMED runner would not reproduce the armed strategy candidate path reliably, so no runner was started.

## Root cause status

The historical Demo 014 journal remains inconclusive at subreason level. Its 920 aggregate `ENTRY_BLOCKED_INVALID_QUOTE` records predate the new diagnostics and do not contain quote snapshots or worker timing. The new live observation produced no candidate, so it neither confirms nor refutes a quote timing race. The offline test from commit `97802e9` continues to prove that a valid synchronized price/bid/ask snapshot reaches REST depth.

No confirmed implementation defect was found in this observation. No threshold or fail-closed check was changed.

## Validation

Full pytest: **198 passed**.

The committed harness source is [`tools_live_market_diagnostic.py`](C:\Users\LENOVO\Documents\Project\BotTradingFuture\tools_live_market_diagnostic.py). The generated SQLite journal is private/ignored and was not committed.

## Recommendation

**NO-GO for another supervised trading session based on this run.** The required evidence—real candidates reaching pre-depth and a guard-rejection distribution—was not produced. A future diagnostic may use a longer pre-approved window or deterministic replay, but should not repeatedly extend observations merely to obtain a signal. Any future Demo trading session still requires separate operator authorization and fresh signed preflight.

