# Định hướng Market Scanner, tối ưu tham số và điều khiển Telegram

Ngày 04/12/2026. Tài liệu định hướng nghiên cứu, nối tiếp [phân tích chiến lược cơ sở](./stop_reverse_research.md) và [Directional Change/Overshoot](./directional_change_edge.md). **Chưa xây bot giao dịch, chưa phát lệnh hoặc kết nối tài khoản.** Scanner và Trading Bot là hai chương trình độc lập. Scanner chỉ đọc dữ liệu và xuất khuyến nghị; Trading Bot chỉ nhận cấu hình do người dùng chủ động chọn và xác nhận. Không có kết quả hiệu quả từ dữ liệu Binance thật ở giai đoạn này.

## 1. Đánh giá khả thi

| Yêu cầu | Khả thi về kỹ thuật? | Điều kiện để kết quả có ý nghĩa |
|---|---|---|
| Quét USDT perpetual đang giao dịch | Có. Lấy universe hiện hành, lọc đúng loại hợp đồng/trạng thái | Lưu universe **theo ngày** khi kiểm định lịch sử; chỉ nhìn danh sách hôm nay gây survivorship bias |
| Lọc thanh khoản, volume, volatility, spread | Có, nhưng spread lịch sử cần quote/BBO, volume trade không thay thế được | Ngưỡng lọc phải đặt trước; chất lượng quote, độ sâu cho khối lượng thực, timestamp đồng bộ |
| DC/Overshoot và mô phỏng baseline | Có, thuật toán quét sự kiện theo giá | Dữ liệu trade/tick đủ mịn; xử lý gap, giá khớp, terminal position và chi phí |
| Tối ưu `D` theo coin | Có về tính toán; **không bảo đảm có D sinh lời** | Walk-forward ngoài mẫu, vùng ổn định, chi phí stress và kiểm soát nhiều phép thử |
| Xếp hạng ứng viên | Có nếu tiêu chí và nguồn dữ liệu nhất quán | Có quyền trả về danh sách rỗng; không xếp hạng các ứng viên không vượt cổng |
| Gửi báo cáo/profile qua Telegram | Có | Bot gửi báo cáo không có quyền giao dịch; tách quyền đọc và quyền đặt lệnh |
| Điều khiển Trading Bot qua Telegram | Có về mặt kỹ thuật, nhưng rủi ro vận hành cao | Xác thực người gửi, lệnh idempotent, trạng thái phiên rõ, xác nhận thao tác quan trọng và bảo vệ khi Telegram lỗi |

