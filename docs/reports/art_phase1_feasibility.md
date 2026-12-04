# ART Phase 1 — Initial Feasibility

Ngày 05/12/2026. **Exploratory**, trên SOL/DOGE/AVAX 01/10–04/11/2026 UTC đã xem trong các nghiên cứu trước. Không mở Untouched Holdout. Trade tape là fill proxy, không phải bằng chứng khớp lệnh thực tế.

## Quy tắc đã khóa trước kết quả

V0 đảo chiều tại fill exit; V1 đóng về FLAT với E=D; V2 đóng về FLAT với E/D=1,5 hoặc 2. D∈{20,50,100} bps. E tuyệt đối = giá tại lúc bắt đầu chu kỳ FLAT × E/10.000; D tuyệt đối = giá fill entry × D/10.000. E cố định khi FLAT, D cố định trong vị thế. Initial entry của cả ba bản dùng cùng directional change từ giá đầu tiên. Source order và event trùng timestamp được giữ. Không xử lý signal mới trên event fill exit. Latency 0 fill ở chính event signal; latency 1 giây fill ở event đầu tiên sau signal+1 giây, tối đa chờ 10 giây, nếu không thì fail closed. Vị thế chỉ đổi sau fill. Terminal mark và phí exit áp dụng tại event cuối toàn kỳ; không đóng ở biên ngày.

Cost proxy tổng round trip chia đều theo notional tại entry/exit; 0/10/13/20 bps. Một đơn vị coin, không đòn bẩy. Cash = 0 PnL. Daily MTM dùng trade cuối tại hoặc trước mốc ngày. Drawdown cập nhật ở mọi trade event. Funding, bid/ask, depth, market impact và thanh lý chưa mô phỏng.

## Kết quả thực tế — cost 13 bps, latency 0 và 1000 ms

Cấu hình không định giá được ở latency 1000 ms được ghi riêng, không đưa vào bảng lợi nhuận.

