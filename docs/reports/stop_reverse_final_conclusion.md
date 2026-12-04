# Kết luận cuối — baseline Trailing Stop and Reverse

Ngày 04/12/2026. **Trạng thái: đóng nghiên cứu baseline giao dịch theo phiên 30–60 phút. Quyết định C: không tiếp tục đầu tư phát triển baseline này.** Kết quả hiện có **không cung cấp đủ bằng chứng về khả năng sinh lời sau chi phí** để chuyển sang phát triển sản phẩm hoặc mở Untouched Holdout. Kết luận chỉ áp dụng cho quy tắc, universe, giai đoạn dữ liệu và mô hình thực thi đã kiểm tra; **không** chứng minh mọi chiến lược Trailing Stop hoặc mọi biến thể Stop and Reverse đều không thể sinh lời.

Đây là tài liệu tổng kết, không thay thế báo cáo gốc. Source, dữ liệu, test và kết quả của các phase được giữ nguyên để kiểm toán. Hai ứng dụng tương lai vẫn là **Market Scanner Bot chỉ đọc và Trading Bot thực thi độc lập**, dự kiến Python trên Binance Futures và giao diện Telegram, nhưng chưa triển khai; kiến trúc này chỉ là tài sản thiết kế có thể tái sử dụng khi có một chiến lược khác được kiểm chứng.

## 1. Chiến lược và câu hỏi nghiên cứu

Baseline dùng một vị thế ròng với khối lượng cố định. Giá vượt mốc ban đầu `D` thì vào LONG/SHORT; khi giá đảo `D` từ cực trị thuận chiều, đóng và đảo vị thế. Không có TP cố định, DCA hay tăng khối lượng martingale. Bản phiên mở sau quyết định, đóng ở biên 30/60 phút hoặc theo stop; phí đóng/mở và vị thế cuối phải được tính. [Phân tích gốc](../research/stop_reverse_research.md) cho thấy mỗi vị thế chỉ có lợi nhuận ròng khi đoạn giá đi tiếp sau vào đủ bù phần trả lại `D`, chi phí và sai số khớp lệnh. Trailing stop là quy tắc quản lý đường giá, không tự tạo lợi thế dự báo.

Câu hỏi kiểm định là: trạng thái thị trường được quan sát **trước** quyết định có giúp chọn coin và `D` để các phiên tiếp theo có return ròng dương, ổn định ngoài mẫu sau chi phí và độ trễ hay không? D tốt nhất chọn **sau** phiên chỉ là oracle; các phiên oracle có lãi không trả lời câu hỏi đó.

## 2. Dòng thời gian và bằng chứng

