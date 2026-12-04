# ART Phase 1.3 — Data Completion & Execution Feasibility Gate

Generated 2026-12-04T22:40:56.356788+00:00. Nghiên cứu exploratory, giữ V2 E=200 bps, D=100 bps, cost=13 bps, execution latency=1000 ms. Không dùng kết quả để điều chỉnh E/D, không mở Untouched Holdout hay triển khai V3/bot.

## 1. Data completion và coverage

| Symbol | Window UTC | Dữ liệu | Kiểm chứng |
|---|---|---|---|
| AIAUSDT | [2026-12-02T17:00:00+00:00, 2026-12-04T17:00:00+00:00) | 416,814 aggTrades | Aggregate ID gaps 0, duplicate 0, tick violations 0; Phase 1.1 manifest/checksum/API boundary |
| EVAAUSDT | [2026-11-28T17:00:00+00:00, 2026-12-04T17:00:00+00:00) | **BLOCKED** | 2026-12-04: neither verified archive nor complete API partition |
| FIGHTUSDT | [2026-11-28T17:00:00+00:00, 2026-12-04T17:00:00+00:00) | 35,111,990 aggTrades | Aggregate ID gaps 0, duplicate 0, tick violations 0; Phase 1.1 manifest/checksum/API boundary |

EVAA 28/11–03/12 UTC: sáu archive và 96.463.495 event đã kiểm checksum/manifest/audit. ZIP và CHECKSUM archive ngày UTC 04/12 đều trả HTTP 404 tại 2026-12-04T22:32:49.2041126Z; cần đúng 17 giờ `[00:00,17:00)` của ngày đó. Không dùng ~18,2 triệu event qua hàng chục nghìn API call nếu có archive chính thức. `art_phase1_3_evaa.py` trả `blocked_coverage`, không tính PnL. `art_volatility_diagnostics.py` đã sửa EVAA thành đủ bảy ngày archive và end 17:00; cache mới được băm theo code, quy tắc, manifest và nội dung partition. Khi archive chưa có, chương trình thất bại trước khi quét partial data. Kết quả EVAA thiếu đoạn cuối của Phase 1.2 vẫn được giữ riêng và không bị gắn nhãn đầy đủ.

## 2. Locked V2: proxy một đơn vị coin

| Symbol | Strict 10s | Strict net bps/initial one-unit notional | Delayed next-trade | Delayed net bps/initial one-unit notional | Diễn giải |
|---|---|---:|---|---:|---|
| AIAUSDT | complete | -33.41 | complete | -33.41 | 203 trade; trade-price proxy, chưa xác nhận market fill |
| EVAAUSDT | BLOCKED | — | BLOCKED | — | thiếu dữ liệu ngày 04/12; không nội suy |
| FIGHTUSDT | timeout | — | complete | -387,181.17 | exit timeout strict; delayed có 1 fill quá 10s, không là fill thực |

`net bps/initial one-unit notional` là chuẩn hóa PnL của một đơn vị coin, **không phải return trên tài khoản vốn hữu hạn**. FIGHT strict không có PnL hoàn chỉnh vì exit timeout: trade đầu tiên sau target đến muộn 38.294 mili giây (khoảng 38,3 giây) ở lỗi đầu tiên. Delayed giữ vị thế và lấy giá trade đầu tiên đến muộn nhưng không chứng minh order book có thanh khoản, spread, depth hoặc khả năng khớp market order. AIA strict hoàn tất trên tape nhưng cũng thiếu bằng chứng BBO/fill thực. Funding, slippage theo phía lệnh, market impact và maintenance margin chưa được mô hình hóa.

## 3. Capital feasibility theo quy tắc sizing đã khóa

