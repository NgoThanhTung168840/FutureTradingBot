# ART Phase 2.4 – Market Stream Integrity Audit

## Finding

The prior diagnostic harness was not fully equivalent to the production market path: it called `Strategy.observe()` directly and did not invoke `Engine.on_market()`. In addition, its LIVE_SHADOW engine remained disarmed, so blindly switching to `Engine.on_market()` would suppress Entry candidates at the normal eligibility gate.

This was a diagnostic harness defect, not a production strategy defect. The harness is now corrected to parse each public aggTrade and call `Engine.on_market()` using a `LIVE_SHADOW` engine with no client. It enables only in-memory diagnostic eligibility (`operator_armed`, `new_entries`, `exchange_verified`) so the strategy path can be exercised; no persisted authorization, client, intent or order method is available.

## Production market path

Production uses `wss://demo-fstream.binance.com/market/ws/<symbol>@aggTrade`, parses JSON `e=aggTrade`, price `p` and event time `E`, queues the raw message, then calls `process_market_message()`. That function converts price to `Decimal` and invokes `Engine.on_market()`, which validates clock/price/age, updates the market anchor and calls `Strategy.observe()`.

The diagnostic uses the same endpoint and message fields and now invokes the same `Engine.on_market()` method. Public `bookTicker` uses the corresponding `/public/ws/<symbol>@bookTicker` stream and corrected atomic `Engine.on_quote()` publication. Reconnect/idle handling is bounded by an explicit timeout; the revised harness records receive, parse, process, observe, quote, candidate and timeout counters and flushes telemetry in `finally`.

## Deterministic integration evidence

The new integration test feeds valid aggTrade messages through `process_aggtrade()` and `Engine.on_market()`:

- first price initializes the anchor;
- second price updates the flat range;
- a controlled 2% movement produces a LONG candidate;
- received, parsed, processed and `Strategy.observe()` counters agree;
- malformed/non-positive events are rejected without strategy invocation;
- no client, intent or order is created.

The test also confirms that bookTicker updates continue through `Engine.on_quote()` and that the atomic quote publication regression remains covered.

## Prior live observation interpretation

The previous post-fix observation processed 11,833 bookTicker events but produced no candidate. Its aggTrade volume was UNKNOWN because the old harness did not maintain/flush market counters before websocket idle termination. Therefore that run must not be labeled conclusive `ZERO_SIGNAL`; it was incomplete for market-stream integrity. No new live observation was run for this audit.

## Acceptance gates

The harness now reports:

- aggTrade received, parsed, processed and rejected counts;
- `Strategy.observe()` invocation count;
- bookTicker received/processed counts;
- candidate count;
- persisted telemetry flush status;
- bounded timeout completion.

If parsed and processed counts or observe count do not reconcile, a future run must report `DATA_INCOMPLETE`, not `ZERO_SIGNAL`.

## Validation and scope

No signed endpoint, credential, trading runner, `start`, `resume`, order, intent or historical-journal modification was used. ART E/D, guard thresholds and risk limits are unchanged.

Full pytest: **201 passed**.

## Recommendation

The diagnostic pipeline is now suitable for a future bounded read-only observation because it exercises the actual production market processing method and has completeness gates. This audit alone is not a reason to open a supervised trading session. A fresh public diagnostic should first demonstrate reconciled aggTrade receive/parse/process/observe counts and then record candidate/quote/depth outcomes. Any future Demo session requires separate operator authorization and fresh signed preflight.

