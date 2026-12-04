# Directional Change, Overshoot và Trading Edge

Ngày 04/12/2026. Nghiên cứu này giữ nguyên **baseline** của [tài liệu trước](./stop_reverse_research.md): một vị thế ròng, `Q` và `D` cố định, LONG có ngưỡng `H−D`, SHORT có ngưỡng `L+D`, đảo vị thế khi chạm ngưỡng, không TP cố định, không bộ lọc, không tăng khối lượng. Không có lệnh giao dịch thật hay tích hợp API đặt lệnh.

## 1. Kết luận quan trọng nhất

Trong mô hình Brownian không drift, liên tục và khớp đúng ngưỡng, overshoot `O` của mỗi chân directional change hoàn tất có phân phối mũ với trung bình `D`. Do đó `E[O]/D=1`, `P(O>D)=e⁻¹≈36,79%`, và PnL gộp kỳ vọng của vị thế là `Q(E[O]−D)=0`. Sau chi phí giao dịch dương, kỳ vọng ròng âm. Đây là **benchmark vô lợi thế**, không phải một thuộc tính đã được xác nhận cho Crypto Futures.

Monte Carlo random walk Gaussian rời rạc tái hiện xu hướng hội tụ về các giá trị đó khi bước giá nhỏ so với `D`. Các bước thô tạo sai lệch đáng kể trong overshoot và xác suất thắng. Một mẫu random walk đơn lẻ có thể có Overshoot Ratio >1 hoặc PnL gộp dương; điều đó không chứng minh edge.

**Chưa có kết quả từ dữ liệu Crypto Futures thực tế.** Nguồn dữ liệu công khai đã được xác minh về loại dữ liệu và cấu trúc, nhưng môi trường chạy hiện tại không phân giải được tên miền nguồn tải, nên không thể tải hay xác minh một tệp thị trường cụ thể. Không có căn cứ hiện tại để khẳng định chiến lược có edge. Các biểu đồ ở cuối tài liệu là **dữ liệu tổng hợp**, không được đọc như kết quả BTC/ETH.

## 2. Mô hình toán học và điều kiện áp dụng

Xét một chân theo chiều đã xác nhận tại sự kiện directional change. Giá khớp vào lý tưởng là `E`, cực trị sau vào là `H` (LONG) hoặc `L` (SHORT). Overshoot sau khi mở là `O=H−E` cho LONG hoặc `O=E−L` cho SHORT. Khi giá quay ngược `D`, thoát lý tưởng ở `H−D` hoặc `L+D`. Với `Q` đơn vị tài sản, chi phí trọn vòng quy đổi theo giá mỗi đơn vị là `C`:

`PnL = Q(O−D−C) + F`, trong đó `F` là funding ròng thực nhận bằng tiền.

Nếu `C` không cố định, `E[PnL]=Q(E[O]−D−E[C])+E[F]`. Khi `F=0`, kỳ vọng dương khi và chỉ khi `E[O]>D+E[C]`. Định nghĩa `OvershootRatio=E[O]/D`, với `D>0` cố định, thì mốc hòa vốn lý tưởng là `OvershootRatio=1+E[C]/D`. Đây là **mốc kỳ vọng PnL**, không phải điều kiện mọi vị thế đều thắng. Nếu `D`, `Q` thay đổi theo sự kiện, hoặc giá khớp không bằng ngưỡng, không thể thay chúng bằng trung bình tùy ý trong công thức; phải tính `E[Q_i(O_i−D_i−C_i)]` và sai số thực thi theo từng vị thế.

Các công thức trên chỉ đúng nếu (1) `O` được đo từ **giá vào thực tế/giả định**, (2) điểm thoát cách cực trị đúng `D`, (3) một vị thế từ vào đến thoát được tính trọn, (4) không có gap hoặc sai lệch khớp ngoài `C`, (5) xử lý vị thế đầu và cuối nhất quán. Với dữ liệu rời rạc, gọi `ε_i` là sai lệch bất lợi của PnL theo giá so với `O−D`, thì `PnL_i=Q(O_i−D−ε_i−C_i)+F_i`; `ε_i` có thể khác 0 và có thể rất lớn khi gap. Không nên gọi `O_i−D` là PnL thực thi nếu đã dùng giá khớp quan sát khác ngưỡng.

