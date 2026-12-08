# ART Phase 2.3.2 — explicit protective stop cancellation protocol

**Decision: NO-GO for a dedicated Demo cancellation attempt with the current engine.** This is a design and offline review, not authorization to trade. Preserve `supervised_006`; its local Exit and verified exchange-terminal `EXPIRED` outcome are complete, while explicit DELETE → `CANCELED` remains unverified.

## Why the current path cannot guarantee `CANCELED`

`reconcile_pending()` confirms the reduce-only Exit and signed flat position, calls `set_position(0)`, then `cancel_stop()`. The latter refuses DELETE if a signed position is nonzero, issues one DELETE, requires matching signed Algo GET `CANCELED` and no open Algo, and otherwise HALTs without retry. This protects an exposed position, but a GTE_GTC close-position stop may already be system-expired by the time the Exit is filled. Binance explicitly documents this `EXPIRED` case in its [USDⓈ-M Algo user-stream specification](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams). Its [DELETE Algo endpoint](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade) can return a success acknowledgement; signed [GET Algo](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade) verifies the final status. An unknown DELETE outcome cannot be interpreted as success. `CANCELED` and `EXPIRED` are separate terminal reasons.

The current engine has exactly one protective stop and no independently verified backup. Canceling that stop **before** the position is flat would create unprotected exposure and violates the existing safety gate. Sending a reduce-only Exit and trying to win a timing race after flat could produce `CANCELED` but cannot reliably do so; repeated cycles solely to obtain that status are unjustified. No parameter, timeout or safety gate should be loosened to force a result.

## Conditional future protocol — not executable now

Only a separately reviewed implementation that establishes **independent, exchange-confirmed protection** for the entire signed exposure could make cancellation of a still-active primary stop testable. The backup mechanism must itself be proven not to reverse or increase exposure, survive partial fills, and reconcile trigger/cancel races. Its order count, fees and risk budget require a new review. No such mechanism is implemented or verified here; operator presence, a local process or an unfilled reduce-only order do not qualify as independent protection. If a future protocol cannot demonstrate this first, abort before DELETE.

For any separately authorized future Demo test, use a fresh journal, Binance Demo only, AIAUSDT One-way/ISOLATED 1x, current exchangeInfo filters and the smallest valid notional within the reviewed 6 USDT reference cap. Require a stopped old runner, read-only signed preflight, zero initial exposure/open orders, healthy market/user streams, explicit operator authorization, one cycle, and fail-closed risk gates. Stop new entries immediately after the first confirmed Entry and maintain the verified protective mechanism until exchange FLAT. No unattended run or automatic retry is permitted.

## Evidence and acceptance checklist

| Check | Required evidence |
|---|---|
| Before DELETE | Matching signed position, exact primary stop identity/status and independently verified protective coverage of the entire exposure **or** signed FLAT; no competing pending order/intent, healthy streams. |
| DELETE submission | Durable intent/request timestamp and clientAlgoId/algoId. Exactly one DELETE; unknown outcome means HALT and signed GET, never automatic retry. |
| Explicit cancellation | DELETE success acknowledgement **and** matching signed Algo GET `CANCELED` with correct symbol, side, type and closePosition. No trigger/actual order/fill. A timeout followed by `CANCELED` proves terminal cancellation but not necessarily that this DELETE caused it. |
| Final exchange safety | Exit `FILLED` for full quantity with reduceOnly, signed position zero, no regular/Algo open orders, complete trade history with no extra fill or reverse exposure. |
| Journal | Entry/Exit/stop IDs, fills, fees and PnL match signed history; stop intent `CANCELED`, no unresolved intent, HALTED or explicitly operator-controlled state, no stale snapshot claiming live verification. |

If Binance reports `EXPIRED`, classify it as exchange-terminal expiry and use the verified expiry recovery path only after its complete audit; mark **Explicit Stop Cancellation NOT PASS**. If `TRIGGERING`, `TRIGGERED`, `FINISHED`, partial fill, mismatch or missing history appears, HALT and conduct supervised recovery. Do not DELETE a still-active stop protecting the only exposure.

**Current acceptance:** `supervised_006` passes Verified Exchange-Terminal Completion through `EXPIRED_AFTER_FLAT_VERIFIED`; it does not pass Explicit Stop Cancellation. A new supervised cycle is not justified solely to chase `CANCELED` with the present one-stop design. Phase 2.3.2 remains PARTIAL and Phase 2.4 remains NO-GO.
