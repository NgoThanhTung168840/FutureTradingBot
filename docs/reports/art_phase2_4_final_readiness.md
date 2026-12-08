# ART Phase 2.4 — final readiness review

**Decision: GO for read-only preflight; NO-GO for activating a supervised Demo session or automated forward trading.** This review is offline. No Demo/Live order, DELETE, `start`, `resume`, or `close-position` was run. `supervised_006` was not changed. ART V2 remains E=200/D=100 bps. Explicit Stop Cancellation remains **NOT VERIFIED** and Phase 2.3.2 remains **PARTIAL**.

## Evidence and changes

The prior `supervised_006` evidence establishes Entry BUY and local reduce-only Exit FILLED, signed position FLAT, no open regular/Algo orders, and protective Algo `EXPIRED`. Verified local expiry recovery reconciled SQLite, but DELETE outcome was `UNKNOWN`. This is **Verified Exchange-Terminal Completion**, not `DELETE → CANCELED`. The dedicated active-stop cancellation attempt remains NO-GO because the existing single stop cannot be removed while exposure exists without an independently verified backup ([protocol](../guides/art_phase2_3_2_stop_cancellation_protocol.md)).

Code review of `reconcile_pending()`, `cancel_stop()`, `on_user_event()`, `close_position()` and expiry recovery found that the local Exit branch already requires a signed flat position before DELETE. A successful `CANCELED` branch requires matching signed Algo GET and no open Algo. An `EXPIRED` response does not complete the cancellation branch; unknown DELETE, late events, partial fill, or mismatched identity leave the runner HALTED. Automatic acceptance of `EXPIRED` would need complete signed entry/exit order and trade history, no additional fills, matching stop identity and consistent journal fees/PnL. The existing read-only expiry audit performs these checks and applies local recovery only with separate operator confirmation. Because those records may be delayed or incomplete during the live callback, **no automatic expiry settlement was added**. A HALT in that case is warranted rather than a false FLAT/`CANCELED` claim.

Three concrete readiness gaps were fixed offline:

1. The first Demo journal now permits only one Entry intent. With `max_orders=2`, Entry MARKET and protective Algo count as orders 1 and 2; a reduce-only Exit is still allowed and becomes order 3. A later `start` or natural signal cannot open another Entry in that journal.
2. The symbol's current public `exchangeInfo.orderTypes` must include `STOP_MARKET` before initialization. This is a capability screen, not a guarantee that a protective Algo placement will be accepted; the runner still verifies the signed active stop after fill and HALTs on failure. Binance documents `STOP_MARKET` as an order type in its [USDⓈ-M common definitions](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/common-definition).
3. A natural Entry now rechecks fresh market data, verified FLAT state, persisted operator authorization, Emergency latch, competing intents, order cap and the existing durable session deadline immediately before MARKET dispatch. A `stop-new-entries` request atomically clears persisted authorization and invalidates older pending `start`/`resume` commands. An older start still processing cannot rearm after a later stop.

The 30-minute deadline from `80540b2` remains durable across restart and reconnect, checked in the control loop and immediately before dispatch. It does not block reduce-only Exit, protective stop, reconciliation or supervised recovery. Extension to at most 60 minutes still needs an explicit new operator decision with journal and signed exchange FLAT; it does not arm Entry.

## Tests and scope

Full `pytest -q`: **188 passed** using a workspace temporary directory. New regressions cover the one-Entry cap, `max_orders=2` accounting and blocking Entry when the protective stop lacks an order slot; stale price after slow account REST; stop request before or during Entry preflight; old queued/processing start after stop; absent `STOP_MARKET` capability; and `EXPIRED` while exposure remains. Existing regressions cover `Exit FILLED → CANCELED`, `Exit FILLED → EXPIRED` with unknown DELETE and supervised recovery, cancellation timeout, late/duplicate events, deadline at dispatch, restart and reconciliation mismatch. These tests use fake exchange responses. They do not verify Demo execution quality.

## Session metrics

`python -m bottrading.art_demo_session_report --config <private-demo-config>` reads the SQLite journal without credentials or exchange requests. It reports a `ZERO_TRADE` session, Entry/Exit requests, requested/filled quantity from recorded user fills, local signal→request→ACK→fill intervals, reference-price slippage when matched, journal fees and gross/net realized PnL, reconciliation failures and stop terminal observations. The report is **journal-only** and must be checked against signed Demo history before accepting execution or PnL.

| Metric | Current evidence |
|---|---|
| REST request→ACK | Local journal interval; includes journal/processing overhead, not pure HTTP wire time. |
| Queue wait p95/p99 | Periodic pipeline summaries exist; exact full-session percentile is `UNAVAILABLE` without raw samples. |
| Fill rate, partial fills, rejects | Journal order requests, fill events and intent states; exchange completeness requires signed history. |
| Commission and gross/net realized PnL | Journal execution events; reconcile against signed trades. |
| Funding paid | `UNAVAILABLE` as an exact amount from the current journal summary; funding events are counted. |
| Mark-to-market drawdown | `UNAVAILABLE`; no continuous equity series. |
| Win rate/holding time | Journal proxy only for a complete, recorded one-cycle entry/exit; otherwise `UNAVAILABLE`. |
| Zero-trade session | Explicitly reported; no fabricated PnL or fill. |

## Readiness gates

| Gate | Result | Evidence and next step |
|---|---|---|
| Technical Readiness | **BLOCKED** | Offline deadline, one-Entry cap, stop identity checks and tests pass. The existing Explicit Stop Cancellation acceptance criterion is still unmet. An operator must separately decide whether verified `EXPIRED_AFTER_FLAT_VERIFIED` can satisfy a revised *exchange-terminal safety* gate for one supervised session; this report does not change that criterion. |
| Execution Quality | **BLOCKED** | No 30-minute natural-signal Demo session has measured actual fill rate, latency, slippage or queue performance under this revision. Require signed exchange/journal reconciliation after any separately authorized session. |
| Risk & Safety | **BLOCKED** | Offline fail-closed checks pass; a live natural Entry could still encounter stop placement failure, timeout or exchange race. Operator supervision and the signed protective-stop check remain mandatory. Explicit `DELETE → CANCELED` is not proven. |
| Strategy Performance | **BLOCKED** | No independent forward sample or Trading Edge evidence. A single 30-minute session cannot establish profitability. |

**GO for preflight** means only read-only Demo account/symbol verification, fresh journal/config review and operator availability check. **A supervised 30-minute session can be proposed only after a separate operator decision on the unchanged Explicit Stop Cancellation gate and new explicit order authorization.** GO for unattended forward trading and any Trading Edge claim are not supported.

The minimal remaining blocker is a governance decision on the acceptance gate. Trying to force `CANCELED` by deleting the only active protective stop while exposed is unsafe. If the operator retains Explicit Stop Cancellation as mandatory, the current one-stop design remains NO-GO for the session; independent protective coverage would need its own reviewed protocol and implementation before a dedicated cancellation test.
