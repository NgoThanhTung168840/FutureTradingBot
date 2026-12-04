# Phase 2: thu thập dữ liệu và nghiên cứu thực nghiệm

Chương trình chỉ dùng endpoint **công khai, chỉ đọc** của Binance USDⓈ-M Futures. Không có API key, lệnh giao dịch, Telegram hay bot production. Chạy với Python 3.10+; các chức năng CSV.GZ chỉ cần thư viện chuẩn. Nếu muốn Parquet, cài `pyarrow` trên máy có Internet rồi thêm `--format parquet`. Dữ liệu nén và kết quả nên đặt ngoài thư mục mã nguồn khi chạy nhiều coin.

## 1. Pilot cố định trước khi xem lợi nhuận

Pilot đề xuất: 18 altcoin trong [pilot_symbols.json](../../config/pilot_symbols.json) và BTCUSDT, ETHUSDT làm benchmark. Nhóm gồm coin vốn hóa/thanh khoản lớn và coin có cấu trúc biến động khác nhau; **đây là danh sách ứng viên nghiên cứu, chưa xác nhận tất cả còn niêm yết vào ngày chạy**. `collect.py` gọi `/fapi/v1/exchangeInfo` và chỉ giữ `PERPETUAL`, `quoteAsset=USDT`, `status=TRADING`; các symbol không đạt được ghi trong `plan.json`. Trạng thái hiện tại không xác minh lịch sử niêm yết: khi phân tích quá khứ cần manifest point-in-time, nếu không phải ghi nhận survivorship bias.

Chốt trước khoảng **2026-11-17 đến 2026-11-30 UTC (14 ngày liên tục)**. Không thay ngày/coin sau khi thấy PnL. Nếu ngày hoặc symbol thiếu archive, `audit.py` báo lỗi; không tự bỏ ngày thiếu rồi gọi phần còn lại là cùng một pilot.

## 2. Chạy trên Windows PowerShell

Từ thư mục gốc dự án, cài package một lần bằng `python -m pip install -e .` (hoặc `python -m pip install -e ".[parquet]"` nếu dùng Parquet). Sau đó chạy các lệnh dưới đây:

Nếu terminal của Codex báo `getaddrinfo failed` khi gọi Binance, hãy thử các lệnh sau trong **PowerShell chạy trực tiếp trên Windows**. Terminal sandbox của Codex có thể chặn DNS dù máy vẫn kết nối Internet:

```powershell
Resolve-DnsName data.binance.vision
Test-NetConnection data.binance.vision -Port 443
python -c "import urllib.request; print(urllib.request.urlopen('https://data.binance.vision', timeout=15).status)"
```

Nếu cả PowerShell trực tiếp cũng thất bại, kiểm tra proxy, VPN, firewall và DNS của mạng đang dùng. Không cần API key để lấy archive công khai. Chạy lại `plan` cho **toàn bộ khoảng ngày cần audit** sau các lần tải mẫu riêng lẻ, vì `plan.json` lưu kế hoạch của lần chạy gần nhất.

```powershell
python -m bottrading.collect universe --root data
python -m bottrading.collect plan --start 2026-11-17 --end 2026-11-30 --root data
python -m bottrading.collect download --start 2026-11-17 --end 2026-11-30 --kind trades --workers 2 --root data --format csv.gz
python -m bottrading.audit --root data
```

Xem `data/plan.json` trước khi download: danh sách symbol hiện hành đã qua lọc, số archive và ước lượng dung lượng ZIP. Khi mạng yếu, chạy lại **cùng lệnh download**: `.part` được nối tiếp nếu máy chủ hỗ trợ Range; archive đã kiểm tra SHA-256 không tải lại; bản chuẩn hóa gắn SHA-256 nguồn để tránh dùng tệp cũ khi archive thay đổi. `data/manifest.jsonl` lưu kết quả từng symbol/ngày, `data/collect.log` ghi tiến độ, `data/audit.json`/`.csv` ghi ngày thiếu và lỗi ID/timestamp. Archive 404 được ghi `missing`, không coi là ngày không có giao dịch.

Để thử một symbol/2 ngày trước:

```powershell
python -m bottrading.collect plan --symbols SOLUSDT --start 2026-11-17 --end 2026-11-18 --root data
python -m bottrading.collect download --symbols SOLUSDT --start 2026-11-17 --end 2026-11-18 --root data --workers 1
python -m bottrading.audit --root data
```

