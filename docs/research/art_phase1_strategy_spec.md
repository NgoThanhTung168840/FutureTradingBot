# ART Phase 1 — locked strategy specification

This specification was written before inspecting ART empirical results. Research only; no executable order API.

## Common setup

- Continuous replay of full-resolution Binance USD-M `aggTrades`, source order preserved even when timestamps tie. One fixed unit of coin, no leverage. Initial state FLAT at first trade, high=low=anchor=first price for **all** versions.
- At each FLAT observation, update high and low. LONG signal if `price-low >= E`; SHORT signal if `high-price >= E`. If both are true on one event, skip the ambiguous event. E is `flat_anchor × D_bps × E/D / 10,000`, fixed until confirmed entry or reset after confirmed exit.
- On confirmed LONG entry, set `entry=high=low=fill price`; SHORT analogous. Exit threshold D is `entry fill price × D_bps / 10,000`, fixed for the position. Update favourable extreme with each event, then test LONG `price <= high-D`, SHORT `price >= low+D`.
- At confirmed exit, V0 immediately opens the opposite position at the same exit fill; V1/V2 become FLAT, set anchor/high/low to exit fill, and do **not** evaluate entry on that event. V1 uses E/D=1; V2 uses 1.5 or 2. There is no take profit or risk scaling.
- Latency 0 uses signal event price as fill. Latency 1000 ms uses the first source event at or after signal+1000 ms, provided the event is within 10 seconds of the target. If no such fill appears, replay fails closed. Signals are blocked while an order is pending. State changes only on fill. Signal and fill prices are distinct ledger fields.
- Initial and subsequent stops are simulated as market exits at tape fill price; a gap can exceed D. A pending exit at final event is terminal-marked at final price. A pending entry that has not filled at terminal does not create a position. No day boundary close. Daily MTM is sampled using most recent event at/before midnight; the final terminal mark is included.
- Round-trip cost proxy is `cost_bps/20,000 × (entry+exit)` in price units for one coin, i.e. half the quoted total rate on each fill notional. Scenarios 0/10/13/20 bps; primary 13 bps and 1000 ms. Cash benchmark is zero. No funding or liquidation.

## Measurements and interpretation

Gross/net PnL use terminal-marked trade. Completed trades exclude terminal for whipsaw. Profit factor uses net wins/net losses. Maximum drawdown is event-level MTM including estimated remaining exit cost. Time in market integrates trade timestamps; equal timestamps add zero duration. `favourable_excursion_capture_ratio` divides total positive gross trade PnL by sum of trade MFE, descriptive hindsight only. Whipsaw frequency is the fraction of completed trades with gross PnL ≤ 0. Profit concentration is the top 10% of positive trades divided by all positive net PnL. These operational definitions can be revised only under a new protocol, not post hoc for ART Phase 1.

Primary comparisons match symbol, D, first/last trade, fixed quantity, cost and latency. `Δ net = Δ gross − Δ cost`. Multiple configurations on the same path are paired, not independent observations. The old untouched holdout remains unopened.
