# Chạy kiểm chứng Phase 2.1 trên Windows PowerShell

Chạy từ thư mục gốc dự án. Cài package một lần bằng `python -m pip install -e .` (hoặc dùng `.venv\Scripts\python` nếu đã tạo môi trường ảo). Các lệnh nghiên cứu chỉ đọc dữ liệu công khai, không đặt lệnh.

## Test và benchmark engine

```powershell
python -m unittest discover -s tests -v
python -m bottrading.benchmark --root data --symbol SOLUSDT --start 2026-11-17 --days 1 --d-bps 20 50 100 --mode absolute entry_pct --cost-bps 0 10 13 --out results/phase2_1/benchmark_sol.json
python -m bottrading.benchmark --root data --symbol BTCUSDT --start 2026-11-17 --days 1 --d-bps 50 100 --mode entry_pct --cost-bps 0 10 --out results/phase2_1/benchmark_btc.json
```

Benchmark chạy **cả engine cũ lẫn mới** trên cùng archive full resolution, so từng metric và lỗi nếu sai số vượt ngưỡng. Không dùng `--sample-every` khi đo tốc độ full resolution.

## Đối chiếu nguồn và tick size

Archive `aggTrades` SOL ngày 17/11 nằm trong `data/`. Tải `trades` vào root riêng để không ghi đè `data/plan.json` của Phase 2:

```powershell
python -m bottrading.collect download --symbols SOLUSDT --start 2026-11-17 --end 2026-11-17 --kind trades --root data/verification --workers 1
python -m bottrading.source_compare --symbol SOLUSDT --day 2026-11-17 --out results/phase2_1/source_compare_sol.json
```

`source_compare` đối chiếu ID trống, D 10/20/50/100 bps trên cả hai nguồn, và so giá với tick trong `data/universe_current.json`. Tick này là metadata hiện hành, không tự chứng minh tick lịch sử.

## Sampling, hai độ trễ và session

```powershell
python -m bottrading.verify_run --out results/phase2_1/sensitivity_sol.json
python -m bottrading.session --root data --kind aggTrades --symbols BTCUSDT SOLUSDT --dates 2026-11-18 --start 2026-11-18T03:00:00Z --end 2026-11-18T07:00:00Z --benchmark-abcd --fixed-symbol SOLUSDT --fixed-d-bps 50 --optimization-min 120 --validation-min 60 --session-min 30 --step-min 60 --decision-delay-min 1 --execution-latency-ms 1000 --d-bps 20 50 100 --min-completed 30 --out results/phase2_1/session_abcd_2coin_4h.json
```

`verify_run` giữ riêng `execution_latency_ms` (tín hiệu→giá trade proxy) và `decision_delay_min` (quyết định→kích hoạt). `session` dùng cửa sổ thời gian nửa mở `[start,end)`, nạp trade tape compact một lần, ghi ledger kể cả `no_candidate`. Bảng A–D trên hai ngày chỉ kiểm tra tính đúng đắn của pipeline.

## Historical Prior

```powershell
python -m bottrading.session --root data --kind aggTrades --symbols BTCUSDT SOLUSDT --dates 2026-11-17 --start 2026-11-17T00:00:00Z --end 2026-11-18T00:00:00Z --build-prior --d-bps 20 50 100 --min-completed 30 --out results/phase2_1/prior_day1.json
```

Khi prior có vùng D, chạy `--policy prior --prior <file>` với ngày evaluation **sau** `trained_until_ms`. Engine từ chối prior đã học quá mốc optimization của quyết định. Với một ngày đã kiểm tra, prior BTC/SOL hiện không có vùng hợp lệ; đây là kết quả `no_candidate`, không phải lỗi chương trình.

## Giới hạn vận hành

Archive lớn; `session` hiện nạp toàn khoảng/symbol vào RAM dưới dạng timestamp và giá. Bắt đầu với ít coin/ngày và kiểm tra RAM trước khi chạy 14 ngày trên 19 coin. Đối chiếu `data/verification/manifest.jsonl` và `data/verification/plan.json` khi dùng nguồn `trades`. Báo cáo, bảng và những blocker còn lại ở [Phase 2.1](../reports/phase2_1_verification.md).
