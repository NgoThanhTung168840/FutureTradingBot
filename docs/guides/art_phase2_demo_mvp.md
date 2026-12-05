# ART Phase 2 — Demo MVP local run

This is an experimental **Binance USD-M Demo-only** runner for ART V2 (E=200 bps, D=100 bps). It is not a production trading bot. The closed Stop and Reverse baseline, old datasets and Untouched Holdout are unchanged.

## Prerequisites

1. Python 3.10+; install with `python -m pip install -e ".[demo]"`.
2. Copy `config/art_demo.sample.json` to a local config. Start with `LIVE_SHADOW`; this connects only to public live market streams and never creates an authenticated client.
3. For `DEMO_TRADING`, create API credentials at [Binance Demo](https://demo.binance.com/en/my/settings/api-management), set `BINANCE_DEMO_API_KEY` and `BINANCE_DEMO_API_SECRET` as local environment variables, and configure the chosen Demo symbol to **One-way, isolated margin, 1x leverage**. Never put keys in JSON or Git. Use a separate Demo account with no unrelated positions/orders.
4. Check `GET /fapi/v1/exchangeInfo` on Demo immediately before use. At the read-only check on 05/12/2026, AIAUSDT and FIGHTUSDT were TRADING, EVAAUSDT was PENDING_TRADING. The runner rechecks symbol status and LOT_SIZE, MIN_NOTIONAL and PRICE_FILTER at startup. Exchange support can change.

```powershell
python -m bottrading.art_demo --config config/art_demo.sample.json run
python -m bottrading.art_demo --config config/art_demo.sample.json status
python -m bottrading.art_demo --config config/art_demo.sample.json positions
python -m bottrading.art_demo --config config/art_demo.sample.json performance
python -m bottrading.art_demo --config config/art_demo.sample.json start
python -m bottrading.art_demo --config config/art_demo.sample.json stop-new-entries
python -m bottrading.art_demo --config config/art_demo.sample.json close-position
python -m bottrading.art_demo --config config/art_demo.sample.json emergency-stop
python -m bottrading.art_demo --config config/art_demo.sample.json update-config
```

`run` starts with new entries disabled. `start` is separate. Control requests are queued in SQLite and confirmed by subsequent `control`/`transition` events; the command-line acknowledgement is not confirmation of an exchange action. Update the JSON only while the runner is confirmed FLAT, then queue `update-config`. Mode, symbol and journal path require a new process/journal. The `data/art_demo/` journal is ignored by Git and contains raw market/user events, signals, order intents/ACKs/fill events/fees/funding, errors and transitions. It can grow quickly. Do not share raw user-stream logs without reviewing their contents.

## Operation and safety

The runner accepts only Demo REST host `https://demo-fapi.binance.com` for account/order calls. Demo market/user WS use `wss://demo-fstream.binance.com` with routed `/market`, `/public` and `/private` paths; shadow public feed uses `wss://fstream.binance.com`. Shadow fills use the first observed bid/ask quote at least 1000 ms after a signal, with the configured fee proxy. They are **not** exchange fills. Demo order ACK is followed by order query; only confirmed filled quantity advances the state. An unresolved request is not retried under a new client ID. Every entry fill requests a close-position stop-market algo order. Failure to confirm the stop halts entries and attempts reduce-only flattening. Strategy trailing exit is handled locally; the exchange stop is a disaster guard.

The bot halts entries on stale feed, disconnect, unexpected existing position, unresolved order, partial fill, symbol/filter mismatch, risk limit or protection failure. It does not automatically resume after a disconnect or restart. Check account state in Demo UI and journal, then restart only when flat and reconciled. `emergency-stop` is queued, so if the process is down use the Demo UI for immediate intervention. Pending order/position mismatches require manual resolution; the runner does not guess whether an order filled.

**Before any Demo order:** run the test suite; confirm Demo symbol, account mode, isolated 1x, account balance and filters; inspect an authenticated read-only account query; review max notional/loss/order/fee caps; verify user stream and protective Algo API on the Demo account. The current phase has **not** passed that last authenticated gate. Demo API availability and fills must be checked with a credentialed, explicitly authorized virtual-money test before calling it forward tested.

## Reproduction

```powershell
$env:PYTHONPATH='src'
python -m unittest discover -s tests -q
```

The local HTTP mock test uses loopback sockets and may require running outside the Codex filesystem/network sandbox. It sends no request to Binance.
