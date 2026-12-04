# Nghiên cứu chiến lược trailing stop và đảo chiều trên Crypto Futures

Ngày 04/12/2026. Phạm vi: chiến lược cơ sở do người dùng xác định, không phải thuật toán đã xác minh từ video. Các con số mô phỏng là ví dụ tổng hợp, **không phải backtest hay dự báo lợi nhuận**.

## 1. Kết luận nghiên cứu

Chiến lược là một quy tắc **trend following theo sự kiện directional change**: đảo vị thế sau khi giá đi ngược cực trị gần nhất một khoảng `D`. Nó hợp lý về mặt cơ chế, nhưng trailing stop và stop-and-reverse **không tự sinh lợi thế thống kê**. Trong mô hình giá martingale, chiến lược tự tài trợ, vị thế hữu hạn và thời hạn hữu hạn, kỳ vọng PnL theo giá bằng 0 trước chi phí, âm sau chi phí dương. Muốn có kỳ vọng ròng dương cần sự tiếp diễn giá sau tín hiệu, cấu trúc sóng đủ lớn, hoặc một nguồn lợi ích khác lớn hơn toàn bộ phí và tổn thất khớp lệnh. Điều này phải được kiểm định trên dữ liệu Crypto Futures ở đúng độ phân giải và quy tắc thực thi.

Mô phỏng minh họa 10 đường giá cho thấy cả thắng lớn và thua liên tục. Kết quả ấy chỉ kiểm tra logic kế toán; không ước lượng xác suất các đường giá xuất hiện. Đặc biệt, đường giá có spike được nội suy và khớp đúng ngưỡng cho lãi `+105,2`, nhưng nếu các bước là gap và lệnh stop-market khớp ở giá đầu tiên sau gap, cùng các mốc giá có thể cho `-134,8` đơn vị tiền. Chênh lệch này cho thấy rủi ro mô hình thực thi là trọng yếu.

## 2. Quy tắc và bản chất kinh tế

Giả sử giá tham chiếu là `P0`, khối lượng cố định `Q`, khoảng đảo chiều cố định `D` (đơn vị giá), và chỉ có một vị thế ròng. Chưa có vị thế: giá chạm `P0+D` thì LONG, chạm `P0-D` thì SHORT. Khi LONG, `H` là mức cao nhất từ lúc vào lệnh, `S=H-D`; khi SHORT, `L` là mức thấp nhất, `S=L+D`. `S` chỉ di chuyển theo chiều có lợi. Chạm `S` thì đóng vị thế hiện tại và mở vị thế đối diện với cùng `Q`. Không có TP cố định, grid, DCA hay martingale khối lượng. Quy tắc thực thi giả định khớp đúng `S` trong phân tích đầu tiên.

Đây là trend following vì vị thế được giữ theo chiều của chuyển động vừa xác nhận. Nó cũng là một dạng momentum có tín hiệu dựa trên **biên độ đảo chiều** thay vì thời gian cố định. `D` tạo ra sự kiện *directional change*; đoạn đi tiếp sau sự kiện thường gọi là *overshoot*. Việc giá vừa đi `D` không bảo đảm nó sẽ đi tiếp. Bot không dự đoán bằng mô hình dự báo tường minh, nhưng **ngầm đặt cược rằng chuyển động sau tín hiệu đủ dai dẳng** để bù phần giá bị bỏ lỡ, phần trả lại và chi phí. Trailing stop quyết định điểm thoát và rủi ro theo đường giá; bản thân nó không làm kỳ vọng martingale thành dương.

Giữ vị thế liên tục giúp không bỏ lỡ cú chuyển động tiếp theo sau đảo chiều và không phải xác định thời điểm tái gia nhập. Đổi lại, bot buộc phải chịu rủi ro giá, funding và thanh lý ở cả những giai đoạn tín hiệu không có thông tin; khi thị trường nhiễu, nó mua sau nhịp tăng và bán sau nhịp giảm lặp lại.

