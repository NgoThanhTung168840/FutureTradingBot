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