Các endpoint/stream, giới hạn và thông số symbol của Binance có thể thay đổi; trước khi triển khai phải đối chiếu tài liệu USDⓈ-M hiện hành. [Danh mục API Binance](https://developers.binance.com/en/docs/catalog), [Binance Public Data](https://github.com/binance/binance-public-data/blob/master/README.md). Telegram cung cấp Bot API, long polling/webhook và `update_id` cho nhận cập nhật; các thông tin này hỗ trợ thiết kế điều khiển nhưng **không thay thế** idempotency ở lớp phiên giao dịch. [Telegram Bot API](https://core.telegram.org/bots/api), [Telegram Bot FAQ](https://core.telegram.org/bots/faq).

## 2. Ranh giới giữa hai bot

```mermaid
flowchart LR
  D[Market data] --> S[Market Scanner: read only]
  S --> R[Report + Trading Profile]
  R --> U[Người dùng xem và chọn]
  U --> T[Trading Bot: kiểm tra profile]
  T --> V[Preview phiên]
  V --> C[Người dùng xác nhận Start]
  C --> X[Trading Bot: phiên giao dịch]
```

Scanner không sở hữu credential đặt lệnh và không được gọi đường đặt lệnh, kể cả khi gửi profile. Trading Bot không tự chọn coin, tự quét, hay tự tối ưu lại. Profile là **đề xuất có thời hạn và provenance**, không phải lệnh giao dịch. Nếu profile hết hạn, không khớp schema/phiên bản chiến lược, hoặc điều kiện thị trường hiện tại vượt ngưỡng an toàn, Trading Bot từ chối bắt đầu và yêu cầu profile mới. Quyết định chấp nhận profile của người dùng và xác nhận `/start` là hai bước tách biệt.

## 3. Tối ưu tham số: MVP chỉ chọn `D`

### 3.1. Vì sao Grid Search + Rolling Walk-forward

Với baseline, `D` quyết định thời điểm vào ban đầu, thời điểm đảo chiều, turnover và chi phí. Một grid **định trước** theo bps, chẳng hạn các mức cách nhau theo tỷ lệ nhân, dễ kiểm toán hơn thuật toán tối ưu black-box. `D` phải được làm tròn theo tick size và đủ lớn so với spread/chi phí đo được. Những mức rất sát nhau nhưng cho cùng giá lệnh sau làm tròn không nên tính thành nhiều phép thử độc lập.

Quy trình rolling walk-forward cho mỗi coin:

1. Chốt một lịch thời gian trước khi tính kết quả: cửa sổ khám phá `W_train`, cửa sổ lựa chọn `W_select`, cửa sổ kiểm chứng `W_test`, rồi cuộn tiến `S` thời gian. Không dùng dữ liệu sau thời điểm phát profile để tính đầu vào của profile.
2. Chạy cùng một grid `D` trên `W_train`. Đánh giá **theo các block thời gian**, không chỉ tổng PnL. Loại mức `D` thiếu mẫu, có chi phí quá lớn, vi phạm drawdown hoặc có kết quả tập trung ở ít giao dịch.
3. Dùng `W_select` để chọn **một vùng D liên tiếp** có kết quả ròng tương đối ổn định. Một điểm cực đại cô lập không đủ. Chọn một giá trị đại diện trong vùng theo quy tắc cố định trước, ví dụ trung vị của vùng; không chỉnh tay sau khi xem `W_test`.
4. Khóa `D` và mọi ngưỡng, chạy `W_test` ngoài mẫu; ghi nhận cả lần thất bại. Cuộn sang kỳ tiếp theo và lặp lại. Các cửa sổ test trùng nhau không được cộng như những quan sát độc lập.
5. Chỉ kết hợp kết quả **test ngoài mẫu** sau khi lịch chọn tham số đã cố định. Báo cáo theo coin, giai đoạn và toàn universe; kết quả của coin bị loại cũng phải được giữ trong hồ sơ nghiên cứu.

Đây là **rolling parameter selection**, không phải chứng minh `D` tối ưu tương lai. Nếu không có vùng vượt các cổng kiểm định, scanner xuất `NO_CANDIDATE`. Các tham số `Entry Distance`, `Trailing Step`, `Maximum Spread`, `Cooldown`, `Maximum Reversal Frequency`, `Session Duration` được ghi và kiểm thử như **hằng số vận hành** trong MVP. Thay chúng đồng thời với `D` sẽ làm nổ số tổ hợp và làm khó phân biệt edge thật với chọn mẫu.

### 3.2. Hàm chọn và vùng ổn định

Không chọn `argmax Net PnL`. Một nguyên tắc đơn giản có thể kiểm thử là **cổng trước, xếp hạng sau**:

- Cổng dữ liệu: đủ ngày/tick, không có gap chưa giải thích, đồng bộ giá và quote, symbol còn giao dịch, đủ lịch sử trước thời điểm quyết định.
- Cổng thực thi: spread và độ sâu đủ cho `Q` dự kiến, chi phí stress không vượt lợi thế gộp, `D` hợp lệ theo tick/giới hạn giao dịch.
- Cổng thống kê: số sự kiện hoàn tất tối thiểu, số block có giao dịch tối thiểu, net expectancy ngoài mẫu dương theo tiêu chí định trước, drawdown/tail risk trong giới hạn, không phụ thuộc gần như toàn bộ vào vài lệnh thắng.
- Cổng ổn định: nhiều `D` **lân cận** cùng vượt cổng; kết quả không đổi dấu mạnh khi thay nhỏ `D`, cửa sổ, chi phí.

Sau cổng, có thể dùng một score **giải thích được** gồm các thành phần chuẩn hóa: net expectancy OOS, tỷ lệ kỳ OOS dương, drawdown/tail risk, ổn định của vùng `D`, thanh khoản và chất lượng thực thi. Score chỉ **xếp thứ tự** các ứng viên đã đạt cổng, không cứu một ứng viên có kỳ vọng ròng âm. Trọng số ban đầu là giả định nghiên cứu, phải được khóa trước OOS; nếu tối ưu trọng số bằng chính OOS thì đó là thêm một vòng data mining. Nên công bố từng thành phần bên cạnh tổng điểm. `Profit Factor` và win rate là chỉ số phụ; chúng có thể rất bất ổn khi ít lệnh hoặc vài thắng lớn. `Market Condition` trong báo cáo nên là mô tả **tại thời điểm phát hành** từ dữ liệu quá khứ, không phải nhãn biết trước tương lai.

### 3.3. Độ dài cửa sổ, mẫu tối thiểu và hiệu lực

Không có số ngày hay số giao dịch tối thiểu phổ quát. `D` nhỏ có rất nhiều giao dịch nhưng các lệnh phụ thuộc mạnh và chi phí cao; `D` lớn có ít lệnh và CI rộng. Thiết kế pilot nên chọn cửa sổ bằng **số sự kiện độc lập tương đối**, số chế độ thị trường và độ rộng CI, rồi kiểm tra độ nhạy với vài lựa chọn cửa sổ đã chốt trước. Một mức tối thiểu kiểu “100 giao dịch” có thể dùng để loại cấu hình quá ít mẫu trong pilot, nhưng **không được coi là chứng nhận ý nghĩa thống kê**; cần số block thời gian đủ lớn và block bootstrap để phản ánh phụ thuộc.

Tần suất tối ưu lại là quyết định thống kê và vận hành: tối ưu quá thường xuyên làm kết quả bám nhiễu gần nhất, quá chậm làm profile lỗi thời. Trong MVP, lịch cập nhật nên cố định và được kiểm định walk-forward; `Valid Until` không được dài hơn thời hạn mà kết quả OOS còn ổn định. Nếu một phiên đang chạy mà profile hết hạn, chính sách nên được ghi trong preview: profile hết hạn **chặn khởi động/tiếp tục phiên mới**, không tự động đổi `D` giữa phiên; phiên hiện tại phải đi theo giới hạn thời gian/rủi ro đã xác nhận. Thay profile cần một phiên mới và xác nhận mới.

### 3.4. Bias và nhiều phép thử

| Rủi ro | Biểu hiện trong dự án | Kiểm soát nghiên cứu |
|---|---|---|
| Look-ahead | Dùng nến hoàn chỉnh, quote tương lai hoặc nhãn trạng thái được biết sau lệnh | Sự kiện theo thứ tự timestamp, feature chỉ từ quá khứ, gap thời gian giữa train/test nếu dữ liệu/nhãn chồng lấn |
| Selection | Chỉ báo cáo Top 3 thắng; bỏ coin không đủ thanh khoản hoặc thất bại | Lưu universe, toàn bộ kết quả và lý do loại theo ngày |
| Survivorship | Quét danh sách coin hiện tại rồi backtest lịch sử | Universe point-in-time: ngày niêm yết, hủy niêm yết, trạng thái giao dịch |
| Multiple testing | Hàng trăm coin × nhiều `D` × nhiều cửa sổ × nhiều score | Khóa grid và score, giữ holdout cuối, điều chỉnh kiểm định theo toàn bộ quá trình chọn (max-statistic/block bootstrap hoặc tương đương) |
| Overfitting cost | Giả định spread/slippage dễ chịu để một coin trông tốt | Dải chi phí và stress theo thanh khoản/volatility, báo cáo break-even cost |

**Đơn vị tái lấy mẫu** nên là block thời gian hoặc ngày, không bootstrap từng giao dịch độc lập. Toàn bộ quy trình chọn coin và `D` phải chạy lại trong mỗi mẫu bootstrap nếu muốn CI cho **scanner hoàn chỉnh**; CI trên coin đã được chọn từ cùng dữ liệu sẽ quá lạc quan. Một holdout cuối chưa từng dùng để đổi grid/cổng/score là bằng chứng quan trọng hơn một p-value đẹp sau nhiều vòng thử.

## 4. Dữ liệu cần thiết và độ phức tạp

Quét universe hiện hành có thể dựa trên metadata symbol, quote asset và contract type/trading status của thị trường USDⓈ-M; không nên suy loại hợp đồng chỉ từ hậu tố `USDT`. Volume 24h chỉ là sàng lọc sơ bộ. Nghiên cứu DC cần **trade-level** hoặc tick đủ mịn; spread cần bid/ask đồng bộ; mô phỏng giá khớp và `Maximum Spread` cần BBO/sổ lệnh lịch sử hoặc thu thập riêng. Binance Public Data chính thức có `trades`/`aggTrades` USD-M theo daily/monthly, nhưng trade price không phải bid/ask và không bảo đảm fill. [Binance Public Data README](https://github.com/binance/binance-public-data/blob/master/README.md). Chưa có tập dữ liệu quote lịch sử đầy đủ và đã xác minh trong workspace; do đó scanner MVP chỉ có thể **nghiên cứu trên dữ liệu trade** nếu chưa thu thập quote, và không được gắn nhãn “execution validated”.

Nếu `K` coin, `G` giá trị `D`, `N_i` giao dịch giá của coin `i`, chi phí quét trực tiếp xấp xỉ `O(G × ΣN_i)`; bộ nhớ có thể `O(max N_i)` khi nạp cả file, hoặc gần `O(G)` khi xử lý streaming theo coin và D. Tối ưu nhiều cửa sổ chồng lấn có thể tính lặp rất nhiều; nên chia theo ngày, cache dữ liệu đã chuẩn hóa và sự kiện, rồi cộng metrics theo cửa sổ **với biên trạng thái được xử lý rõ**. Đầu vào trade-level toàn thị trường có thể lớn hơn nhiều so với OHLCV; một MVP hợp lý là sàng lọc metadata/volume/spread trước, rồi chỉ tải và phân tích tick của một nhóm nhỏ. Sàng lọc này phải được tái hiện point-in-time trong kiểm định lịch sử.

## 5. Hợp đồng Trading Profile

Profile là tài liệu cấu hình bất biến cho **một symbol, một phiên bản chiến lược, một lần nghiên cứu**. Có thể gửi dưới dạng JSON qua người dùng; hai bot không cần chung database. Ví dụ dưới đây là **mẫu schema minh họa, không phải khuyến nghị giao dịch**:

```json
{
  "schema_version": "1.0",
  "profile_id": "scan-2026-12-04T09:00:00Z-EXAMPLEUSDT-001",
  "symbol": "EXAMPLEUSDT",
  "market": "BINANCE_USDM_PERPETUAL",
  "strategy_type": "TRAILING_STOP_REVERSE",
  "strategy_version": "baseline-1",
  "trading_parameters": {
    "trailing_distance_bps": 50,
    "entry_distance_bps": 50,
    "trailing_step_bps": 0,
    "max_spread_bps": 4,
    "cooldown_seconds": 0,
    "max_reversals_per_hour": 20,
    "session_duration_minutes": 60
  },
  "validation": {
    "result": "RESEARCH_ONLY",
    "oos_net_expectancy_bps": null,
    "oos_profit_factor": null,
    "oos_max_drawdown_pct": null,
    "sample_trades": 0,
    "stable_d_range_bps": [40, 60],
    "data_quality": "UNVERIFIED",
    "execution_cost_model": "UNVERIFIED"
  },
  "market_snapshot": {
    "observed_at": "2026-12-04T09:00:00Z",
    "spread_bps": null,
    "volatility_bps": null,
    "volume_24h_usdt": null
  },
  "generated_at": "2026-12-04T09:00:00Z",
  "valid_until": "2026-12-04T10:00:00Z",
  "research_run_id": "example-only"
}
```

Trường `RESEARCH_ONLY`, symbol giả và `null` khiến ví dụ **không đủ điều kiện khởi động**. Một profile thật phải có nguồn dữ liệu, khoảng train/select/test, tham số chi phí, thời điểm tính và kết quả validation đầy đủ; `profile_id` không nên tự cấp quyền. Có thể thêm digest của nội dung chuẩn hóa để phát hiện profile bị sửa khi sao chép, nhưng digest **không chứng minh nguồn phát** nếu không có cơ chế xác thực. Trading Bot phải kiểm tra: schema/strategy version hỗ trợ, symbol đúng thị trường và còn giao dịch, `generated_at < now < valid_until` theo UTC tin cậy, không có trường lạ nguy hiểm, số hợp lệ/đơn vị rõ, `D` phù hợp tick size, profile chưa bị thu hồi, kết quả validation đủ điều kiện, spread/thanh khoản hiện tại trong giới hạn, và các giới hạn vốn/đòn bẩy/rủi ro do người dùng thiết lập **nằm ngoài** profile Scanner. Không cho profile ghi đè quyền giao dịch hoặc giới hạn rủi ro của Trading Bot.

### Báo cáo Telegram của Scanner

Báo cáo nên có `Generated At`, `Valid Until`, vũ trụ đã quét, số coin qua từng cổng, các giả định phí/quote, và nếu không đạt cổng thì **“Không có ứng viên đủ điều kiện”**. Top 3 chỉ là giới hạn hiển thị, không phải quota phải lấp. Mỗi ứng viên có symbol, score và các thành phần, market condition mô tả, volatility, biên độ/thời lượng sóng, Overshoot Ratio, whipsaw, spread và độ sâu, `D` đề xuất/vùng ổn định, tham số cố định khác, net expectancy/PF/drawdown OOS, số giao dịch/block, kết quả validation, cảnh báo rủi ro. Nhãn rõ: **“mô phỏng lịch sử, không dự báo lợi nhuận tương lai”**. Nếu spread không có dữ liệu, ghi `N/A`, không điền giá ước lượng như quan sát thực.

## 6. Telegram Control: quy trình và trạng thái

Chỉ chấp nhận điều khiển từ `from.id` trong allowlist của bot và trong chat riêng được phép; không dựa vào username, tên hiển thị hoặc nội dung profile để xác thực. Với webhook, kiểm tra secret header và TLS; với polling, ghi bền `update_id` đã xử lý. Telegram nêu rằng polling và webhook là hai cách nhận update thay thế, và `getUpdates` dùng offset để xác nhận update; việc nhận lại hoặc mất kết nối vẫn đòi hỏi **idempotency nghiệp vụ**. [Telegram Bot FAQ](https://core.telegram.org/bots/faq), [Telegram Bot API](https://core.telegram.org/bots/api).

```mermaid
stateDiagram-v2
  [*] --> EMPTY
  EMPTY --> PROFILE_LOADED: /config hợp lệ
  PROFILE_LOADED --> READY: /capital /leverage /risk + kiểm tra
  READY --> PREVIEW: /start yêu cầu xem trước
  PREVIEW --> RUNNING: xác nhận đúng phiên, còn hiệu lực
  RUNNING --> PAUSED: /pause
  PAUSED --> RUNNING: /resume + kiểm tra lại + xác nhận
  RUNNING --> STOPPED: /stop
  PAUSED --> STOPPED: /stop
  RUNNING --> EMERGENCY: /emergency
  PAUSED --> EMERGENCY: /emergency
  STOPPED --> [*]
  EMERGENCY --> [*]
```

`/config` nhận profile nhưng **không đặt lệnh**. `/capital`, `/leverage`, `/risk` chỉnh giới hạn phiên trong trạng thái chuẩn bị và làm mất hiệu lực preview cũ. `/start` trước hết tạo preview: symbol, D, khối lượng tối đa, giá trị vị thế, ký quỹ, đòn bẩy, phí/slippage giả định, giới hạn lỗ, thời hạn profile/phiên và hành động khi pause/stop. Chỉ một xác nhận gắn `session_id + preview_hash + nonce + expiry` mới chuyển sang `RUNNING`; callback cũ hoặc sau khi cấu hình đổi phải bị từ chối. `/status`, `/position`, `/pnl`, `/history` chỉ đọc và phải phân biệt PnL đã chốt, chưa chốt, phí/funding và thời điểm cập nhật.

`/pause` cần định nghĩa cụ thể vì bot luôn giữ vị thế theo baseline: đề xuất **ngừng tạo vị thế mới, đóng vị thế hiện tại và hủy lệnh chờ rồi giữ cấu hình để có thể tiếp tục**. `/resume` phải kiểm tra lại profile/market/risk và cần preview/xác nhận mới; không thể ngầm nối lại với vị thế cũ. `/stop` đóng vị thế/hủy lệnh rồi kết thúc phiên. `/emergency` ưu tiên cao nhất: hủy lệnh chờ, đóng vị thế, khóa lệnh mới, xác minh trạng thái sàn và báo kết quả thực tế; không được chỉ báo “đã dừng” vì đã gửi yêu cầu. Nếu đóng/hủy thất bại hoặc trạng thái sàn không rõ, báo `UNRESOLVED` và tiếp tục đối soát. Đây là **đề xuất ngữ nghĩa vận hành** cần chốt trước khi code; không phải hành vi đã triển khai.

Chống lệnh trùng theo nhiều lớp: `update_id`/callback ID để chống nhận lại, khóa chuyển trạng thái theo `session_id`, idempotency key cho mỗi tác vụ nghiệp vụ, và đối soát order/position trước khi thử lại khi phản hồi API không rõ. Nút Telegram có thể được bấm nhiều lần hoặc đến muộn; không tin `callback_data` hay text do người gửi cung cấp. Lệnh khẩn cấp có thể được nhận mà không cần một vòng xác nhận chậm, nhưng vẫn phải kiểm tra người gửi và trạng thái, ghi audit, rồi xác minh kết quả. Các thao tác làm tăng rủi ro (`/start`, `/resume`, tăng vốn/đòn bẩy) cần xác nhận ngay tại thời điểm hành động. Telegram Bot API có `CallbackQuery`/nút nhưng chúng chỉ là cơ chế tương tác, không tự đảm bảo quyền hạn hoặc tính một-lần. [Telegram Bot API](https://core.telegram.org/bots/api).

### Tình huống bất thường cần quyết định trước

| Sự kiện | Hành vi nghiên cứu đề xuất |
|---|---|
| Profile hết hạn trước `/start` hoặc `/resume` | Từ chối; yêu cầu báo cáo/profile mới |
| Profile hết hạn giữa phiên | Không tự thay `D`; tuân thủ thời hạn phiên và giới hạn rủi ro đã xác nhận, cảnh báo người dùng |
| Telegram mất kết nối nhưng giao dịch còn chạy | Bot giữ các giới hạn rủi ro cục bộ đã xác nhận; không dựa vào Telegram để thoát lệnh; đánh dấu điều khiển từ xa không khả dụng |
| API trạng thái lệnh timeout/không rõ | Không gửi lại mù; đối soát order ID/vị thế trước khi quyết định tiếp |
| Một phần lệnh đảo chiều được khớp | Trạng thái `UNRESOLVED`; khóa lệnh mới cho đến khi biết vị thế ròng thực |
| Spread tăng hoặc thanh khoản giảm vượt cổng | Không bắt đầu phiên mới; phiên đang chạy dùng chính sách rủi ro đã xác nhận, không tự tối ưu tham số |
| Lệnh `/pause`/`/stop` đến lúc đang đảo chiều | Tuần tự hóa chuyển trạng thái; ưu tiên ngừng mở mới, rồi đối soát và đóng/cancel theo trạng thái thật |
| Bot khởi động lại | Phục hồi từ trạng thái lưu bền và **đối soát sàn** trước khi chấp nhận điều khiển mới |
| Hai profile cùng symbol hoặc hai phiên chồng nhau | Chỉ một phiên sở hữu symbol/tài khoản theo giới hạn đã định; profile mới không tự thay phiên đang chạy |

## 7. Phương án MVP và kế hoạch nghiên cứu

**MVP nghiên cứu** có thể gồm: (1) universe USDT perpetual point-in-time cho một tập giai đoạn; (2) cổng dữ liệu/thanh khoản/spread minh bạch; (3) grid một chiều `D`; (4) walk-forward cố định, tính đủ gross/net, OOS, drawdown, chi phí stress, vùng D lân cận; (5) xếp hạng ứng viên qua cổng, có thể trả danh sách rỗng; (6) xuất báo cáo và profile `RESEARCH_ONLY` có cấu trúc. Chưa cần Trading Bot có quyền đặt lệnh để kiểm định liệu Scanner có dự báo được hiệu quả OOS. Telegram ở pha này chỉ gửi báo cáo, không nhận lệnh giao dịch.

**Thứ tự kiểm chứng:**

1. Xác minh dữ liệu trade và quote lịch sử, metadata symbol theo thời điểm, chất lượng và dung lượng. Nếu không có quote đáng tin cậy, giới hạn kết luận ở cấu trúc giá và stress cost.
2. Khóa trước grid D, cổng, cách tính score, lịch train/select/test, đơn vị bootstrap và dải chi phí. Dùng một số coin thanh khoản cao để kiểm tra đường xử lý trước khi quét toàn bộ universe.
3. Chạy walk-forward và lưu **mọi** kỳ scan, cả khi không có ứng viên. So sánh Top N với baseline đơn giản và với lựa chọn ngẫu nhiên/không chọn, xét cùng chi phí và cùng tập ngày.
4. Kiểm tra profile đề xuất có còn hiệu quả trong thời gian `Valid Until` ngoài mẫu hay không; nếu hiệu quả chỉ tồn tại trên train/select, không đưa khuyến nghị giao dịch.
5. Chỉ khi có bằng chứng OOS lặp lại sau chi phí mới thiết kế chi tiết Trading Bot và thử điều khiển bằng môi trường không đặt lệnh thật, với trạng thái phiên và tình huống lỗi ở trên.

**Điều kiện dừng:** nếu không có vùng D ổn định với net expectancy OOS dương dưới chi phí/quote khả thi, hoặc kết quả chỉ đến từ vài coin/giai đoạn được chọn sau khi nhìn dữ liệu, dừng hướng scanner tối ưu `D` cho baseline. Không tăng số tham số để “cứu” một baseline không có edge. Nếu nghiên cứu có tín hiệu nhưng chưa có quote/fill, kết luận chỉ là **ứng viên cần kiểm chứng thực thi**, không phải cấu hình sẵn sàng giao dịch.