## 3. Kế toán PnL theo từng vị thế

Gọi `E_i` là giá vào, `X_i` là giá thoát, `q_i=+Q` cho LONG và `q_i=-Q` cho SHORT. PnL theo giá của vị thế `i` là `G_i=q_i(X_i-E_i)`. Nếu `C_i` là toàn bộ chi phí vào và ra, quy đổi thành đơn vị giá trên một coin, và `F_i` là funding ròng bằng tiền (dương khi nhận), thì:

`N_i = q_i(X_i-E_i) - Q C_i + F_i`.

Đối với LONG vào `E`, đỉnh sau vào `H`, thoát đúng `H-D`, đặt `M=H-E >= 0`: `G_LONG=Q(M-D)`. SHORT vào `E`, đáy sau vào `L`, thoát đúng `L+D`, `M=E-L`: `G_SHORT=Q(M-D)`. Nếu vừa vào đã đảo chiều `D`, `M=0` và lỗ gộp `QD`, lỗ ròng `Q(D+C)` nếu funding bằng 0. Gap có thể làm lỗ lớn hơn `QD`.

Đối với một sóng từ cực trị trước `B` đến cực trị mới `T` có biên độ `A=|T-B|`, giả sử bot chỉ vào sau khi rời `B` đúng `D`, tức `E=B±D`, và thoát trước `T` đúng `D`. Khi đó `M=A-D` và `N=Q(A-2D-C)`: bỏ lỡ `D` lúc vào, trả lại `D` lúc thoát. Cần `A>2D+C` để riêng sóng đó có lãi ròng. **Công thức này không áp dụng khi lệnh đã mở ngay tại `B`.** Nếu vào tại cực trị, `M=A`, nên `N=Q(A-D-C)`. Tổng quát hơn, nếu vào cách cực trị đầu `d_in`, thoát cách cực trị cuối `d_out`, và sai lệch khớp bất lợi `e`, thì `N=Q(A-d_in-d_out-e-C)+F`. Ở mô hình cơ sở, `d_out=D`, còn `d_in` phụ thuộc trạng thái trước đó và cách định nghĩa một “sóng”.

Ví dụ vào LONG 100, đỉnh 105, `D=0,5`, `Q=10`: thoát 104,5, lãi gộp 45. Đây là `Q(M-D)` hoặc `Q(A-D)` nếu lấy cực trị đầu là 100; không phải `Q(A-2D)`.

Sau `n` vị thế đã đóng và một vị thế cuối được đánh dấu theo giá cuối kỳ, tổng PnL là `Σ q_i(X_i-E_i) - QΣ C_i + ΣF_i`. Phải tính cả vị thế cuối, nếu không báo cáo có thể giấu lỗ chưa chốt. Nếu bắt đầu và kết thúc ở trạng thái không có vị thế, công thức vẫn như trên với vị thế cuối được đóng thật.

## 4. Expected value và điều kiện hòa vốn

Nếu một vị thế có xác suất thắng `p`, lãi gộp trung bình của nhóm thắng `W>0`, lỗ gộp trung bình theo trị tuyệt đối của nhóm thua `L>0`, và chi phí cố định mỗi vị thế `QC`, thì:

`EV_net = pW - (1-p)L - QC + E[F]`.

Không funding, tỷ lệ thắng hòa vốn là `p*=(L+QC)/(W+L)`. Nếu đã định nghĩa `W_net` và `L_net` **sau chi phí**, thì `p*=L_net/(W_net+L_net)`. Ví dụ `W=3QD`, `L=QD`, `C=0,2D`, cần `p>(1,2)/(4)=30%`. Tỷ lệ thắng cao không đủ: khi `W<L`, ngưỡng hòa vốn có thể rất cao. Ngược lại, tỷ lệ thắng thấp vẫn có thể sinh lời nếu `W` đủ lớn. Các công thức theo vị thế này cần thận trọng khi vị thế không độc lập và thời gian giữ rất khác nhau; nên đánh giá cả lợi nhuận theo thời gian và drawdown.