| Coin | D | Version | Latency ms | Trades | Net bps/giá đầu | Gross bps | Cost bps | Max DD bps | Time in market |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| SOLUSDT | 20 | V0 | 0 | 7023 | -90434.0 | -9686.6 | 80747.4 | 90458.2 | 100.0% |
| SOLUSDT | 20 | V0 | 1000 | 6357 | -73886.4 | -511.6 | 73374.8 | 73912.3 | 100.0% |
| SOLUSDT | 20 | V1 | 0 | 4586 | -57251.1 | -4485.3 | 52765.8 | 57252.8 | 62.2% |
| SOLUSDT | 20 | V1 | 1000 | 4203 | -48724.7 | -221.1 | 48503.6 | 48726.4 | 62.2% |
| SOLUSDT | 20 | V2_1p5 | 0 | 3206 | -38491.2 | -1615.3 | 36875.8 | 38495.4 | 41.9% |
| SOLUSDT | 20 | V2_1p5 | 1000 | 3038 | -35175.8 | -169.4 | 35006.3 | 35180.8 | 42.1% |
| SOLUSDT | 20 | V2_2 | 0 | 2272 | -25889.3 | +260.9 | 26150.2 | 25903.9 | 27.6% |
| SOLUSDT | 20 | V2_2 | 1000 | 2214 | -25130.5 | +365.9 | 25496.5 | 25149.0 | 27.7% |
| SOLUSDT | 50 | V0 | 0 | 1139 | -13589.8 | -488.6 | 13101.2 | 13680.9 | 99.8% |
| SOLUSDT | 50 | V0 | 1000 | 1137 | -14003.8 | -925.9 | 13077.9 | 14088.1 | 99.8% |
| SOLUSDT | 50 | V1 | 0 | 748 | -8349.0 | +255.9 | 8604.9 | 8443.4 | 61.5% |
| SOLUSDT | 50 | V1 | 1000 | 746 | -8821.8 | -239.7 | 8582.1 | 8913.7 | 61.1% |
| SOLUSDT | 50 | V2_1p5 | 0 | 529 | -6121.8 | -30.5 | 6091.3 | 6290.5 | 40.2% |
| SOLUSDT | 50 | V2_1p5 | 1000 | 525 | -5933.9 | +112.7 | 6046.6 | 6099.2 | 40.5% |
| SOLUSDT | 50 | V2_2 | 0 | 388 | -5302.5 | -840.3 | 4462.2 | 5392.7 | 27.1% |
| SOLUSDT | 50 | V2_2 | 1000 | 385 | -4965.6 | -536.2 | 4429.3 | 5054.1 | 27.5% |
| SOLUSDT | 100 | V0 | 0 | 289 | -3691.0 | -365.9 | 3325.1 | 4164.7 | 99.4% |
| SOLUSDT | 100 | V0 | 1000 | 289 | -3832.4 | -507.4 | 3325.0 | 4325.6 | 99.4% |
| SOLUSDT | 100 | V1 | 0 | 192 | -2428.4 | -221.1 | 2207.3 | 3134.0 | 64.5% |
| SOLUSDT | 100 | V1 | 1000 | 190 | -2311.9 | -128.8 | 2183.2 | 3155.0 | 64.8% |
| SOLUSDT | 100 | V2_1p5 | 0 | 132 | -1226.1 | +290.6 | 1516.6 | 1918.5 | 42.3% |
| SOLUSDT | 100 | V2_1p5 | 1000 | 132 | -1316.8 | +199.9 | 1516.7 | 1994.7 | 42.4% |
| SOLUSDT | 100 | V2_2 | 0 | 89 | -84.0 | +932.7 | 1016.8 | 1130.5 | 27.1% |
| SOLUSDT | 100 | V2_2 | 1000 | 88 | +115.1 | +1119.0 | 1003.9 | 1134.9 | 27.5% |
| DOGEUSDT | 20 | V0 | 0 | 9397 | -159071.3 | -51596.8 | 107474.5 | 159164.2 | 100.0% |
| DOGEUSDT | 20 | V1 | 0 | 5970 | -95598.4 | -27444.4 | 68154.0 | 95680.7 | 61.6% |
| DOGEUSDT | 20 | V2_1p5 | 0 | 4054 | -63299.3 | -17097.4 | 46201.9 | 63352.0 | 42.1% |
| DOGEUSDT | 20 | V2_1p5 | 1000 | 3352 | -38030.4 | -61.4 | 37969.0 | 38082.0 | 42.2% |
| DOGEUSDT | 20 | V2_2 | 0 | 2859 | -45142.6 | -12576.7 | 32565.9 | 45159.4 | 27.3% |
| DOGEUSDT | 20 | V2_2 | 1000 | 2457 | -28487.2 | -651.9 | 27835.3 | 28503.9 | 27.7% |
| DOGEUSDT | 50 | V0 | 0 | 1532 | -32117.1 | -14622.2 | 17494.9 | 32247.9 | 99.9% |
| DOGEUSDT | 50 | V0 | 1000 | 1288 | -16865.6 | -2278.3 | 14587.3 | 16996.4 | 99.9% |
| DOGEUSDT | 50 | V1 | 0 | 973 | -18200.7 | -7111.1 | 11089.6 | 18276.5 | 61.9% |
| DOGEUSDT | 50 | V1 | 1000 | 845 | -10785.8 | -1216.9 | 9568.9 | 10861.6 | 61.8% |
| DOGEUSDT | 50 | V2_1p5 | 0 | 637 | -9628.6 | -2409.5 | 7219.0 | 9695.8 | 39.1% |
| DOGEUSDT | 50 | V2_1p5 | 1000 | 595 | -7090.1 | -357.7 | 6732.4 | 7154.2 | 39.7% |
| DOGEUSDT | 50 | V2_2 | 0 | 446 | -6912.6 | -1862.4 | 5050.1 | 7060.8 | 25.7% |
| DOGEUSDT | 50 | V2_2 | 1000 | 426 | -5786.8 | -970.4 | 4816.4 | 5923.3 | 26.2% |
| DOGEUSDT | 100 | V0 | 0 | 321 | -3912.7 | -272.0 | 3640.7 | 4418.7 | 99.8% |
| DOGEUSDT | 100 | V0 | 1000 | 311 | -2584.1 | +943.9 | 3528.0 | 3076.3 | 99.8% |
| DOGEUSDT | 100 | V1 | 0 | 211 | -1832.8 | +556.6 | 2389.4 | 2457.0 | 61.8% |
| DOGEUSDT | 100 | V1 | 1000 | 205 | -1162.1 | +1158.7 | 2320.8 | 1968.5 | 61.8% |
| DOGEUSDT | 100 | V2_1p5 | 0 | 147 | -752.5 | +914.3 | 1666.8 | 1398.2 | 38.4% |
| DOGEUSDT | 100 | V2_1p5 | 1000 | 144 | -413.1 | +1218.0 | 1631.1 | 1215.7 | 38.5% |
| DOGEUSDT | 100 | V2_2 | 0 | 101 | +418.5 | +1564.0 | 1145.5 | 850.5 | 27.7% |
| DOGEUSDT | 100 | V2_2 | 1000 | 100 | +540.9 | +1675.1 | 1134.2 | 717.7 | 27.9% |
| AVAXUSDT | 20 | V0 | 0 | 12055 | -162614.7 | -22079.8 | 140535.0 | 162646.7 | 100.0% |
| AVAXUSDT | 20 | V1 | 0 | 7891 | -102719.9 | -10776.5 | 91943.4 | 102773.4 | 63.4% |
| AVAXUSDT | 20 | V2_1p5 | 0 | 5663 | -73214.8 | -7297.4 | 65917.4 | 73266.7 | 42.6% |
| AVAXUSDT | 20 | V2_2 | 0 | 4111 | -54772.7 | -6949.0 | 47823.8 | 54863.2 | 29.4% |
| AVAXUSDT | 50 | V0 | 0 | 2121 | -34489.6 | -9792.4 | 24697.2 | 34611.2 | 99.9% |
| AVAXUSDT | 50 | V1 | 0 | 1388 | -20557.0 | -4397.3 | 16159.7 | 20653.4 | 61.8% |
| AVAXUSDT | 50 | V2_1p5 | 0 | 991 | -15463.8 | -3932.7 | 11531.1 | 15519.1 | 41.7% |
| AVAXUSDT | 50 | V2_2 | 0 | 721 | -12860.0 | -4486.9 | 8373.1 | 12946.5 | 27.5% |
| AVAXUSDT | 50 | V2_2 | 1000 | 688 | -9189.2 | -1202.7 | 7986.5 | 9272.0 | 27.9% |
| AVAXUSDT | 100 | V0 | 0 | 547 | -11783.5 | -5405.2 | 6378.3 | 11992.4 | 99.9% |
| AVAXUSDT | 100 | V0 | 1000 | 501 | -5403.4 | +427.1 | 5830.5 | 5996.6 | 99.9% |
| AVAXUSDT | 100 | V1 | 0 | 356 | -5961.4 | -1809.0 | 4152.4 | 6396.5 | 63.5% |
| AVAXUSDT | 100 | V1 | 1000 | 330 | -2366.0 | +1478.9 | 3844.9 | 3095.8 | 64.0% |
| AVAXUSDT | 100 | V2_1p5 | 0 | 247 | -3653.9 | -777.4 | 2876.5 | 4254.5 | 43.9% |
| AVAXUSDT | 100 | V2_1p5 | 1000 | 232 | -1062.4 | +1636.2 | 2698.6 | 1969.8 | 44.1% |
| AVAXUSDT | 100 | V2_2 | 0 | 165 | -374.1 | +1539.2 | 1913.3 | 1109.9 | 30.1% |
| AVAXUSDT | 100 | V2_2 | 1000 | 163 | +142.4 | +2031.3 | 1888.9 | 1084.3 | 30.3% |

