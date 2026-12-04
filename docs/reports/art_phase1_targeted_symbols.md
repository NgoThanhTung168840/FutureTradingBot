# ART Phase 1 — ba symbol và khoảng thời gian mới

Nghiên cứu exploratory trên **AIAUSDT, EVAAUSDT, FIGHTUSDT** theo đúng cửa sổ Asia/Bangkok mà người dùng chỉ định. Khoảng thời gian half-open; không dùng dữ liệu ngoài cửa sổ để tính PnL. Kết quả ART cũ được giữ nguyên trong `results/art_phase1/`. Không mở Untouched Holdout cũ.

## Nguồn và coverage

Archive aggTrades ngày UTC trước 04/12/2026 tải qua Binance public data, kiểm tra SHA-256 và manifest; phần 04/12 00:00–17:00 UTC lấy qua `GET /fapi/v1/aggTrades`, phân trang theo aggregate ID. Event đầu tiên ngoài 17:00 UTC được ghi làm bằng chứng mốc kết thúc. Dữ liệu API không có checksum do Binance phát hành; SHA-256 của file normalized được lưu để kiểm tra tính toàn vẹn sau thu thập.

| Symbol | Last-day source | Window UTC | Rows | Median aggTrades/hour | Median quote USDT/hour | Max gap ms | Aggregate ID gaps | Underlying trade ID gaps | Tick violations | Current tick | Min D=20 ticks |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AIAUSDT | api | [2026-12-02T17:00:00+00:00, 2026-12-04T17:00:00+00:00) | 416,814 | 8,210 | 618,352 | 84,200 | 0 | 285 | 0 | 1e-05 | 5.5 |
| EVAAUSDT | — | [2026-11-28T17:00:00+00:00, 2026-12-04T17:00:00+00:00) | **BLOCKED** | — | — | — | — | — | — | 0.0001 | — |
| FIGHTUSDT | api | [2026-11-28T17:00:00+00:00, 2026-12-04T17:00:00+00:00) | 35,111,990 | 218,196 | 17,562,192 | 149,398 | 0 | 13,469 | 0 | 1e-06 | 5.8 |

- AIAUSDT: initial one-unit notional 0.065810 USDT versus current minimum 5 USDT; one-unit proxy fails the minimum order notional.
- FIGHTUSDT: initial one-unit notional 0.003025 USDT versus current minimum 5 USDT; one-unit proxy fails the minimum order notional.

Cả ba contract đều có onboard date trong exchangeInfo trước cửa sổ tương ứng, contractType=PERPETUAL, quoteAsset=USDT và status hiện tại TRADING; thông báo listing chính thức được dẫn ở cuối báo cáo. Aggregate ID liên tiếp là kiểm tra event tape; gap ở underlying trade ID được báo riêng, không tự coi là thiếu event aggTrades. Tick hiện tại từ exchangeInfo chưa chứng minh tick lịch sử không đổi. Thanh khoản được đo bằng số aggTrades và tổng quote quantity theo giờ trong summary JSON; chúng không đo spread, depth hoặc fill probability.

**Khả năng đặt lệnh:** ExchangeInfo hiện tại ghi min notional 5 USDT cho cả ba mã. Replay dùng một đơn vị coin để chuẩn hóa PnL; giá một đơn vị dưới 5 USDT sẽ không đạt min notional. Có thể nhân toàn bộ PnL và vốn theo một khối lượng cố định đủ lớn cho từng symbol mà không đổi bps, nhưng cần khóa sizing từ thông tin có trước entry và kiểm tra step size/giới hạn vốn trước khi giao dịch thực tế.

## Cấu hình và kế toán

V0 reversal; V1 FLAT với E=D; V2 FLAT với E/D=1,5 hoặc 2. D=20/50/100 bps; cost 0/10/13/20 bps; latency 0/1000 ms. Continuous replay, một đơn vị coin cố định trong từng symbol, không nhân đòn bẩy; terminal close tại event cuối của đúng cửa sổ. Daily MTM theo mốc 00:00 Asia/Bangkok, không reset trạng thái. Cost là proxy round trip, fill là trade đầu tiên sau signal+latency trong tối đa 10 giây. Cấu hình không định giá được được ghi invalid, không nội suy PnL.

