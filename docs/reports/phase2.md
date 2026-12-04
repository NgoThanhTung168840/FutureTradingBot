# Phase 2: báo cáo thu thập dữ liệu và mức sẵn sàng nghiên cứu

Ngày 04/12/2026. **Trạng thái: pipeline đã chạy với dữ liệu Binance thật cho khảo sát hai ngày trên 19 coin; pilot 14 ngày chưa chạy.** Kết quả bên dưới là trade-tape reference PnL, chưa phải backtest giá khớp khả thi. Các tệp tổng hợp ở `results/synthetic_phase1/` thuộc nghiên cứu trước và không được sử dụng làm kết quả Phase 2.

## 1. Kiểm tra truy cập dữ liệu

Terminal sandbox của Codex từng báo `urllib.error.URLError: [Errno 11001] getaddrinfo failed`. Chạy ngoài sandbox trên cùng máy đã phân giải DNS và nhận HTTPS 200; tải archive công khai thành công. Đây là giới hạn mạng của môi trường sandbox, không phải bằng chứng lỗi DNS của Windows. Bộ test HTTP giả lập vẫn được giữ để kiểm tra hành vi retry/cache mà không cần mạng.

Nguồn chính thức [Binance Public Data](https://github.com/binance/binance-public-data/blob/master/README.md) mô tả archive daily/monthly cho USD-M futures `trades` và `aggTrades`, cột dữ liệu, tệp `.CHECKSUM` đi kèm, và khả năng archive được cập nhật sau này. Tài liệu tải chính thức mô tả loại `um` và phạm vi bắt đầu từ năm 2020 nói chung; **ngày bắt đầu và tính liên tục của từng symbol phải được kiểm tra bằng tệp thật**. [Binance downloader README](https://github.com/binance/binance-public-data/blob/master/python/README.md). Một số issue trong chính repo nguồn cho thấy ngày bị thiếu hoặc ID lặp có thể xảy ra, nên checksum hợp lệ không đủ thay thế audit nội dung. [Ví dụ issue archive thiếu](https://github.com/binance/binance-public-data/issues/525), [ví dụ issue ID lặp](https://github.com/binance/binance-public-data/issues/529).

## 2. Sản phẩm đã tạo

| Thành phần | File | Đã kiểm tra ở đây | Giới hạn |
|---|---|---|---|
| Universe, download, checksum, resume, normalize, manifest | [collect.py](../../src/bottrading/collect.py) | HTTP giả lập và 38 archive thật, SHA-256, trade ID/timestamp | Chưa chạy 14 ngày |
| Audit completeness/biên ngày | [audit.py](../../src/bottrading/audit.py) | 38 partition đã kiểm tra | Khoảng trống ID cần đối chiếu nguồn |
| Backtest trade tape và rolling window | [backtest.py](../../src/bottrading/backtest.py) | Hai chế độ D, 1.140 tổ hợp | Chưa có bid/ask, order book, funding, fill thực |
| Danh sách pilot định trước | [pilot_symbols.json](../../config/pilot_symbols.json) | 18 altcoin + 2 benchmark, PEPEUSDT bị loại theo universe hiện tại | Lịch sử niêm yết chưa xác minh |
| Hướng dẫn chạy | [running.md](../guides/running.md) | Câu lệnh Windows/Linux và output schema | Cần mạng và dung lượng đủ |
| Kiểm tra hồi quy | [test_phase2.py](../../tests/test_phase2.py) | 6 bài kiểm tra chạy được không cần mạng | Không mô phỏng toàn bộ hành vi Binance |

Mặc định chuẩn hóa theo **partition từng symbol/ngày** thành CSV.GZ bằng thư viện chuẩn. Có lựa chọn Parquet với `pyarrow` trên máy ngoài sandbox. Quá trình normalize và backtest đọc streaming từng partition, không nạp toàn bộ market vào RAM. Raw ZIP giữ nguyên để kiểm toán. `manifest.jsonl` ghi mỗi lần chạy; bản ghi mới nhất của symbol/ngày được audit dùng. SHA-256 kiểm tra theo `.CHECKSUM` đúng tên file, và cache bản chuẩn hóa được gắn hash raw archive. Tệp ngày bị 404 sẽ hiện `missing`, không bị silently skip. Người dùng cần xem `audit` trước khi coi chuỗi 7–14 ngày là liên tục.

## 3. Pilot, phương pháp và giới hạn chọn mẫu

Chọn trước 18 altcoin: BNB, SOL, XRP, ADA, DOGE, LINK, AVAX, LTC, BCH, TRX, DOT, NEAR, SUI, APT, ARB, OP, PEPE, WIF; BTC/ETH là benchmark. Đây là **danh sách đề xuất có chủ đích**, không phải xác nhận chúng đều còn `TRADING` hoặc archive đủ 14 ngày. Chương trình lọc universe hiện tại bằng `contractType=PERPETUAL`, `quoteAsset=USDT`, `status=TRADING`; không tự thay coin bị loại bằng coin vừa tăng mạnh. Khoảng đề xuất là **17–30/11/2026 UTC**, cố định trước khi xem PnL. Tại thời điểm chạy bên ngoài sandbox, `plan.json`, `manifest` và `audit` sẽ cho biết universe và dữ liệu khả dụng. Universe hiện tại không chứng minh membership lịch sử; kiểm định trên nhiều năm cần danh sách niêm yết/hủy niêm yết point-in-time.

Data `trades` có event order theo nguồn, giá, lượng, thời gian và ID; `aggTrades` gộp nhiều khớp lệnh. Chúng đủ để nghiên cứu DC/Overshoot **trên trade tape**. Chúng không chứa lịch sử BBO đồng bộ để biết spread và giá khớp stop-market. Vì vậy mọi PnL hiện được gọi **trade-tape reference PnL**, chưa phải execution backtest. Kline 1m không đủ vì baseline có thể đảo nhiều lần trong một nến. Lịch sử funding và quote cần nguồn, timestamp và phép đối soát riêng trước khi tính vào kết quả cuối.

## 4. Chi phí và hai biến thể D

Mặc định dùng **5 bps taker vào + 5 bps taker ra = 10 bps trọn vòng**; spread/slippage được khai báo riêng và mặc định 0 vì chưa có quote/độ sâu thật. Đây là giả định nghiên cứu người dùng yêu cầu, **không phải biểu phí đã xác minh cho tài khoản cụ thể**. Tài liệu Binance minh họa Regular User USDⓈ-M taker `0,05%` và nhấn mạnh phí thực tế thay đổi theo VIP, maker/taker, ưu đãi BNB và thời điểm; cần đối chiếu bảng phí tài khoản trước kết luận kinh tế. [Binance Futures Fee Structure](https://www.binance.com/en/support/faq/detail/360033544231). Funding là khoản riêng, có lịch và hướng thu/trả riêng, hiện chưa tính. [Binance Futures fees](https://www.binance.com/en/support/faq/detail/98488a516eb84e3eb34605683dffd554).

Backtest xuất dải tổng chi phí **0, 5, 10, 13, 15, 20, 30 bps**; mức 0 là benchmark toán học, không phải khả thi giao dịch. Nếu chưa có bid/ask, spread và slippage là stress proxy. Nếu sau này gross PnL tính từ ask/bid, không trừ spread proxy lần nữa. Độ trễ chưa có mô hình fill riêng; không được tính một khoản “latency” trùng với slippage đã đo từ giá sau độ trễ.

`absolute`: `D` tuyệt đối cố định bằng giá đầu **cửa sổ** × bps grid; đây là bản đối chiếu baseline trước. `entry_pct`: `D_i = EntryPrice_i × d`, giữ cố định suốt từng vị thế, cập nhật ở vị thế kế tiếp. Không áp dụng nguyên xi benchmark overshoot Brownian với D tuyệt đối cho biến thể theo %; `OvershootRatio` của biến thể dùng trung bình `O_i/D_i` theo vị thế. Cả hai chạy trên **cùng dữ liệu và cùng chiều dài cửa sổ**. Đơn vị báo cáo PnL là quote currency trên 1 coin; expectancy chuẩn hóa bằng bps trên notional lúc vào. Không dùng đòn bẩy để tăng số liệu.

## 5. Bảng kết quả thực nghiệm

Đã chạy khảo sát **19 coin × 2 ngày** trên archive `aggTrades` 17–18/11/2026. `PEPEUSDT` không còn trong universe hiện hành nên bị loại theo bộ lọc đã định trước. Backtest dùng mỗi sự kiện thứ năm (`sample_every=5`), 1 ngày optimization + 1 ngày validation, `D = 10, 20, 50, 100, 200 bps`, hai mode, và tổng chi phí 0/10/13 bps. **Đây là thử nghiệm pipeline và độ nhạy sơ bộ, không thay thế pilot 14 ngày hoặc kết quả full resolution.**

Bảng đầy đủ **1.140 hàng** theo từng coin, D, giai đoạn, mode và chi phí ở [results.csv](../../results/pilot_2day_agg_sample5/results.csv); các chỉ số bổ sung ở [results.json](../../results/pilot_2day_agg_sample5/results.json). Bảng dưới là lát cắt cố định `entry_pct`, `D=50 bps`, chi phí 10 bps; `n` gồm vị thế cuối được đánh dấu theo giá cuối ngày. Số liệu là Net Expectancy bps/lệnh, không phải lợi nhuận tài khoản.

| Coin | Optimization bps | n | Validation bps | n |
|---|---:|---:|---:|---:|
| ADAUSDT | -18.58 | 71 | -17.69 | 48 |
| APTUSDT | -14.02 | 83 | -10.99 | 73 |
| ARBUSDT | -5.74 | 64 | -10.62 | 55 |
| AVAXUSDT | -10.46 | 67 | -8.13 | 54 |
| BCHUSDT | -9.29 | 45 | -12.17 | 38 |
| BNBUSDT | -8.51 | 20 | -1.79 | 16 |
| BTCUSDT | 2.50 | 25 | 3.88 | 20 |
| DOGEUSDT | -2.89 | 41 | -8.89 | 39 |
| DOTUSDT | -13.66 | 59 | -10.34 | 46 |
| ETHUSDT | -7.27 | 53 | -7.38 | 38 |
| LINKUSDT | -9.20 | 55 | -13.60 | 45 |
| LTCUSDT | -10.26 | 37 | -6.42 | 30 |
| NEARUSDT | -8.26 | 120 | -9.64 | 99 |
| OPUSDT | -6.98 | 87 | -12.09 | 69 |
| SOLUSDT | -6.50 | 61 | -7.11 | 44 |
| SUIUSDT | -7.74 | 67 | -12.98 | 55 |
| TRXUSDT | -35.84 | 7 | -38.84 | 5 |
| WIFUSDT | -15.01 | 64 | -15.85 | 49 |
| XRPUSDT | -17.11 | 59 | -6.08 | 45 |

Trong 190 tổ hợp validation tại chi phí 10 bps, 26 dương, 160 âm, 4 không có lệnh; **không tổ hợp dương nào có đủ 30 lệnh**. Theo quy tắc chọn trên optimization, cả 38 cặp coin/mode đều có `selected_d_bps=null` trong [selections.json](../../results/pilot_2day_agg_sample5/selections.json). 38 biểu đồ SVG ở [thư mục kết quả](../../results/pilot_2day_agg_sample5/); ví dụ [SOLUSDT entry_pct](../../results/pilot_2day_agg_sample5/SOLUSDT_entry_pct_validation.svg) và [BTCUSDT absolute](../../results/pilot_2day_agg_sample5/BTCUSDT_absolute_validation.svg). Biểu đồ mô tả validation ở chi phí lựa chọn 10 bps; không dùng validation để chọn D. Ngưỡng 30 lệnh không phải kiểm định thống kê.

## 6. Kiểm tra đã chạy và rủi ro còn lại

`python -m unittest tests.test_phase2 -v`: **6/6 qua**. Trong terminal sandbox, DNS Binance báo `getaddrinfo failed`; chạy ngoài sandbox trên cùng máy đã xác minh DNS và HTTPS 200. Đã lấy universe hiện hành, tải **38/38 archive**, xác nhận SHA-256 với `.CHECKSUM`, chuẩn hóa **10.413.484 bản ghi** và chạy backtest 1.140 tổ hợp. [Audit](../../data/audit.json) báo khoảng trống ID trên 38/38 partition `aggTrades`, nhưng không có archive thiếu, ID trùng hoặc timestamp đi lùi; cần xác minh nguồn trước khi coi dữ liệu liên tục tuyệt đối. Chưa chạy pilot 14 ngày, độ phân giải đầy đủ hoặc xác minh execution fill. `plan` có HEAD estimate dựa trên vài ZIP; ước lượng có thể sai lớn khi coin/ngày có hoạt động khác nhau.

Những giới hạn quan trọng trước quyết định tiếp tục dự án:

1. **Trade tape ≠ executable fill.** Stop-market có thể khớp sau ngưỡng; spread, depth, partial fill, latency chưa có. Kết quả PnL dương theo tape chỉ là bước sàng lọc.
2. **Chất lượng dữ liệu.** Checksum kiểm tra tính toàn vẹn file được phát hành, còn audit ID/timestamp kiểm tra tính liên tục tương đối. Thiếu quote và những ngày archive lỗi vẫn có thể làm lệch kết quả.
3. **Funding, mark price, thanh lý** chưa có; drawdown hiện theo trade price, không phải equity thực tế của tài khoản có ký quỹ.
4. **Rolling selection sơ bộ.** Chưa có block-bootstrap, điều chỉnh multiple testing toàn universe, holdout cuối hay kiểm định survivorship. Không dùng `selections.json` để giao dịch.
5. **Chi phí tính toán.** Quét lặp từng `D × mode × cost × fold × phase` đọc lại partition; bộ nhớ giữ thấp nhưng I/O/CPU có thể rất lớn trên 20 coin × 14 ngày. Pilot một vài coin/ngày trước để đo tài nguyên; chưa hứa thời gian hoàn thành trên VPS cụ thể.
6. **Biên cửa sổ.** Mỗi optimization/validation window tự khởi tạo từ giá đầu và đóng giả định cuối; không mang vị thế qua biên. Đây là so sánh cùng độ dài phiên, nhưng có thể khác bot chạy liên tục và cần được nghiên cứu riêng sau pilot.

### Điều kiện ra quyết định sau khi chạy dữ liệu thật

Chỉ tiếp tục phát triển Market Scanner nếu có nhiều coin/giai đoạn có net expectancy ngoài mẫu dương dưới chi phí **ít nhất 10 bps phí taker trọn vòng cộng spread/slippage hợp lý**, vùng D lân cận ổn định, kết quả không phụ thuộc vài thắng lớn, drawdown chấp nhận được, và lợi thế không biến mất khi chuyển sang giá khớp khả thi. Nếu chỉ dương ở 0–5 bps hoặc chỉ trên optimization, kết luận baseline chưa đủ edge cho cấu hình taker đã giả định; không mở rộng số tham số để cứu kết quả trong cùng tập dữ liệu.
