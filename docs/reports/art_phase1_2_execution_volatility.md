# ART Phase 1.2 — Execution Model Verification & Volatility Diagnostics

Nghiên cứu chẩn đoán trên quy tắc ART đã khóa. Không mở rộng grid E/D, không triển khai V3 và không dùng kết quả này để chọn latency có PnL tốt nhất. Phase 1 và 1.1 được giữ nguyên. Checkpoint replay mới có run fingerprint từ cửa sổ, grid, source, manifest và API metadata; checkpoint cũ thiếu fingerprint bị từ chối khi resume. File diagnostic từng symbol cũng lưu fingerprint để chặn tái sử dụng với code/dữ liệu khác.

## Trạng thái dữ liệu EVAA

Archive UTC 04/12/2026 của EVAAUSDT và checksum vẫn trả HTTP 404 ở lần kiểm tra 04/12/2026 20:36 UTC. Sáu archive trước đó (28/11–03/12) đã được kiểm checksum và audit; 96.463.495 aggTrades. Không dùng hàng chục nghìn request API, không tạo PnL EVAA và không thay cửa sổ `[2026-11-28T17:00Z, 2026-12-04T17:00Z)`. ATR EVAA bên dưới chỉ dùng đoạn đã thu thập, không được coi là kết quả cửa sổ đầy đủ.

## Execution model

Baseline strict: signal tại aggTrade, target = signal timestamp + latency; giá tham chiếu là aggTrade đầu tiên tại/sau target nếu chờ không quá 10 giây. Quá hạn thì cả nhánh bị đánh dấu timeout, không xóa lệnh/vị thế và không gán PnL bằng 0. Sensitivity `next_trade` dùng giá aggTrade đầu tiên kể cả quá 10 giây; đây là **delayed trade-price proxy, không phải market-order fill**. Hai nhánh có cùng tín hiệu trước khi thời gian fill làm thay đổi trạng thái về sau.

Không có trade trên tape trong 10 giây chỉ chứng minh thiếu giá giao dịch quan sát được; không chứng minh order book không có thanh khoản. Execution latency là độ trễ giả định trước khi tìm giá. Data gap là thiếu event trong dữ liệu và phải được kiểm bằng ID/timestamp/coverage riêng; Phase 1.1 ghi 0 aggregate ID gap trong cửa sổ AIA/FIGHT nên các khoảng chờ này không tự động là lỗi dữ liệu. Entry timeout xảy ra khi đang FLAT; exit timeout xảy ra khi còn vị thế và có rủi ro giá tiếp tục chạy. Các nguyên nhân này không thể gộp làm một.

### Latency sensitivity cố định: V2, D=100 bps, E=200 bps, cost=13 bps

Wait/price delta, break-even cost và Return/DD thuộc nhánh delayed; ở nhánh strict hoàn tất hai mô hình có cùng kết quả. Return/DD = net bps ban đầu / max drawdown bps ban đầu, không phải Sharpe hoặc return trên vốn cấp phát.