`Profit Factor = tổng lãi ròng của các vị thế có lãi / |tổng lỗ ròng của các vị thế lỗ|`. PF > 1 là điều kiện kết quả mẫu có lãi, chưa chứng minh kỳ vọng tương lai dương. Nếu không có vị thế lỗ, PF không xác định hoặc vô hạn trong mẫu; điều đó không phải bằng chứng chắc chắn. `Average Win`, `Average Loss`, tỷ lệ thắng và PF phải tính trên **cùng một quy ước chi phí và xử lý vị thế cuối**.

Nếu có `N` vị thế và chi phí trọn vòng cố định `QC`, tổng lãi gộp tối thiểu để hòa vốn là `NQC - ΣF_i`. Chi phí hòa vốn tối đa trên một coin mỗi vị thế là `C_max = G_total/(NQ) + ΣF_i/(NQ)` khi `N>0`. `C_max<=0` nghĩa là đường giá đã không có lãi gộp. Tăng tần suất `N` làm tổng phí tăng tuyến tính trong mô hình này, trong khi lợi nhuận gộp không nhất thiết tăng.

## 5. Chứng minh ranh giới martingale

Xét giá tham chiếu `P_t` là martingale theo thông tin có sẵn trước mỗi bước: `E[P_{t+1}-P_t | F_t]=0`. Vị thế `q_t∈{-Q,0,+Q}` do quy tắc trailing quyết định từ `F_t`, tức không biết trước bước giá tiếp theo. Trong thời hạn hữu hạn `T`, với các điều kiện khả tích phù hợp:

`E[G_T] = E[Σ_(t=0)^(T-1) q_t(P_(t+1)-P_t)] = Σ E[q_t E[ΔP_(t+1)|F_t]] = 0`.

Vì vậy, **trên giá martingale không có thông tin dự báo, đảo chiều và trailing không tạo lợi nhuận kỳ vọng theo giá**. Sau phí dương và số lần giao dịch kỳ vọng dương, `E[N_T]<0` nếu không có nguồn lợi khác như funding nhận được. Định lý không nói mọi đường giá đều lỗ; một đường random walk cụ thể có thể lãi lớn. Nó cũng không áp dụng nguyên xi nếu giá tham chiếu có drift, vị thế phụ thuộc thông tin dự báo thực sự, có funding, giá giao dịch khác giá tham chiếu, hoặc chiến lược bị dừng bằng quy tắc làm thay đổi ràng buộc rủi ro. Các điều kiện đó cần được mô hình hóa, không thể dùng để mặc định có edge.

Biến động cao làm giá chạm ngưỡng thường xuyên hơn, nhưng **không tự thay đổi kết luận martingale**. Edge cần `E[q_t ΔP_(t+1)]` đủ dương, sau khi cộng tất cả bước, để vượt chi phí. Với mô hình các sóng lý tưởng, có thể viết điều kiện gần đúng `E[A-2D] > E[C]` trên các sóng được giao dịch, nhưng cách chọn sóng theo chính thuật toán tạo thiên lệch chọn mẫu; chứng minh martingale là phép kiểm tra chéo quan trọng. Không được suy ra edge chỉ từ trung bình overshoot dương: đường ngẫu nhiên cũng có overshoot.

## 6. Mô phỏng 10 kịch bản

Mã và nhật ký đầy đủ: [simulate_stop_reverse.py](../../experiments/phase1/simulate_stop_reverse.py), [simulation_results.txt](../../results/synthetic_phase1/simulation_results.txt). Các mốc giá dưới đây được nối **tuyến tính**, lệnh khớp đúng ngưỡng, không trượt giá, không funding. `P0=100`, `Q=10` coin, `D=1`, chi phí trọn vòng `C=0,12` đơn vị giá/coin (`QC=1,2` tiền/vị thế). `*` đánh dấu vị thế cuối được **đóng giả định tại mốc cuối** để so sánh; trong hoạt động liên tục, đó là PnL đánh dấu theo thị trường và chi phí đóng dự kiến. Cột PnL viết `gộp/ròng`.