`--kind aggTrades` dùng archive aggregated trades. Không trộn `trades` và `aggTrades` trong một phép so sánh. `--skip-universe-check` chỉ dành cho xử lý archive đã tải trong môi trường offline; `plan.json` sẽ ghi `universe_verified_current=false`.

Để tái tạo bảng khảo sát hai ngày của toàn bộ coin còn giao dịch trong danh sách pilot:

```powershell
python -m bottrading.collect download --start 2026-11-17 --end 2026-11-18 --kind aggTrades --root data --workers 4
python -m bottrading.audit --root data
$symbols = (Get-Content data\plan.json | ConvertFrom-Json).selected
python -m bottrading.backtest --root data --kind aggTrades --symbols $symbols --start 2026-11-17 --window-days 1 --folds 1 --d-bps 10 20 50 100 200 --mode both --cost-bps 0 10 13 --sample-every 5 --min-trades 30 --out results/pilot_2day_agg_sample5
```

`audit.py` trả mã lỗi khi thấy khoảng trống ID. Đọc `data/audit.json` để phân biệt ngày thiếu, checksum lỗi và cảnh báo ID; chỉ chạy backtest sau khi đã xem và ghi rõ ngoại lệ. Lệnh trên dùng mỗi sự kiện thứ năm để khảo sát tốc độ, nên kết quả không đại diện cho độ phân giải đầy đủ của archive.

## 3. Chạy trên Linux/VPS

```bash
python3 -m bottrading.collect universe --root data
python3 -m bottrading.collect plan --start 2026-11-17 --end 2026-11-30 --root data
python3 -m bottrading.collect download --start 2026-11-17 --end 2026-11-30 --kind trades --workers 2 --root data --format csv.gz
python3 -m bottrading.audit --root data
```

Tăng `--workers` từ từ, tối đa 8 theo chương trình; dữ liệu trade-level có thể rất lớn. Dùng `--format parquet` nếu đã cài `pyarrow`. Mỗi ZIP được chuẩn hóa độc lập thành một partition `data/normalized/<kind>/<symbol>/<date>.csv.gz` hoặc `.parquet`, nên không cần nạp cả thị trường vào RAM. Riêng backtest đọc streaming từng partition. Đảm bảo ổ đĩa đủ cho **ZIP gốc + bản chuẩn hóa + kết quả**, thường lớn hơn ước lượng ZIP đơn thuần.

## 4. Backtest và rolling validation

Chỉ chạy khi `audit.py` không báo dữ liệu thiếu/lỗi, hoặc sau khi đã xem và ghi rõ ngoại lệ. Ví dụ 7 ngày optimization và 7 ngày validation, hai symbol, hai định nghĩa D:

```powershell
python -m bottrading.backtest --root data --symbols SOLUSDT AVAXUSDT --start 2026-11-17 --window-days 7 --step-days 7 --folds 1 --d-bps 10 15 20 30 50 75 100 150 200 --mode both --cost-bps 0 5 10 13 15 20 30 --entry-fee-bps 5 --exit-fee-bps 5 --spread-bps-roundtrip 0 --slippage-bps-roundtrip 0 --min-trades 30 --out results/pilot
```

Linux dùng cùng tham số với `python3`. Đối với tất cả coin trong pilot, đưa danh sách symbol đã được `plan.json` xác nhận vào `--symbols`. Kết quả:

- `results.csv` và `results.json`: **mỗi coin × fold × phase × mode × D × chi phí**. Chứa số lệnh, gross/net PnL, expectancy, win rate, PF, overshoot, whipsaw, tần suất, holding time, chi phí hòa vốn, drawdown gồm unrealized và LONG/SHORT riêng trong JSON.
- `selections.json`: chọn vùng D liên tiếp có net expectancy dương và đủ lệnh trên **optimization**; báo validation của D đại diện mà không dùng validation để chọn. Nếu không có vùng, `selected_d_bps=null`.
- `<symbol>_<mode>_validation.svg`: biểu đồ D và net expectancy ở fold đầu, mức chi phí lựa chọn.
- `cost_assumptions.json`: fee 5 bps entry + 5 bps exit mặc định, spread/slippage tách riêng. `--cost-bps` là dải **tổng chi phí trọn vòng** để stress. Khi không chỉ định `--selection-cost-bps`, mức lựa chọn bằng tổng các thành phần (mặc định 10 bps).

