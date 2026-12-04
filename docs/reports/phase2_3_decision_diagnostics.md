# Phase 2.3 — Decision Diagnostics và tính khả thi của baseline

Ngày 04/12/2026. Nghiên cứu này bắt đầu từ commit `9103a67`, giữ nguyên dữ liệu và kết quả [Phase 2.2](phase2_2_market_opportunity.md), gate, D grid, cost proxy và Untouched Holdout. Không có bot hoặc thuật toán giao dịch mới. Các kết quả PnL dùng trade tape, cost round-trip 13 bps, execution latency proxy 1000 ms và decision delay 1 phút; chưa phải fill thực tế.

## 1. Candidate Selection Funnel

Gate Phase 2.2 nguyên bản: optimization 120 phút, validation 60 phút trước quyết định; mỗi D cần ≥2 completed reversals, net expectancy >0, cận dưới mean−1 SE >0; cần hai D liền kề qua optimization, chọn D giữa vùng rồi yêu cầu validation cùng điều kiện. Lượt chẩn đoán xét 21 thời điểm 03–23 UTC/ngày × 14 ngày × 3 coin. Không phân tích những ngày Holdout.

| Bước sống sót tuần tự | Quyết định | Tỷ lệ trên lịch 882 |
|---|---:|---:|
| Có trong lịch | 882 | 100% |
| Đủ dữ liệu optimization/validation | 879 | 99,7% |
| Ít nhất một D có ≥2 completed | 879 | 99,7% |
| Ít nhất một D có Net Expectancy dương | 151 | 17,1% |
| Ít nhất một D có lower bound dương | 25 | 2,8% |
| Có vùng hai D liền kề | 5 | 0,6% |
| Validation đạt | 0 | 0% |

| Lý do cuối cùng | SOL | DOGE | AVAX | Tổng / 882 | Tỷ lệ |
|---|---:|---:|---:|---:|---:|
| Thiếu dữ liệu optimization/validation | 1 | 1 | 1 | 3 | 0,3% |
| Không đủ completed ở mọi D | 0 | 0 | 0 | 0 | 0% |
| Net expectancy âm ở các D còn đủ mẫu | 245 | 249 | 234 | 728 | 82,5% |
| Mean dương nhưng lower bound không đạt | 42 | 39 | 45 | 126 | 14,3% |
| Có D qua riêng lẻ, không có vùng D liền kề | 5 | 4 | 11 | 20 | 2,3% |
| Optimization đạt, validation thất bại | 1 | 1 | 3 | 5 | 0,6% |
| Được chọn | 0 | 0 | 0 | 0 | 0% |

Đây là lý do **loại trừ theo thứ tự** ở cấp quyết định. Ở cấp từng D, thiếu mẫu rất phổ biến: tại D=50, 114/293 cửa sổ đủ dữ liệu AVAX, 191/293 DOGE và 193/293 SOL có <2 completed; D=200 của các coin gần như luôn thiếu mẫu. Vì vậy `0` ở hàng “mọi D thiếu mẫu” không có nghĩa mọi D đủ mẫu: D nhỏ vẫn có giao dịch, nhưng thường expectancy âm. [JSON funnel](../../results/phase2_3/funnel/summary.json) có số lượng và tỷ lệ theo coin, D, ngày, giờ UTC; [quyết định chi tiết](../../results/phase2_3/funnel/decisions.json) ghi metric optimization và validation. Một standard error trên 2–3 giao dịch **không** phải xác nhận thống kê; các trade và cửa sổ còn phụ thuộc nhau.

## 2. Fixed D: bắt buộc giao dịch hay có quyền đứng ngoài

Phase 2.2 chọn `argmax` điểm Training trong D grid mà không có lựa chọn cash. Cả sáu điểm `mean daily return−1 SE` tốt nhất đều âm, nên `argmax` vẫn trả một D “ít xấu nhất”; đó là hành vi của quy tắc, không phải bằng chứng nên giao dịch. Quy tắc chẩn đoán **abstain nếu điểm Training ≤0** sẽ không mở phiên nào ở cả sáu stream; đây là benchmark cash, không phải một edge mới được tối ưu trên Development.