| Giai đoạn | Giả thuyết / phương pháp | Kết quả và ý nghĩa |
|---|---|---|
| Phase 1 — cơ chế và giá tổng hợp | Kế toán từng vị thế, overshoot, whipsaw; 10 đường giá minh họa và Gaussian random walk/Monte Carlo. | Logic có thể tạo thắng lớn hoặc chuỗi lỗ theo đường giá. Trong benchmark Brownian không drift, overshoot kỳ vọng bằng `D`, PnL gộp kỳ vọng bằng 0 và âm sau chi phí dương trong các giả định mô hình. Mẫu tổng hợp không dự báo thị trường thật. [Stop/reverse](../research/stop_reverse_research.md), [Directional Change](../research/directional_change_edge.md). |
| Phase 2 — pipeline và thử nghiệm hai ngày | Thu thập/checksum/audit archive Binance Futures, chuẩn hóa; backtest 19 coin × 2 ngày, sampling stride 5, 1.140 tổ hợp. | Pipeline chạy; 38 archive, 10.413.484 hàng normalized. Tại cost 10 bps, 26/190 tổ hợp validation dương, 160 âm, 4 không giao dịch, nhưng không tổ hợp dương nào đạt 30 lệnh; 38 cặp coin/mode không chọn được D theo gate. Đây là thử nghiệm pipeline, không phải pilot full resolution. [Báo cáo Phase 2](phase2.md). |
| Phase 2.1 — xác minh kỹ thuật | Unit test giao dịch, trailing, reversal, terminal, cost/drawdown; đối chiếu full resolution/stride 2/5, `trades`/`aggTrades`, latency, rolling session và biên phiên. | Sampling thay đổi kết quả, nên khảo sát chiến lược sau đó dùng full resolution. Demo 4 giờ Fixed session có thể dương nhưng cấu hình/ngày đã xem và mẫu quá nhỏ. Gate 30 completed trên 2 giờ thường không khả thi ở D50/100; stop/extension mới được test kỹ thuật, chưa chứng minh lợi nhuận. [Báo cáo Phase 2.1](phase2_1_verification.md). |
| Phase 2.2 — cơ hội và độ bền tham số | 3 altcoin SOL/DOGE/AVAX, Training 01–21/10 và Development 22/10–04/11/2026 UTC, full-resolution `aggTrades`; phiên 30/60 phút; D 10–200 bps, cost 10/13/20 bps, latency 0/1000 ms. So Fixed D, Rolling D và volatility-scaled D; kiểm tra completeness và sửa unclosed. | 105 archive, 17.998.454 hàng normalized. Oracle trên Development có ít nhất một D lời trong khoảng 23,7–41,4% phiên theo coin/độ dài ở cost 13 bps, latency 1 giây, nhưng vùng hai D liền kề cùng lời và ≥3 reversal chỉ 0–1,87%. Cả sáu stream Fixed D và cả sáu stream volatility-scaled D đều lỗ ngoài mẫu; Rolling không có ứng viên. K của mô hình volatility luôn ở biên trên lưới 0,5. [Báo cáo Phase 2.2](phase2_2_market_opportunity.md). |
| Phase 2.3 — chẩn đoán quyết định | Giữ nguyên gate và kết quả Phase 2.2; phân rã 882 quyết định, so Fixed bắt buộc với cash/abstain, replay trade, kiểm tra range trước phiên, benchmark random và D=200 cùng lịch. | 728/882 (82,5%) quyết định bị loại vì expectancy âm; 126 vì lower bound, 20 thiếu vùng D liền kề, 5 trượt validation, 3 thiếu dữ liệu; 0 được chọn. Fixed D chọn “ít xấu nhất” dù mọi điểm Training đều âm; những phiên thật sự vào lệnh có return trung bình âm ở cả 6 stream. 73 trade trong các stream Fixed có median net/trade âm, whipsaw cao và phần lãi tập trung. Range trước phiên chưa cho tín hiệu dự báo bền vững trên Development. [Báo cáo Phase 2.3](phase2_3_decision_diagnostics.md). |

Các số liệu Phase 2 và Phase 2.2 dùng tập coin, ngày, stride, gate và lịch quyết định khác nhau; không ghép thành một equity curve hay dùng kết quả Phase 2 hai ngày để suy lợi nhuận dài hạn. Cost là proxy trọn vòng, không phải phí/fill tài khoản thật. Phase 2.2/2.3 không chạy 19 coin; không xem Untouched Holdout 19/11–02/12/2026.

## 3. Tình trạng các giả thuyết phiên

Các giả thuyết H1–H5 được định nghĩa trước trong [kế hoạch session](../research/session_based_adaptive_trading.md). Kết quả hiện có không cho phép gọi mọi giả thuyết là “bị bác bỏ thống kê”; phạm vi kiểm tra khác nhau:

| Giả thuyết | Trạng thái kết luận |
|---|---|
| H1 — trạng thái thuận lợi 2–3 giờ tiếp diễn ở phiên sau | Chưa có bằng chứng dự báo đủ tin cậy. Range tercile học trên Training cho kết quả Development không nhất quán; profitable sessions rất hiếm. Phân tích overshoot/whipsaw trong phiên là hindsight. |
| H2 — Rolling D cải thiện so với Fixed D | Không đánh giá được hiệu quả có lệnh vì Rolling 0 candidate trên Development. Gate không được hạ sau khi xem kết quả. Fixed D cũng lỗ ngoài mẫu. |
| H3 — chọn coin + D cải thiện | Không đánh giá được ranking coin khi không có ứng viên Rolling. Oracle chọn D sau phiên không thể thay thế selection dự báo. |
| H4 — giới hạn phiên giảm rủi ro đủ bù chi phí cơ hội | Đã kiểm tra logic/biên phiên và demo ngắn; chưa có so sánh A/B ngoài mẫu đầy đủ với cùng capital allocation. Không suy từ 4 giờ demo. |
| H5 — gia hạn có điều kiện cải thiện | Đã test logic trước biên phiên; chưa có bảng đánh giá ngoài mẫu đủ điều kiện. Không phải lý do tiếp tục tối ưu baseline trên Development đã xem. |