| Symbol | Latency ms | Strict | Strict net bps | Delayed net bps | Delayed trades | Wait p50/p90/p99/max ms | Price Δ median / p90 abs bps | >10s fills | Max pending exit MFE | Break-even cost bps | Return/DD |
|---|---:|---|---:|---:|---:|---|---|---:|---:|---:|---:|
| AIAUSDT | 0 | complete | -9,119.29 | -9,119.29 | 344 | 0/0/0/0 | 0.00 / 0.00 | 0 | 0.001450 | -29.74 | -0.98 |
| AIAUSDT | 100 | complete | -262.42 | -262.42 | 250 | 42/455/2,827/9,795 | 0.00 / 83.55 | 0 | 0.005570 | 11.30 | -0.22 |
| AIAUSDT | 250 | complete | -1,113.21 | -1,113.21 | 231 | 64/548/2,840/9,645 | 0.00 / 97.23 | 0 | 0.002820 | 5.20 | -0.63 |
| AIAUSDT | 500 | complete | 280.98 | 280.98 | 218 | 69/542/3,560/9,395 | 0.00 / 108.64 | 0 | 0.003010 | 15.09 | 0.33 |
| AIAUSDT | 1000 | complete | -33.41 | -33.41 | 203 | 96/649/3,060/8,895 | 0.00 / 103.12 | 0 | 0.006140 | 12.74 | -0.02 |
| AIAUSDT | 2000 | complete | 2,519.97 | 2,519.97 | 186 | 115/711/4,966/7,895 | -0.80 / 99.70 | 0 | 0.005900 | 34.85 | 2.81 |
| FIGHTUSDT | 0 | complete | -2,169,027.25 | -2,169,027.25 | 6,472 | 0/0/0/0 | 0.00 / 0.00 | 0 | 0.001823 | -48.42 | -1.00 |
| FIGHTUSDT | 100 | timeout | — | -295,384.79 | 4,497 | 11/70/254/39,194 | 0.00 / 42.84 | 1 | 0.001843 | 1.31 | -0.98 |
| FIGHTUSDT | 250 | timeout | — | -325,204.26 | 4,412 | 13/79/276/39,044 | 0.00 / 48.77 | 2 | 0.001870 | -0.06 | -0.99 |
| FIGHTUSDT | 500 | timeout | — | -316,884.26 | 4,283 | 14/80/268/38,794 | 0.00 / 56.97 | 2 | 0.001869 | -0.05 | -0.99 |
| FIGHTUSDT | 1000 | timeout | — | -387,181.17 | 4,114 | 15/85/309/38,294 | 0.00 / 68.37 | 1 | 0.002163 | -3.52 | -0.99 |
| FIGHTUSDT | 2000 | timeout | — | -376,397.72 | 3,836 | 18/100/370/37,294 | 0.00 / 88.45 | 1 | 0.001871 | -4.07 | -0.99 |

Price delta trong JSON là `(trade_price/signal_price − 1) × 10.000`, có dấu theo hướng giá, chưa quy đổi thành adverse slippage theo phía lệnh. MFE pending exit trong bảng là gross favorable PnL lớn nhất so với **giá entry** tại signal exit và các trade event trong lúc pending, đo bằng đơn vị giá của một coin; ở latency 0 nó chính là giá trị tại signal, không phải phần tăng thêm sau signal. Mỗi timeout JSON lưu signal/target/first-trade timestamp, giá, side, entry, gross MTM trước timeout và MFE quan sát được trong lúc pending exit trước ngưỡng timeout. Đây không phải order-book liquidity test.

### Timeout và trade ledger

| Symbol | Latency | Timeout | Signal ms/price | Target ms | Last observed ms/price | First late trade ms/price | Wait ms | Price delta bps | Position side | Gross MTM before timeout | Pending exit MFE |
|---|---:|---|---|---:|---|---|---:|---:|---:|---:|---:|
| FIGHTUSDT | 100 | exit | 1795919115962 / 0.002936 | 1795919116062 | 1795919115962 / 0.002935 | 1795919155256 / 0.002936 | 39194 | 0.00 | 1 | -0.000024 | 0.000000 |
| FIGHTUSDT | 250 | entry | 1795917780484 / 0.00296 | 1795917780734 | 1795917780684 / 0.002959 | 1795917791249 / 0.002961 | 10515 | 3.38 | 0 | 0.000000 | 0.000000 |
| FIGHTUSDT | 500 | entry | 1795917780484 / 0.00296 | 1795917780984 | 1795917780684 / 0.002959 | 1795917791249 / 0.002961 | 10265 | 3.38 | 0 | 0.000000 | 0.000000 |
| FIGHTUSDT | 1000 | exit | 1795919115962 / 0.002936 | 1795919116962 | 1795919115962 / 0.002935 | 1795919155256 / 0.002936 | 38294 | 0.00 | 1 | -0.000026 | 0.000000 |
| FIGHTUSDT | 2000 | exit | 1795919115962 / 0.002936 | 1795919117962 | 1795919115962 / 0.002935 | 1795919155256 / 0.002936 | 37294 | 0.00 | 1 | -0.000026 | 0.000000 |