| Coin | Phiên | D Training | Quyết định đủ dữ liệu | Phiên có lệnh | Phiên có lãi / có lệnh | Tổng forced (bps) | Trung bình / phiên có lệnh (bps) |
|---|---:|---:|---:|---:|---:|---:|---:|
| SOL | 30m | 100 | 293 | 17 | 4/17 | −566,0 | −33,3 |
| SOL | 60m | 200 | 279 | 6 | 2/6 | −291,2 | −48,5 |
| DOGE | 30m | 200 | 293 | 1 | 0/1 | −100,4 | −100,4 |
| DOGE | 60m | 150 | 279 | 13 | 4/13 | −365,4 | −28,1 |
| AVAX | 30m | 200 | 293 | 7 | 1/7 | −309,6 | −44,2 |
| AVAX | 60m | 200 | 279 | 12 | 4/12 | −483,0 | −40,3 |

Mỗi coin có thêm một quyết định thiếu dữ liệu trong lịch 294/280 quyết định. Phần lớn quyết định **đủ dữ liệu** là không phát sinh lệnh, không được gộp với phiên lỗ hay phiên lãi. Mean return trên toàn bộ quyết định đủ dữ liệu bằng tổng ở bảng chia 293/279, gồm cả phiên no-trade =0; quyết định thiếu dữ liệu có mẫu số riêng và không được gán return. Kết quả chi tiết trong [feasibility JSON](../../results/phase2_3/feasibility/summary.json). Trung bình có điều kiện ở bảng cho thấy các phiên đã thực sự giao dịch cũng lỗ. Tổng bps là cộng phiên cùng notional, không phải portfolio equity.

## 3. Vì sao k luôn ở biên trên

Không đổi lưới k=0,1–0,5. Trung bình đều 18 ô coin × độ dài phiên × regime trên **Training**:

| k | D được chọn trung bình (bps) | Tỷ lệ phiên có lệnh | Net return trung bình/phiên (bps) |
|---:|---:|---:|---:|
| 0,1 | 14,7 | 98,4% | −204,0 |
| 0,2 | 27,2 | 87,8% | −81,9 |
| 0,3 | 41,1 | 70,4% | −39,2 |
| 0,4 | 54,3 | 53,5% | −24,3 |
| 0,5 | 68,1 | 39,5% | −14,3 |

K lớn hơn chọn D lớn hơn, giảm số phiên có lệnh và giảm lỗ do whipsaw/cost, nhưng return trung bình vẫn âm. Việc mọi ô chọn biên trên phù hợp với **né giao dịch** hơn là bằng chứng volatility scaling tạo edge. Không mở rộng lưới dựa trên Development. [k_boundary.json](../../results/phase2_3/k_boundary.json) có đủ 90 ô k/coin/phiên/regime.

## 4. Trade distribution và cấu trúc sóng

Replay toàn bộ quyết định Fixed D đủ dữ liệu trên Development, đối chiếu return từng phiên với ledger Phase 2.2 ở sai số tuyệt đối <1e−7 bps. Có 73 giao dịch trong 6 stream cộng lại (các stream 30/60 phút có thể chồng lấn, **không** coi 73 giao dịch là quan sát độc lập).

| Coin | Phiên | Số trade | Median net/trade (bps entry) | Tỷ lệ whipsaw* | Median holding (phút) | Top 5% trade lời / tổng phần lời |
|---|---:|---:|---:|---:|---:|---:|
| SOL | 30m | 23 | −22,5 | 95,7% | 7,8 | 48,8% |
| SOL | 60m | 8 | −61,6 | 87,5% | 13,8 | 61,6% |
| DOGE | 30m | 1 | −102,9 | 100% | 12,9 | không có trade lời |
| DOGE | 60m | 17 | −53,3 | 88,2% | 21,3 | 71,5% |
| AVAX | 30m | 8 | −74,5 | 100% | 12,9 | 60,0% |
| AVAX | 60m | 16 | −68,1 | 93,8% | 13,2 | 57,7% |

*Ở đây `whipsaw` là overshoot của **mọi trade** ≤D, gồm cả terminal trade; không phải structural whipsaw rate chỉ trên completed reversals của Phase 2.2. Median overshoot/D lần lượt SOL 0,18/0,21; DOGE 0,13/0,33; AVAX 0,30/0,30 cho phiên 30/60m. Net trade p10/p90, gross vs net win rate, giá và thời gian từng giao dịch trong [trade JSON](../../results/phase2_3/feasibility/fixed_trades.json). D lớn khiến nhiều phiên không giao dịch; khi vào lệnh, đa số trade không tạo overshoot đủ lớn để bù trailing distance và chi phí. Profit concentration ở mẫu ít trade rất không ổn định.

### Điều kiện trước phiên và phân biệt hindsight

