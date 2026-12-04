# Phase 2.1 — implementation và kiểm chứng trên dữ liệu thật

Ngày 04/12/2026. Đây là **kiểm chứng kỹ thuật**, không phải kết luận về Trading Edge. Kết quả [Phase 2](phase2.md) và các archive cũ được giữ nguyên để đối chiếu. Mọi PnL dưới đây dùng giá trade quan sát và cost proxy; không phải giá khớp lệnh khả thi.

## 1. Trạng thái bàn giao

| Hạng mục | Trạng thái | Bằng chứng / giới hạn |
|---|---|---|
| Unit test giao dịch tính tay | Đã triển khai và chạy | [test_verification.py](../../tests/test_verification.py): entry, trailing, reversal, phí, overshoot, terminal, drawdown |
| Backtest một lượt đọc nhiều D/cost | Đã triển khai, chạy và đối chiếu | [grid.py](../../src/bottrading/grid.py), [benchmark SOL](../../results/phase2_1/benchmark_sol.json), [benchmark BTC](../../results/phase2_1/benchmark_btc.json); giữ [backtest.py](../../src/bottrading/backtest.py) làm reference |
| Full resolution vs stride 2/5 | Đã chạy | [sensitivity_sol.json](../../results/phase2_1/sensitivity_sol.json); sampling chỉ là kiểm tra độ phân giải |
| `trades` vs `aggTrades`, ID gap | Đã chạy trên SOLUSDT 17/11 | [source_compare_sol.json](../../results/phase2_1/source_compare_sol.json); chưa xác minh nhiều coin/ngày |
| Tick size | Đã kiểm tra metadata hiện tại và dữ liệu SOL | Tick hiện hành 0,0100; 0 giá agg off-tick; không chứng minh tick lịch sử |
| Execution latency | Đã mô phỏng và test | [latency.py](../../src/bottrading/latency.py): giá trade đầu tại/sau `signal+latency`; chưa có BBO/depth/latency đo thật |
| Scanner→người dùng→Trading Bot delay | Đã mô phỏng riêng | `decision_delay_min` dịch activation nhưng không dịch thời điểm chọn coin/D; [test_session.py](../../tests/test_session.py) kiểm tra phân tách |
| Rolling session, no candidate, stop, extension | Đã triển khai và chạy kỹ thuật | [session.py](../../src/bottrading/session.py), [ledger A–D](../../results/phase2_1/session_abcd_2coin_4h.json); chưa có holdout dài ngày |
| Historical Prior + adaptation | Đã triển khai và thử ngày 1 | [prior_day1.json](../../results/phase2_1/prior_day1.json) không tìm thấy vùng D hợp lệ; chưa thể so lợi nhuận C với B |
| Production Scanner/Trading Bot/Telegram | Chưa thực hiện | Ngoài phạm vi Phase 2.1 |

## 2. Kết quả kiểm chứng source và hiệu năng

Hàm cũ đọc/decompress mỗi partition một lần cho **mỗi D × mode × cost**. [Bộ xử lý mới](../../src/bottrading/grid.py) đọc/decompress một lần cho toàn grid; trạng thái trailing riêng cho từng D/mode, còn các kịch bản cost dùng chung tín hiệu và giao dịch nhưng giữ equity/drawdown riêng. Benchmark so **mọi trường metric** với hàm cũ ở sai số `rel≤1e-12`, `abs≤1e-10`; các fixture nhỏ còn so stride 1/2/5 và ba mức cost.

| Archive 1 ngày, full resolution | Cấu hình | Cũ (giây) | Mới (giây) | Nhanh hơn | Kết quả |
|---|---:|---:|---:|---:|---|
| SOLUSDT 17/11 | 18 | 27,30 | 4,79 | 5,70× | Mọi metric tương đương |
| BTCUSDT 17/11 | 4 | 32,47 | 11,89 | 2,73× | Mọi metric tương đương |

