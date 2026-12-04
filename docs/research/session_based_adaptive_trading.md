# Định hướng nghiên cứu: giao dịch thích ứng theo phiên

Ngày 04/12/2026. Đây là **kế hoạch kiểm định**, chưa phải kết quả chứng minh lợi thế giao dịch hay đặc tả bot production. Hai ứng dụng tương lai vẫn độc lập: Scanner chỉ đọc dữ liệu và đề xuất tối đa ba Trading Profile; Trading Bot chỉ chạy cấu hình người dùng xác nhận trong phiên 30–60 phút. Chưa xây dựng hai ứng dụng hoặc Telegram ở giai đoạn này.

## 1. Đánh giá khả thi và phản biện

Mô hình phiên ngắn khả thi về mặt mô phỏng, nhưng khả năng sinh lời **chưa được xác nhận**. Cửa sổ 2–3 giờ có thể chứa rất ít lần đảo chiều hoàn chỉnh ở D lớn; cửa sổ ngắn cũng khiến ước lượng lợi nhuận, whipsaw và vùng D nhiễu. Quét nhiều coin rồi chỉ báo coin tốt nhất làm tăng selection bias. Khi chọn coin dựa trên validation, validation trở thành dữ liệu **chọn ứng viên**; chỉ Trading Session tiếp theo mới là kết quả ngoài mẫu cho toàn quy trình. Coin thay đổi cấu trúc nhanh có thể làm kết quả 2–3 giờ cũ mất giá trị trước khi người dùng xác nhận. Phiên ngắn có thể tăng số lần đóng/mở vị thế và chi phí. Dừng khi lỗ có thể cắt lỗ lớn, nhưng cũng có thể cắt trước một sóng có lợi; phải đo cả lợi ích và tổn phí.