## 4. Vì sao chưa tìm được Trading Edge

1. **Không có tham số chọn trước nào chứng minh return dương bền vững.** Fixed D được chọn trên Training bằng `argmax` bắt buộc dù điểm tốt nhất vẫn âm. Quy tắc có quyền abstain theo điểm Training sẽ giữ cash ở cả sáu stream; cash không phải edge, nhưng cho thấy giao dịch bắt buộc không có căn cứ kinh tế.
2. **Vấn đề là cấu trúc giao dịch, không chỉ gate.** Funnel Phase 2.3 cho thấy 879/882 quyết định có ít nhất một D đủ hai completed reversals, nhưng chỉ 151 có D expectancy dương, 25 có D vượt lower bound, 5 có vùng D liền kề và 0 qua validation. Ở D lớn mẫu mỏng; ở D nhỏ giao dịch nhiều nhưng bị whipsaw/chi phí. Phase 2.3 ghi median net/trade âm, tỷ lệ whipsaw 87,5–100% trên các stream Fixed; số trade ít nên độ bất định vẫn lớn.
3. **Oracle nhìn lại không chuyển thành quy tắc dự báo.** Phiên có D lời sau khi kết thúc không chỉ ra D nào chọn được trước. Vùng D ổn định rất hiếm. Range trước phiên có vài nhóm Development mean dương nhưng tỷ lệ phiên lời thấp và quan hệ Training→Development không nhất quán.
4. **Scaling volatility chủ yếu giảm giao dịch.** Trên Training, k tăng từ 0,1 lên 0,5 làm D trung bình tăng và tỷ lệ phiên vào lệnh giảm từ 98,4% xuống 39,5%; mean return vẫn âm. Biên k=0,5 ở mọi regime không phải xác nhận mô hình thích nghi.
5. **Giả định thực thi còn lạc quan/chưa đầy đủ.** Trade tape không có lịch sử bid/ask, depth, queue hay fill stop-market; funding, impact, partial fill và thanh lý chưa được mô phỏng. Vì kết quả đã thiếu edge dưới proxy, dữ liệu thực thi tốt hơn có thể đổi con số nhưng hiện không tạo cơ sở đầu tư triển khai.

## 5. Mức chắc chắn của kết luận

**Đã kiểm chứng trong phạm vi implementation/dữ liệu đã chạy:** logic kế toán và terminal position qua unit test; kết quả full resolution khác sampling; 105 archive Phase 2.2 có checksum/audit; các cửa sổ thiếu dữ liệu được ghi riêng; replay trade Phase 2.3 khớp ledger Fixed D Phase 2.2; gate Phase 2.2 trên 882 quyết định Development không sinh ứng viên; Fixed/volatility-scaled đã chọn từ Training lỗ trên sáu stream Development. Đây là quan sát tái lập từ mã và artifact đã lưu, không phải chứng minh xác suất lợi nhuận âm của mọi giai đoạn tương lai.

**Kết luận giới hạn trong mẫu và protocol:** không đủ bằng chứng sinh lời của baseline phiên 30–60 phút trên SOL/DOGE/AVAX trong 35 ngày Training/Development đã dùng, tại các D/cost/latency proxy đã thử. Quyết định dừng là quyết định phân bổ nguồn lực dựa trên bằng chứng hiện có. Các cửa sổ 30/60 phút và giờ liền nhau chồng lấn, 73 trade Fixed thuộc nhiều stream, nên không coi chúng là mẫu độc lập hoặc suy CI từ một standard error trên 2–3 trade. Khảo sát Phase 2 hai ngày stride 5 không nâng độ chắc chắn của kết luận này.