| # | Kịch bản và chuỗi giá | Giao dịch theo thứ tự: hướng vào→ra (gộp/ròng) | Tổng gộp | Tổng ròng |
|---|---|---|---:|---:|
| 1 | Tăng sạch: `100,101,103,105,104.6,108,109,108` | LONG 101→108 `+70/+68,8`; SHORT 108→108* `0/-1,2` | +70 | +67,6 |
| 2 | Giảm sạch: `100,99,97,95,95.4,92,91,92` | SHORT 99→92 `+70/+68,8`; LONG 92→92* `0/-1,2` | +70 | +67,6 |
| 3 | Sideway hẹp: `100,101,100,101,100,101,100` | LONG 101→100 `-10/-11,2`; SHORT 100→101 `-10/-11,2`; LONG 101→100 `-10/-11,2`; SHORT 100→101 `-10/-11,2`; LONG 101→100 `-10/-11,2`; SHORT 100→100* `0/-1,2` | -50 | -57,2 |
| 4 | Sideway rộng: `100,101,106,105,99,100,106,105` | LONG 101→105 `+40/+38,8`; SHORT 105→100 `+50/+48,8`; LONG 100→105 `+50/+48,8`; SHORT 105→105* `0/-1,2` | +140 | +135,2 |
| 5 | Tăng nhưng nhiễu: `100,101,103,102,104,103,105,104,107,106` | LONG 101→102 `+10/+8,8`; SHORT 102→103 `-10/-11,2`; LONG 103→103 `0/-1,2`; SHORT 103→104 `-10/-11,2`; LONG 104→104 `0/-1,2`; SHORT 104→105 `-10/-11,2`; LONG 105→106 `+10/+8,8`; SHORT 106→106* `0/-1,2` | -10 | -19,6 |
| 6 | Dao động mạnh, thiếu hướng: `100,101,102,101,102,101,99,100,99,100,99` | LONG 101→101 `0/-1,2`; SHORT 101→102 `-10/-11,2`; LONG 102→101 `-10/-11,2`; SHORT 101→100 `+10/+8,8`; LONG 100→99 `-10/-11,2`; SHORT 99→100 `-10/-11,2`; LONG 100→99 `-10/-11,2`; SHORT 99→99* `0/-1,2` | -40 | -49,6 |
| 7 | Gần như đứng yên: `100,100.2,99.8,100.3,99.7,100.1` | Không có lệnh, vì chưa chạm `P0±D` | 0 | 0 |
| 8 | Random walk 120 bước `±0,5`, seed 20261204 | 19 vị thế; chi tiết ở bảng dưới | +10 | -12,8 |
| 9 | Spike/gap, **nội suy lý tưởng**: `100,101,103,97,102,98` | LONG 101→102 `+10/+8,8`; SHORT 102→98 `+40/+38,8`; LONG 98→101 `+30/+28,8`; SHORT 101→98* `+30/+28,8` | +110 | +105,2 |
| 10 | Đổi trạng thái: `100,101,105,104,105,104,105,104,99,100,100.2` | LONG 101→104 `+30/+28,8`; SHORT 104→105 `-10/-11,2`; LONG 105→104 `-10/-11,2`; SHORT 104→105 `-10/-11,2`; LONG 105→104 `-10/-11,2`; SHORT 104→100 `+40/+38,8`; LONG 100→100,2* `+2/+0,8` | +32 | +23,6 |

