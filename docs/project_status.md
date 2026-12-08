# Project status

**08/12/2026 — ART Phase 2.3.2:** supervised Demo `supervised_006` đã có Entry và Local Reduce-only Exit FILLED, stop `EXPIRED_AFTER_FLAT_VERIFIED`, exchange FLAT/không có open orders và SQLite recovery nhất quán. Explicit DELETE → `CANCELED` chưa được chứng minh; [protocol](guides/art_phase2_3_2_stop_cancellation_protocol.md) đánh giá bài test riêng là NO-GO với một stop hiện tại. [Phase 2.4 forward plan](research/art_phase2_4_supervised_demo_forward_test_plan.md) chưa được kích hoạt; deadline tự disarm Entry còn thiếu. Phase 2.3.2 PARTIAL, Phase 2.4 NO-GO. Các cập nhật cũ bên dưới phản ánh thời điểm của chúng.

**05/12/2026 — ART Phase 2.1 final readiness:** command queue và telemetry batching đã chạy test/stress offline. [Báo cáo final fixes](reports/art_phase2_1_final_demo_readiness.md) ghi kết quả và cổng Demo chỉ đọc. Private WebSocket ping chưa chứng minh user-stream execution events; chưa có lệnh Demo.

**05/12/2026 — ART Phase 2.1:** đã harden Demo MVP và chạy 115 test pytest pass. Chưa chạy xác minh Demo có xác thực hoặc đặt lệnh tiền ảo vì chưa có credentials/quyền kích hoạt. [Báo cáo](reports/art_phase2_1_demo_hardening.md) và [runbook](guides/art_phase2_1_supervised_demo.md) là trạng thái hiện hành; các kết quả Phase trước giữ nguyên.

**05/12/2026 — ART Phase 2 Demo MVP:** đã thêm prototype Demo-only và shadow, test cục bộ qua mock; chưa có authenticated Demo integration hoặc virtual-money forward test. [Báo cáo](reports/art_phase2_demo_mvp.md) ghi rõ safety blocker về partial fill và recovery. Trạng thái baseline cũ bên dưới không thay đổi.

**Cập nhật 04/12/2026 — Research closed for current baseline.** Dự án hiện là kho nghiên cứu và pipeline dữ liệu/backtest chỉ đọc. Baseline Trailing Stop and Reverse theo phiên 30–60 phút không có đủ bằng chứng về khả năng sinh lời để tiếp tục đầu tư phát triển. [Tài liệu kết luận](reports/stop_reverse_final_conclusion.md) là điểm vào chính; [roadmap](roadmap.md) ghi cổng quyết định.

| Hạng mục | Trạng thái hiện tại |
|---|---|
| Source, dữ liệu, unit test, kết quả Phase 1–2.3 | Giữ nguyên để tái lập và review. |
| Binance Futures public-data collector/audit/backtest | Có source và kết quả nghiên cứu; không đặt lệnh. |
| Baseline D/k/candidate selection | Đóng; không tiếp tục tối ưu trên Development đã xem. |
| Untouched Holdout | Chưa mở, không dùng cho kết luận baseline. |
| Market Scanner Bot, Trading Bot, Telegram production | Chưa triển khai; không có kế hoạch triển khai cho baseline. |
| Kiến trúc hai bot độc lập, Python, Binance Futures, Telegram | Giữ như thiết kế có thể tái sử dụng cho chiến lược khác nếu được kiểm chứng riêng. |

Kết luận dừng không áp dụng cho mọi chiến lược Trailing Stop hoặc mọi biến thể Stop and Reverse. Các giới hạn quan trọng: chỉ ba coin và 35 ngày trong Phase 2.2/2.3, trade-price execution proxy, không có BBO/depth/funding/fill thực, cửa sổ có phụ thuộc và chưa kiểm tra Holdout.

**Hướng nghiên cứu độc lập:** [Conditional Trend Following Event Study](research/conditional_trend_following_event_study.md) có protocol riêng và đã được chạy exploratory ở Phase 1. Không thay đổi trạng thái đóng của baseline hoặc sử dụng Untouched Holdout.

[CTF Phase 1](reports/ctf_phase1_momentum_edge.md) đã hoàn tất implementation và Event Study exploratory. Primary 30 phút, cost 13 bps, latency 1 giây không cho thấy edge của breakout/RVOL so với cash hoặc matched control. Không triển khai exit, Scanner, Trading Bot, Telegram hay human-delay sensitivity; Untouched Holdout cũ vẫn giữ nguyên.
