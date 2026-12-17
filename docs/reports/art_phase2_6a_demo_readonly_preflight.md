# ART Phase 2.6A – Binance Futures Demo Read-Only Preflight

## Environment

- Repository branch: `codex/art-phase2-3-1-stop-recovery`
- Baseline: `6b0f64f` (implementation changes are in the follow-up commit for this preflight control)
- Endpoint hard-coded by the client: `https://demo-fapi.binance.com`
- Symbol/config target: HEIUSDT, DEMO_TRADING

## Safety controls

`ReadOnlyDemoClient` was added as a separate interface for preflight. It permits only authenticated/public GET paths required for time, exchangeInfo, position mode/risk, symbol configuration, account, open regular orders, open Algo orders and read-only Algo lookup. Any non-GET or unlisted path raises `PermissionError` before transport. The preflight command no longer creates a listen key or calls keepalive/close endpoints; private user-stream connectivity is reported `NOT_VERIFIED_READ_ONLY_POLICY` rather than using state-changing listen-key lifecycle calls.

The command does not instantiate or arm `Engine`, does not create a journal intent and cannot submit/cancel orders or change account configuration.

## Authenticated result

The execution environment did not contain `BINANCE_DEMO_API_KEY` or `BINANCE_DEMO_API_SECRET` (presence checks were false for both; values were never printed). Therefore no signed request was attempted and no successful account, position, order, Algo or reconciliation result is claimed.

Final classification: **BLOCKED_CREDENTIALS**.

The following checks are consequently **NOT_VERIFIED**: authenticated connectivity, server-time sync against Demo, account access, one-way mode, ISOLATED 1x, balance, HEIUSDT position, regular orders, Algo orders, actual exchange filters and live reconciliation.

## Tests

Added deterministic coverage that rejects POST order calls and unlisted GET paths through the read-only client. Existing schema, reconciliation fail-closed, dirty-account, filter and execution safety tests remain active.

Full pytest: **204 passed**.

## Remaining risks

Without credentials, compatibility with the current Demo account response schemas and HEIUSDT filters cannot be established. Private user-stream execution-event integration also remains unverified by design. No readiness approval is possible from incomplete evidence.

## Readiness

**Not ready for supervised planning.** An operator may run the dedicated read-only preflight locally after injecting the two environment variables through the approved secret mechanism. No credentials should be pasted into chat or committed. The command must be run with no active runner and its sanitized output reviewed before any future decision.