`--mode absolute`: `D = price đầu cửa sổ × d_bps / 10000`, giữ cố định toàn cửa sổ. `--mode entry_pct`: `D_i = entry_price_i × d_bps / 10000`, giữ cố định trong vị thế và tính lại khi đảo chiều. Grid 10–200 bps tương ứng 0,1–2%. Mỗi cửa sổ reset trạng thái ở đầu và đánh dấu/đóng giả định vị thế cuối; không chuyển vị thế qua biên optimization/validation. Cửa sổ có **cùng số ngày**, nhưng số lệnh có thể khác. `--folds 2` cần thêm dữ liệu đến hết validation của fold thứ hai.

`--sample-every 2` hoặc `5` để kiểm tra độ nhạy với độ phân giải (lấy mỗi N trade trong từng partition); **không coi chuỗi lấy mẫu thưa là giá khớp thực**. `--tick-size` cho một symbol kiểm tra D không nhỏ hơn tick size đã biết; công cụ chưa mô phỏng mọi quy tắc làm tròn lệnh của sàn. Để so sánh nhiều tick size khác nhau, dùng từng symbol và tick size tương ứng từ metadata đã lưu.

## 5. Phương pháp PnL và giới hạn

Đầu vào là **trade tape**, không phải bid/ask hay order book. Sự kiện được kích hoạt ở giá giao dịch quan sát đầu tiên vượt ngưỡng; gross PnL = hướng × (giá thoát − giá vào) trên **1 đơn vị coin**. Đây là phép đo theo tape, **không phải giá khớp khả thi** của một lệnh đặt thật. `cost_bps` trừ theo notional trung bình của entry và exit: 10 bps tương ứng gần đúng 5 bps taker mỗi leg. Spread và slippage chỉ là stress proxy do người chạy cung cấp; không được cộng lại nếu sau này dùng giá bid/ask đã phản ánh spread. Funding chưa tính vì chưa có dữ liệu đồng bộ. Không dùng đòn bẩy trong PnL.

Mỗi tick cập nhật mark-to-market của vị thế hiện tại; drawdown báo cáo bao gồm unrealized PnL và chi phí đóng dự kiến. Vị thế còn mở cuối cửa sổ được đánh dấu ở giá cuối và tính chi phí trọn vòng dự kiến. `whipsaw_rate` là tỷ lệ vị thế hoàn tất có overshoot `≤D`; đó là định nghĩa nghiên cứu, không nhất thiết đồng nhất với lệnh lỗ thực khi gap. `overshoot_ratio` lấy trung bình `O_i/D_i` trên các vị thế hoàn tất, giữ cả overshoot bằng 0. `break_even_cost_bps` là tổng gross chia tổng notional trung bình của các vị thế, **không phải mức phí sàn**.

Mã sẽ từ chối thiếu partition, timestamp đi lùi, giá/khối lượng không hợp lệ. `audit` phát hiện ID thiếu/trùng trong ngày và qua ngày, nhưng ID bị thiếu có thể cần xác minh với nguồn trước khi kết luận archive lỗi; cùng timestamp vẫn giữ thứ tự gốc. Backtest theo ngày ở đây chưa mô phỏng latency; [Phase 2.1](phase2_1.md) có mô hình độ trễ dùng giá trade tham chiếu. Vẫn chưa có bid/ask lịch sử, order-book depth, partial fill, latency đo thật, funding, thanh lý, giá mark, quy tắc phí VIP/BNB, quy tắc lệnh, hoặc kiểm định thống kê chống multiple testing. `selections.json` là **khảo sát tham số**, không phải khuyến nghị giao dịch. Cần kiểm tra độ ổn định qua nhiều fold và holdout cuối trước khi kết luận có edge.

## 6. Kiểm tra mã trên máy phát triển

```powershell
python -m unittest tests.test_phase2 -v
```

Các bài kiểm tra dùng HTTP giả lập trong bộ nhớ, nên chạy được ngay cả khi mạng bị chặn. Chúng kiểm tra checksum, cache, resume, thứ tự trade, ID thiếu/trùng, hai định nghĩa D, vị thế cuối, drawdown và output walk-forward. Chúng **không thay thế** thử tải archive thật và đối chiếu schema nếu Binance đổi định dạng.
