# ART Phase 2.4 – Supervised Demo 014 Execution Result

## Scope

Một phiên Binance Futures Demo có giám sát duy nhất trên `HEIUSDT`, dùng ART V2 (`E=200 bps`, `D=100 bps`), ISOLATED 1x, reference notional khoảng 6 USDT và deadline 30 phút. Không sử dụng test-only entry và không gửi lệnh ngoài phạm vi phiên.

## Preflight and activation

- Endpoint: Binance Futures Demo; credentials không được ghi vào báo cáo.
- Signed preflight trước khi chạy: PASS. One-way, HEIUSDT đang TRADING, ISOLATED 1x, account đọc được, position FLAT, Regular Open Orders = 0, Algo Open Orders = 0, private WebSocket kiểm tra connectivity thành công.
- Public preflight: quote/depth hợp lệ trong mẫu; spread p50 khoảng 30.72 bps, cực đại khoảng 60.98 bps (2 ticks). Đây là quan sát thị trường, không phải bằng chứng slippage hay fill.
- Runtime Entry Guard được cấu hình theo quyền đã duyệt: tối đa 2 ticks, depth coverage 1.0, estimated impact tối đa 20 bps, quote age tối đa 2,000 ms.
- Operator đã xác nhận đang trực tiếp giám sát Binance Demo UI trước khi kích hoạt.

Lệnh `start` duy nhất hoàn tất thành công. Session bắt đầu lúc `1797232558901` (Unix ms), deadline `1797234358901` (30 phút). Không gọi `resume`, không gia hạn và không gửi Test-only Entry.

## Observed result

| Item | Result |
|---|---|
| Natural Entry | 0 |
| MARKET orders | 0 |
| Fills | 0 |
| Protective Stops | 0 |
| Fees / realized PnL | 0 / 0 |
| Final position | FLAT |
| Session deadline | Reached; entries auto-disabled |
| Final signed audit | PASS: no position, no Regular/Algo open orders |

The persisted journal contains 1,605 events, including 61 periodic reconciliation cycles, 63 reconciliation timing records, 61 stream/pipeline snapshots and 920 market-quality decisions. All recorded market-quality decisions were rejected with `ENTRY_BLOCKED_INVALID_QUOTE`; no order intent was created. This is a fail-closed guard outcome, not a fill rejection by Binance.

At deadline, `session_expired=true`, `operator_armed=false`, `new_entries=false`, and `entry_eligible=false`. The runner was stopped with Ctrl+C after the observation window. A final signed read-only verification again confirmed FLAT and zero open Regular/Algo orders.

## Runtime telemetry

Values below are persisted telemetry, not estimates of unrecorded events. The implementation stores bucket summaries rather than a full raw-latency sample, so full-session p95/p99 cannot be reconstructed beyond the reported buckets.

- Periodic reconciliation: 61 cycles; observed duration maximum 1,312 ms.
- Latest persisted pipeline snapshot: market queue depth maximum 1; market queue wait maximum 7 ms (median 0, reported p95 1 ms, p99 7 ms); market processing maximum 53 ms (median 1 ms, reported p95 22 ms, p99 53 ms).
- Quote queue depth maximum 0; quote queue wait maximum 0 ms; quote processing maximum 0.1 ms.
- No `queue_backlog`, stale-stream halt, reconciliation failure, order request, fill or unresolved intent was recorded during the run.
- `exchange_verified` was temporarily false during normal reconciliation transitions and recovered without operator resume or order activity. No safety bypass occurred.

## Deadline and shutdown safety

The deadline disarmed new entries without closing a position or cancelling a protective stop (there was no position/stop). Shutdown left the journal HALTED and entries disabled. No automatic restart or re-arm occurred.

## Acceptance assessment

- Managed Demo runner, signed preflight, reconciliation, deadline disarm and fail-closed Entry Guard: **PASS**.
- Market-data pipeline health for the persisted sample: **PASS**; no backlog or stale-induced HALT.
- Natural Entry → Protective Stop → Exit → FLAT lifecycle: **NOT TESTED / INCONCLUSIVE** because zero eligible Entry was dispatched.
- Trading performance or Trading Edge: **NOT ASSESSED**.

The invalid-quote decisions show a remaining execution-readiness risk: quote/market timing can prevent entry even while the stream is connected. This run does not establish whether the guard would permit and fill an order under a valid natural signal, nor does it establish profitability.

## Final state and next step

The account is safe and FLAT, and the session authorization was consumed. Do not reuse this journal, automatically resume, or infer authorization for another session. A future supervised session would require a new operator authorization, a fresh signed preflight, and explicit acceptance of the still-unverified execution lifecycle. Phase 2.4 trading readiness therefore remains **INCONCLUSIVE for execution lifecycle** despite the technical safety gates passing.

