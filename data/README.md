# Dữ liệu nghiên cứu

`raw/<kind>/<symbol>/` giữ ZIP Binance và `.CHECKSUM`; `normalized/<kind>/<symbol>/<date>.csv.gz` giữ partition đã chuẩn hóa. `manifest.jsonl` ghi từng lần tải; `plan.json` là kế hoạch gần nhất; `audit.json` và `audit.csv` là kết quả kiểm tra gần nhất. Không dùng `plan.json` của một khoảng ngày khác để diễn giải audit hiện tại. Các ZIP lớn có thể tạo lại từ nguồn công khai bằng lệnh trong [hướng dẫn](../docs/guides/running.md).
