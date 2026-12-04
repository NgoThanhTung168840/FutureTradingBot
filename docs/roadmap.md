# Roadmap và cổng quyết định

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

[Conditional Trend Following — Momentum Breakout](research/conditional_trend_following_event_study.md) đang ở bước nghiên cứu tài liệu và thiết kế Event Study. Chưa chạy tín hiệu, chưa kiểm chứng edge, chưa nghiên cứu exit hoặc xây bot. Dữ liệu SOL/DOGE/AVAX cũ chỉ dùng cho exploratory research; Holdout của baseline đã đóng tiếp tục được giữ nguyên. Chỉ cân nhắc bước implementation Event Study sau khi quy tắc thông tin, đối chứng, cost và inference trong protocol được review.