Các giá trị bps chia cho **initial notional của một đơn vị coin**, không phải return trên tài khoản đã cấp vốn. Time in market trong bảng/CSV dùng toàn bộ cửa sổ; khoảng từ start đến event đầu và từ event cuối đến end được coi FLAT. Vì ba coin có giá và độ dài cửa sổ khác nhau, không cộng raw PnL hoặc coi tổng là portfolio.

## Primary — cost 13 bps, latency 1000 ms

| Symbol | D | Version | Trades | Net bps | Net bps/hour | Cost bps/hour | Net expectancy bps/trade | Max DD bps | Market time |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| AIAUSDT | 100 | V0 | 596 | -4859.15 | -101.23 | 98.92 | -15.93 | 6107.78 | 99.1% |
| AIAUSDT | 100 | V2_2 | 203 | -33.41 | -0.70 | 34.19 | -4.97 | 1824.29 | 24.0% |

Các chỉ số primary bổ sung (đơn vị bps trên initial notional, trừ số giao dịch):

| Symbol | D | Version | Gross bps | Trading cost bps | Net bps/day | Trades/hour | Gross expectancy bps/trade | Daily MTM bps |
|---|---:|---|---:|---:|---:|---:|---:|---|
| AIAUSDT | 100 | V0 | -110.93 | 4748.22 | -2429.57 | 12.42 | -2.94 | -2685.41, -2173.74 |
| AIAUSDT | 100 | V2_2 | +1607.66 | 1641.07 | -16.71 | 4.23 | +8.02 | +426.05, -459.46 |

## Latency sensitivity — cost 13 bps

`INVALID` nghĩa là không có fill trong 10 giây, không phải PnL bằng 0.

| Symbol | D | Version | Net bps 0 ms | Net bps 1000 ms |
|---|---:|---|---:|---:|
| AIAUSDT | 20 | V0 | -288111.08 | INVALID |
| AIAUSDT | 20 | V1 | -164739.29 | INVALID |
| AIAUSDT | 20 | V2_1p5 | -125254.06 | INVALID |
| AIAUSDT | 20 | V2_2 | -97544.97 | INVALID |
| AIAUSDT | 50 | V0 | -96527.42 | INVALID |
| AIAUSDT | 50 | V1 | -54972.50 | INVALID |
| AIAUSDT | 50 | V2_1p5 | -40709.32 | INVALID |
| AIAUSDT | 50 | V2_2 | -29589.08 | INVALID |
| AIAUSDT | 100 | V0 | -36729.00 | -4859.15 |
| AIAUSDT | 100 | V1 | -19475.65 | INVALID |
| AIAUSDT | 100 | V2_1p5 | -12119.84 | INVALID |
| AIAUSDT | 100 | V2_2 | -9119.29 | -33.41 |
| FIGHTUSDT | 20 | V0 | -62314651.73 | INVALID |
| FIGHTUSDT | 20 | V1 | -35843441.92 | INVALID |
| FIGHTUSDT | 20 | V2_1p5 | -28805132.25 | INVALID |
| FIGHTUSDT | 20 | V2_2 | -23454330.40 | INVALID |
| FIGHTUSDT | 50 | V0 | -27058075.12 | INVALID |
| FIGHTUSDT | 50 | V1 | -14473297.07 | INVALID |
| FIGHTUSDT | 50 | V2_1p5 | -10902675.47 | INVALID |
| FIGHTUSDT | 50 | V2_2 | -7852358.92 | INVALID |
| FIGHTUSDT | 100 | V0 | -12382085.89 | INVALID |
| FIGHTUSDT | 100 | V1 | -6470653.89 | INVALID |
| FIGHTUSDT | 100 | V2_1p5 | -3703916.37 | INVALID |
| FIGHTUSDT | 100 | V2_2 | -2169027.25 | INVALID |

## Cost sensitivity — V2 E/D=2, D=100

Net bps/initial notional theo từng chi phí, không chọn lại cấu hình bằng bảng này.