Kịch bản 1–2: xu hướng kéo dài hơn `D`; phần được giữ vượt phần trả lại và phí. Kịch bản 3 và 6: đảo chiều lặp lại ngay sau khi vào; mỗi lần có thể mất tới `QD` cộng chi phí. Kịch bản 4: không có xu hướng từ đầu đến cuối, nhưng các **chân sóng** đủ rộng để thắng cả hai chiều. Kịch bản 5: giá cuối cao hơn đầu `6`, nhưng quy tắc bị đánh bật bởi các nhịp hồi đúng `D`, nên vẫn lỗ. Kịch bản 7: không có tín hiệu khởi tạo; nếu bot đã có vị thế từ trước, PnL và funding vẫn thay đổi. Kịch bản 10: sóng đầu và cuối thắng, đoạn giữa whipsaw; tổng dương phụ thuộc mạnh vào vài giao dịch lớn.

Trong kịch bản 8, thứ tự 19 vị thế là:

| # | Giao dịch (gộp/ròng) | # | Giao dịch (gộp/ròng) |
|---:|---|---:|---|
| 1 | SHORT 99→99 `0/-1,2` | 11 | SHORT 91,5→91,5 `0/-1,2` |
| 2 | LONG 99→98 `-10/-11,2` | 12 | LONG 91,5→92 `+5/+3,8` |
| 3 | SHORT 98→99 `-10/-11,2` | 13 | SHORT 92→93 `-10/-11,2` |
| 4 | LONG 99→98 `-10/-11,2` | 14 | LONG 93→96,5 `+35/+33,8` |
| 5 | SHORT 98→95 `+30/+28,8` | 15 | SHORT 96,5→96,5 `0/-1,2` |
| 6 | LONG 95→94,5 `-5/-6,2` | 16 | LONG 96,5→95,5 `-10/-11,2` |
| 7 | SHORT 94,5→92,5 `+20/+18,8` | 17 | SHORT 95,5→96,5 `-10/-11,2` |
| 8 | LONG 92,5→91,5 `-10/-11,2` | 18 | LONG 96,5→96 `-5/-6,2` |
| 9 | SHORT 91,5→92 `-5/-6,2` | 19 | SHORT 96→95* `+10/+8,8` |
| 10 | LONG 92→91,5 `-5/-6,2` |  |  |

Một random walk có lãi gộp `+10` trong **một mẫu** hoàn toàn tương thích với kỳ vọng gộp bằng 0 trên nhiều mẫu. Chọn `D=2` trên đúng mẫu này còn cho `+86,4` ròng; đó là ví dụ điển hình của nguy cơ tối ưu theo một đường giá, không phải bằng chứng `D=2` có edge.

### Cảnh báo riêng về gap ở kịch bản 9

Mô hình nội suy giả sử giá thật sự giao dịch qua mọi mức giữa `103` và `97`. Nếu thay bằng các bước nhảy `103→97→102→98`, và stop-market khớp ở giá quan sát đầu tiên sau mỗi gap, ta có: LONG 101→97 `-40`; SHORT 97→102 `-50`; LONG 102→98 `-40`; SHORT 98→98* `0`. Tổng gộp `-130`, ròng `-134,8`. Đây cũng chỉ là một mô hình khớp lệnh, nhưng nó cho thấy không thể suy PnL từ các nến hoặc các mốc thưa mà bỏ qua đường đi và sổ lệnh. Với gap, ngưỡng stop là **mức kích hoạt**, không phải giá khớp được bảo đảm.

## 7. Vai trò của D và tính nhạy tham số

`D` nhỏ nhận tín hiệu sớm, bỏ lỡ và trả lại ít giá hơn trên các sóng sạch, nhưng tăng số lần đảo chiều và tác động của chi phí, spread, nhiễu vi cấu trúc. `D` lớn giảm whipsaw và tần suất giao dịch, nhưng vào muộn, trả lại nhiều hơn, có thể không khởi tạo giao dịch, và lỗ tối đa trước gap của một lần đảo chiều sai tăng theo `QD`. Tỷ lệ thắng, lãi/lỗ trung bình không đơn điệu theo `D`, vì `D` thay đổi cả vị trí vào, thời gian giữ và cách phân đoạn một đường giá.

