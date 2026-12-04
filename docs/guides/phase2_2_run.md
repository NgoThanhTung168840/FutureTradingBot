# Chạy nghiên cứu Phase 2.2 trên máy local

Chạy tại thư mục gốc repo bằng Python trong `.venv`. Mốc thời gian dùng UTC; `--end` gồm cả ngày cuối. Tệp cấu hình khóa phạm vi là `config/phase2_2_research.json`. Không đưa ngày Untouched Holdout vào các lệnh dưới đây.

## 1. Thu thập và audit

```powershell
.\.venv\Scripts\python -m bottrading.collect download --symbols SOLUSDT DOGEUSDT AVAXUSDT --start 2026-10-01 --end 2026-11-04 --kind aggTrades --root data\phase2_2 --workers 4
.\.venv\Scripts\python -m bottrading.audit --root data\phase2_2
```

Archive gốc và dữ liệu chuẩn hóa được bỏ qua bởi Git; `plan.json`, `manifest.jsonl`, `audit.json` ghi lại dữ liệu dùng. Kiểm tra `audit.json` trước khi chạy backtest. Cảnh báo ID gap được báo cáo riêng, không tự động nội suy giao dịch.

## 2. Opportunity census

```powershell
.\.venv\Scripts\python -m bottrading.opportunity --root data\phase2_2 --symbols SOLUSDT DOGEUSDT AVAXUSDT --start 2026-10-01 --end 2026-10-21 --out results\phase2_2\training
.\.venv\Scripts\python -m bottrading.opportunity --root data\phase2_2 --symbols SOLUSDT DOGEUSDT AVAXUSDT --start 2026-10-22 --end 2026-11-04 --out results\phase2_2\development
.\.venv\Scripts\python -m bottrading.opportunity_table --grid results\phase2_2\training\session_grid.csv.gz --out results\phase2_2\training\coin_d_summary.csv
.\.venv\Scripts\python -m bottrading.opportunity_table --grid results\phase2_2\development\session_grid.csv.gz --out results\phase2_2\development\coin_d_summary.csv
```

Mỗi phiên được chạy ở full resolution cho D=10,20,30,50,75,100,150,200 bps, round-trip cost=10,13,20 bps và execution latency=0,1000 ms. Kết quả D tốt nhất sau phiên chỉ là oracle benchmark. `session_grid.csv.gz` chứa metric mỗi D; `window_status.json` chỉ rõ cửa sổ thiếu dữ liệu.

## 3. Sample size và persistence

```powershell
.\.venv\Scripts\python -m bottrading.sample_size --root data\phase2_2 --symbols SOLUSDT DOGEUSDT AVAXUSDT --start 2026-10-01 --end 2026-10-21 --out results\phase2_2\sample_size
.\.venv\Scripts\python -m bottrading.persistence --root data\phase2_2 --training results\phase2_2\training --development results\phase2_2\development --out results\phase2_2\persistence
.\.venv\Scripts\python -m pytest -q
```

Fixed D và volatility k được fit trên Training. Rolling D dùng optimization 120 phút, validation 60 phút liền trước quyết định. Ngưỡng completed>=2 và cận dưới một standard error là **quy tắc nghiên cứu**, chưa được chứng minh có độ tin cậy thống kê cao. Không dùng kết quả Development để đổi lưới D/k hoặc quy tắc chọn trước khi chốt báo cáo.

Các return phiên là bps trên notional ban đầu, cộng tuyến tính để so chính sách cùng lịch quyết định; chúng không phải equity curve của portfolio thực thi. Phiên 30 và 60 phút cùng thời điểm là hai kịch bản riêng, không cộng chung.
