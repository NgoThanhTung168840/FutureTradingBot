# Phase 2.2 — Market Opportunity và Parameter Persistence

Ngày 04/12/2026. Đây là nghiên cứu backtest trên **trade tape**, chưa chứng minh Trading Edge và không phải kết quả giao dịch có thể thực thi. Kết quả Phase 2 và [Phase 2.1](phase2_1_verification.md) được giữ nguyên.

## Phạm vi và nguyên tắc thời gian

- Training: 01–21/10/2026 UTC; Development: 22/10–04/11/2026 UTC. SOLUSDT, DOGEUSDT, AVAXUSDT, toàn bộ `aggTrades` trong 105 archive ngày đã được tải, xác minh checksum và audit. 17.998.454 hàng normalized; không thiếu archive. 105/105 ngày có cảnh báo ID gap; audit không xác định được các ID đó là trade thiếu hay cách Binance cấp ID. Untouched Holdout 19/11–02/12 không được đọc.
- Decision delay 1 phút; phiên 30 hoặc 60 phút; D=10,20,30,50,75,100,150,200 bps; round-trip cost proxy 10/13/20 bps; execution latency proxy 0/1000 ms. Full resolution, không sampling.
- Cửa sổ thiếu event đầu/cuối hoặc gap nội bộ >5 phút bị loại và gắn `data_incomplete`; không được tính là phiên lợi nhuận 0. Phiên vượt ranh giới UTC ngày bị loại. Mọi ngày được đọc một lần cho opportunity grid.
- Giá khớp là giá trade đầu tại/sau mốc tín hiệu cộng latency; không có BBO, depth, market impact, funding, liquidation, thực đo hệ thống hay partial fill. Return phiên quy đổi theo notional ban đầu, cộng tuyến tính để so chính sách cùng lịch, không phải equity curve của portfolio.

## Independent Review: sửa lỗi và hạn chế phương pháp

| Vấn đề | Phân loại | Xử lý |
|---|---|---|
| Unclosed không vào `summarize_ledger`, phiên sau có thể mở | Lỗi implementation | Ghi số unclosed, vô hiệu tổng return khi chưa đóng; khóa mọi quyết định còn lại. |
| Thiếu kiểm tra độ phủ optimization/validation/session | Lỗi implementation | Kiểm tra event đầu/cuối/gap; loại cửa sổ thiếu. |
| Optimization/validation bỏ execution latency | Lỗi implementation | Dùng latency grid giống phiên trading. |
| `min_validation_completed=1` và rank expectancy thô | Hạn chế phương pháp, default dễ gây hiểu sai | Phase 2.1 default nâng lên 3; Phase 2.2 dùng >=2 cùng cận dưới 1 SE và vùng D liền kề, ghi rõ đây chưa phải bảo đảm độ tin cậy. So sánh các kiểu rank ngoài mẫu. |
| Market extension chỉ dựa price range | Hạn chế phương pháp | Bổ sung tối thiểu 2 completed reversals, overshoot ratio và whipsaw trong dữ liệu trước biên phiên. Ngưỡng là giả thuyết, chưa được hiệu chỉnh ngoài mẫu. |
| Prior theo coin, `observed_range/4` | Hạn chế phương pháp | Bỏ hệ số cố định. Phase 2.2 học k theo low/mid/high volatility regime chỉ từ Training; không coi đây là bằng chứng k dự báo được. |

Kiểm thử gồm expected results theo giao dịch từ Phase 2.1 và unit test Phase 2.2 cho coverage, khóa unclosed, calibration, phân phối mẫu, bảng coin/D và ranking. Xem [hướng dẫn chạy](../guides/phase2_2_run.md).

## Sample size, 2–3 giờ Training

Mỗi coin có 462 cửa sổ 120 phút và 441 cửa sổ 180 phút, ra quyết định mỗi giờ. Bảng sau dùng 13 bps cost và 1000 ms execution latency.

