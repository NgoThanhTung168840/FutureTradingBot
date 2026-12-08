# ART Phase 2.3.2 — protective stop terminal verification

**Scope:** `supervised_006` on Binance USDⓈ-M Futures Demo, AIAUSDT. Review from commit `fdcf2bf` on `codex/art-phase2-3-1-stop-recovery`. Journal inspected through SQLite `mode=ro`; `PRAGMA quick_check=ok`. No exchange write, journal edit, code change, or new supervised session was performed. Times below are UTC (Bangkok = UTC+7).

## Official Binance behavior

The [USDⓈ-M user-stream specification](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams) distinguishes Algo `CANCELED` (conditional order canceled) from `EXPIRED` (canceled by the **system**). It explicitly gives a GTE_GTC conditional order whose symbol position has been fully closed as an example of `EXPIRED`. `TRIGGERING` means the condition was met and forwarded to matching; `TRIGGERED` means an order was placed there; `FINISHED` means the triggered order was filled or canceled there. A `FINISHED` status alone therefore does not prove a fill.

The signed [GET `/fapi/v1/algoOrder`](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade) accepts `algoId` or `clientAlgoId`, returns `algoStatus`, identity and (where applicable) `actualOrderId`, `actualPrice`, `actualQty` and `triggerTime`. It is the direct terminal-status query after a DELETE with unknown outcome. Binance documents retention limits: a canceled/expired Algo with no fill may disappear from this query after three days, and all Algo orders after 90 days. A later query failure therefore cannot automatically be interpreted as safe expiry. Signed open Algo orders, position, regular open orders, [order query](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade) and [account trades](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade) provide complementary evidence. The [DELETE endpoint](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade) documents a success response, but a client timeout cannot establish whether that response was generated.

**Documented:** system-led expiry after full position close is a supported scenario. **Observed:** this Demo Algo reported `EXPIRED` immediately after the local reduce-only Exit, and the operator's later signed GET still reported `EXPIRED`. **Inference:** full position close is the most consistent explanation, but the payload has no reason field proving this specific cause. The journal cannot establish whether the timed-out DELETE reached Binance. `EXPIRED` must never be rewritten as historical `CANCELED`.

## Read-only journal audit

| UTC; journal event | Observation | Confidence |
|---|---|---|
| 04:33:49.572–50.194; 477–479 | BUY MARKET order `516949663` for 212 AIA; signed order query `FILLED` at 0.0279300. | High: order query and matching fill event 500. |
| 04:33:50.540–51.125; 481–483 | SELL STOP_MARKET `clientAlgoId=art2_36264f0c60d94fff89fc197187a`, `algoId=1000000320035640`, `closePosition=true`, trigger 0.02765; query `NEW`, intent `ACTIVE`. | High: placement acknowledgement, query and signed open Algo snapshot. |
| 04:33:52.144–54.026; 485–500 | Signed position +212, one matching open stop, Entry command DONE; entry TRADE ID `63800096`, fee 0.00296058 USDT. | High. |
| 04:35:05.532–07.601; 527–536 | `close_position` starts; SELL MARKET order `516950069`, `reduceOnly=true`, quantity 212; signed order query `FILLED` at 0.0278800; exit intent FILLED; local quantity becomes zero. | High for order fill; no final stop proof yet. |
| 04:35:08.215–08.265; 537–540 | `cancel_algo()` fails with `Unknown outcome for /fapi/v1/algoOrder`. No DELETE success response or `stop_cancel_ack` exists. Old command #2 incorrectly becomes DONE. | High for uncertainty; DELETE delivery unknown. |
| 04:35:08.271–08.298; 541–550 | ACCOUNT_UPDATE `pa=0`; exit TRADE ID `63800251`, fee 0.00295528, trade realized -0.0106. ALGO_UPDATE `EXPIRED`, matching IDs, symbol, SELL, `STOP_MARKET`, `cp=true`; `ai` empty, `q=0`, `tt=0`. Old code raises false side mismatch after local side becomes zero. | High for event payload; fields support no observed stop trigger but do not replace trade-history audit. |
| 04:35:26.405–04:39:04.115; 554–645 | Repeated historical signed snapshots show no nonzero position, regular order or open Algo. SQLite remains HALTED with protective intent ACTIVE and stop ID. | High for those snapshot times; current state needs separate signed evidence. |

SQLite contains exactly two `order_request`, two `order_ack`, two `order_query`, and two unique fill keys: `(AIAUSDT,516949663,63800096)` and `(AIAUSDT,516950069,63800251)`. It has one protective placement and no stop execution fill, duplicate fill, reverse position, or additional entry/exit request. Journal totals: fees **0.00591586 USDT**, realized net **-0.01651586 USDT**. Eight later reconciliations fail because the journal expects an ACTIVE stop while signed open-Algo snapshots are empty. No success response to the DELETE was recorded.