| Symbol | Latency ms | 0 bps | 10 bps | 13 bps | 20 bps |
|---|---:|---:|---:|---:|---:|
| AIAUSDT | 0 | -6345.54 | -8479.19 | -9119.29 | -10612.85 |
| AIAUSDT | 1000 | +1607.66 | +345.30 | -33.41 | -917.06 |
| FIGHTUSDT | 0 | -1709937.19 | -2063083.39 | -2169027.25 | -2416229.59 |
| FIGHTUSDT | 1000 | INVALID | INVALID | INVALID | INVALID |

## Phân rã so với V0

Cùng symbol, D, cost và latency: Δ Net = Δ Gross − Δ Cost. Cost reduction rate = 1 − cost(strategy)/cost(V0). Không đồng nhất giảm phí với Trading Edge.

| Symbol | D | Version | Δ Gross bps | Δ Cost bps | Δ Net bps | Cost reduction |
|---|---:|---|---:|---:|---:|---:|
| AIAUSDT | 100 | V2_2 | +1718.58 | -3107.15 | +4825.73 | 65.4% |

## Kết quả không định giá được

23 nhánh/cửa sổ có blocker; mỗi lỗi fill ảnh hưởng đồng thời bốn mức phí vì đường tín hiệu độc lập chi phí.
- AIAUSDT fill D=20 V0 latency=1000: Unpriced exit fill: gap 18538 ms
- AIAUSDT fill D=20 V1 latency=1000: Unpriced entry fill: gap 12757 ms
- AIAUSDT fill D=20 V2_1p5 latency=1000: Unpriced exit fill: gap 17598 ms
- AIAUSDT fill D=20 V2_2 latency=1000: Unpriced exit fill: gap 18538 ms
- AIAUSDT fill D=50 V0 latency=1000: Unpriced exit fill: gap 14621 ms
- AIAUSDT fill D=50 V1 latency=1000: Unpriced entry fill: gap 26297 ms
- AIAUSDT fill D=50 V2_1p5 latency=1000: Unpriced entry fill: gap 26297 ms
- AIAUSDT fill D=50 V2_2 latency=1000: Unpriced exit fill: gap 10570 ms
- AIAUSDT fill D=100 V1 latency=1000: Unpriced exit fill: gap 12981 ms
- AIAUSDT fill D=100 V2_1p5 latency=1000: Unpriced entry fill: gap 10991 ms
- EVAAUSDT coverage D=— — latency=—: 2026-12-04: neither verified archive nor complete API partition
- FIGHTUSDT fill D=20 V0 latency=1000: Unpriced exit fill: gap 15369 ms
- FIGHTUSDT fill D=20 V1 latency=1000: Unpriced entry fill: gap 10880 ms
- FIGHTUSDT fill D=20 V2_1p5 latency=1000: Unpriced entry fill: gap 10985 ms
- FIGHTUSDT fill D=20 V2_2 latency=1000: Unpriced entry fill: gap 10976 ms
- FIGHTUSDT fill D=50 V0 latency=1000: Unpriced entry fill: gap 12462 ms
- FIGHTUSDT fill D=50 V1 latency=1000: Unpriced entry fill: gap 12462 ms
- FIGHTUSDT fill D=50 V2_1p5 latency=1000: Unpriced entry fill: gap 59021 ms
- FIGHTUSDT fill D=50 V2_2 latency=1000: Unpriced entry fill: gap 12320 ms
- FIGHTUSDT fill D=100 V0 latency=1000: Unpriced exit fill: gap 38294 ms
- FIGHTUSDT fill D=100 V1 latency=1000: Unpriced entry fill: gap 17329 ms
- FIGHTUSDT fill D=100 V2_1p5 latency=1000: Unpriced entry fill: gap 11418 ms
- FIGHTUSDT fill D=100 V2_2 latency=1000: Unpriced exit fill: gap 38294 ms

## Giai đoạn biến động mạnh và nhiễu — mô tả hậu nghiệm

Phân nhóm giờ trong từng coin theo top quartile của range bps và top quartile của tỷ lệ đảo dấu price change. Ngưỡng được tính từ **toàn cửa sổ**, chỉ dùng phân tích mô tả sau khi replay, tuyệt đối không làm tín hiệu chọn phiên. Bảng dùng V2 E/D=2, D=100, cost 13, latency 1000 ms khi định giá được.

