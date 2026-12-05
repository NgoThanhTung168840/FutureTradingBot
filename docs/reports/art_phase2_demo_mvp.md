# ART Phase 2 — Demo MVP implementation status (05/12/2026)

## Scope and evidence

ART V2 remains fixed at E=200 and D=100 bps. The new module `src/bottrading/art_demo.py` separates strategy state, Demo REST client, risk checks, SQLite journal and stream runner within one source module. No historical backtest was extended, no V3 or parameter optimization was added, and the old Untouched Holdout was not opened.

| Check | Result |
|---|---|
| Official Demo REST/WS endpoint documentation | Confirmed by Binance General Info. |
| Public Demo `exchangeInfo` read-only query, 05/12/2026 | 744 symbols; AIAUSDT and FIGHTUSDT TRADING PERPETUAL; EVAAUSDT PENDING_TRADING PERPETUAL. |
| Public Demo WebSocket read-only probe | AIAUSDT `aggTrade` on `/market/ws` and `bookTicker` on `/public/ws` both delivered data. |
| Shadow runner read-only probe | 8-second run recorded 6 market events and 39 quotes; FLAT, zero orders. |
| ART V2 signal and state tests | Passed locally. |
| Signed REST request through local HTTP mock | Passed; client order ID, API header and signature observed. |
| All repository unittest regression | 67 passed on 05/12/2026. |
| Demo authenticated account/order/user-stream/stop order | **Not run**: no Demo credentials or explicit forward-test authorization supplied. |
| Virtual-money forward test and metrics | **Not run**. No order sent. |

## Implemented gates

- Fixed-host Demo client; shadow mode has no authenticated client. One-way, isolated 1x and Demo symbol/filter checks at startup.
- Durable client order intents before POST. Timeout/5xx outcome is uncertain; no duplicate order resend. ACK is not a fill; order query drives state. Partial fill and unresolved restart halt entries.
- Entry/exit pending states, reduce-only exit, exchange close-position STOP_MARKET request through `/fapi/v1/algoOrder`, strict FLAT config update, stale-feed/disconnect halt, separate manual start and emergency-stop commands.
- SQLite events include market/quote, signals, order request intent/ACK/query, fills and fees, funding event, state transitions and errors. Duplicate trade IDs are de-duplicated for fee/PnL accounting.
- Shadow marks entries/exits at bid/ask after 1000 ms and 13 bps round-trip fee proxy. It does not prove executable prices.

## Remaining blockers and limitations

1. Authenticated Demo endpoint behavior, listen-key lifecycle, Algo stop acceptance and exchange fill semantics still need credentialed integration verification. Documentation states most, not all, endpoints are available on Demo.
2. Partial fills halt entries, request a close-position protective stop and cancel the remaining order quantity. The final position and stop state still require manual reconciliation; cancel/stop races remain a **safety blocker** for unattended forward testing.
3. The current risk/position reconciliation polls every 30 seconds during market flow and halts on mismatch. It does not implement complete automatic restart recovery or robust cancellation/replace of a stop after all exchange race conditions. An active Demo position after restart requires manual intervention.
4. Shadow performance is a quote proxy. It lacks queue position, market depth, market-order slippage and funding accrual. A public book ticker cannot prove a fill.
5. CLI emergency commands are queued through the running process, so a dead process requires direct Demo UI intervention. No Telegram controller or production scanner exists.
6. No virtual-money performance, latency, slippage, uptime or reconciliation statistics exist yet. No Trading Edge conclusion follows from the source tests.

**Decision:** technical prototype complete enough for independent code review; **No-Go for unattended Demo forward testing** until partial-fill recovery and authenticated Demo integration have been verified. No production trading endpoint is configured or used.

## Sources

- [Binance USD-M general info and Demo endpoints](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info)
- [Binance USD-M REST Trade API: order and Algo order](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade)
- [Binance USD-M WebSocket routing](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Connect)
- [Binance USD-M user data stream](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams)