**Hòa vốn trước phí** cần được giữ riêng trong thống kê. Đặt `p+=P(G>0)`, `p−=P(G<0)`, `p0=P(G=0)`, `W=E[G|G>0]`, `L=−E[G|G<0]`. Khi đó `p++p−+p0=1` và `EV_gross=p+W−p−L`. Nếu chi phí `K_i` bằng tiền, `EV_net=p+W−p−L−E[K]+E[F]`. Không được viết `p−=1−p+` nếu `p0>0`. Với Brownian liên tục, `O` liên tục nên `p0=0`; với tick rời rạc hoặc giá bị làm tròn, các vị thế có `O=D` hay PnL gộp bằng 0 có thể có khối lượng xác suất dương.

### Quy ước giá và chi phí để không tính trùng

Chọn **một** trong hai kế toán sau:

1. **Giá tham chiếu** (trade price hoặc mid): `G=q(P_exit−P_entry)`. Trừ phí, nửa spread ở lúc vào và lúc ra, slippage bổ sung so với bid/ask hoặc so với giả định fill đã chọn, và tác động thị trường. Nếu trade price là giá giao dịch bên mua/bán hỗn hợp, nó không phải mid đáng tin cậy; kết quả chỉ là gross theo trade tape.
2. **Giá khớp khả thi**: LONG mở ở ask và đóng ở bid; SHORT mở ở bid và đóng ở ask, có xét độ sâu sổ lệnh và latency. Khi đó spread đã nằm trong `X−E`; **không trừ thêm spread proxy**. Chỉ trừ phí, tác động/slippage chưa phản ánh trong giá khớp, và funding.

Funding là dòng tiền tại các thời điểm tài khoản còn giữ vị thế; có thể là khoản nhận hoặc trả. Không cộng funding như chi phí trọn vòng cố định khi thời gian giữ khác nhau. Mã phân tích hiện tại tính gross bằng **giá giao dịch tham chiếu**, cộng phí/slippage/spread theo tham số giả định, **chưa mô phỏng order book hoặc funding**. Các trường bid/ask trong CSV chỉ được kiểm tra tính hợp lệ, chưa dùng để giả lập fill; cung cấp bid/ask mà không sửa mô hình fill không biến kết quả thành backtest thực thi.

## 3. Benchmark Brownian liên tục

Gọi `X_t=σW_t` là Brownian một chiều không drift, `σ>0`, xét sau một directional change lý tưởng ở mức 0. Quá trình tiếp tục lập cực trị thuận chiều cho đến khi giảm từ cực trị đúng `D`. Gọi `O` là cực trị thuận chiều cao nhất trước khi sự kiện đảo chiều kế tiếp hoàn tất. Với tính Markov và tính liên tục, khi cực trị đang ở `x`, xác suất đạt thêm `dx` trước khi giảm `D` là `D/(D+dx)=1−dx/D+o(dx)`. Do đó hàm sống `P(O>x)` thỏa `S'(x)=−S(x)/D`, `S(0)=1`, suy ra:

`P(O>x)=exp(−x/D), x≥0`; `f_O(x)=exp(−x/D)/D`; `E[O]=D`; `median(O)=D ln 2`.

Xác suất lãi gộp là `P(O>D)=e⁻¹≈0,367879`. Với chi phí cố định `C≥0`, xác suất lãi ròng là `P(O>D+C)=exp(−1−C/D)`. PnL gộp `Q(O−D)` có kỳ vọng 0. Cụ thể, `E[(O−D)^+]=D/e` và `E[(D−O)^+]=D/e`: lãi gộp bình quân có điều kiện thắng là `QD`; lỗ gộp bình quân có điều kiện thua là `QD/(e−1)≈0,582QD`. Tỷ lệ thắng 36,79% vẫn hòa vốn gộp vì thắng lớn hơn thua trung bình. Điều này **không phải lợi thế**; nó là tính chất đường đi ngẫu nhiên và stopping rule.