The operator reports a **fresh signed Demo audit** after the session: `nonzero_positions=[]`, regular open orders `0`, Algo open orders `0`; GET of the same `algoId`/`clientAlgoId` returns `EXPIRED`, SELL, `closePosition=true`; account safety gate passed. This is user-supplied signed API evidence, not a fresh Agent query or retained raw response. It independently supports the current exchange-flat/no-open-order conclusion, while the exact audit timestamp and complete trade history were not supplied here.

## Terminal classification

| Outcome | Exchange evidence required | Historical meaning | Local handling |
|---|---|---|---|
| Verified `CANCELED` | Matching signed Algo GET `CANCELED`, no open Algo; correlate identity and DELETE acknowledgement where available. | Stop canceled; if DELETE outcome was unknown, source of cancellation remains unproven without its acknowledgement. | Record terminal `CANCELED`, with separate `cancel_requested`/`cancel_acknowledged` facts. |
| Verified `EXPIRED` after flat | Matching signed Algo GET `EXPIRED`, position zero, no regular/Algo open orders, Exit FILLED for full quantity, no stop execution/other exposure in order and trade history. | Exchange-system expiry; **not proof of bot DELETE success**. | Record terminal `EXPIRED_AFTER_FLAT_VERIFIED`; keep original DELETE outcome `UNKNOWN`. |
| `TRIGGERING` / `TRIGGERED` / `FINISHED` | Matching Algo identity plus actual order and trade/position checks. | Trigger path; `FINISHED` alone does not prove FILLED. | Supervised stop settlement; never infer flat or cancel solely from Algo status. |
| Unknown / contradictory | Query unavailable, identity mismatch, active Algo, partial/unmatched fill, nonzero exposure or competing order. | Terminal state unproven. | HALTED, unresolved intent, no automatic DELETE or MARKET retry. |

An `EXPIRED` Algo with matching immutable identity and no open Algo cannot subsequently trigger *as that same order* under the documented status model. The independent position/open-order/trade checks are needed because a different order, partial fill, or external action could still create exposure. An empty open-Algo list alone is insufficient; it does not distinguish expired, canceled, triggered, API lag or missing data.

## Acceptance decision

| Gate | Result | Reason |
|---|---|---|
| Exchange-side safety | **PASS on the operator's fresh signed snapshot**, subject to the supplied audit's scope | Exit FILLED 212; current position and both open-order lists empty; matching Algo terminal `EXPIRED`. No stop-trigger fill or extra exposure is visible in the journal. Full independent trade-history cross-check was not supplied. |
| Full **Exchange Safety** acceptance as written | **PARTIAL / not PASS** | SQLite still says stop ACTIVE with unresolved intent, so SQLite and exchange cannot currently reconcile consistently. A verified, separately labeled expiry recovery is needed before this gate can pass. |
| **Explicit Stop Cancellation** | **FAIL** | No DELETE acknowledgement; signed Algo status is `EXPIRED`, not `CANCELED`. Another cycle would be needed only if proving this *specific cancel branch* remains an acceptance objective. |

## Code gap and minimal design recommendation

At `fdcf2bf`, `reconcile_pending()` sets local position to zero before `cancel_stop()`. The corrected `expected_stop_side()` reads the durable placement side, preventing the false BUY-vs-SELL mismatch. `cancel_stop()` intentionally accepts only signed `CANCELED`; with an unknown DELETE followed by exchange `EXPIRED`, it leaves the stop intent ACTIVE. `on_user_event()` HALTs on `EXPIRED` without distinguishing verified expiry after flat from an unsafe expiry while exposed. `reconcile()` then repeatedly reports a missing ACTIVE stop. `process_control()` now rejects incomplete `close_position`, so the old false DONE does not recur, but it cannot finish this historical journal without an explicit recovery path.

**A code fix is warranted, but is not implemented in this verification-only task.** Add a read-only, operator-confirmed recovery route for an exact matching terminal `EXPIRED` Algo. It should verify signed order FILLED and full quantity, signed FLAT and zero regular/Algo open orders, immutable stop identity/side/type, terminal `EXPIRED`, no actual stop order/fill, and complete order/trade history for the cycle. Atomically append a terminal reason and evidence digest to the journal, mark the protective intent `EXPIRED_AFTER_FLAT_VERIFIED`, clear the stop ID, and retain HALTED/entries disabled until explicit operator review. Preserve separate facts for cancellation requested, acknowledgement absent, and exchange expiry. Do not issue DELETE, MARKET or automatic resume. If any evidence is missing or conflicting, leave the intent unresolved. Tests should cover expiry before/after ACCOUNT_UPDATE, late/duplicate ALGO_UPDATE, restart, timeout, unmatched Algo ID, trigger/partial stop fill, order-history gap, and active stop despite flat position.

**No new supervised Demo cycle is needed to establish that `supervised_006` reached an exchange-terminal `EXPIRED` state or to test the proposed recovery logic offline.** A new cycle would be justified only after this fix and an explicit decision that observing a `CANCELED` protective stop is still required. Phase 2.4 remains **NO-GO**.