Đây là hai lượt đo wall-clock trên máy local, không phải phân bố benchmark nhiều lần hoặc cam kết tốc độ VPS. Bản mới vẫn chạy Python loop qua các trạng thái D/cost; ước lượng CPU cho pilot dài ngày cần đo lại sau khi chốt grid. Bộ test hiện có chạy `python -m unittest discover -s tests -v`.

### Giao dịch tính tay

Fixture `100→102→104→103→100→98→101`, D tuyệt đối 1, cost 10 bps: LONG `102→103` gross `+1`, cost `0,1025`, net `+0,8975`; SHORT `103→101` gross `+2`, cost `0,102`, net `+1,898`; LONG cuối `101→101` gross `0`, cost `0,101`, net `−0,101`. Tổng net `2,6945`, max drawdown gồm unrealized `3,1025`. Test kiểm cả thời điểm và overshoot từng lệnh. Test tick size từ chối D nhỏ hơn tick đã truyền.

## 3. Đối chiếu dữ liệu và độ phân giải

Archive SOLUSDT 17/11/2026 đều khớp SHA-256. `aggTrades` có **309.651** hàng; `trades` có **2.296.840** hàng. `aggTrades` có 203 underlying trade ID trống giữa các khoảng; **cả 203 cũng trống trong archive `trades`**. Archive `trades` có thêm 22 ID trống nằm trong các khoảng first–last của `aggTrades`. Vì vậy cảnh báo không do riêng bước gộp bỏ qua 203 giao dịch có mặt trong archive raw-trades. Vẫn chưa biết nguồn sàn có cấp các ID đó cho sự kiện không xuất hiện trong archive hay không; không khẳng định thị trường đã mất giao dịch. Ở `entry_pct`, cost 10 bps, full resolution, hai nguồn cho kết quả giống nhau trong phép thử này:

| D (bps) | Completed reversals cả hai nguồn | Net expectancy cả hai (bps/lệnh) |
|---:|---:|---:|
| 10 | 1.276 | -10,056 |
| 20 | 367 | -9,143 |
| 50 | 60 | -5,012 |
| 100 | 21 | -26,760 |

Đây là một coin/ngày; không được suy rộng độ tương đương cho mọi D/ngày. `exchangeInfo` được lưu ở [universe_current.json](../../data/universe_current.json) báo tick SOLUSDT hiện tại `0,0100`; 309.651 giá `aggTrades` đều là bội số của tick này, và D=50 bps tại giá đầu `71,52` tương ứng `0,3576` > tick. Tick lịch sử chưa được xác minh point-in-time.

Trên cùng archive `aggTrades` SOL ngày 17/11, D=50 bps, cost 10 bps:

| Stride | Sự kiện dùng | Completed reversals | Net expectancy (bps/lệnh) |
|---:|---:|---:|---:|
| 1 | 309.651 | 60 | -5,012 |
| 2 | 154.826 | 58 | -4,285 |
| 5 | 61.931 | 60 | -6,503 |

Sampling thay đổi kết quả dù tần suất giao dịch gần giống. Vì thế **mọi kết luận chiến lược phải dùng full resolution**; stride chỉ là phép kiểm tra độ nhạy, không thay thế execution latency.

## 4. Hai loại độ trễ và rolling session

Execution latency được mô phỏng **sau khi** tín hiệu trailing/entry xuất hiện: fill proxy tại trade đầu có timestamp `≥ signal_time + latency`. Với SOL 17/11, D=50, cost 10:

| Execution latency | Completed reversals | Net expectancy (bps/lệnh) |
|---:|---:|---:|
| 0 ms | 60 | -5,012 |
| 250 ms | 60 | -4,812 |
| 1.000 ms | 60 | -5,255 |
| 5.000 ms | 60 | -6,588 |

Độ trễ Scanner báo cáo→người dùng kích hoạt dịch **activation** khỏi decision. Chọn coin/D vẫn chỉ thấy `[T-O-V,T)`, không thấy delay hay session. Tại activation, chiến lược bắt đầu từ trade đầu sau mốc đó; phí đóng/mở được tính khi đảo và khi kết thúc phiên. Kết quả kỹ thuật SOL 03:00–07:00 UTC ngày 17/11, phiên 30 phút mỗi 60 phút, D50, cost 10, không execution latency:

| Decision delay | Mốc quyết định | Phiên có lệnh | Tổng session return chuẩn hóa (bps, không ghép lãi) |
|---:|---:|---:|---:|
| 0 phút | 4 | 2 | -41,792 |
| 1 phút | 4 | 2 | -15,296 |
| 5 phút | 4 | 3 | -8,518 |
| 10 phút | 4 | 3 | -38,602 |

Các con số không đơn điệu vì delay đổi cả tín hiệu và số phiên có lệnh; không phải latency thực tế đo từ hệ thống. Chưa có spread, order book, partial fill, funding. Nếu giá trade sau delay đã dùng làm giá tham chiếu, không cộng lại cùng một hiệu ứng vào slippage proxy.

### Benchmark A–D kỹ thuật

Hai coin BTC/SOL, 18/11 03:00–07:00 UTC, phiên 30 phút mỗi 60 phút, decision delay 1 phút, execution latency proxy 1 giây, cost 10 bps, min completed 30 trên optimization 120 phút, validation 60 phút. D cố định 50 bps/SOL chỉ để thử chương trình, **không được chọn độc lập khỏi hai ngày đã xem**.

| Chính sách | Tổng return chuẩn hóa (bps) | Phiên có lệnh | No candidate | Ghi chú |
|---|---:|---:|---:|---|
| A: một coin/D, liên tục | -111,134 | — | — | 6 vị thế, không đóng ở biên phiên |
| B: cùng coin/D, theo phiên | +17,330 | 2/4 | 0 | Đóng tại trade đầu ở/sau biên phiên |
| C: một coin, D rolling | 0 | 0/4 | 4/4 | Không đạt cổng sự kiện/vùng D |
| D: chọn coin + D rolling | 0 | 0/4 | 4/4 | Không đạt cổng, giữ tiền mặt |

Kết quả B dương ở bốn giờ **không là bằng chứng H4 hoặc Trading Edge**: cấu hình và ngày đã được quan sát, số phiên cực nhỏ, giá khớp chỉ là proxy. `run_policy` ghi cả `no_candidate`, `no_trade` và mốc bị chiếm bởi phiên đang chạy. Stop loss có thể chấm dứt phiên; gia hạn `pnl`, `market` hoặc `both` chỉ dùng trạng thái có trước biên, với `max_extensions`. Các quy tắc dừng/gia hạn đã có unit test, **chưa có bảng so sánh ngoài mẫu**.

## 5. Sample size: A/B/C và pilot dài ngày

Đã kiểm tra trước đó 24 cửa sổ hai giờ không chồng lấn (stride 5) cho BTC/SOL tại D50/100: **0/24 đạt 30 đảo chiều hoàn chỉnh** trong mỗi cấu hình; median BTC là 0, SOL D50 là 2. Vì vậy cổng 30 của window theo ngày không thể bê nguyên sang 2 giờ. Không hạ ngưỡng sau khi thấy PnL. Cần xem phân bố completed reversals full resolution trên nhiều coin/ngày, độ bất định của expectancy và tần suất `no_candidate` để chốt cổng trước holdout.

- **A — Fixed Parameter:** D/coin cố định phải chốt từ giai đoạn training trước evaluation, không lấy “D tốt nhất” từ hai ngày đã xem.
- **B — Short-window Optimization:** chọn vùng D liền kề trên optimization, dùng validation làm cổng/xếp hạng; phiên sau là ngoài mẫu cho **toàn pipeline**. Cửa sổ quá ít sự kiện trả `no_candidate`.
- **C — Historical Prior + adaptation:** [build_prior](../../src/bottrading/session.py) tạo vùng D từ `[training_start, training_end)`; prior bị từ chối nếu `trained_until` vượt trước `optimization_start` của quyết định. Short-window chỉ ước lượng biên độ để chọn D **trong vùng prior**; validation vẫn là cổng. Thử prior BTC/SOL từ 17/11 với grid 20/50/100, min 30 cho `regions_bps={}`. Chưa có prior dài ngày hợp lệ, nên **chưa thể xác minh C giảm overfitting hay tốt hơn B**.