Ledger CSV của cấu hình chính V2 D=100/E=200, latency 1000 ms được xuất riêng cho strict và delayed ở những nhánh hoàn tất. Ledger AIA V0 D=100, latency 1000 ms cũng được xuất vì đây là nhánh primary còn lại hoàn tất trong Phase 1.1. Ledger lưu entry/exit, tín hiệu, gross/cost/net, MFE và terminal flag. Với nhánh strict timeout, ledger dừng ở trạng thái *không định giá được*; không công bố PnL giả.
- [AIA V0 strict ledger](../../results/art_phase1_2/aiausdt_v0_d100_1000ms_ledger.csv), [AIA V2 strict ledger](../../results/art_phase1_2/aiausdt_v2_d100_e200_strict_ledger.csv), [AIA V2 delayed ledger](../../results/art_phase1_2/aiausdt_v2_d100_e200_next_trade_ledger.csv).
- [FIGHT V2 delayed ledger](../../results/art_phase1_2/fightusdt_v2_d100_e200_next_trade_ledger.csv); strict 1000 ms bị timeout nên không có ledger PnL hoàn chỉnh.

## Min notional, step size và vốn

Dùng bộ lọc exchangeInfo **hiện tại**, chưa chứng minh các bộ lọc này không đổi trong quá khứ. Số lượng cố định tối thiểu dưới đây đáp ứng min notional 5 USDT ngay cả tại giá thấp nhất quan sát được; đây là phép chặn dưới bảo thủ theo toàn cửa sổ, không phải quy tắc sizing giao dịch khả thi theo thông tin trước thời điểm entry. Cash proxy = quantity × (max observed price + max observed drawdown trên một đơn vị), không gồm maintenance margin, funding hay liquidation.

| Symbol | Market step | Min qty | Fixed qty proxy | Min notional at low | Max position notional | Drawdown cash proxy | Conservative cash proxy |
|---|---:|---:|---:|---:|---:|---:|---:|
| AIAUSDT | 1 | 1 | 184.0 | 5.03 | 12.27 | 11.28 | 23.56 |
| FIGHTUSDT | 1 | 1 | 1,734.0 | 5.00 | 51.83 | 1,140.28 | 1,192.11 |
| EVAAUSDT | 0.1 | 0.1 | — | — | — | — | — |

## ATR(30) từ nến một phút đã đóng

True Range của nến đã đóng = max(high−low, |high−close trước|, |low−close trước|). ATR là trung bình 30 TR liên tiếp, chia close nến hiện tại rồi đổi sang bps. Khoảng phút thiếu làm reset warm-up; không dùng nến đang mở. Directional change là đổi dấu giữa hai lần thay đổi giá khác 0 liên tiếp trên trade tape, chia số giờ quan sát. SOL/DOGE/AVAX dùng 17–18/11/2026, hai ngày kỹ thuật đã xem trong Phase 2.1 và nằm trước Untouched Holdout 19/11–02/12; AIA/FIGHT dùng cửa sổ đã khóa, EVAA dùng phần 28/11 17:00–04/12 00:00 UTC vì thiếu archive cuối. Khác giai đoạn, nên so sánh chỉ mô tả, không là phép kiểm tra nhân quả giữa coin.

| Symbol | Rows | ATR bars | ATR p10 | Median | p90 | p99 | Median D/ATR | Median E/ATR | Direction changes/hour |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SOLUSDT | 558,414 | 2,851 | 9.78 | 12.56 | 22.12 | 31.62 | 7.96 | 15.92 | 4,775.35 |
| DOGEUSDT | 236,297 | 2,851 | 8.05 | 10.84 | 18.62 | 28.47 | 9.23 | 18.46 | 1,712.02 |
| AVAXUSDT | 214,495 | 2,851 | 10.19 | 13.16 | 21.53 | 32.12 | 7.60 | 15.20 | 1,226.12 |
| AIAUSDT | 416,814 | 2,851 | 18.70 | 47.59 | 78.74 | 293.12 | 2.10 | 4.20 | 3,188.71 |
| EVAAUSDT* | 92,666,610 | 7,591 | 81.00 | 166.50 | 326.58 | 530.68 | 0.60 | 1.20 | 128,166.48 |
| FIGHTUSDT | 35,111,990 | 8,204 | 74.78 | 149.67 | 297.13 | 514.05 | 0.67 | 1.34 | 64,005.90 |