## Phân rã so với V0 — cùng coin và D

Δ Net = Δ Gross − Δ Cost, đơn vị bps trên notional ban đầu. Giảm lỗ do đứng ngoài vẫn là Δ Gross, không tự động là Trading Edge.

| Coin | D | Version | Latency ms | Δ Gross | Δ Cost | Δ Net |
|---|---:|---|---:|---:|---:|---:|
| SOLUSDT | 20 | V1 | 0 | +5201.3 | -27981.7 | +33183.0 |
| SOLUSDT | 20 | V1 | 1000 | +290.6 | -24871.2 | +25161.7 |
| SOLUSDT | 20 | V2_1p5 | 0 | +8071.2 | -43871.6 | +51942.9 |
| SOLUSDT | 20 | V2_1p5 | 1000 | +342.2 | -38368.4 | +38710.7 |
| SOLUSDT | 20 | V2_2 | 0 | +9947.5 | -54597.3 | +64544.7 |
| SOLUSDT | 20 | V2_2 | 1000 | +877.6 | -47878.3 | +48755.9 |
| SOLUSDT | 50 | V1 | 0 | +744.5 | -4496.3 | +5240.8 |
| SOLUSDT | 50 | V1 | 1000 | +686.1 | -4495.8 | +5182.0 |
| SOLUSDT | 50 | V2_1p5 | 0 | +458.1 | -7009.9 | +7468.0 |
| SOLUSDT | 50 | V2_1p5 | 1000 | +1038.5 | -7031.3 | +8069.9 |
| SOLUSDT | 50 | V2_2 | 0 | -351.7 | -8638.9 | +8287.2 |
| SOLUSDT | 50 | V2_2 | 1000 | +389.7 | -8648.6 | +9038.2 |
| SOLUSDT | 100 | V1 | 0 | +144.9 | -1117.8 | +1262.6 |
| SOLUSDT | 100 | V1 | 1000 | +378.7 | -1141.9 | +1520.5 |
| SOLUSDT | 100 | V2_1p5 | 0 | +656.5 | -1808.4 | +2464.9 |
| SOLUSDT | 100 | V2_1p5 | 1000 | +707.3 | -1808.4 | +2515.7 |
| SOLUSDT | 100 | V2_2 | 0 | +1298.7 | -2308.3 | +3607.0 |
| SOLUSDT | 100 | V2_2 | 1000 | +1626.4 | -2321.1 | +3947.5 |
| DOGEUSDT | 20 | V1 | 0 | +24152.4 | -39320.5 | +63472.9 |
| DOGEUSDT | 20 | V2_1p5 | 0 | +34499.5 | -61272.6 | +95772.0 |
| DOGEUSDT | 20 | V2_2 | 0 | +39020.1 | -74908.6 | +113928.7 |
| DOGEUSDT | 50 | V1 | 0 | +7511.1 | -6405.4 | +13916.5 |
| DOGEUSDT | 50 | V1 | 1000 | +1061.4 | -5018.5 | +6079.9 |
| DOGEUSDT | 50 | V2_1p5 | 0 | +12212.7 | -10275.9 | +22488.6 |
| DOGEUSDT | 50 | V2_1p5 | 1000 | +1920.6 | -7854.9 | +9775.5 |
| DOGEUSDT | 50 | V2_2 | 0 | +12759.8 | -12444.8 | +25204.6 |
| DOGEUSDT | 50 | V2_2 | 1000 | +1307.9 | -9771.0 | +11078.9 |
| DOGEUSDT | 100 | V1 | 0 | +828.6 | -1251.3 | +2079.9 |
| DOGEUSDT | 100 | V1 | 1000 | +214.8 | -1207.2 | +1422.0 |
| DOGEUSDT | 100 | V2_1p5 | 0 | +1186.2 | -1973.9 | +3160.2 |
| DOGEUSDT | 100 | V2_1p5 | 1000 | +274.1 | -1896.9 | +2170.9 |
| DOGEUSDT | 100 | V2_2 | 0 | +1836.0 | -2495.2 | +4331.2 |
| DOGEUSDT | 100 | V2_2 | 1000 | +731.2 | -2393.8 | +3125.0 |
| AVAXUSDT | 20 | V1 | 0 | +11303.3 | -48591.6 | +59894.8 |
| AVAXUSDT | 20 | V2_1p5 | 0 | +14782.3 | -74617.5 | +89399.9 |
| AVAXUSDT | 20 | V2_2 | 0 | +15130.8 | -92711.2 | +107842.0 |
| AVAXUSDT | 50 | V1 | 0 | +5395.1 | -8537.5 | +13932.6 |
| AVAXUSDT | 50 | V2_1p5 | 0 | +5859.7 | -13166.1 | +19025.8 |
| AVAXUSDT | 50 | V2_2 | 0 | +5305.5 | -16324.1 | +21629.6 |
| AVAXUSDT | 100 | V1 | 0 | +3596.1 | -2225.9 | +5822.0 |
| AVAXUSDT | 100 | V1 | 1000 | +1051.8 | -1985.7 | +3037.4 |
| AVAXUSDT | 100 | V2_1p5 | 0 | +4627.8 | -3501.8 | +8129.6 |
| AVAXUSDT | 100 | V2_1p5 | 1000 | +1209.1 | -3131.9 | +4341.0 |
| AVAXUSDT | 100 | V2_2 | 0 | +6944.4 | -4465.0 | +11409.4 |
| AVAXUSDT | 100 | V2_2 | 1000 | +1604.2 | -3941.6 | +5545.8 |