Pilot đề xuất đã ghi thành [config/phase2_1_pilot.json](../../config/phase2_1_pilot.json): 19 symbol; prior training **01–21/10**, development **22/10–04/11**, validation **05–16/11**, giữ 17–18/11 chỉ cho kỹ thuật, holdout chưa xem PnL **19/11–02/12/2026**. Cấu hình primary cố định `O/V/S=120/60/30 phút`, decision delay 1 phút, execution latency proxy 1 giây, D grid 10–200 bps, cost stress 13 bps và min 30 completed reversals. Cấu hình này có thể tạo rất nhiều `no_candidate`; đó là kết quả cần báo, không là lý do chỉnh ngưỡng trên holdout. 5 cửa sổ, các delay/cost và stop/extension khác là sensitivity **thứ cấp**, không chọn cấu hình thắng nhất rồi đổi nhãn primary. Cần point-in-time listing và quy tắc xử lý symbol hủy niêm yết; nếu không, ghi survivorship bias. Báo kết quả theo ngày/cụm thời gian, no-trade rate, mọi mốc quyết định và confidence interval theo block ngày; không coi rolling window chồng lấn là mẫu độc lập.

Trên 19 coin × 2 ngày, 38 ZIP `aggTrades` dùng **135,7 MiB**, partition chuẩn hóa **228,4 MiB** (tổng khoảng 364 MiB, chưa tính file tạm). Nội suy thô cho 14 ngày cùng hoạt động là khoảng **2,5 GiB** ZIP + normalized; biến động/ngày có thể làm sai lớn, nên chạy `collect plan`/HEAD và dự phòng nhiều lần ước tính trước khi tải. 10,4 triệu hàng × 16 byte cho mảng timestamp/price là tối thiểu khoảng **159 MiB** trong session store hai ngày; 14 ngày khoảng **1,1 GiB tối thiểu** nếu nạp tất cả cùng lúc. Bản session hiện dùng mảng compact nhưng vẫn nạp toàn khoảng; trước pilot lớn cần chạy thử RAM và/hoặc triển khai cache cuốn chiếu theo ngày. CPU không ngoại suy chính xác từ hai benchmark một ngày; đo trên grid/cửa sổ pilot thực trước khi hứa thời gian chạy.

## 6. Chưa thực hiện và blocker

1. Chưa có BBO/depth, funding, phí tài khoản và latency hệ thống đo thật; **execution PnL bị chặn**. Trade-price proxy có thể lệch giá khớp stop-market. Tick đã kiểm tra nhưng threshold/giá lệnh chưa được lượng tử hóa theo quy tắc đặt lệnh lịch sử.
2. Chưa đối chiếu `trades`/`aggTrades` trên nhiều coin/ngày hoặc xác định ý nghĩa sàn cấp cho 225 ID trống trong archive SOL raw-trades.
3. Chưa có historical prior đủ dài, point-in-time universe, nhiều chế độ thị trường và holdout độc lập. H1–H5 chưa được đánh giá về lợi nhuận.
4. Chưa có full policy comparison cho stop/extension, chưa kiểm soát multiple testing bằng block bootstrap hoặc thống kê tương đương.
5. Session loader hiện nạp toàn khoảng vào RAM; tối ưu tiếp trước khi chạy nhiều tuần/toàn universe. Benchmark chỉ đo wall-clock, chưa ghi peak RSS chuẩn hóa theo cấu hình máy.

Lệnh tái lập ở [hướng dẫn Phase 2.1](../guides/phase2_1.md). Nghiên cứu hai ngày này không được dùng để chọn chiến lược giao dịch thật.
