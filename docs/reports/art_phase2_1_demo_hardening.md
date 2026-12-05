# ART Phase 2.1 — Demo integration hardening

Date: 05/12/2026. Branch: `codex/art-phase2-1-demo-hardening`. ART V2 parameters remain E=200/D=100 bps. The old studies and Untouched Holdout were not touched.

## Implemented

- Partial ENTRY and partial EXIT now follow different paths. EXIT cumulative `executedQty` is checked against the reduction in signed exchange position; it is not treated as remaining quantity. Partial EXIT preserves the original strategy entry and trailing watermarks.
- Journal persists signed side, absolute quantity, pending order kind/ID, stop ID and strategy watermarks. Startup/reconnect reconciliation reads positions, regular open orders and Algo open orders, detects orphan/stale orders, and blocks trading on differences. Restart never enables entries automatically. A position after a gap stays HALTED with its stop and requires supervised close.
- Stop trigger is rounded down for a long-protecting SELL and up for a short-protecting BUY. The bot confirms Algo status, side, close-position flag and trigger price. Local EXIT retains the stop until the exchange is flat; cancellation is verified against open Algo orders. Stop/exit races halt for manual review.
- Synchronous REST and engine calls run through `asyncio.to_thread`; separate market, quote and user readers feed a bounded queue. Market/quote freshness and private-stream ping are monitored separately. Queue overflow/disconnect halts entries. Controls are polled every 250 ms even without market events and during reconnect backoff. Cancellation shuts down without deleting a protective stop.
- Added `verify-demo`: read-only account/position/filter/open-order/Algo-order checks plus user-stream listen-key lifecycle and private WebSocket ping. Optional existing Algo ID query. No order submission occurs in this command.

## Tests actually run

| Check | Result |
|---|---|
| Full `python -m pytest -q` with workspace-local Windows TMP/TEMP | **115 passed**. |
| Partial long/short ENTRY/EXIT, duplicate trade events, unknown timeout, stop race, restart with position/pending order, orphan orders, stale stop, signed mismatch, slow REST, stale feed, emergency control without market event | Passed in local mocks. |
| Local signed HTTP mock | Passed; no Binance trading call. |
| Authenticated Demo read-only verification | **Not run** — Demo credentials not supplied. |
| Supervised virtual-money order lifecycle | **Not run** — explicit authorization and credentials not supplied. |

An initial plain `pytest -q` attempt encountered a Windows system Temp ACL error in three unrelated `tmp_path` fixtures; a workspace-local TMP/TEMP resolved that environment issue. The final full command passed.

## Remaining limitations and gate

The Demo account's actual Algo response, user-stream schema/latency, partial fills and exchange order races still require authenticated validation. A close-position stop is confirmed via REST before a normal position state, but no code can guarantee exchange availability or fill price. On any uncertain cancellation, orphan order, stale stop or position mismatch the bot halts and leaves protective state for supervised handling. No unattended forward test is approved in this phase.

**Decision:** ready for the **read-only authenticated Demo gate**. After that gate passes and the user explicitly authorizes it, a small, supervised virtual-money lifecycle test can be attempted under the [runbook](../guides/art_phase2_1_supervised_demo.md). This is a technical readiness decision, not evidence of Trading Edge.

## Official API references

- [Binance USD-M Demo endpoints](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info)
- [Positions, open regular/Algo orders and Algo stop API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade)
- [Routed market WebSocket endpoints](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Connect)
- [User Data Stream lifecycle](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams)