| Coin | D | Median completed 120m | Tỷ lệ ≥30, 120m | Median completed 180m | Tỷ lệ ≥30, 180m |
|---|---:|---:|---:|---:|---:|
| SOL | 20 | 10 | 9,5% | 17 | 23,1% |
| SOL | 50 | 1 | 0% | 2 | 0% |
| SOL | 100 | 0 | 0% | 0 | 0% |
| DOGE | 20 | 11 | 14,7% | 18 | 29,3% |
| DOGE | 50 | 1 | 0,2% | 2 | 0,7% |
| DOGE | 100 | 0 | 0% | 0 | 0% |
| AVAX | 20 | 20 | 30,3% | 32 | 54,2% |
| AVAX | 50 | 3 | 0,4% | 5 | 1,4% |
| AVAX | 100 | 0 | 0% | 0 | 0% |

Đây là phân phối số mẫu, **không** phải bằng chứng các giao dịch ở D nhỏ sinh lời. Chi tiết p10/p90 và tỷ lệ ≥2/≥3 ở [`sample_size/summary.json`](../../results/phase2_2/sample_size/summary.json). Ngưỡng 2 cộng 1 SE chỉ là gate thử nghiệm để có thể so ngoài mẫu; vì trade phụ thuộc nhau, SE đơn giản có thể quá lạc quan.

## Market Opportunity Frequency

Oracle lấy D có net return cao nhất **sau khi phiên kết thúc** trong 8 D, nên chỉ cho thấy trần cơ hội trong grid đã thử. `Vùng D ổn định` ở đây là ít nhất hai D liền kề cùng net positive và mỗi D có ≥3 completed reversals; đây là mô tả hindsight, không phải tín hiệu ra quyết định.

| Coin | Phiên | Training: oracle có D lời | Development: oracle có D lời | Development: vùng D ổn định | Top 5% phiên lời chiếm tỷ trọng* |
|---|---:|---:|---:|---:|---:|
| SOL | 30m | 22,1% | 24,4% | 0,46% | 23,6% |
| SOL | 60m | 30,0% | 32,4% | 0,31% | 23,2% |
| DOGE | 30m | 22,2% | 23,7% | 0% | 24,4% |
| DOGE | 60m | 29,2% | 28,3% | 0,31% | 23,8% |
| AVAX | 30m | 32,5% | 30,7% | 0,76% | 26,8% |
| AVAX | 60m | 40,0% | 41,4% | 1,87% | 24,7% |

Cost=13 bps và execution latency=1000 ms ở bảng trên. *Tỷ trọng trong tổng net return dương của các phiên oracle có lời, không phải tỷ trọng lợi nhuận của chiến lược triển khai. Kết quả mỗi coin, D, phiên, cost và latency có trong [`coin_d_summary.csv` Training](../../results/phase2_2/training/coin_d_summary.csv) và [`Development`](../../results/phase2_2/development/coin_d_summary.csv); tất cả metric theo từng phiên/D trong các `session_grid.csv.gz` tương ứng. [`summary.json` Development](../../results/phase2_2/development/summary.json) có phân bố theo giờ UTC, tổng số cửa sổ và oracle sensitivity.

Tỷ lệ oracle có D lời ở Development khi giữ latency=1000 ms:

| Coin | 30m: cost 10 / 13 / 20 | 60m: cost 10 / 13 / 20 |
|---|---|---|
| SOL | 30,3% / 24,4% / 17,8% | 40,2% / 32,4% / 21,5% |
| DOGE | 28,9% / 23,7% / 14,2% | 33,0% / 28,3% / 20,6% |
| AVAX | 35,8% / 30,7% / 20,5% | 45,2% / 41,4% / 29,0% |

Development có 6 cửa sổ `data_incomplete` do gap event chung cả ba coin ngày 27/10 (mỗi coin một phiên 30m và một phiên 60m), đã loại khỏi mẫu số. Training không có cửa sổ bị loại theo quy tắc gap 5 phút. Tỷ lệ oracle có D lời khác tỷ lệ kiếm tiền ngoài mẫu của một D được chọn trước phiên; vùng D ổn định hiếm hơn nhiều. Chưa có phân rã đóng góp ở mức từng giao dịch trên toàn grid; chỉ đo concentration theo phiên.

## Parameter Persistence ngoài mẫu

