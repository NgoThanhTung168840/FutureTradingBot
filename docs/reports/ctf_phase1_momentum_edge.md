# CTF Phase 1 — Momentum Edge Experiment

Ngày 04/12/2026. **Exploratory research**, không phải confirmatory holdout. SOL/DOGE/AVAX 01/10–04/11/2026 từng được xem trong nghiên cứu cũ; Untouched Holdout cũ không được mở. Đây là trade-tape reference, không phải fill có thể thực thi.

## Quy tắc và dữ liệu

Nến 5 phút dựng từ full-resolution aggTrades; close nến đã đóng vượt high/low 12 nến trước, RVOL = volume nến tín hiệu / mean 24 nến trước, filter ≥1,5. Event lặp trong 60 phút bị chặn. Fill proxy là trade đầu tại/sau tín hiệu hoặc exit horizon cộng latency; chờ tối đa 10 giây, loại gap trade >60 giây. Chi phí trọn vòng 10/13/20 bps; 0/1000 ms latency. Horizon chính 30 phút, 13 bps, 1000 ms. [Protocol](../research/conditional_trend_following_event_study.md).

| Coin | Nến | Breakout không chồng lấn | Control unmatched | Ngày có nến hợp lệ |
|---|---:|---:|---:|---:|
| SOLUSDT | 10,080 | 492 | 1 | 35 |
| DOGEUSDT | 10,080 | 477 | 0 | 35 |
| AVAXUSDT | 10,080 | 495 | 0 | 35 |

## Primary 30 phút: 13 bps, 1000 ms — Development

CI 95% được resample theo ngày UTC chung cho ba coin. B là tập con A, không phải mẫu độc lập. C_A là control matched của A; các cặp unmatched và unpriced không bị gán return 0.