**Chưa kiểm chứng:** Untouched Holdout; 16 coin còn lại trong universe pilot 19 coin ở protocol dài ngày; point-in-time listing đầy đủ; nguồn BBO/depth/funding/latency thực, fill và rủi ro portfolio có ký quỹ; ý nghĩa các gap ID trong archive; block bootstrap/multiple-testing cho mọi chính sách; H4/H5 ngoài mẫu. Các mục chưa kiểm chứng là giới hạn của phát biểu, **không** là lý do thay gate hoặc tối ưu tiếp baseline trên cùng Development.

## 6. Tài sản có thể tái sử dụng cho chiến lược khác

| Thành phần | Công dụng tái sử dụng | Điều kiện/giới hạn |
|---|---|---|
| [`collect.py`](../../src/bottrading/collect.py), [`audit.py`](../../src/bottrading/audit.py) | Lập universe, tải/checksum archive Futures, chuẩn hóa partition, manifest và audit chất lượng. | Cần xác minh point-in-time universe, ID gap và loại dữ liệu cho nghiên cứu mới. |
| [`backtest.py`](../../src/bottrading/backtest.py), [`grid.py`](../../src/bottrading/grid.py), [`latency.py`](../../src/bottrading/latency.py) | Kế toán PnL/cost/drawdown, reference replay và lượt đọc nhiều tham số, latency proxy. | Replay signal/trailing của baseline mang logic chiến lược; thay thế tín hiệu/exit cho chiến lược mới, đối chiếu execution thật. |
| [`session.py`](../../src/bottrading/session.py) | Đồng hồ quyết định, lookback/validation/session, coverage, no-candidate, biên phiên, stop/extension và ledger. | Rule chọn D và gia hạn đang gắn baseline; không dùng như bằng chứng lợi nhuận. |
| [`opportunity.py`](../../src/bottrading/opportunity.py), [`opportunity_table.py`](../../src/bottrading/opportunity_table.py), [`sample_size.py`](../../src/bottrading/sample_size.py) | Census full-resolution theo cửa sổ, scenario chi phí/latency, bảng coin/param và phân phối số sự kiện. | Oracle là hindsight; định nghĩa event/metric phải đổi khi đổi chiến lược. |
| [`persistence.py`](../../src/bottrading/persistence.py), [`decision_diagnostics.py`](../../src/bottrading/decision_diagnostics.py), [`feasibility.py`](../../src/bottrading/feasibility.py) | Mẫu thiết kế tách Training/Development, phân rã funnel, kiểm tra benchmark cùng lịch và conditional vs all decisions. | D/k, gate và chính sách hiện tại đã thất bại; tái dùng khung kiểm định, không chuyển tham số sang chiến lược mới. |
| [`tests/`](../../tests/), [`results/`](../../results/) | Regression cho kế toán/thời gian, artifact và benchmark đối chiếu. | Test chứng minh logic theo fixture, không chứng minh Trading Edge. |

## 7. Quyết định đóng và kiến trúc tương lai

Không tối ưu thêm `D`, `k`, cost gate hoặc candidate gate của baseline trên dữ liệu đã xem; không mở Holdout để “thử lần cuối”. Không xây production Trading Bot, Market Scanner Bot hay Telegram cho baseline. Chỉ lưu trữ và bảo trì tài liệu/kết quả phục vụ kiểm toán.

Kiến trúc hai bot độc lập vẫn được giữ ở cấp thiết kế: **Market Scanner Bot** đọc thị trường và xuất profile nghiên cứu; **Trading Bot** chỉ chạy profile người dùng chọn và xác nhận, với quyền giao dịch tách khỏi Scanner; Python, Binance Futures và Telegram là nền tảng dự kiến. [Thiết kế Scanner/Telegram](../research/scanner_optimization_telegram.md) là tài liệu lịch sử, **không phải roadmap triển khai baseline**. Một chiến lược mới, nếu được đề xuất sau này, cần giả thuyết, protocol, nguồn chi phí/thực thi và tiêu chí Go/No-Go mới được chốt trước khi phát triển bot.