Fixed D được chọn theo cận dưới `mean daily return − 1 SE` trên 21 ngày Training. K regime-specific được chọn cùng tiêu chí trong ba nhóm range thấp/trung/cao, với lưới k=0,1–0,5, rồi `D = grid point gần k × observed 120m range`. Rolling D chỉ dùng optimization 120 phút, validation 60 phút trước quyết định; cần hai D liền kề có ≥2 completed reversals và net expectancy LCB 1 SE >0 ở optimization; D giữa vùng cũng phải có ≥2 completed và LCB >0 ở validation. Không dùng kết quả phiên sau để chọn coin hoặc D. Đây là quy tắc nghiên cứu đơn giản, **chưa được chứng minh đáng tin cậy với mẫu nhỏ**.

Training đã chọn Fixed D 30m/60m: SOL 100/200, DOGE 200/150, AVAX 200/200 bps. Mọi cận dưới daily return của Fixed D và mọi k được chọn đều **âm** trên Training. K tốt nhất ở cả ba regime và cả sáu cấu hình đều là biên trên lưới 0,5; đây là dấu hiệu mô hình muốn D lớn hơn để giảm giao dịch/chi phí, không phải bằng chứng scaling theo volatility hiệu quả. Chi tiết ở [`training_parameters.json`](../../results/phase2_2/persistence/training_parameters.json).

Development, cost 13 bps, execution latency 1000 ms. `Tổng` là tổng bps của các phiên cùng notional, không ghép lãi, không có coin allocation; mỗi coin/phiên là một stream riêng:

| Coin | Phiên | Fixed: số phiên / tổng bps | Rolling: số ứng viên | Volatility-scaled: số phiên / tổng bps |
|---|---:|---:|---:|---:|
| SOL | 30m | 293 / −566,0 | 0/293 | 293 / −2.683,4 |
| SOL | 60m | 279 / −291,2 | 0/279 | 279 / −5.570,5 |
| DOGE | 30m | 293 / −100,4 | 0/293 | 293 / −2.897,6 |
| DOGE | 60m | 279 / −365,4 | 0/279 | 279 / −6.084,9 |
| AVAX | 30m | 293 / −309,6 | 0/293 | 293 / −1.512,7 |
| AVAX | 60m | 279 / −483,0 | 0/279 | 279 / −4.562,0 |

Mỗi stream có một ngày/cửa sổ thiếu dữ liệu được đánh dấu `data_incomplete`; 30m có 294 quyết định và 60m có 280 quyết định/coin. Rolling có **No-candidate Rate 100%** trên 3 coin Development, do đó không thể ước lượng profitable-session rate, drawdown hay parameter stability của những lệnh chưa tồn tại; không ghi return 0 như bằng chứng chiến lược hòa vốn. Fixed có parameter persistence 100% theo định nghĩa; volatility-scaled giữ cùng D ở hai quyết định liên tiếp khoảng 43–46%, nhưng thay đổi D không mang lợi nhuận ngoài mẫu. Profitable session rate của Fixed chỉ 0–1,4% theo stream; volatility-scaled 6,1–14,7%, song tổng lỗ lớn hơn.

Độ nhạy cost/latency vẫn âm ở mọi cấu hình. Gộp ba coin theo từng độ dài phiên chỉ để tóm tắt, tại latency 1000 ms: Fixed 30m tổng −880/−976/−1.199 bps ở cost 10/13/20; Fixed 60m −1.017/−1.140/−1.425 bps. Volatility-scaled 30m −5.403/−7.094/−11.039 bps; 60m −12.757/−16.217/−24.292 bps. Ở cost 13, độ trễ 0 ms cũng âm (Fixed 30m −1.054, 60m −1.350; scaled 30m −7.972, 60m −17.247 bps). Độ trễ proxy đôi lúc cải thiện số liệu do thay đổi giá fill, không thể coi là lợi ích của latency. Chi tiết return, drawdown, selected D theo từng quyết định trong [`development_ledger.json`](../../results/phase2_2/persistence/development_ledger.json) và [`summary.json`](../../results/phase2_2/persistence/summary.json).

