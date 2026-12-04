# Tái lập Phase 2.3 trên máy local

Chạy từ thư mục gốc repo, dùng dữ liệu Training/Development và kết quả Phase 2.2 đã khóa. Không đưa Untouched Holdout 19/11–02/12/2026 vào lệnh.

```powershell
.\.venv\Scripts\python -m bottrading.decision_diagnostics --root data\phase2_2 --start 2026-10-22 --end 2026-11-04 --out results\phase2_3\funnel
.\.venv\Scripts\python -m bottrading.feasibility --root data\phase2_2 --phase2-2 results\phase2_2 --out results\phase2_3\feasibility
.\.venv\Scripts\python -m bottrading.k_boundary --root data\phase2_2 --phase2-2 results\phase2_2 --out results\phase2_3\k_boundary.json
.\.venv\Scripts\python -m bottrading.time_bias --phase2-2 results\phase2_2 --out results\phase2_3\time_bias.json
.\.venv\Scripts\python -m pytest -q
```

`decision_diagnostics` áp dụng nguyên gate Phase 2.2 và xuất từng lý do loại theo D/quyết định. `feasibility` đối chiếu replay từng phiên Fixed D với ledger Phase 2.2 trước khi tính trade distribution; dừng nếu return lệch. Benchmark random chọn D đều trên grid bằng seed cố định, cùng những decision key hợp lệ trong Fixed ledger, cost 13 bps, latency 1000 ms. Các phiên 30 và 60 phút là các stream riêng; không cộng chúng thành portfolio. `k_boundary` chỉ đọc Training. `time_bias` so các mốc 00–02 UTC và 03+ trên Development như một phép kiểm tra lịch lấy mẫu, không phải chính sách Rolling hoàn chỉnh.
