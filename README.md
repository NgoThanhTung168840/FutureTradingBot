# BotTradingFuture — nghiên cứu Binance Futures

**Trạng thái: đóng nghiên cứu baseline Trailing Stop and Reverse theo phiên 30–60 phút.** Kết quả hiện có không đủ bằng chứng về khả năng sinh lời để tiếp tục đầu tư phát triển baseline. Đây không phải kết luận về mọi chiến lược Trailing Stop hoặc mọi biến thể Stop and Reverse. Xem [kết luận cuối](docs/reports/stop_reverse_final_conclusion.md), [project status](docs/project_status.md) và [roadmap](docs/roadmap.md).

Repo gồm pipeline nghiên cứu lịch sử và **ART Phase 2 Demo MVP thử nghiệm**. Module mới có đường đặt lệnh chỉ tới Binance Demo; chưa dùng credentials, chưa gửi lệnh và chưa chạy forward test. Source, dữ liệu, unit test và kết quả nghiên cứu cũ được giữ để tái lập. Untouched Holdout chưa được mở. Xem [hướng dẫn Demo](docs/guides/art_phase2_demo_mvp.md) và [trạng thái kiểm thử](docs/reports/art_phase2_demo_mvp.md).

[ART Phase 2.1](docs/reports/art_phase2_1_demo_hardening.md) đã siết reconciliation, partial fill, protective stop và runtime. [Runbook supervised Demo](docs/guides/art_phase2_1_supervised_demo.md) ghi cổng xác minh API chỉ đọc và xử lý khẩn cấp. Chưa cung cấp Demo key hoặc gửi lệnh.

[Final Demo readiness fixes](docs/reports/art_phase2_1_final_demo_readiness.md) thay single-slot command bằng queue bền vững, giảm ghi market telemetry và phân biệt WebSocket ping với kiểm chứng execution events. Vẫn chưa gửi lệnh Demo.

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `src/bottrading/` | Mã thu thập, audit và backtest đang dùng |
| `tests/` | Kiểm tra hồi quy không cần mạng |
| `config/` | Danh sách coin nghiên cứu định trước |
| `docs/guides/` | Hướng dẫn cài đặt và chạy |
| `docs/reports/` | Kết luận cuối, phương pháp và kết quả thực nghiệm |
| `docs/research/` | Tài liệu nền tảng và thiết kế từ giai đoạn trước |
| `experiments/phase1/` | Script thử nghiệm lịch sử, tách khỏi pipeline chính |
| `data/` | Archive Binance, partition chuẩn hóa, manifest và audit |
| `results/` | CSV, JSON, biểu đồ và kết quả tổng hợp cũ |

## Bắt đầu

Chạy trong thư mục gốc dự án với Python 3.10+:

```powershell
python -m pip install -e .
python -m pytest -q
python -m bottrading.collect --help
```

Xem [hướng dẫn dữ liệu](docs/guides/running.md) và các báo cáo lịch sử [Phase 2](docs/reports/phase2.md), [Phase 2.1](docs/reports/phase2_1_verification.md), [Phase 2.2](docs/reports/phase2_2_market_opportunity.md), [Phase 2.3](docs/reports/phase2_3_decision_diagnostics.md). Các tài liệu trong `docs/research/` ghi lại giả thuyết và thiết kế ở thời điểm nghiên cứu, không còn là kế hoạch triển khai baseline.

Kiến trúc dự kiến gồm **Market Scanner Bot và Trading Bot độc lập**, Python, Binance Futures và Telegram được giữ làm thiết kế có thể tái sử dụng cho một chiến lược khác. Chưa triển khai production Scanner, Trading Bot hay Telegram cho baseline đã đóng.

## Hướng nghiên cứu mới

[Conditional Trend Following — Momentum Breakout Event Study](docs/research/conditional_trend_following_event_study.md) là **protocol nghiên cứu độc lập** đã được dùng cho thử nghiệm exploratory Phase 1. Nó kiểm tra tín hiệu vào lệnh breakout 5 phút và một bộ lọc RVOL; trạng thái FLAT được phép. Hướng này không mở lại hoặc tối ưu baseline Stop and Reverse đã đóng.

[CTF Phase 1](docs/reports/ctf_phase1_momentum_edge.md) đã chạy Event Study exploratory trên SOL/DOGE/AVAX và cho kết quả **No-Go cho việc phát triển chiến lược/bot ở cấu hình tín hiệu hiện tại**. [Hướng dẫn tái lập](docs/guides/ctf_phase1_run.md) ghi lệnh chạy. Không dùng kết quả để tối ưu lookback, RVOL hoặc horizon; Holdout cũ vẫn chưa được mở.

## Adaptive Reactive Trading

[ART Phase 1 gốc](docs/reports/art_phase1_feasibility.md) so sánh V0/V1/V2 trên ba coin cũ, lưu nguyên để đối chiếu. **Phạm vi empirical hiện tại** được thay bằng AIAUSDT, EVAAUSDT và FIGHTUSDT trên ba cửa sổ Asia/Bangkok do người dùng chỉ định. [Hướng dẫn thu thập và chạy lại](docs/guides/art_phase1_targeted_run.md) cùng [báo cáo ba symbol](docs/reports/art_phase1_targeted_symbols.md) dùng thư mục dữ liệu/kết quả riêng. Nếu archive chưa được công bố hoặc API không thể phủ toàn bộ khoảng đánh giá, coin đó được ghi blocker và không có PnL. Không dùng Untouched Holdout cũ, không triển khai V3 hay bot production.

[ART Phase 1.2](docs/reports/art_phase1_2_execution_volatility.md) kiểm tra timeout fill nghiêm ngặt so với delayed trade-price proxy và mô tả ATR(30) từ nến một phút đã đóng của sáu symbol. [Hướng dẫn chạy](docs/guides/art_phase1_2_run.md) giữ nguyên kết quả Phase 1/1.1; archive UTC 04/12 của EVAA còn là blocker cho đến khi Binance công bố.

[ART Phase 1.3](docs/reports/art_phase1_3_feasibility_gate.md) kiểm tra coverage EVAA và mô phỏng vốn hữu hạn cho V2 cố định. [Hướng dẫn tái lập](docs/guides/art_phase1_3_run.md) dùng kết quả riêng; kết luận hiện tại là No-Go cho triển khai V3, còn Trading Edge chưa thể xác định vì giới hạn execution và dữ liệu.