Trade tape `aggTrades` hiện có đủ để kiểm tra logic thời gian và giá tham chiếu, nhưng không có bid/ask đồng bộ, depth, funding, thời điểm tiếp nhận thực của scanner hay giá khớp lệnh. Dữ liệu archive có vào ngày sau; trong replay phải giả định rõ luồng trade đã được quan sát vào thời điểm sự kiện, **không** cho quyết định lúc 12:00 biết nội dung archive cả ngày. Nguồn Binance mô tả `aggTrades` là giao dịch được gộp, chứa first/last underlying trade ID; `trades` là bản ghi trade riêng. [Binance Public Data](https://github.com/binance/binance-public-data/blob/master/README.md). Vì vậy độ nhạy `aggTrades` so với `trades` phải được kiểm tra trước kết luận về ngưỡng đảo rất nhỏ.

## 2. Giả thuyết và tiêu chí bác bỏ

| Giả thuyết | Phép thử ngoài mẫu | Điều kiện không ủng hộ |
|---|---|---|
| H1: trạng thái thuận lợi 2–3 giờ tiếp diễn 30–60 phút | Xếp hạng trạng thái chỉ từ quá khứ; so sánh session return/whipsaw của nhóm đạt và không đạt điều kiện, cùng thời điểm | Chênh lệch mất đi sau chi phí, độ trễ, hoặc qua các giai đoạn holdout |
| H2: D rolling tốt hơn D cố định | So C với B trên cùng coin, lịch, vốn và chi phí; D cố định chốt từ training | Chênh lệch ngoài mẫu không dương ổn định, hoặc không vượt độ bất định |
| H3: chọn coin + D cải thiện kết quả | So D với C và đối chiếu universe cùng thời điểm | Lợi ích biến mất sau điều chỉnh multiple testing/chi phí/chọn coin |
| H4: giới hạn phiên giảm rủi ro | So B với A theo drawdown, worst session loss và tổng PnL sau phí | Giảm rủi ro không đủ bù phần lợi nhuận/chi phí cơ hội đã mất |
| H5: gia hạn có điều kiện tốt hơn liên tục hoặc dựa PnL | So quy tắc gia hạn cố định, PnL, trạng thái, kết hợp | Không cải thiện cùng thước đo đã chốt trước trên holdout |

Không chọn lại mục tiêu, ngưỡng hoặc cửa sổ bằng kết quả holdout. Báo cả effect size và khoảng bất định; p-value đơn lẻ không đủ.

## 3. Đồng hồ quyết định và chống nhìn trước

Với mỗi mốc `T` theo UTC, chia cửa sổ **không chồng lấn trong một quyết định**:

```text
[T-O-V, T-V)  Optimization, dài O
[T-V,   T)  Validation, dài V
[T, T+L)    Độ trễ báo cáo → người dùng xác nhận, dài L
[T+L, T+L+S) Trading Session, dài S
```

Chỉ dùng trade có event time **và** giả định availability time không muộn hơn biên quyết định. D được chọn trên Optimization. Validation là cổng kiểm tra/điểm xếp hạng ứng viên, không dùng để sửa lại D. Chốt coin và D tại `T`; không nhìn dữ liệu trong delay hoặc session. Nếu cần quét lại tại `T+L`, đó là **một chính sách khác** và phải được kiểm thử riêng. Ghi `decision_time`, `report_time`, `activation_time`, `first_eligible_trade_time`, cửa sổ, dữ liệu nguồn và hash cấu hình cho mọi quyết định.

Lịch quyết định định trước, ví dụ mỗi 30 phút. Những session chồng lấn không được mở vị thế thứ hai nếu quy tắc chỉ cho một vị thế; phải quy định bỏ qua, đợi hết phiên hoặc thay thế, rồi dùng cùng quy tắc cho A–D. Khi không có ứng viên đạt cổng, giữ tiền mặt và ghi `no_trade` thay vì loại mốc đó khỏi mẫu. Giới hạn tối đa một coin, một vị thế ròng và cùng vốn/notional cho mọi benchmark.

## 4. Chọn D và chọn coin

Grid D, định nghĩa `absolute` hay `entry_pct`, phí, thanh khoản tối thiểu, min completed reversals và tiêu chí vùng ổn định phải chốt trên training. Một vùng D chỉ hợp lệ khi nhiều D lân cận có đủ sự kiện, kết quả sau phí không phụ thuộc một lệnh thắng lớn và không bị validation bác bỏ. Nếu sự kiện ít, trả `no_candidate`; không hạ ngưỡng sau khi thấy PnL. Không tối ưu lại D chỉ vì vài lệnh thua.

Coin selection nên bắt đầu bằng cổng minh bạch: niêm yết point-in-time, dữ liệu đủ, thanh khoản/quote khả dụng, tần suất sự kiện, whipsaw, net expectancy sau phí và độ ổn định D. Không xếp hạng theo một điểm PnL cao nhất. Top 3 là **đầu ra báo cáo**, còn mô phỏng một phiên phải chỉ rõ người dùng chọn hạng nào hoặc dùng quy tắc chọn cố định (ví dụ hạng 1); không giả định người dùng luôn chọn coin về sau có lãi nhất. Các ngưỡng cổng/ranking cũng là tham số phải chốt ngoài holdout.

## 5. Window sensitivity và độ trễ

Chạy tối thiểu các cấu hình `(O,V,S)` phút: `(60,30,30)`, `(120,60,30)`, `(120,60,60)`, `(180,60,60)`, `(360,120,60)`. Độ trễ báo cáo đến kích hoạt: `L = 0, 1, 5, 10` phút, cộng phân bố độ trễ đo được nếu sau này có nhật ký thực. Đây là grid nghiên cứu định trước; không chọn cấu hình thắng nhất trên toàn mẫu rồi gọi đó là out-of-sample. Báo số phiên có đủ dữ liệu, số phiên đủ sự kiện, no-trade rate, phân bố completed reversals, độ nhạy theo giờ UTC và ngày.

Mỗi phiên bắt đầu với trạng thái chiến lược được quy định trước, không kế thừa cực trị/entry từ optimization hoặc validation. Cần quy định warm-up bằng dữ liệu trước activation hay chờ ngưỡng D đầu tiên từ giá activation; hai phương án phải được so riêng. Giá tại `T+L` không được lấy từ trade trước `T+L` nếu mô phỏng lệnh vào sau kích hoạt. Độ trễ nhận trade và độ trễ đặt/khớp lệnh là hai biến khác nhau. Có thể stress giá thực hiện sau ngưỡng, nhưng không cộng cùng một hiệu ứng slippage hai lần.

## 6. Quản lý phiên và benchmark công bằng

Tối thiểu bốn chính sách: **A** một coin + D cố định chạy liên tục; **B** cùng coin/D cố định nhưng phiên cố định; **C** cùng coin, D rolling; **D** coin selection + D rolling. Coin và D cố định của A/B được chốt từ training; C và D chỉ dùng dữ liệu quá khứ. Chạy trên cùng lịch, vốn, số vị thế tối đa, phí và cùng tập ngày hợp lệ. Với A, báo equity theo các mốc phiên để so rủi ro; không tự đóng vị thế tại mỗi mốc. Với B/C/D, đóng vị thế ở cuối phiên và tính chi phí đầy đủ; nếu chuyển phiên/coin, tính cả chi phí mở lại. PnL của vị thế mở tại biên chỉ là mark-to-market cho đến khi giả định đóng được thực hiện.

Các chính sách gia hạn nghiên cứu riêng: phiên cố định 30/60 phút; chỉ PnL; chỉ trạng thái thị trường; kết hợp PnL+trạng thái; stop theo giới hạn lỗ/drawdown; stop theo thay đổi trạng thái. Mọi quyết định gia hạn chỉ dùng thông tin tới **biên phiên** và phải giới hạn thời lượng tối đa. Nếu gia hạn giữ vị thế, giữ D cũ đến mốc chính sách cho phép đổi; nếu đóng/mở lại, ghi hai phí và giá tương ứng. So với liên tục và không gia hạn trên cùng mốc cơ hội. Dừng theo PnL âm đơn thuần không là mặc định.

## 7. Chỉ số và kế hoạch dữ liệu

Xuất per-decision/per-session ledger (kể cả no-trade), không chỉ bảng tổng hợp: coin/D, cổng quyết định, thời gian, delay, entry/exit tham chiếu, lệnh hoàn tất, phí/spread/slippage/funding riêng, vị thế cuối, stop/extension reason và equity. Tổng hợp Net PnL per Session, Average Session Return, Profitable Session Rate, Maximum Session Drawdown, Worst Session Loss, Parameter Persistence, Candidate Success Rate, Opportunity Frequency, No-trade Rate, Decision Delay Sensitivity và tổng lợi nhuận sau chi phí. Định nghĩa mẫu số trước: profitable rate trên phiên có giao dịch; no-trade rate trên **mọi mốc quyết định**. Báo cả số mốc và số ngày.

Hai ngày dữ liệu hiện có chỉ dùng kiểm tra đồng hồ, không nhìn trước, event sparsity, biên phiên, chi phí và hiệu năng. Sau đó lấy nhiều giai đoạn thị trường, ưu tiên **trade-level full resolution** cho các coin/ngày được chọn, quote/BBO và funding nếu có nguồn đồng bộ. Kiểm tra point-in-time universe, archive/checksum, gap ID và ngày thiếu. Chia thời gian thành development, validation và **holdout cuối độc lập**; giữ nguyên thiết kế trước khi mở holdout. Đơn vị bất định nên là block theo ngày/tuần hoặc cụm thời gian, vì rolling windows chồng lấn không độc lập. Báo kết quả theo coin, giai đoạn biến động và stress cost; điều chỉnh cho việc thử nhiều D/coin/window/policy.

## 8. Thứ tự triển khai có cổng kiểm chứng

1. **Phase 2.1 — verification:** rà soát source, đối chiếu `trades` với `aggTrades`, sampling, tick size, giá vượt ngưỡng, terminal/chi phí, latency assumptions và đo thời gian/RAM. Sửa lỗi phát hiện được và tạo fixture hand-checkable.
2. **Session engine tối thiểu:** replay một coin với timeline trên; unit test biên thời gian, delay và no-trade. Xuất ledger có thể tái lập. Chưa tối ưu coin.
3. **Benchmark A–C:** chạy cùng một coin qua nhiều ngày, fixed D vs rolling D; kiểm tra sensitivity cửa sổ và số sự kiện.
4. **Benchmark D:** thêm universe point-in-time, cổng thanh khoản, xếp hạng coin và Top 3 báo cáo. Session chỉ chọn theo quy tắc đã chốt.
5. **Quản lý phiên:** thêm dừng/gia hạn như các chính sách độc lập; kiểm tra chuyển vị thế và chi phí.
6. **Holdout và execution validation:** khóa thiết kế, chạy nhiều chế độ thị trường; chỉ sau đó xem xét scanner/Telegram và bot vận hành.

Điều kiện tiếp tục: kết quả ngoài mẫu đủ số phiên, lợi thế sau chi phí và delay có độ ổn định qua ngày/coin/window, kiểm tra giá khớp khả thi không xóa hết lợi thế, drawdown phù hợp giới hạn vốn. Nếu không đạt, báo kết luận âm hoặc chưa xác định; không mở thêm grid để cứu PnL trên cùng dữ liệu.