### Cùng E=2%, D=1%: turnover và whipsaw

| Symbol | Window | Trades/hour | Holding s | Gross expectancy bps/trade | Net expectancy bps/trade | Whipsaw completed |
|---|---|---:|---:|---:|---:|---:|
| SOLUSDT | 17–18/11, 48h | 0.19 | 4613.44 | 0.31 | -12.68 | 66.67% |
| DOGEUSDT | 17–18/11, 48h | 0.17 | 1815.35 | -39.47 | -52.46 | 87.50% |
| AVAXUSDT | 17–18/11, 48h | 0.23 | 3589.56 | -25.30 | -38.29 | 72.73% |
| AIAUSDT | 48h target | 7.17 | 108.62 | -28.72 | -41.72 | 71.51% |
| FIGHTUSDT | 144h target | 44.94 | 20.28 | -50.75 | -63.75 | 73.17% |
| EVAAUSDT | target incomplete | — | — | — | — | — |

ATR mô tả biên độ nến một phút; tần suất đảo chiều và mật độ event ảnh hưởng số lần chạm D/E ở mức microsecond–second. Vì vậy cùng D/E danh nghĩa có thể dẫn đến turnover khác nhau mạnh giữa coin. Đây là **diễn giải cơ chế phù hợp với dữ liệu**, chưa phải kiểm định rằng ATR dự báo turnover hay lợi nhuận. Chưa chọn hệ số ATR.

## Khả năng bổ sung microstructure

Đã tải mẫu [archive `bookDepth` AIAUSDT 03/12](https://data.binance.vision/?prefix=data%2Ffutures%2Fum%2Fdaily%2FbookDepth%2FAIAUSDT%2F), checksum SHA-256 khớp. File có 2.880 snapshot trong ngày, các cột `timestamp,percentage,depth,notional`, mức ±0,2% đến ±5%; không có best bid/ask, hàng đợi hay trạng thái book ở đúng từng signal. Đã kiểm tra đường dẫn archive daily `bookTicker` và `depth` cho AIA 03/12 nhưng không thấy file theo cấu trúc đó; điều này không chứng minh không có nguồn bên thứ ba. Archive fundingRate monthly của AIA 11/2026 có checksum, và Binance có [funding history REST](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data) cùng [market WebSocket streams](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Live-Subscribing-Unsubscribing-to-streams). Chưa thu thập funding hay BBO lịch sử đồng bộ cho toàn cửa sổ; không dùng order book hiện tại để dựng quá khứ. Nếu tiếp tục nghiên cứu, thu thập realtime `bookTicker`, depth diff/snapshot, aggTrade, funding/mark price và local receive timestamp cùng sequence/update ID, đồng bộ đồng hồ và kiểm tra gap trước khi mô phỏng market order.

## Kết luận

**Chưa đủ cơ sở nghiên cứu V3 hoặc đánh giá Trading Edge.** EVAA còn thiếu 17 giờ cuối UTC 04/12; market-order fill chưa được xác minh bằng BBO/depth đồng bộ; capital ledger, funding và margin chưa mô phỏng. AIA dương ở latency 500/2000 ms trong sensitivity nhưng cấu hình chính 1000 ms âm, và không được chọn lại latency sau khi xem kết quả. Strict timeout và delayed trade-price proxy phải được đọc song song, không chọn nhánh cho kết quả dương để ra quyết định. Kết quả ATR/turnover chỉ gợi ý cơ chế cần kiểm tra trước trên dữ liệu mới. Không mở Untouched Holdout, không triển khai production bot/Telegram/Risk Manager nâng cao.