| D | Sideway hẹp: N / gộp / ròng | Sideway rộng | Tăng nhiễu | Một random walk |
|---:|---:|---:|---:|---:|
| 0,5 | 6 / +5 / -2,2 | 4 / +175 / +170,2 | 8 / +65 / +55,4 | 62 / -15 / -89,4 |
| 1 | 6 / -50 / -57,2 | 4 / +140 / +135,2 | 8 / -10 / -19,6 | 19 / +10 / -12,8 |
| 2 | 0 / 0 / 0 | 3 / +90 / +86,4 | 1 / +40 / +38,8 | 3 / +90 / +86,4 |
| 4 | 0 / 0 / 0 | 3 / -10 / -13,6 | 1 / +20 / +18,8 | 2 / +20 / +17,6 |

Không tất yếu tồn tại một `D` tối ưu **sinh lời**. Trên giá martingale với chi phí dương, mọi `D` có giao dịch đều có kỳ vọng ròng âm trong mô hình đã chứng minh; `D` quá lớn có thể cho 0 giao dịch và kỳ vọng 0, không phải edge. Trên thị trường thật, có thể có `D` cho kết quả tốt nhất trong mẫu, nhưng mức tối ưu có thể không ổn định qua thời gian và thay đổi khi chi phí/volatility thay đổi. So sánh `D` phải tính theo cả đơn vị giá, tỷ lệ % và tỷ lệ với biến động ở cùng horizon; không thể mang một giá trị tuyệt đối từ coin này sang coin khác.

## 8. Trading edge: những đại lượng cần kiểm chứng

Nguồn lợi tiềm năng là **sự tiếp diễn sau khi directional change đã xảy ra**, hoặc cấu trúc các chân sóng có overshoot đủ dài sau tín hiệu. Với một vị thế trọn sóng, điều kiện gần đúng là `E[M] > D + E[C]` nếu `M` đo từ điểm vào và bỏ funding; theo sóng cực trị đến cực trị, `E[A] > 2D + E[C]` dưới giả định vào/ra đối xứng. Tuy nhiên, quan sát overshoot lớn trên vài sóng hoặc thậm chí trung bình overshoot lớn không đủ: phải tính mọi lệnh, lệnh bị whipsaw, vị thế cuối, phí, và xác suất/tần suất các trạng thái.

Các phép đo có ý nghĩa trực tiếp hơn một bộ chỉ báo:

1. Phân phối `M/D` và `A/D` **theo chính các sự kiện mà thuật toán tạo ra**, kèm tần suất sóng ròng có lãi `A>2D+C`.
2. PnL và `E[q_t ΔP_(t+1)|F_t]` theo horizon sau tín hiệu; kiểm tra liệu hướng mới có lợi thế tiếp diễn hay đảo chiều ngược.
3. Hazard của lần đảo chiều kế tiếp, độ dài overshoot, thời gian giữ vị thế, số lệnh mỗi giờ/ngày và chuỗi thua lỗ.
4. Tự tương quan của biến động giá theo nhiều horizon, tách biến động bid/ask khỏi mid; có thể có momentum ở horizon này và mean reversion ở horizon khác.
5. Phân phối PnL đuôi, drawdown, đóng góp của top 1% và 5% giao dịch thắng; nếu bỏ vài giao dịch thắng mà toàn bộ lợi nhuận biến mất, ước lượng edge rất mong manh.
6. Chi phí khớp lệnh có điều kiện theo tín hiệu và trạng thái thị trường; spread/slippage thường xấu nhất đúng khi tín hiệu stop xuất hiện. Kiểm định trên dữ liệu theo thời gian ngoài mẫu và nhiều chế độ thị trường.