| Coin | Hướng | Nhóm | Event / priced | Net mean (bps) | CI 95% | Net win rate | False breakout gross |
|---|---|---|---:|---:|---|---:|---:|
| SOLUSDT | SHORT | A | 101/101 | -8.22 | [-14.49, -0.34] | 29.7% | 54.5% |
| SOLUSDT | SHORT | B | 45/45 | -15.63 | [-26.62, -4.25] | 22.2% | 57.8% |
| SOLUSDT | SHORT | C_A | 101/101 | 3.25 | [-2.88, 8.87] | 47.5% | 31.7% |
| SOLUSDT | LONG | A | 91/91 | -17.61 | [-22.60, -12.09] | 29.7% | 52.7% |
| SOLUSDT | LONG | B | 42/42 | -23.88 | [-30.73, -14.11] | 16.7% | 57.1% |
| SOLUSDT | LONG | C_A | 90/90 | -2.13 | [-11.45, 6.43] | 50.0% | 33.3% |
| SOLUSDT | ALL | A | 192/192 | -12.67 | [-17.10, -7.74] | 29.7% | 53.6% |
| SOLUSDT | ALL | B | 87/87 | -19.61 | [-27.06, -11.48] | 19.5% | 57.5% |
| SOLUSDT | ALL | C_A | 191/191 | 0.71 | [-4.70, 6.41] | 48.7% | 32.5% |
| DOGEUSDT | SHORT | A | 95/94 | -12.86 | [-22.27, -2.28] | 33.0% | 54.3% |
| DOGEUSDT | SHORT | B | 51/51 | -7.30 | [-25.00, 9.06] | 43.1% | 51.0% |
| DOGEUSDT | SHORT | C_A | 95/94 | -3.58 | [-11.71, 5.29] | 45.7% | 40.4% |
| DOGEUSDT | LONG | A | 94/94 | -9.94 | [-16.93, -1.22] | 28.7% | 55.3% |
| DOGEUSDT | LONG | B | 39/39 | -6.40 | [-20.25, 13.61] | 25.6% | 56.4% |
| DOGEUSDT | LONG | C_A | 94/94 | 6.05 | [-1.74, 15.12] | 53.2% | 27.7% |
| DOGEUSDT | ALL | A | 189/188 | -11.40 | [-18.10, -4.13] | 30.9% | 54.8% |
| DOGEUSDT | ALL | B | 90/90 | -6.91 | [-19.97, 7.37] | 35.6% | 53.3% |
| DOGEUSDT | ALL | C_A | 189/188 | 1.23 | [-5.17, 8.35] | 49.5% | 34.0% |
| AVAXUSDT | SHORT | A | 105/104 | -8.85 | [-14.59, -1.81] | 38.5% | 51.0% |
| AVAXUSDT | SHORT | B | 50/50 | 2.06 | [-14.58, 21.74] | 52.0% | 40.0% |
| AVAXUSDT | SHORT | C_A | 105/105 | 17.81 | [7.50, 29.82] | 51.4% | 30.5% |
| AVAXUSDT | LONG | A | 88/88 | -6.79 | [-19.61, 7.33] | 34.1% | 52.3% |
| AVAXUSDT | LONG | B | 28/28 | -12.52 | [-24.57, 0.71] | 35.7% | 57.1% |
| AVAXUSDT | LONG | C_A | 88/86 | 17.51 | [4.49, 31.19] | 60.5% | 30.2% |
| AVAXUSDT | ALL | A | 193/192 | -7.91 | [-14.82, 0.32] | 36.5% | 51.6% |
| AVAXUSDT | ALL | B | 78/78 | -3.17 | [-15.91, 12.12] | 46.2% | 46.2% |
| AVAXUSDT | ALL | C_A | 193/191 | 17.68 | [9.20, 27.52] | 55.5% | 30.4% |
| ALL | SHORT | A | 301/299 | -9.90 | [-14.88, -4.06] | 33.8% | 53.2% |
| ALL | SHORT | B | 146/146 | -6.66 | [-18.70, 5.63] | 39.7% | 49.3% |
| ALL | SHORT | C_A | 301/300 | 6.20 | [-0.27, 12.59] | 48.3% | 34.0% |
| ALL | LONG | A | 273/273 | -11.48 | [-17.67, -4.72] | 30.8% | 53.5% |
| ALL | LONG | B | 109/109 | -14.71 | [-21.75, -6.88] | 24.8% | 56.9% |
| ALL | LONG | C_A | 272/270 | 6.97 | [-0.73, 15.65] | 54.4% | 30.4% |
| ALL | ALL | A | 574/572 | -10.65 | [-15.18, -5.79] | 32.3% | 53.3% |
| ALL | ALL | B | 255/255 | -10.10 | [-18.24, -1.24] | 33.3% | 52.5% |
| ALL | ALL | C_A | 573/570 | 6.57 | [0.83, 13.14] | 51.2% | 32.3% |

## Horizon comparison — Development, cả ba coin/hướng

| Horizon | A net | B net | C matched net | A count | B count | A−C paired net | B−(A\B) net |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5m | -11.56 | -11.16 | 4.86 | 572 | 255 | -16.39 | 0.73 |
| 15m | -11.00 | -10.42 | 6.00 | 572 | 255 | -17.08 | 1.04 |
| 30m | -10.65 | -10.10 | 6.57 | 572 | 255 | -17.26 | 1.00 |
| 60m | -8.54 | -8.16 | 8.27 | 568 | 251 | -17.16 | 0.68 |

![Net forward return](../../results/ctf_phase1/forward_return.svg)

![MFE and MAE](../../results/ctf_phase1/mfe_mae.svg)

MFE/MAE chỉ mô tả đường giá, không phải giá thoát có thể khớp. Bảng đầy đủ theo coin/hướng/horizon/cost/latency, distribution, concentration, unmatched/unpriced và CI trong [summary.json](../../results/ctf_phase1/summary.json); [event ledger](../../results/ctf_phase1/event_ledger.csv) và [match ledger](../../results/ctf_phase1/match_ledger.csv) cho phép đối chiếu từng event.

