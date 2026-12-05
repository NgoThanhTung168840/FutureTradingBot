# ART Phase 2.2 — Binance Demo authenticated verification

Date: 06/12/2026 (Asia/Bangkok). **Status: BLOCKED before authenticated verification. No trading order was sent.**

## Environment

| Check | Observed result |
|---|---|
| Branch at start | `codex/art-phase2-1-demo-hardening` |
| Base commit | `f83545b` |
| Python | 3.13.16 |
| pytest | 9.2.0 |
| websockets | 15.0.1 |
| Full test suite | `118 passed` via `python -m pytest -q` (workspace-local `TMP`/`TEMP` on Windows) |
| Private Demo config | Not present in `config/`; only `art_demo.sample.json` is present, and it is configured for `LIVE_SHADOW` |
| Credentials in Agent command environment | `BINANCE_DEMO_API_KEY`: absent; `BINANCE_DEMO_API_SECRET`: absent. Values were never read or printed. |

The sample config contains no API key or secret. Its E/D are 200/100 bps. No private Demo config was created or modified.

## Endpoint and command audit

Static review of `verify-demo` shows that signed REST calls use the fixed `https://demo-fapi.binance.com` base and private connectivity uses `wss://demo-fstream.binance.com/private/ws/<listenKey>`. The separate `LIVE_PUBLIC_WS` constant is used for public shadow market data only; it is not a trading endpoint. The `verify-demo` path is limited to time sync, exchangeInfo, account, position mode, symbol configuration, positions, regular/Algo open orders, optional existing Algo-order query, and listen-key create/keepalive/close plus private WebSocket ping. It does not call order placement/cancellation, leverage/margin changes, `run`, `start`, `resume` or `emergency-stop`.

This is a **code-path audit**, not an authenticated endpoint response check. No `verify-demo` invocation was attempted because the required credentials and private Demo config were absent.

## Authenticated verification matrix

| Required result | Status |
|---|---|
| Symbol is USDⓈ-M PERPETUAL and TRADING on the intended Demo account | Not verified in this phase |
| One-way position mode | Not verified |
| Isolated margin and 1x leverage | Not verified |
| Account read/schema | Not verified |
| Open positions | Not verified |
| Open regular orders | Not verified |
| Open Algo orders / optional Algo query | Not verified |
| Listen-key lifecycle | Not verified |
| Private WebSocket connect and ping | Not verified |
| User-stream execution-event integration | **Not tested**; a future ping would establish connectivity only, not fill-event delivery |

No live error response or schema incompatibility was observed because no authenticated endpoint was called. The blocker is environmental: both required environment variables and a private `DEMO_TRADING` config are missing from the Agent execution environment. No credentials, listen key, signature, account ID, or raw account response is stored in this report.

## Decision and next gate

**No-Go for a supervised virtual-money order test now.** First make the two Demo environment variables available to the Agent process and provide a private Demo config containing no credentials. Then run only:

```powershell
python -m bottrading.art_demo --config <private-demo-config> verify-demo
```

Review the sanitized result for symbol filters, account mode, margin/leverage, positions, open orders, and private WebSocket ping. Even a successful read-only verification would mean only **Ready for supervised Demo order test**, after separate explicit authorization. It would not establish execution-event integration or readiness for unattended forward trading.