Kết quả mũ áp dụng cho Brownian liên tục không drift với ngưỡng **tuyệt đối** và sự kiện hoàn tất, không tự động đúng cho random walk rời rạc, jump process, giá có tick size, dữ liệu trade-level có bid-ask bounce, hoặc ngưỡng theo % được cập nhật theo giá. Công thức martingale cho PnL tổng ở thời hạn hữu hạn vẫn cho kỳ vọng gộp 0 đối với chiến lược thích nghi khả tích, dù phân phối overshoot của quá trình rời rạc có thể khác phân phối mũ. Nghiên cứu directional-change thực nghiệm trên FX ghi nhận overshoot trung bình xấp xỉ ngưỡng ở một số cỡ ngưỡng, nhưng tác giả không chứng minh điều đó là trading edge sau chi phí. [Glattfelder, Dupuis & Olsen, *Patterns in High-Frequency FX Data*](https://arxiv.org/abs/0809.1040).

## 4. Monte Carlo: độ phân giải, thời hạn và vị thế cuối

Chương trình [directional_change.py](../../experiments/phase1/directional_change.py) sinh các bước Gaussian độc lập, không drift, từ giá 100. Mỗi đường dùng cùng seed gốc để tái lập, nhưng **các cấu hình độ phân giải không phải các đường Brownian được ghép đôi**. Trình trích xuất rời rạc vào và đảo tại **giá quan sát đầu tiên vượt ngưỡng**, không nội suy. Chi phí cố định MC là `0,12` đơn vị tiền trên mỗi vị thế với `Q=1`; điều này chỉ minh họa chi phí dương, không phải biểu phí sàn. Cột PnL tổng **đánh dấu vị thế cuối theo giá ở cuối thời hạn và tính chi phí thoát dự kiến**. Overshoot chỉ tính trên các vị thế đã hoàn tất; vị thế cuối bị kiểm duyệt phải được báo cáo riêng. CI 95% là `mean ± 1,96×SE` trên các **đường độc lập**; đó là khoảng xấp xỉ Monte Carlo, không phải CI cho thị trường thật. Mỗi cấu hình dưới đây dùng 120 đường.

| Bước SD | Số bước/đường | Sự kiện hoàn tất TB | Mean O/D [CI 95%] | P(O>D) [CI 95%] | PnL gộp/đường [CI 95%] | PnL ròng/đường [CI 95%] |
|---:|---:|---:|---:|---:|---:|---:|
| 0,10 | 3.000 | 22,7 | 1,082 [1,033;1,131] | 0,386 [0,367;0,405] | +0,273 [-0,788;1,335] | -2,568 [-3,704;-1,431] |
| 0,10 | 12.000 | 93,8 | 1,072 [1,052;1,093] | 0,390 [0,382;0,399] | +1,083 [-0,839;3,005] | -10,295 [-12,363;-8,227] |
| 0,05 | 48.000 | 106,0 | 1,030 [1,013;1,046] | 0,378 [0,370;0,386] | +0,419 [-1,306;2,143] | -12,422 [-14,271;-10,574] |
| 0,025 | 192.000 | 113,2 | 1,013 [0,995;1,030] | 0,369 [0,361;0,378] | -0,373 [-2,308;1,562] | -14,076 [-16,174;-11,978] |

Chi tiết máy đọc: [MC ngắn](../../results/synthetic_phase1/mc_short.json), [MC bước thô](../../results/synthetic_phase1/mc_coarse.json), [MC bước vừa](../../results/synthetic_phase1/mc_medium.json), [MC bước mịn](../../results/synthetic_phase1/mc_fine.json). Ở cấu hình mịn, sai số so với lý thuyết là `+0,0128` cho ratio và `+0,00153` cho xác suất; CI bao gồm giá trị 1 và `e⁻¹`. Ở cấu hình thô, ratio và xác suất bị đẩy lên do giá vượt ngưỡng một đoạn trong mỗi bước. Việc số sự kiện tăng khi bước nhỏ đi, dù tổng phương sai đường xấp xỉ như nhau, cũng cho thấy độ phân giải làm thay đổi turnover và chi phí.

So sánh 3.000 và 12.000 bước cùng SD cho thấy thời hạn dài hơn tạo thêm sự kiện và tăng độ lớn tổng phí. Thời hạn ngắn có tỷ lệ vị thế cuối trên tổng giao dịch cao hơn, nên **loại bỏ vị thế cuối** sẽ làm méo PnL hơn. Ví dụ cấu hình mịn có PnL gộp vị thế cuối trung bình `+0,542` trên mỗi đường; bỏ nó sẽ chuyển mean gộp từ `-0,373` thành khoảng `-0,915`. Đây là sai số kiểm duyệt chứ không phải alpha âm. Khi phân tích thực tế, cần vừa báo cáo sự kiện hoàn tất, vừa báo cáo MTM vị thế còn mở; không lấy mẫu chỉ gồm những giao dịch đã đóng để suy kỳ vọng tổng tài khoản.

## 5. Ví dụ độ nhạy D trên **một đường ngẫu nhiên tổng hợp**

Mã tạo 100.001 giá từ random walk Gaussian (`seed=20261204`, SD bước 0,1), xuất [synthetic_walk.csv](../../results/synthetic_phase1/synthetic_walk.csv), rồi chạy D bằng `25, 50, 100, 200` bps **so với giá đầu 100**. Đây là ngưỡng tuyệt đối giữ cố định trong cả tệp, không phải ngưỡng phần trăm tái tính từng tick. Chi phí ví dụ: fee 2 bps mỗi leg, slippage 1 bps mỗi leg, spread proxy 1 bp cả vòng; không funding. Kết quả [summary.json](../../results/synthetic_phase1/synthetic_analysis/summary.json) và [events.csv](../../results/synthetic_phase1/synthetic_analysis/events.csv) có thể tái lập từ mã. Giá trị PnL trên một đơn vị tài sản, không đòn bẩy.

| D ban đầu | Sự kiện hoàn tất | O/D | Gộp/vị thế | Ròng/vị thế | Tổng gộp | Tổng ròng | Tổng chi phí | Chi phí hòa vốn/vị thế |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25 bp | 7.287 | 1,276 | +0,0101 | -0,0698 | +73,54 | -508,58 | 582,13 | 0,0101 |
| 50 bp | 2.603 | 1,162 | +0,0222 | -0,0579 | +57,82 | -150,67 | 208,49 | 0,0222 |
| 100 bp | 825 | 1,071 | +0,0129 | -0,0672 | +10,63 | -55,54 | 66,17 | 0,0129 |
| 200 bp | 246 | 0,966 | -0,1227 | -0,2029 | -30,31 | -50,11 | 19,80 | -0,1227 |

![Phân phối Overshoot/D của đường giá tổng hợp, D=25 bp](../../results/synthetic_phase1/synthetic_analysis/overshoot_distribution.svg)

![Net expectancy theo D trên đường giá tổng hợp](../../results/synthetic_phase1/synthetic_analysis/net_expectancy.svg)

Ở D nhỏ, `O/D` nhìn có vẻ cao hơn 1, nhưng đây chủ yếu là hiệu ứng **bước giá 0,1 quá lớn so với D=0,25** và chọn một đường. PnL ròng vẫn âm khi cộng chi phí. Bảng không phải bằng chứng có D tối ưu; không được chọn D sau khi xem kết quả rồi tuyên bố hiệu quả ngoài mẫu. `Maximum Drawdown` trong JSON chỉ là drawdown của PnL **sau mỗi lần đóng vị thế**, chưa tính drawdown nội vị thế; nó đánh giá thấp rủi ro thanh lý.

## 6. Nguồn dữ liệu Crypto Futures và giới hạn xác minh

Nguồn ưu tiên là **Binance Public Data** cho USD-M Futures BTCUSDT, ETHUSDT. Kho `daily/monthly` chính thức có `trades` và `aggTrades`; bản mô tả chính thức cho biết `trades` của USD-M lấy từ `/fapi/v1/trades` với cột `trade id, price, qty, quoteQty, time, isBuyerMaker`, còn `aggTrades` gộp các giao dịch cùng giá và cùng lệnh. Các tệp có `CHECKSUM`; mô tả lịch sử cho biết công cụ tải futures có dữ liệu từ năm 2020, nhưng **chưa xác minh ngày bắt đầu cụ thể của BTCUSDT/ETHUSDT hay tính đầy đủ từng ngày**. [Binance Public Data README](https://github.com/binance/binance-public-data/blob/master/README.md), [hướng dẫn downloader chính thức](https://github.com/binance/binance-public-data/blob/master/python/README.md).

Trade-level có thứ tự giao dịch, giá, khối lượng và timestamp, phù hợp để nghiên cứu cấu trúc directional change theo **giá khớp**. Nó không cung cấp spread tại mỗi quyết định, thứ tự trong sổ lệnh, độ sâu khả dụng cho `Q`, latency, hoặc giá khớp stop-market của bot. `aggTrades` giảm chi tiết hơn `trades`. Kline OHLCV không đủ cho chiến lược có thể đổi chiều nhiều lần trong một nến. Không thể suy khớp lệnh khả thi chỉ từ giá trade. Nếu có lịch sử bid/ask hoặc order-book đáng tin cậy, cần đối chiếu timestamp, tính đầy đủ và điều kiện truy cập riêng; tài liệu public-data được kiểm tra ở đây **không xác nhận** có một bộ quote lịch sử đồng bộ đầy đủ cho mọi giai đoạn.

Thử kiểm tra URL tệp daily bằng `HEAD` tại máy đã thất bại vì DNS (`getaddrinfo failed`), trước khi nhận được phản hồi HTTP. Do đó **chưa có tệp BTC/ETH nào được tải, kiểm tra checksum hoặc chạy nghiên cứu thực tế**. Đây là giới hạn môi trường nghiên cứu hiện tại, không phải bằng chứng nguồn dữ liệu không tồn tại.

## 7. Chương trình nghiên cứu thực tế có thể chạy khi có dữ liệu

1. Tải từ nguồn chính thức các tệp **USD-M Futures `trades`** của BTCUSDT và ETHUSDT theo ngày, kèm `.CHECKSUM`. Ghi manifest gồm URL, ngày UTC, byte size, SHA-256, số bản ghi, timestamp đầu/cuối, số trade ID thiếu/trùng và khoảng trống thời gian. Không trộn spot với futures, không trộn `trades` với `aggTrades` trong cùng một phép so sánh.
2. Dùng [prepare_binance_trades.py](../../experiments/phase1/prepare_binance_trades.py) để kiểm tra SHA-256 và chuyển ZIP thành CSV `timestamp,price`. Chương trình nhận `--max-rows` để chạy pilot có ghi rõ cắt dữ liệu. Ví dụ: `python experiments/phase1/prepare_binance_trades.py BTCUSDT-trades-YYYY-MM-DD.zip data/derived/btc_day.csv --sha256 <digest> --max-rows 500000`.
3. Chạy `python experiments/phase1/directional_change.py file --csv data/derived/btc_day.csv --out results/phase1_trade_analysis --d-bps 5 10 20 50 100 --fee-bps-leg 2 --slip-bps-leg 1 --spread-bps-roundtrip 1`. Các số chi phí ở đây chỉ là **tham số ví dụ**, phải thay bằng dữ liệu thực. Chương trình xuất `summary.json`, `events.csv`, biểu đồ overshoot và D/net expectancy. Tệp đầu vào phải sắp theo timestamp; khi nhiều trade có cùng millisecond, giữ nguyên thứ tự bản ghi nguồn. `D` là khoảng tuyệt đối quy đổi từ bps tại **giá đầu tệp**; chọn cửa sổ và cách đặt lại ngưỡng trước khi xem kết quả.
4. Báo cáo riêng LONG/SHORT, sự kiện hoàn tất, vị thế cuối còn mở, overshoot bằng 0, PnL gộp/ròng, phí, độ dài giữ, chuỗi lỗ. Không nối hai ngày nếu có khoảng thiếu dữ liệu mà không ghi rõ cách xử lý trạng thái. Không chọn chỉ những ngày biến động mạnh sau khi đã thấy giá.
5. Chia **theo thời gian**: tập khám phá để định nghĩa phép đo; tập chọn D/chi phí; tập kiểm chứng ngoài mẫu khóa lại. Dùng nhiều cửa sổ ngoài mẫu nối tiếp cho các chế độ thị trường. Không dùng đặc điểm của cả cửa sổ tương lai để gắn nhãn trạng thái tại thời điểm vào lệnh.
6. Để kiểm định edge, lấy **ngày hoặc block thời gian** đủ dài làm đơn vị bootstrap nhằm giữ phụ thuộc sự kiện trong block; nếu block cắt ngang vị thế thì phải chuyển trạng thái/mark-to-market đúng cách hoặc bootstrap trên chuỗi ngày PnL đã hoàn tất với điều kiện biên rõ. Báo cáo CI cho net expectancy và `O/D−1−C/D`, cùng p-value đã điều chỉnh cho việc thử nhiều D/cặp/giai đoạn (ví dụ max-statistic bootstrap hoặc khóa một tập kiểm chứng cuối). Kiểm định bền với giả định block length và chi phí.
7. Khi có quote/order-book, đối chiếu tín hiệu trên trade/mid với giá khớp khả thi, latency, độ sâu và funding. Nếu kết quả dương biến mất dưới chi phí thực tế hợp lý, dừng nghiên cứu phiên bản baseline.

Chương trình hiện tại là **bộ phân tích thử nghiệm**, chưa phải backtest thực thi hoàn chỉnh. Nó tải toàn bộ CSV vào bộ nhớ, phù hợp pilot có giới hạn số hàng; phân tích nhiều ngày trade-level lớn cần streaming/partition và kiểm soát biên ngày. Chưa có block bootstrap tự động, chưa xử lý funding, và biểu đồ chỉ mang tính mô tả. Những giới hạn này được đặt rõ để tránh diễn giải sai là đã xác nhận trading edge.

## 8. Những phép đo cần dùng để tìm edge

| Đại lượng | Câu hỏi nghiên cứu | Giới hạn diễn giải |
|---|---|---|
| Mean/median/SD/percentile `O/D` | Có nhiều overshoot lớn hay chỉ vài đuôi cực trị? | Trung bình >1 trong mẫu chưa đủ nếu phụ thuộc và chi phí |
| `P(O>D)` và `P(O>D+C)` | Tần suất lãi gộp/ròng lý tưởng? | Chi phí từng lệnh thay đổi; phải dùng `C_i` cho kết quả ròng thực |
| DC frequency, holding time | Bao nhiêu đảo chiều và tổng chi phí? | Tần suất cao có thể là nhiễu bid/ask |
| Gross/net expectancy, PF, drawdown | Edge còn sau chi phí và rủi ro? | Phải tính terminal MTM; drawdown giao dịch đóng chưa đủ |
| LONG/SHORT riêng | Edge có đối xứng? | Có thể là drift thị trường hoặc funding, không phải quy tắc DC |
| Theo giai đoạn, D, cặp | Có ổn định ngoài mẫu? | Multiple testing và chọn giai đoạn có thể tạo ảo giác |
| Độ nhạy spread/slippage/latency | Edge có khả thi thực thi? | Trade tape đơn thuần không xác định các đại lượng này |

Các đặc điểm như volatility, persistence, noise, reversal frequency, liquidity và momentum chỉ có giá trị **dự báo** nếu được tính từ dữ liệu sẵn có *trước* thời điểm vào lệnh và cải thiện kết quả ngoài mẫu. So sánh hậu nghiệm “ngày thắng có xu hướng mạnh” chỉ là mô tả, không cho thấy bot có thể nhận ra ngày đó trước giao dịch. Nghiên cứu về Crypto intraday đã tìm thấy cả momentum lẫn reversal, tùy điều kiện thị trường; kết quả ấy khuyến khích kiểm định nhưng không chuyển thẳng thành edge của quy tắc này. [Wen và cộng sự, *Intraday Return Predictability in the Cryptocurrency Markets*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4080253).

## 9. Điều kiện dừng nghiên cứu baseline

Nên dừng đầu tư tiếp vào **baseline cố định D** nếu đồng thời thấy: (a) net expectancy ngoài mẫu không dương đáng tin cậy dưới dải chi phí và slippage khả thi; (b) chênh lệch overshoot so với Brownian biến mất khi tăng độ phân giải, xử lý terminal và phụ thuộc thời gian; (c) kết quả dương chỉ xuất hiện ở vài D/ngày/cặp được chọn sau khi xem dữ liệu hoặc do vài giao dịch thắng lớn; (d) quote/order-book cho thấy giá khớp khả thi xóa hết gross edge; hoặc (e) drawdown, chuỗi lỗ và thanh lý vượt giới hạn vốn khả dụng. Khảo sát Binance thật hai ngày ở [báo cáo Phase 2](../reports/phase2.md) là bước đầu; **chưa thể kết luận các điều kiện này đã xảy ra ổn định trên BTCUSDT/ETHUSDT** từ mẫu ngắn và trade tape chưa có giá khớp khả thi.

### Phân loại trạng thái kết luận

- **Toán học:** Công thức `Q(O−D−C)+F` và mốc `E[O]>D+E[C]` trong giả định đã nêu; benchmark Brownian `O~Exp(mean D)`, `P(O>D)=e⁻¹`, EV gộp 0; EV sau chi phí dương bị loại trừ nếu không có nguồn lợi khác.
- **Monte Carlo:** Sai lệch rời rạc thu hẹp khi giảm bước; CI PnL gộp chứa 0, PnL ròng âm trong các cấu hình giả định đã chạy.
- **Dữ liệu thị trường thực tế:** Chưa có kết quả; không được suy ra từ biểu đồ và bảng tổng hợp.
- **Chưa kiểm chứng:** Có hay không edge trên BTCUSDT/ETHUSDT, độ bền của edge theo D/thời gian, chi phí và latency thực tế, khả năng vốn chịu drawdown.
