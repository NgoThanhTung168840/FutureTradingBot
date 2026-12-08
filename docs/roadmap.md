# Roadmap và cổng quyết định

**08/12/2026 — ART Phase 2.3.2 → 2.4 gate:** `supervised_006` đã xác minh Entry/Local Exit FILLED và protective stop `EXPIRED_AFTER_FLAT_VERIFIED`; SQLite recovery và exchange FLAT nhất quán. Nhánh explicit DELETE → `CANCELED` chưa được xác minh. [Protocol hủy stop](guides/art_phase2_3_2_stop_cancellation_protocol.md) kết luận NO-GO cho bài test riêng với thiết kế chỉ có một stop hiện tại; không hủy bảo vệ khi còn exposure. [Kế hoạch forward Demo](research/art_phase2_4_supervised_demo_forward_test_plan.md) chỉ là thiết kế, còn blocker về nhánh cancellation và session deadline tự ngừng Entry. Phase 2.3.2 PARTIAL; Phase 2.4 NO-GO. Các mốc cũ bên dưới là trạng thái tại thời điểm viết.

**ART Phase 2.1 final fixes:** [command queue, telemetry stress và verification labels](reports/art_phase2_1_final_demo_readiness.md) hoàn tất cục bộ. Cổng kế tiếp vẫn là `verify-demo` có xác thực nhưng không đặt lệnh, rồi mới xem xét supervised virtual-money test khi được cho phép riêng.

**ART Phase 2.1:** hoàn tất hardening cục bộ và full pytest. Cổng kế tiếp: Demo credential chỉ đọc → kiểm tra account/position/Algo/user stream → chỉ sau quyền người dùng mới test lifecycle một lệnh ảo có giám sát. Không chạy unattended hoặc production. Xem [báo cáo](reports/art_phase2_1_demo_hardening.md).

**ART Phase 2 (05/12/2026):** Demo-only MVP đã có source và test mock. Cổng tiếp theo là review độc lập, xử lý partial-fill protection/recovery, kiểm tra API có xác thực bằng Demo key và chỉ sau quyền kích hoạt rõ ràng mới forward test bằng tiền ảo. Xem [báo cáo ART Phase 2](reports/art_phase2_demo_mvp.md). Không triển khai production.

Ngày 04/12/2026. **Baseline Trailing Stop and Reverse theo phiên 30–60 phút đã đóng nghiên cứu.** Xem [kết luận cuối](reports/stop_reverse_final_conclusion.md). Những kế hoạch trong `docs/research/` và các báo cáo phase trước phản ánh thời điểm được viết, không còn là công việc đang triển khai cho baseline.

| Mốc | Trạng thái | Quyết định |
|---|---|---|
| Phase 1 — cơ chế, mô phỏng tổng hợp | Hoàn tất | Kiểm tra toán học và kế toán, không chứng minh edge thị trường. |
| Phase 2 — pipeline Binance Futures và khảo sát 2 ngày | Hoàn tất | Chứng minh pipeline hoạt động, không dùng sampling để kết luận chiến lược. |
| Phase 2.1 — verification và rolling session | Hoàn tất | Đã kiểm tra logic/hiệu năng, chưa chứng minh edge. |
| Phase 2.2 — opportunity/persistence Training–Development | Hoàn tất | Fixed và volatility-scaled lỗ ngoài mẫu; Rolling no candidate. |
| Phase 2.3 — decision diagnostics | Hoàn tất | Nguyên nhân chính là expectancy âm; quyết định dừng baseline. |
| Untouched Holdout 19/11–02/12/2026 | Đóng, chưa dùng | Không mở cho baseline đã bị dừng. |
| Production Scanner, Trading Bot, Telegram | Chưa bắt đầu | Không triển khai cho baseline. |

Không có mốc phát triển baseline tiếp theo. Không tiếp tục tối ưu D, k hoặc gate để cứu kết quả trên dữ liệu Development đã xem. Bảo tồn code, data, test và artifact cho Independent Review.

Kiến trúc dự kiến cho **một chiến lược khác trong tương lai** vẫn gồm hai bot độc lập: Market Scanner Bot chỉ đọc và Trading Bot có quyền thực thi sau xác nhận của người dùng; Python, Binance Futures và Telegram là lựa chọn nền tảng. Việc tái khởi động cần một đề xuất chiến lược mới, protocol kiểm định và tiêu chí Go/No-Go được chốt trước khi dùng dữ liệu đánh giá hay xây bot. Đây là cổng quyết định, không phải cam kết triển khai.

## Hướng độc lập đang ở bước thiết kế

[Conditional Trend Following — Momentum Breakout](research/conditional_trend_following_event_study.md) có protocol Event Study độc lập. Dữ liệu SOL/DOGE/AVAX cũ chỉ dùng cho exploratory research; Holdout của baseline đã đóng tiếp tục được giữ nguyên. Chưa nghiên cứu exit hoặc xây bot.

**CTF Phase 1 đã chạy:** [Event Study exploratory](reports/ctf_phase1_momentum_edge.md) cho thấy primary breakout A và RVOL-filtered B đều âm sau cost 13 bps, latency 1 giây; A kém matched control. Kết luận hiện tại là No-Go cho phát triển exit/bot theo tín hiệu này. Human decision delay không được chạy vì cổng tín hiệu ban đầu không đạt. Protocol gốc được giữ làm lịch sử thiết kế, không tối ưu lại tham số trên kết quả này.
