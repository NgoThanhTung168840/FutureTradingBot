# ART Phase 2.4 – Post-Fix Market Validation

## Scope and harness equivalence

One public-only diagnostic process was run against Demo HEIUSDT with a maximum 30-minute bound. No runner, `start`, `resume`, credentials, signed endpoint or order method was used. The candidate journal and engine journal were new, private/ignored files; Demo 014 was not reused.

The harness now instantiates `Engine` in `LIVE_SHADOW` with `client=None` and sends every public `bookTicker` through the corrected `Engine.on_quote()` method. This exercises the atomic quote publication fix. The strategy remains the shared ART `Strategy`; depth uses public REST only and the existing `entry_market_quality_reasons()` function. In LIVE_SHADOW initialization no authenticated exchange client is created and no order-capable dispatch can execute.

## Observation

The quote stream produced 11,833 processed bookTicker events. Persisted quote event timestamps span approximately 20.76 minutes before the public stream became idle. The process was stopped at the bounded observation limit after the websocket idle condition; it was not extended or restarted.

Candidate result:

| Metric | Result |
|---|---:|
| ART candidates | 0 |
| Valid price anchors at candidate | 0 |
| Valid bid/ask at candidate | 0 |
| Pre-depth pass/reject | 0 / 0 |
| REST depth attempts | 0 |
| Full Entry Guard passes | 0 |
| Repeated FLAT candidates | 0 |
| Orders / intents | 0 |

The harness revision did not flush a market-event counter before the first process was stopped, so `aggTrade` received/processed volume for this run is **UNKNOWN**. This is a telemetry limitation, not an inferred zero. The revised harness now maintains explicit counters and guarantees telemetry flush plus timeout termination for future runs.

## Interpretation

This run confirms that real-time bookTicker messages can be delivered through the corrected `Engine.on_quote()` path and persisted without any order path. It did not produce an ART candidate, so it cannot demonstrate a live candidate reaching REST depth or establish a post-fix rejection distribution. The previous Demo 014 aggregate rejection pattern is therefore neither reproduced nor disproved.

No confirmed remaining quote-visibility defect was observed. No threshold, ART parameter or fail-closed rule was changed.

## Validation

Full pytest: **200 passed**. The revised harness has an explicit timeout, counters for market/quote events, and final telemetry flush; it remains public-only and orderless.

## Recommendation

**NO-GO for a new supervised Demo session based on this observation.** The required evidence of a genuine ART candidate reaching pre-depth was not obtained, and market-event volume was incomplete in this run. A future diagnostic can use the revised harness once, under a separately approved observation window, or rely on deterministic replay; it should not infer trading readiness from quote traffic alone. Any future trading session requires new operator authorization and fresh signed preflight.

