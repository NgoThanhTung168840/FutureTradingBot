# BotTradingFuture — nghiên cứu Binance Futures

Dự án hiện là **pipeline nghiên cứu chỉ đọc**: thu thập archive công khai Binance USD-M, chuẩn hóa và audit, rồi backtest chiến lược stop and reverse trên trade tape. Chưa có chương trình đặt lệnh hoặc kết nối tài khoản.

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `src/bottrading/` | Mã thu thập, audit và backtest đang dùng |
| `tests/` | Kiểm tra hồi quy không cần mạng |
| `config/` | Danh sách coin nghiên cứu định trước |
| `docs/guides/` | Hướng dẫn cài đặt và chạy |
| `docs/reports/` | Phương pháp và kết quả thực nghiệm |
| `docs/research/` | Tài liệu nền tảng và thiết kế từ giai đoạn trước |
| `experiments/phase1/` | Script thử nghiệm lịch sử, tách khỏi pipeline chính |
| `data/` | Archive Binance, partition chuẩn hóa, manifest và audit |
| `results/` | CSV, JSON, biểu đồ và kết quả tổng hợp cũ |

## Bắt đầu

Chạy trong thư mục gốc dự án với Python 3.10+:

```powershell
python -m pip install -e .
python -m unittest tests.test_phase2 -v
python -m bottrading.collect --help
```

Xem [hướng dẫn chạy](docs/guides/running.md) để tải và kiểm tra dữ liệu. [Báo cáo Phase 2](docs/reports/phase2.md) liên kết bảng 1.140 tổ hợp và biểu đồ của khảo sát 19 coin × 2 ngày. Kết quả này chỉ là nghiên cứu trên giá giao dịch quan sát, chưa xác minh giá khớp lệnh thực tế.

Định hướng tiếp theo: [kiểm định giao dịch theo phiên](docs/research/session_based_adaptive_trading.md) và [kiểm chứng Phase 2.1](docs/reports/phase2_1_verification.md). Hai tài liệu tách rõ những gì đã đo từ hai ngày dữ liệu và những gì còn phải xây/test trước khi đánh giá H1–H5.

[Hướng dẫn Phase 2.1](docs/guides/phase2_1.md) chứa lệnh tái lập benchmark engine, đối chiếu `trades`/`aggTrades`, mô phỏng hai loại độ trễ và session A–D. Kết quả Phase 2 trước đó vẫn được giữ trong `results/pilot_2day_agg_sample5/` để đối chiếu.

[Báo cáo Phase 2.2](docs/reports/phase2_2_market_opportunity.md) có kết quả Training/Development trên SOL, DOGE, AVAX, oracle opportunity, sample size và parameter persistence. [Hướng dẫn chạy Phase 2.2](docs/guides/phase2_2_run.md) ghi các lệnh tái lập. Kết luận hiện tại là **No-Go** cho bot production; Untouched Holdout chưa được dùng.

[Báo cáo Phase 2.3](docs/reports/phase2_3_decision_diagnostics.md) phân rã No Candidate, kiểm tra Fixed D bắt buộc giao dịch so với quyền đứng ngoài, phân phối giao dịch và benchmark cùng lịch. [Hướng dẫn tái lập](docs/guides/phase2_3_run.md) ghi lệnh chạy. Kết luận nghiên cứu hiện tại: dừng phát triển baseline phiên 30–60 phút; Holdout vẫn chưa được mở.