Median observed range 120 phút **trước quyết định** cao hơn ở phiên Fixed có lãi so với phiên có lệnh bị lỗ trong nhiều stream: SOL 30m 129 so với 115 bps, DOGE 60m 123 so với 93 bps, AVAX 60m 121 so với 85 bps. Đây là mô tả có nguy cơ selection bias vì chỉ chọn các phiên đã phát sinh lệnh. Overshoot và whipsaw **trong phiên** khác nhau theo kết quả là hindsight, không thể dùng tại thời điểm chọn.

Để kiểm tra khả năng dự báo, hai ngưỡng range tercile được xác định **chỉ trên Training**, rồi cùng Fixed D đó được chấm theo low/mid/high range trên Development. Trong 6 stream, high-range Development có mean return dương ở AVAX 60m (+1,5 bps/69 phiên) và DOGE 60m (+4,5 bps/80 phiên), nhưng tỷ lệ phiên có lãi chỉ 1,4% và 2,5%; bốn stream còn lại high-range mean không dương. Quan hệ Training→Development không nhất quán: chẳng hạn DOGE 60m Training mid-range +3,4 bps còn Development mid-range −5,3 bps. Vì vậy chưa có bằng chứng range trước phiên dự báo edge bền vững. [range_prediction JSON](../../results/phase2_3/feasibility/summary.json) có mọi nhóm và mẫu số; 30/60m và các giờ liền nhau không phải quan sát độc lập.

## 5. Benchmark cùng lịch và giới hạn lấy mẫu

Benchmark random dùng 1.000 lần chọn D đều trên lưới bằng seed cố định; Fixed D và D=200 dùng đúng **cùng decision keys đủ dữ liệu** của Phase 2.2, cost 13 bps và latency 1000 ms. Random median tổng bps của 6 stream nằm từ −8.829 đến −25.531; Fixed tốt hơn random trong 100% 1.000 lần mô phỏng ở mỗi stream, chủ yếu vì ít giao dịch. Nhưng Fixed vẫn lỗ so với cash=0; D=200 đơn giản cũng lỗ ở cả sáu stream và lỗ ít hơn Fixed tại SOL 30m và DOGE 60m. Random uniform D là tham chiếu khả năng tránh overtrading, không phải đối thủ đầu tư mạnh; việc thắng random không chứng minh Trading Edge. [Chi tiết benchmark](../../results/phase2_3/feasibility/summary.json).

Phase 2.2 chỉ bắt đầu quyết định Rolling lúc 03:00 UTC do lookback 120+60 phút được đọc trong cùng ngày. Kiểm tra riêng Fixed D ở mốc nguyên giờ 00–02 UTC trên Development có 41 phiên đủ dữ liệu/stream, chỉ 1–5 phiên có lệnh; mean return có dấu khác nhau theo coin. Đó là một **kiểm tra độ nhạy lịch**, không đủ để khẳng định loại bỏ giờ đầu làm mất edge; Rolling tại các giờ này cần dữ liệu ngày trước và protocol mới. [time_bias.json](../../results/phase2_3/time_bias.json) ghi số phiên/trade/lợi nhuận. Ngày 27/10 có khoảng trống event chung ở ba coin; funnel loại 3 optimization/validation window và Phase 2.2 loại 6 session windows. Không thay phiên thiếu bằng return 0.

## 6. Kết luận có thể kiểm chứng

**Chọn C: dừng đầu tư phát triển baseline Trailing Stop and Reverse cho phiên 30–60 phút theo protocol hiện tại.** Nguyên nhân chính không phải gate quá nghiêm: 82,5% quyết định đã có đủ trade ở ít nhất một D nhưng expectancy âm; Fixed D được chọn từ Training bằng quy tắc bắt buộc giao dịch, khi thực sự vào lệnh vẫn lỗ; vùng D ổn định hiếm và validation không cứu được. Những phiên có lãi nhìn lại không tạo được quy tắc dự báo đủ rõ trước phiên. Không có căn cứ để thêm chỉ báo hoặc ML, và không có lý do mở Untouched Holdout lúc này.

Quyết định này giới hạn ở 3 coin, 35 ngày và trade-price execution proxy. Chưa kiểm định 19 coin, order book, spread, funding, impact hoặc fill thật; vì vậy không kết luận mọi biến thể stop-and-reverse đều không thể sinh lời. Nếu sau này xét hướng A hoặc B, cần **giả thuyết và protocol mới được khóa trước** (universe, training/development/holdout, gate, cost, latency, day-block inference, điều kiện dừng) và ngân sách dữ liệu/tính toán được duyệt độc lập. Phase 2.3 không thay đổi hoặc mở Holdout, không triển khai production Scanner, Trading Bot hay Telegram.
