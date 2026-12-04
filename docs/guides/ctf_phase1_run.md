# Tái lập CTF Phase 1 trên máy local

Chạy từ thư mục gốc repo. Cần Python theo `pyproject.toml`, các partition `data/phase2_2/normalized/aggTrades/{SOLUSDT,DOGEUSDT,AVAXUSDT}/` ngày 01/10–04/11/2026 và manifest/audit tương ứng. Nếu chưa có, dùng [hướng dẫn thu thập Phase 2.2](phase2_2_run.md). **Không tải hoặc mở Untouched Holdout cũ.**

```powershell
.\.venv\Scripts\python -m bottrading.audit --root data\phase2_2
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m bottrading.ctf_study --root data\phase2_2 --out results\ctf_phase1
.\.venv\Scripts\python -m bottrading.ctf_report --summary results\ctf_phase1\summary.json --out results\ctf_phase1 --report docs\reports\ctf_phase1_momentum_edge.md
```

`ctf_study` không dùng `backtest.read_partition` nên không thay đổi reader hay logic Stop and Reverse cũ. OHLCV được dựng từ quantity trên toàn bộ aggTrades, warm-up và breakout chảy qua biên ngày. Cấu hình cố định trong source và `summary.json`: 5 phút, lookback 12/24, RVOL 1,5, horizon 5/15/30/60 phút, cost 10/13/20 bps, latency 0/1000 ms; fill timeout 10 giây, gap trade tối đa 60 giây. Event ở biên Training/Development hoặc cuối dữ liệu không được dùng giá tương lai của split khác. Mọi event/horizon không định giá được có dòng `unpriced` và lý do trong `event_ledger.csv`.

`event_ledger.csv` lưu A và control C cho từng horizon/cost/latency; B là tập con A theo `rvol_pass`, không được đếm như sample độc lập. `match_ledger.csv` ghi control unmatched. `summary.json` có bảng nhóm, confidence interval theo ngày UTC và các chênh lệch A−C, B−(A\B). `comparison_table.csv`, `forward_return.svg`, `mfe_mae.svg` và báo cáo Markdown được tạo lại từ summary. Kết quả là exploratory trên dữ liệu cũ, không phải holdout mới hay executable fill PnL.