## Cấu hình không định giá được

36 / 288 cấu hình bị loại bởi quy tắc fill tối đa 10 giây đã khóa trước khi xem PnL. Không suy kết quả primary từ các cấu hình này. Chi tiết trong `summary.json`.

- DOGEUSDT D=20 V0 latency=1000 ms: Unpriced exit fill: gap 11051 ms
- DOGEUSDT D=20 V1 latency=1000 ms: Unpriced exit fill: gap 11051 ms
- AVAXUSDT D=20 V0 latency=1000 ms: Unpriced exit fill: gap 10725 ms
- AVAXUSDT D=20 V1 latency=1000 ms: Unpriced entry fill: gap 10462 ms
- AVAXUSDT D=20 V2_1p5 latency=1000 ms: Unpriced entry fill: gap 10659 ms
- AVAXUSDT D=20 V2_2 latency=1000 ms: Unpriced exit fill: gap 10731 ms
- AVAXUSDT D=50 V0 latency=1000 ms: Unpriced exit fill: gap 13042 ms
- AVAXUSDT D=50 V1 latency=1000 ms: Unpriced entry fill: gap 13042 ms
- AVAXUSDT D=50 V2_1p5 latency=1000 ms: Unpriced entry fill: gap 10295 ms

## Monte Carlo