Nghiên cứu về futures truyền thống có ghi nhận time-series momentum ở **horizon dài hơn rất nhiều**, từ tháng chứ không phải tick/M1; không thể chuyển kết quả ấy sang bot này. [Moskowitz, Ooi & Pedersen, *Time Series Momentum*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2089463). Nghiên cứu về Bitcoin intraday ghi nhận cả momentum lẫn reversal và tính phụ thuộc vào thanh khoản, cú nhảy giá và giai đoạn; đó là lý do phải kiểm định đúng horizon và thị trường. [Wen và cộng sự, *Intraday Return Predictability in the Cryptocurrency Markets*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4080253). Khái niệm directional change/overshoot đã được nghiên cứu thực nghiệm, nhưng thống kê overshoot của FX không chứng minh lợi nhuận sau chi phí cho Crypto Futures. [Glattfelder, Dupuis & Olsen, *Patterns in High-Frequency FX Data*](https://arxiv.org/abs/0809.1040).

## 9. Chi phí, đòn bẩy và rủi ro thực thi

`C` là **tổng chi phí kinh tế trên một coin cho một vị thế hoàn chỉnh**: phí mở, phí đóng, chênh lệch bid/ask, slippage, tác động thị trường và sai số khớp lệnh. Không cộng spread hai lần nếu PnL đã tính bằng giá ask lúc mua và bid lúc bán. Đảo chiều trực tiếp từ `+Q` sang `-Q` đổi ròng `2Q`; về kinh tế có một lệnh đóng `Q` và một lệnh mở `Q`, dù hệ thống có thể thực thi bằng một hoặc nhiều lệnh. Funding là dòng tiền theo thời gian nắm giữ và có thể nhận hoặc trả; không nên nhét nó vào `C` cố định nếu thời gian nắm giữ khác nhau. Độ trễ tạo sai lệch giá có điều kiện; khi giá tiếp tục di chuyển nhanh sau tín hiệu, sai lệch có thể lớn hơn phí niêm yết.

Ví dụ mô phỏng sideway rộng: tổng gộp `140`, `N=4`, `Q=10`, nên chi phí tối đa hòa vốn là `C_max=140/(4×10)=3,5` đơn vị giá/coin/vị thế nếu không funding. Với `C=0,12`, ròng `135,2`; với `C=1`, ròng `100`; với `C=3`, ròng `20`; với `C=4`, ròng `-20`. Trên random walk minh họa, gộp `10`, `N=19`, nên `C_max≈0,0526`; `C=0,12` đã biến lãi gộp thành lỗ ròng `-12,8`. Đây là chi phí giả định, **không phải biểu phí của sàn nào**.

Ở giá xấp xỉ 100, `Q=10` tạo giá trị vị thế khoảng `1.000` đơn vị tiền. Lãi `10` là **1% trên notional**. Nếu dùng đòn bẩy 10 lần và ký quỹ ban đầu khoảng `100`, cùng khoản lãi `10` là **10% trên ký quỹ trước phí/funding**; khoản lỗ cũng phóng đại tương tự. Đòn bẩy không cải thiện `E[return trên notional]` hay edge, nhưng rút ngắn khoảng cách tới thanh lý. Trong perpetual futures, funding và thanh lý là đặc tính quan trọng của sản phẩm; nghiên cứu BIS mô tả rủi ro margin/liquidation trong crypto futures, và nghiên cứu về perpetual futures cho thấy giá với funding cần được xét riêng khỏi spot. [BIS, *Crypto carry*](https://www.bis.org/publications/working-paper-1087-crypto-carry), [*Fundamentals of Perpetual Futures*](https://arxiv.org/abs/2212.06888).

## 10. Phản biện và phân loại điểm yếu

| Điểm yếu | Cơ chế | Bản chất hay có thể giảm? |
|---|---|---|
| Whipsaw và chuỗi lỗ | Mỗi lần đổi hướng có thể mất `QD+QC`; dao động sát ngưỡng lặp lại | **Bản chất** của tín hiệu trễ; chọn `D` chỉ đánh đổi tần suất với độ trễ, không xóa được |
| Phí tích lũy | Mỗi đảo chiều có hai chân giao dịch kinh tế | **Bản chất** của turnover; có thể giảm mức phí/thực thi nhưng không làm phí dương biến mất |
| Phụ thuộc vài thắng lớn | Các sóng dài bù nhiều lỗ nhỏ | **Bản chất** của kiểu trend following; cần đo tail và thời gian chờ, không thể suy từ win rate |
| Gap, slippage, giá stop không bảo đảm | Giá nhảy qua ngưỡng; lệnh có thể khớp xa ngưỡng | Rủi ro thị trường/thực thi **không thể loại bỏ hoàn toàn**; mô hình lý tưởng phải được thay bằng dữ liệu khớp thực tế |
| `D` nhạy với chế độ | Một `D` có thể quá nhỏ ở giai đoạn nhiễu, quá lớn ở giai đoạn êm | Có thể nghiên cứu giảm độ nhạy, nhưng **không có bảo đảm** tìm được `D` có edge |
| Luôn có vị thế | Chịu rủi ro khi tín hiệu yếu, funding, thanh lý | Hệ quả của **giả định mô hình cơ sở**; bỏ giả định sẽ thành chiến lược khác |
| Backtest sai đường đi | Nến OHLC không cho biết thứ tự chạm đỉnh/đáy và giá khớp | Vấn đề đo lường có thể giảm bằng tick/order-book, không thể sửa bằng tối ưu `D` |

Không có ngưỡng thua lỗ bảo đảm chỉ bằng `D`, vì gap và thanh lý có thể vượt ngưỡng. Drawdown còn phụ thuộc vào chuỗi lỗ và giá trị vị thế so với vốn. Một hệ thống có EV dương nhưng xác suất phá sản cao vẫn không phải hệ thống có thể vận hành bền vững.

## 11. Điều đã biết và chương trình kiểm chứng tiếp theo

**Đã chứng minh trong mô hình:** PnL từng vị thế, điều kiện hòa vốn theo xác suất thắng/kích thước thắng thua, công thức chi phí, và kỳ vọng gộp bằng 0 của chiến lược dựa trên thông tin quá khứ khi giá tham chiếu là martingale. Các chứng minh có giả định rõ ràng; chúng không nói giá Crypto Futures là martingale ở mọi horizon.

**Mô phỏng minh họa:** 10 đường giá và bảng độ nhạy `D` chứng minh khả năng có lãi/lỗ theo từng đường và sự nguy hiểm của khớp lệnh lý tưởng. Chúng không cho biết kỳ vọng thật, độ tin cậy thống kê hay xác suất sống sót.

**Giả thuyết cần dữ liệu:** sau tín hiệu `D`, có continuation đủ lớn và đủ thường xuyên trên một số cặp/horizon; cấu trúc overshoot vẫn tồn tại sau spread và slippage; chi phí có điều kiện trong các cú biến động không xóa edge; tham số có tính ổn định ngoài mẫu; drawdown và tail risk chấp nhận được. Chưa có bằng chứng để khẳng định các giả thuyết này đúng.

**Ưu tiên nghiên cứu:** (1) đo phân phối PnL và overshoot bằng tick/bid-ask theo quy tắc sự kiện; (2) kiểm tra null martingale hoặc đường giá xáo trộn nhưng giữ đặc tính biến động phù hợp; (3) tính phí và slippage theo điều kiện khớp lệnh, nhất là spike; (4) đánh giá ổn định theo giai đoạn, cặp, `D`, horizon và vốn; (5) xem drawdown, chuỗi lỗ, top-trade concentration và xác suất thanh lý. Chưa cần thiết kế bot production để làm các phép kiểm chứng này.

**Đánh giá cuối:** Có đủ lý do để tiếp tục **nghiên cứu có giới hạn**, vì chiến lược có giả thuyết định lượng rõ và dễ bác bỏ bằng dữ liệu. Chưa có cơ sở để kết luận nó sinh lời dài hạn hoặc đáng đưa vào giao dịch thực tế. Nếu dữ liệu cho thấy `E[q_tΔP]` không vượt chi phí trên các mẫu ngoài thời gian, thì tối ưu `D` không cứu được mô hình cơ sở.