| Symbol | Group | Hours | Mean hourly net bps/initial notional |
|---|---|---:|---:|
| AIAUSDT | high_range | 13 | +24.84 |
| AIAUSDT | high_flip | 13 | -26.62 |

## Kết luận

**BLOCKED cho so sánh đầy đủ ba coin.** Thiếu cửa sổ được xác minh của EVAAUSDT. Kết quả của các coin còn lại là exploratory riêng lẻ; không thay thế hoặc nội suy kết quả coin bị thiếu. Chưa có cơ sở Go cho V3 hay production.
- EVAAUSDT: 6 archive 28/11–03/12 đã tải/chuẩn hóa, 96,463,495 aggTrades, checksum và aggregate ID kiểm tra đạt; audit ghi gap underlying trade ID riêng.
- Archive UTC 04/12 của EVAA trả 404 khi kiểm tra trước chạy. Hai query biên API cho ID 306391887 và 324616705, tương ứng 18.224.818 aggTrades nếu ID liên tục, tối thiểu 18.225 trang ở limit 1.000. Không tạo PnL khi thiếu đoạn này. Bằng chứng và trạng thái trong `data/art_phase1_live/api_feasibility.json`.
- AIAUSDT: 0/2 cấu hình primary định giá được có net dương so với cash; đây không phải tỷ lệ thành công ngoài mẫu.
- FIGHTUSDT: 0/0 cấu hình primary định giá được có net dương so với cash; đây không phải tỷ lệ thành công ngoài mẫu.

## Tài nguyên và giới hạn

- Backtest wall 2036.3 s; CPU 1957.3 s; peak RSS 1563.4 MiB. Archive download/API collection đo riêng qua manifest và metadata. EVAA normalization chạy đồng thời một phần thời gian, nên wall benchmark không phải phép đo throughput cô lập.
- Test, synthetic và Monte Carlo của ART Phase 1 được giữ nguyên; bộ test hiện tại kiểm tra thêm half-open window, pagination, duplicate/gap và daily mark. Không thay đổi grid hoặc state machine sau kết quả cũ.
- Không có BBO/depth, spread lịch sử, funding, market impact, queue, liquidation hoặc capital ledger. Một đơn vị coin chỉ là chuẩn PnL. Replay giữ khối lượng cố định dù lỗ tích lũy có thể vượt initial notional; đây **không phải** mô phỏng một tài khoản không vay vốn có thể tiếp tục đặt lệnh. Cần sizing theo min notional, vốn dự phòng định trước và quy tắc dừng khi không đủ vốn trước khi diễn giải feasibility kinh tế.
- Ba symbol/cửa sổ do người dùng chọn trước phép chạy này nhưng không là mẫu ngẫu nhiên đại diện. Kết quả là exploratory, không phải Untouched Holdout hoặc bằng chứng lợi nhuận dài hạn. Không nghiên cứu V3 hay triển khai production bot.

## Nguồn chính thức

- [Binance USDⓈ-M market data API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#compressed-aggregate-trades-list): `aggTrades` tối đa 1.000 event/request, IP weight 20.
- [AIAUSDT listing](https://www.binance.com/en/support/announcement/detail/4e7c59d4078e4babbc191c80fe6698e7), [EVAAUSDT listing](https://www.binance.com/en/support/announcement/detail/a77f1232bd7c446796d87a3047e71819), [FIGHTUSDT listing](https://www.binance.com/en/support/announcement/detail/3edd59bc38c147259945b634a1d2c039).
- Archive URL/checksum cụ thể và thời điểm tải nằm trong manifest riêng của từng symbol; API boundary/checksum normalized nằm trong file `2026-12-04.api.json` khi thu thập thành công.

## Biểu đồ

- AIAUSDT: [daily MTM](../../results/art_phase1_targeted/aiausdt_daily_pnl.svg), [equity](../../results/art_phase1_targeted/aiausdt_equity.svg), [drawdown](../../results/art_phase1_targeted/aiausdt_drawdown.svg).
- FIGHTUSDT: [daily MTM](../../results/art_phase1_targeted/fightusdt_daily_pnl.svg), [equity](../../results/art_phase1_targeted/fightusdt_equity.svg), [drawdown](../../results/art_phase1_targeted/fightusdt_drawdown.svg).