Xếp hạng coin bằng validation expectancy thô, cận dưới có xét sample và kết quả phiên validation/độ rộng vùng D được triển khai để so sánh cùng thời điểm. Nhưng **cả ba đều không có ứng viên** sau gate Rolling, nên ranking comparison trên Development là bất khả định, không phải ba phương pháp tương đương. Không hạ gate để làm xuất hiện ứng viên sau khi đã thấy Development.

## Benchmark tài nguyên

Pilot một ngày SOL 01/10: 72 cửa sổ quyết định, 3.360 hàng D × cost × latency; 17,38 giây wall, 16,77 giây CPU, RAM đỉnh 29.601.792 byte. Đây là benchmark trên máy local, không suy ra hiệu suất khi mở rộng 19 coin. Toàn bộ Training/Development sẽ có wall/CPU/RAM riêng trong summary JSON.

| Lượt | Cửa sổ quyết định | Hàng grid | Wall | CPU | RAM đỉnh |
|---|---:|---:|---:|---:|---:|
| Training 3 coin × 21 ngày | 4.536 | 211.680 | 982,5 s | 933,1 s | 193,6 MB |
| Development 3 coin × 14 ngày | 3.024 | 140.832 | 646,3 s | 612,1 s | 143,0 MB |
| Persistence fit Training + chấm Development | 5.166 policy rows | — | 227,9 s | 220,6 s | 255,5 MB |

Hai lượt đầy đủ có lúc chạy đồng thời với nghiên cứu sample size, nên wall time phản ánh tranh chấp CPU/IO trên máy local, không phải benchmark cô lập. Full resolution được giữ nguyên. Chưa benchmark 19 coin × toàn bộ pilot; mở rộng cần dự toán từ đo thực tế và kiểm tra dung lượng đĩa.

## Go/No-Go và blocker

**No-Go** cho production Trading Bot, Market Scanner Bot và Telegram, và **chưa mở Untouched Holdout**. Oracle cho thấy một số phiên có D sinh lời khi nhìn lại, nhưng vùng D ổn định hiếm; mọi Fixed/volatility stream đã chọn từ Training đều lỗ ngoài mẫu, còn Rolling không có ứng viên. Không đủ bằng chứng để khóa một chính sách có kỳ vọng dương.

Các blocker trước khi cân nhắc một pilot mới:

1. Chỉ 3/19 coin; chưa kiểm tra tính đại diện của universe và selection bias. Dữ liệu 35 ngày chưa đủ để kết luận dài hạn. Mở rộng 19 coin cần dự toán lưu trữ/CPU từ benchmark này và khóa trước tiêu chí nghiên cứu.
2. AggTrade tape không cung cấp spread/depth/queue/market impact; cost và execution latency là proxy, chưa xác minh fills thực tế. ID gap và khoảng trống chung ngày 27/10 cần đối chiếu nguồn dữ liệu/incident.
3. LCB một SE với 2–3 reversal không cho bảo đảm thống kê; trade và các cửa sổ chồng lấn phụ thuộc nhau. Gate Rolling 100% no candidate khiến so ranking và persistence của chính sách này chưa kiểm chứng được.
4. Regime theo observed range và k tốt nhất ở biên lưới không chứng minh mô hình volatility-scaled; market extension thresholds mới chỉ được unit test và chưa có nghiên cứu ngoài mẫu riêng. Chưa có phân rã profit concentration theo từng trade trên toàn grid.
5. Phiên/cost/latency được đo từng stream, không mô phỏng quản lý vốn đa coin, xung đột vị thế, funding, liquidation, hay dừng theo portfolio drawdown. Oracle và các phiên 30/60 phút chồng lấn không thể cộng thành portfolio return.

Giai đoạn tiếp theo, nếu tiếp tục nghiên cứu: xác minh dữ liệu/market microstructure, định nghĩa tiêu chí candidate reliability dựa trên block bootstrap theo ngày và một tập Development mới được khóa trước, thử thêm coin theo từng đợt tài nguyên, rồi chỉ mở Holdout **sau khi** quy tắc chọn, dừng, gia hạn, chi phí và Go/No-Go được khóa độc lập. Không điều chỉnh quy tắc hiện tại dựa trên Development để tìm kết quả dương.