Tại mỗi entry signal: quantity = làm tròn lên theo MARKET_LOT_SIZE để đạt `5 USDT × 1,01` **tại giá signal đã biết**. Không dùng giá fill hoặc cực trị tương lai để chọn quantity. Nếu quantity × giá fill proxy dưới 5 USDT, dừng với `trade_price_notional_below_min_proxy` vì không thể xác nhận order admission. [Quy tắc Binance Futures](https://developers.binance.com/zh-CN/docs/products/derivatives-trading-usds-futures/common-definition) dùng **mark price** để kiểm `MIN_NOTIONAL` của lệnh MARKET; tape hiện không có mark price đồng bộ. Đây không phải bằng chứng sàn đã từ chối lệnh. Mỗi trade event khi có vị thế: equity = initial capital + realized net + gross MTM − entry fee − estimated exit fee; cần equity >0 và equity ≥ quantity × current trade price để duy trì **không đòn bẩy**. Nếu không, dừng ở event đầu tiên và ghi trạng thái; không cho chiến lược tiếp tục giao dịch sau thiếu vốn. Cost 13 bps là proxy chia đôi entry/exit. Bộ lọc quantity/min notional là exchangeInfo hiện tại, chưa chứng minh không đổi trong lịch sử.

| Symbol | Execution input | Initial USDT | Completed trades before stop | Status | Max required cash on observed prefix | Min MTM equity | First failure / equity |
|---|---|---:|---:|---|---:|---:|---|
| AIAUSDT | strict | 100 | 40/203 | trade_price_notional_below_min_proxy | 5.57 | 99.82 | trade 41, signal 0.04398, fill 0.04219, qty 115.0, entry notional 4.85 USDT |
| AIAUSDT | strict | 1,000 | 40/203 | trade_price_notional_below_min_proxy | 5.57 | 999.82 | trade 41, signal 0.04398, fill 0.04219, qty 115.0, entry notional 4.85 USDT |
| AIAUSDT | strict | 1,000,000 | 40/203 | trade_price_notional_below_min_proxy | 5.57 | 999,999.82 | trade 41, signal 0.04398, fill 0.04219, qty 115.0, entry notional 4.85 USDT |
| EVAAUSDT | — | — | — | not run | — | — | — |
| FIGHTUSDT | delayed_next_trade_only | 100 | 80/4114 | trade_price_notional_below_min_proxy | 5.48 | 99.55 | trade 81, signal 0.004029, fill 0.003982, qty 1254.0, entry notional 4.99 USDT |
| FIGHTUSDT | delayed_next_trade_only | 1,000 | 80/4114 | trade_price_notional_below_min_proxy | 5.48 | 999.55 | trade 81, signal 0.004029, fill 0.003982, qty 1254.0, entry notional 4.99 USDT |
| FIGHTUSDT | delayed_next_trade_only | 1,000,000 | 80/4114 | trade_price_notional_below_min_proxy | 5.48 | 999,999.55 | trade 81, signal 0.004029, fill 0.003982, qty 1254.0, entry notional 4.99 USDT |

Max required cash là mức lớn nhất **chỉ trên đoạn trước lần dừng đầu tiên**, không phải vốn cần thiết để giao dịch hết cửa sổ. Mức 1.000.000 USDT chỉ là phép kiểm tra xem lỗi có biến mất khi vốn rất lớn; **không** là khuyến nghị vốn. Proxy dưới 5 USDT không được gọi là order rejection: tăng vốn ban đầu không đổi quantity đã gửi, nhưng mark price lịch sử có thể làm kết quả kiểm lọc khác trade price. Vốn khả dụng thực tế còn phụ thuộc mark price, margin và quy tắc sàn; tape MTM ở đây dùng trade price và kiểm no-leverage bảo thủ. Kết quả không chứng minh toàn bộ chiến lược thiếu vốn, vì đường vốn bị dừng trước khi quét hết ledger. Nếu strict timeout, capital audit trên delayed chỉ là chẩn đoán có điều kiện, không chuyển thành kết quả khả thi.

## 4. V3: protocol giả thuyết tối thiểu, chưa triển khai

Giả thuyết cần kiểm tra trên dữ liệu mới: ATR(30) từ nến một phút đã đóng có thể dùng để chuẩn hóa khoảng D và E, với E/D giữ tỷ lệ 2, nhằm **giảm độ phân tán trades/hour giữa coin/trạng thái** so với D=100/E=200 bps cố định. Chọn một mức ATR tham chiếu và giới hạn hợp lệ từ Training chưa dùng cho ART, khóa trước Development; không chọn hệ số dựa trên AIA/EVAA/FIGHT đã xem. Chỉ cập nhật ngưỡng khi FLAT hoặc lúc entry và đóng băng trong vị thế; ATR thiếu warm-up thì abstain. Primary diagnostic là dispersion trades/hour và tỷ lệ thiếu tín hiệu/fill; Net PnL chỉ là safety/outcome phụ, không mặc định cải thiện. Trước mọi implementation phải có archive EVAA đầy đủ, dữ liệu BBO/depth đồng bộ để kiểm tra fill và quy tắc vốn/margin đã khóa.

## 5. Quyết định

**No-Go cho triển khai V3 hiện nay; Trading Edge vẫn inconclusive.** Cửa sổ EVAA chưa đủ; FIGHT strict 1000 ms invalid; AIA chỉ có trade-price proxy và capital check phải dừng theo sizing đã khóa. Delayed proxy và kết quả một đơn vị coin không được gộp thành bằng chứng khả thi với vốn hữu hạn. Giữ nguyên kết quả Phase 1/1.1/1.2 và Untouched Holdout. Chưa triển khai bot production.