## Primary comparisons và sensitivity

Development A gross/net 2.35/-10.65 bps/event, net CI [-15.18, -5.79]; B gross/net 2.90/-10.10, net CI [-18.24, -1.24]. Paired A−C: -17.26 bps, CI [-21.06, -13.63], 569 cặp. B−(A\B): 1.00 bps, CI [-7.49, 9.47].

A: mean MFE/MAE 38.77/30.02 bps; net p10/median/p90 -58.94/-14.11/36.36 bps. Top 1%/5% event lời chiếm 10.9%/30.0% tổng net dương. B: mean MFE/MAE 43.07/31.79 bps, top 5% chiếm 31.3%. A có 2 unpriced {'split_boundary': 2}; C_A có 3 unpriced.

| Cost | Latency | A net | B net | C matched net | A−C |
|---:|---:|---:|---:|---:|---:|
| 10 | 0 ms | -7.78 | -7.29 | 9.51 | -17.40 |
| 10 | 1000 ms | -7.65 | -7.10 | 9.57 | -17.26 |
| 13 | 0 ms | -10.78 | -10.29 | 6.51 | -17.40 |
| 13 | 1000 ms | -10.65 | -10.10 | 6.57 | -17.26 |
| 20 | 0 ms | -17.78 | -17.29 | -0.49 | -17.40 |
| 20 | 1000 ms | -17.65 | -17.10 | -0.43 | -17.26 |

## Tính hợp lệ và giới hạn

Match cùng symbol, hướng, giờ UTC, volatility tercile học trên Training; chọn control gần ngày nhất trong cùng split, không nhìn forward return. Hướng control được gán từ breakout ở mốc khác: C chỉ là benchmark thống kê, không phải chính sách giao dịch độc lập. Một breakout có thể xuất hiện **sau mốc control trong forward horizon**; loại các control đó sẽ dùng tương lai, nên chênh lệch A−C có thể bị ảnh hưởng bởi sự kiện tiếp theo. A−cash âm là phép đo trực tiếp hơn. Control có thể thuộc ngày khác; bootstrap dùng ngày quan sát của từng leg trên lịch UTC chung across coins. Event ở biên split bị ghi unpriced. Mỗi coin có 30 **mốc xét signal** bị loại vì nến hiện tại hoặc 24 nến warm-up không hợp lệ; 35 ngày có nến hợp lệ không có nghĩa mọi nến trong ngày đều đầy đủ. Không coi event cùng ngày, hai hướng hay các horizon là độc lập. CI resample 5.000 lần ở cấu hình primary, 1.000 lần ở secondary, seed cố định; Development 14 ngày còn dưới feasibility floor đề xuất 20 ngày, và các CI chưa điều chỉnh cho mọi bảng phụ. Kết quả này không có holdout sạch.

Benchmark tài nguyên: wall 188.1 giây, CPU 184.3 giây, peak RSS 316.6 MB trên máy local. Số liệu là một lượt xử lý, không ngoại suy tuyến tính cho 19 coin.

## Kết luận

**No-Go cho việc phát triển chiến lược/bot ở cấu hình hiện tại.** Cash benchmark = 0 bps. A và B primary đều âm, paired A−C âm, nên **không chạy human decision delay sensitivity**: điều kiện kích hoạt ở yêu cầu Phase 1 không đạt. Không chọn lại timeframe/lookback/RVOL/horizon theo lát cắt phụ. Human delay khác execution latency đã đo; nếu một protocol mới từng yêu cầu nó, tín hiệu vẫn ở T và exit horizon neo T+h+L. Chưa xây trailing exit, TP/SL, sizing hay bot. Nếu cần xác nhận một giả thuyết khác, phải khóa protocol và lấy dữ liệu mới độc lập.