100 đường mỗi quá trình, 2.000 event/đường, cùng đường giá cho V0/V1/V2. Random walk cộng không drift, drift dương, mean reversion và chế độ drift đổi dấu. Bảng là mean gross bps trên giá đầu; standard error theo đường giá. Đây là kiểm tra logic, không là bằng chứng về thị trường Binance.

| Process | V0 | V1 | V2 E/D=1,5 | V2 E/D=2 |
|---|---:|---:|---:|---:|
| random_walk | +46.9 ± 80.1 | +69.2 ± 65.0 | +45.0 ± 58.1 | +53.8 ± 50.5 |
| drift | +516.6 ± 76.0 | +823.0 ± 69.3 | +776.0 ± 61.9 | +672.7 ± 52.3 |
| mean_reverting | -1232.9 ± 87.4 | -1587.7 ± 63.9 | -1391.1 ± 52.9 | -1225.1 ± 46.1 |
| regime_switching | +1468.4 ± 100.8 | +1768.4 ± 94.8 | +1612.7 ± 87.3 | +1443.2 ± 77.1 |

## Đường giá tổng hợp — D=100 bps, cost=0

Số trong ô: net PnL giá đơn vị / số trade (kể cả terminal). Cùng đường giá cho mọi phiên bản; các kịch bản dùng để phát hiện sai logic, không được dùng để chọn tham số thị trường.

| Scenario | V0 | V1 | V2 1,5 | V2 2 |
|---|---:|---:|---:|---:|
| uptrend | +5.0 / 1 | +5.0 / 1 | +4.0 / 1 | +4.0 / 1 |
| downtrend | +5.0 / 1 | +5.0 / 1 | +4.0 / 1 | +4.0 / 1 |
| wide_sideway | -18.0 / 6 | -10.0 / 3 | -10.0 / 3 | -10.0 / 3 |
| narrow_sideway | +0.0 / 0 | +0.0 / 0 | +0.0 / 0 | +0.0 / 0 |
| pullback_trend | -16.0 / 7 | -4.0 / 4 | -4.0 / 4 | -4.0 / 4 |
| whipsaw | -2.0 / 4 | -2.0 / 3 | -1.0 / 2 | -1.0 / 2 |
| spike_gap | -5.0 / 3 | -3.0 / 2 | -7.0 / 2 | -7.0 / 2 |
| regime_change | -5.0 / 4 | -4.0 / 3 | -6.0 / 3 | -6.0 / 3 |

## Chẩn đoán kết quả và quyết định

- V1/V2 giảm turnover và time in market so với V0, do đó giảm phần lớn chi phí. Nhiều cấu hình vẫn lỗ sâu; tiết kiệm phí không đủ để xác nhận edge.
- Ở primary 13 bps, latency 1000 ms, 3/27 cấu hình định giá được có net dương: SOL +115,1, DOGE +540,9 và AVAX +142,4 bps/giá đầu, đều tại V2 E/D=2, D=100. Đây là cấu hình trong grid khóa trước nhưng được nhận diện sau khi xem kết quả exploratory, không phải kết quả chọn tham số ngoài mẫu.
- Cùng cấu hình tại latency 0 ms: SOL −84,0, DOGE +418,5, AVAX −374,1 bps/giá đầu. Tại cost 20 bps và latency 1000 ms cả ba đều âm (−425,5/−69,8/−874,7). Lợi nhuận mỏng và phụ thuộc fill proxy/chi phí.
- Ở D=100, E/D=2, latency 1000 ms, Δ Gross so V0 dương ở cả ba coin (+1626/+731/+1604 bps), đồng thời Δ Cost âm (−2321/−2394/−3942 bps). Vì vậy cải thiện tương đối có cả thành phần đường giá và tiết kiệm phí; chưa xác định phần nào bền vững ngoài mẫu.
- **Inconclusive cho Trading Edge; No-Go với V3 và production hiện tại.** Hợp lý nhất là khóa riêng cấu hình V2 D=100, E/D=2 và protocol fill/capital trước khi kiểm tra dữ liệu mới độc lập. Không dùng dữ liệu này để mở rộng grid hay chọn k volatility.

## Benchmark tài nguyên

- Wall time lượt chạy cuối (resume từ checkpoint 6 cấu hình): 1065.5 s.
- Peak RSS: 215.4 MiB.
- Thời gian load và replay từng cấu hình có trong results.csv. Mỗi coin được đọc một lần vào array, không giảm độ phân giải.

## Giới hạn

Kết quả chỉ so sánh cấu trúc chiến lược trên dữ liệu exploratory. Cải thiện tương đối so với V0, lợi nhuận dương so với cash và khả năng duy trì ngoài mẫu là ba điều kiện khác nhau. Chưa có kiểm định trên dữ liệu độc lập cho ART. Long-wave capture là proxy tỷ lệ gross thắng trên tổng MFE của trades, dùng hindsight chỉ để mô tả, không làm tín hiệu.

Không có BBO/depth/funding, stop-market có thể trượt xa hơn giá trade, daily MTM ở trade cuối trước biên ngày, dữ liệu đã xem trước đây, các cấu hình cùng tape phụ thuộc nhau, Monte Carlo process giả định đơn giản. PnL bps chia cho giá đầu của một đơn vị coin, **không phải tỷ suất sinh lời trên vốn tài khoản**; replay không mô phỏng margin/capital adequacy dù không nhân đòn bẩy. Cần khóa vốn dự phòng và kiểm tra khả năng duy trì một đơn vị vị thế trước khi diễn giải kết quả như chiến lược không vay vốn. Chart equity/drawdown dùng latency 0 ms để đủ bốn phiên bản. Kết quả phụ cost/latency có trong CSV/JSON.

## Biểu đồ

- AVAXUSDT: [equity](../../results/art_phase1/avaxusdt_equity.svg), [daily drawdown](../../results/art_phase1/avaxusdt_drawdown.svg) tại D=50, cost 13 bps, latency 0 ms; đủ bốn phiên bản để so sánh.
- DOGEUSDT: [equity](../../results/art_phase1/dogeusdt_equity.svg), [daily drawdown](../../results/art_phase1/dogeusdt_drawdown.svg) tại D=50, cost 13 bps, latency 0 ms; đủ bốn phiên bản để so sánh.
- SOLUSDT: [equity](../../results/art_phase1/solusdt_equity.svg), [daily drawdown](../../results/art_phase1/solusdt_drawdown.svg) tại D=50, cost 13 bps, latency 0 ms; đủ bốn phiên bản để so sánh.
