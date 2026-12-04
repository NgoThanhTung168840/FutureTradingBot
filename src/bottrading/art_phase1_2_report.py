"""Render ART Phase 1.2 execution and volatility diagnostics, preserving prior reports."""
from __future__ import annotations

import json
import math
from pathlib import Path


def capital_proxy(min_price,max_price,step,min_qty,min_notional,max_drawdown_one_unit):
    """Observed fixed-quantity lower bound, not exchange margin or liquidation model."""
    qty=max(min_qty,math.ceil((min_notional/min_price-1e-12)/step)*step)
    return {"fixed_qty":qty,"min_order_notional_at_low":qty*min_price,
            "max_observed_position_notional":qty*max_price,
            "observed_drawdown_cash":qty*max_drawdown_one_unit,
            "conservative_cash_proxy":qty*(max_price+max_drawdown_one_unit)}


def fmt(value,digits=2):
    return "—" if value is None else f"{value:,.{digits}f}"


def report(root=Path("results/art_phase1_2")):
    prior=json.loads(Path("results/art_phase1_targeted/summary.json").read_text(encoding="utf-8"))
    universe=json.loads(Path("data/art_phase1_live/universe_current.json").read_text(encoding="utf-8"))
    info={s["symbol"]:s for s in universe["symbols"] if s["symbol"] in ("AIAUSDT","EVAAUSDT","FIGHTUSDT")}
    execution={s:json.loads((root/(s.lower()+"_execution.json")).read_text(encoding="utf-8"))
               for s in ("AIAUSDT","FIGHTUSDT") if (root/(s.lower()+"_execution.json")).exists()}
    vol={s:json.loads((root/(s.lower()+"_volatility.json")).read_text(encoding="utf-8"))
         for s in ("SOLUSDT","DOGEUSDT","AVAXUSDT","AIAUSDT","EVAAUSDT","FIGHTUSDT")
         if (root/(s.lower()+"_volatility.json")).exists()}
    old={s:json.loads((root/(s.lower()+"_v2_replay.json")).read_text(encoding="utf-8"))
         for s in ("SOLUSDT","DOGEUSDT","AVAXUSDT") if (root/(s.lower()+"_v2_replay.json")).exists()}
    lines=["# ART Phase 1.2 — Execution Model Verification & Volatility Diagnostics","",
           "Nghiên cứu chẩn đoán trên quy tắc ART đã khóa. Không mở rộng grid E/D, không triển khai V3 và không dùng kết quả này để chọn latency có PnL tốt nhất. Phase 1 và 1.1 được giữ nguyên. Checkpoint replay mới có run fingerprint từ cửa sổ, grid, source, manifest và API metadata; checkpoint cũ thiếu fingerprint bị từ chối khi resume. File diagnostic từng symbol cũng lưu fingerprint để chặn tái sử dụng với code/dữ liệu khác.","",
           "## Trạng thái dữ liệu EVAA","",
           "Archive UTC 04/12/2026 của EVAAUSDT và checksum vẫn trả HTTP 404 ở lần kiểm tra 04/12/2026 20:36 UTC. Sáu archive trước đó (28/11–03/12) đã được kiểm checksum và audit; 96.463.495 aggTrades. Không dùng hàng chục nghìn request API, không tạo PnL EVAA và không thay cửa sổ `[2026-11-28T17:00Z, 2026-12-04T17:00Z)`. ATR EVAA bên dưới chỉ dùng đoạn đã thu thập, không được coi là kết quả cửa sổ đầy đủ.","",
           "## Execution model","",
           "Baseline strict: signal tại aggTrade, target = signal timestamp + latency; giá tham chiếu là aggTrade đầu tiên tại/sau target nếu chờ không quá 10 giây. Quá hạn thì cả nhánh bị đánh dấu timeout, không xóa lệnh/vị thế và không gán PnL bằng 0. Sensitivity `next_trade` dùng giá aggTrade đầu tiên kể cả quá 10 giây; đây là **delayed trade-price proxy, không phải market-order fill**. Hai nhánh có cùng tín hiệu trước khi thời gian fill làm thay đổi trạng thái về sau.","",
           "Không có trade trên tape trong 10 giây chỉ chứng minh thiếu giá giao dịch quan sát được; không chứng minh order book không có thanh khoản. Execution latency là độ trễ giả định trước khi tìm giá. Data gap là thiếu event trong dữ liệu và phải được kiểm bằng ID/timestamp/coverage riêng; Phase 1.1 ghi 0 aggregate ID gap trong cửa sổ AIA/FIGHT nên các khoảng chờ này không tự động là lỗi dữ liệu. Entry timeout xảy ra khi đang FLAT; exit timeout xảy ra khi còn vị thế và có rủi ro giá tiếp tục chạy. Các nguyên nhân này không thể gộp làm một.","",
           "### Latency sensitivity cố định: V2, D=100 bps, E=200 bps, cost=13 bps","",
           "Wait/price delta, break-even cost và Return/DD thuộc nhánh delayed; ở nhánh strict hoàn tất hai mô hình có cùng kết quả. Return/DD = net bps ban đầu / max drawdown bps ban đầu, không phải Sharpe hoặc return trên vốn cấp phát.","",
           "| Symbol | Latency ms | Strict | Strict net bps | Delayed net bps | Delayed trades | Wait p50/p90/p99/max ms | Price Δ median / p90 abs bps | >10s fills | Max pending exit MFE | Break-even cost bps | Return/DD |",
           "|---|---:|---|---:|---:|---:|---|---|---:|---:|---:|---:|"]
    for s in ("AIAUSDT","FIGHTUSDT"):
        if s not in execution:continue
        by={(x["latency_ms"],x["policy"]):x for x in execution[s]["rows"]}
        for latency in (0,100,250,500,1000,2000):
            a=by[(latency,"strict")];b=by[(latency,"next_trade")]
            wait="/".join(fmt(b[k],0) for k in ("wait_ms_median","wait_ms_p90","wait_ms_p99","wait_ms_max"))
            sn=a["summary"]["net_bps_initial"] if a["summary"] else None
            bn=b["summary"]["net_bps_initial"] if b["summary"] else None
            nt=b["summary"]["trade_count"] if b["summary"] else None
            price_delta=fmt(b["price_delta_bps_median"])+" / "+fmt(b["price_delta_bps_p90_abs"])
            lines.append(f'| {s} | {latency} | {a["state"]} | {fmt(sn)} | {fmt(bn)} | {fmt(nt,0)} | {wait} | {price_delta} | {b["fills_exceed_10s"]} | {fmt(b.get("pending_exit_mfe_max"),6)} | {fmt(b.get("break_even_cost_bps"))} | {fmt(b.get("return_drawdown_ratio"))} |')
    lines += ["", "Price delta trong JSON là `(trade_price/signal_price − 1) × 10.000`, có dấu theo hướng giá, chưa quy đổi thành adverse slippage theo phía lệnh. MFE pending exit trong bảng là gross favorable PnL lớn nhất so với **giá entry** tại signal exit và các trade event trong lúc pending, đo bằng đơn vị giá của một coin; ở latency 0 nó chính là giá trị tại signal, không phải phần tăng thêm sau signal. Mỗi timeout JSON lưu signal/target/first-trade timestamp, giá, side, entry, gross MTM trước timeout và MFE quan sát được trong lúc pending exit trước ngưỡng timeout. Đây không phải order-book liquidity test.","",
              "### Timeout và trade ledger","",
              "| Symbol | Latency | Timeout | Signal ms/price | Target ms | Last observed ms/price | First late trade ms/price | Wait ms | Price delta bps | Position side | Gross MTM before timeout | Pending exit MFE |",
              "|---|---:|---|---|---:|---|---|---:|---:|---:|---:|---:|"]
    for s,x in execution.items():
        for row in x["rows"]:
            if row["policy"]!="strict" or not row["timeout_detail"]:continue
            t=row["timeout_detail"][0]
            lines.append(f'| {s} | {row["latency_ms"]} | {t["action"]} | {t["signal_ms"]} / {t["signal_price"]} | {t["target_ms"]} | {t["last_observed_before_timeout_ms"]} / {t["last_observed_before_timeout_price"]} | {t["first_trade_ms"]} / {t["first_trade_price"]} | {t["wait_ms"]} | {fmt(t["price_delta_bps"])} | {t["position_side"]} | {fmt(t["unrealized_gross_before_timeout"],6)} | {fmt(t["pending_mfe"],6)} |')
    lines += ["", "Ledger CSV của cấu hình chính V2 D=100/E=200, latency 1000 ms được xuất riêng cho strict và delayed ở những nhánh hoàn tất. Ledger AIA V0 D=100, latency 1000 ms cũng được xuất vì đây là nhánh primary còn lại hoàn tất trong Phase 1.1. Ledger lưu entry/exit, tín hiệu, gross/cost/net, MFE và terminal flag. Với nhánh strict timeout, ledger dừng ở trạng thái *không định giá được*; không công bố PnL giả.",
              "- [AIA V0 strict ledger](../../results/art_phase1_2/aiausdt_v0_d100_1000ms_ledger.csv), [AIA V2 strict ledger](../../results/art_phase1_2/aiausdt_v2_d100_e200_strict_ledger.csv), [AIA V2 delayed ledger](../../results/art_phase1_2/aiausdt_v2_d100_e200_next_trade_ledger.csv).",
              "- [FIGHT V2 delayed ledger](../../results/art_phase1_2/fightusdt_v2_d100_e200_next_trade_ledger.csv); strict 1000 ms bị timeout nên không có ledger PnL hoàn chỉnh.","",
              "## Min notional, step size và vốn","",
              "Dùng bộ lọc exchangeInfo **hiện tại**, chưa chứng minh các bộ lọc này không đổi trong quá khứ. Số lượng cố định tối thiểu dưới đây đáp ứng min notional 5 USDT ngay cả tại giá thấp nhất quan sát được; đây là phép chặn dưới bảo thủ theo toàn cửa sổ, không phải quy tắc sizing giao dịch khả thi theo thông tin trước thời điểm entry. Cash proxy = quantity × (max observed price + max observed drawdown trên một đơn vị), không gồm maintenance margin, funding hay liquidation.","",
              "| Symbol | Market step | Min qty | Fixed qty proxy | Min notional at low | Max position notional | Drawdown cash proxy | Conservative cash proxy |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in ("AIAUSDT","FIGHTUSDT"):
        c=prior["coverage"][s];f=info[s]["filters"]
        lot=next(v for v in f if v["filterType"]=="MARKET_LOT_SIZE")
        base=next(v for v in prior["results"] if v["symbol"]==s and v["version"]=="V2_2" and v["d_bps"]==100 and v["cost_bps"]==13 and v["latency_ms"]==0)
        cap=capital_proxy(c["min_price"],c["max_price"],float(lot["stepSize"]),
                          float(lot["minQty"]),5,base["max_drawdown"])
        lines.append(f'| {s} | {lot["stepSize"]} | {lot["minQty"]} | {fmt(cap["fixed_qty"],1)} | {fmt(cap["min_order_notional_at_low"])} | {fmt(cap["max_observed_position_notional"])} | {fmt(cap["observed_drawdown_cash"])} | {fmt(cap["conservative_cash_proxy"])} |')
    evaa_lot=next(v for v in info["EVAAUSDT"]["filters"] if v["filterType"]=="MARKET_LOT_SIZE")
    lines.append(f'| EVAAUSDT | {evaa_lot["stepSize"]} | {evaa_lot["minQty"]} | — | — | — | — | — |')
    lines += ["", "## ATR(30) từ nến một phút đã đóng","",
              "True Range của nến đã đóng = max(high−low, |high−close trước|, |low−close trước|). ATR là trung bình 30 TR liên tiếp, chia close nến hiện tại rồi đổi sang bps. Khoảng phút thiếu làm reset warm-up; không dùng nến đang mở. Directional change là đổi dấu giữa hai lần thay đổi giá khác 0 liên tiếp trên trade tape, chia số giờ quan sát. SOL/DOGE/AVAX dùng 17–18/11/2026, hai ngày kỹ thuật đã xem trong Phase 2.1 và nằm trước Untouched Holdout 19/11–02/12; AIA/FIGHT dùng cửa sổ đã khóa, EVAA dùng phần 28/11 17:00–04/12 00:00 UTC vì thiếu archive cuối. Khác giai đoạn, nên so sánh chỉ mô tả, không là phép kiểm tra nhân quả giữa coin.","",
              "| Symbol | Rows | ATR bars | ATR p10 | Median | p90 | p99 | Median D/ATR | Median E/ATR | Direction changes/hour |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s,x in vol.items():
        a=x["atr_bps"]
        lines.append(f'| {s}{"*" if x["incomplete_target_window"] else ""} | {x["rows"]:,} | {x["atr_observations"]:,} | {fmt(a["p10"])} | {fmt(a["median"])} | {fmt(a["p90"])} | {fmt(a["p99"])} | {fmt(x["d100_over_atr_median"])} | {fmt(x["e200_over_atr_median"])} | {fmt(x["directional_changes_per_hour"])} |')
    lines += ["", "### Cùng E=2%, D=1%: turnover và whipsaw", "",
              "| Symbol | Window | Trades/hour | Holding s | Gross expectancy bps/trade | Net expectancy bps/trade | Whipsaw completed |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for s in ("SOLUSDT","DOGEUSDT","AVAXUSDT","AIAUSDT","FIGHTUSDT"):
        if s in old:
            x=old[s]["summary"];duration=48;window="17–18/11, 48h"
        else:
            c=prior["coverage"][s]
            x=next(v for v in prior["results"] if v["symbol"]==s and v["version"]=="V2_2" and v["d_bps"]==100 and v["cost_bps"]==13 and v["latency_ms"]==0)
            duration=(c["end_ms_exclusive"]-c["start_ms"])/3_600_000
            window=f'{duration:.0f}h target'
        lines.append(f'| {s} | {window} | {x["trade_count"]/duration:.2f} | {x["average_holding_ms"]/1000:.2f} | {fmt(x["gross_expectancy_bps"])} | {fmt(x["net_expectancy_bps"])} | {fmt(x["whipsaw_frequency_completed"]*100)}% |')
    lines.append("| EVAAUSDT | target incomplete | — | — | — | — | — |")
    lines += ["", "ATR mô tả biên độ nến một phút; tần suất đảo chiều và mật độ event ảnh hưởng số lần chạm D/E ở mức microsecond–second. Vì vậy cùng D/E danh nghĩa có thể dẫn đến turnover khác nhau mạnh giữa coin. Đây là **diễn giải cơ chế phù hợp với dữ liệu**, chưa phải kiểm định rằng ATR dự báo turnover hay lợi nhuận. Chưa chọn hệ số ATR.","",
              "## Khả năng bổ sung microstructure","",
              "Đã tải mẫu [archive `bookDepth` AIAUSDT 03/12](https://data.binance.vision/?prefix=data%2Ffutures%2Fum%2Fdaily%2FbookDepth%2FAIAUSDT%2F), checksum SHA-256 khớp. File có 2.880 snapshot trong ngày, các cột `timestamp,percentage,depth,notional`, mức ±0,2% đến ±5%; không có best bid/ask, hàng đợi hay trạng thái book ở đúng từng signal. Đã kiểm tra đường dẫn archive daily `bookTicker` và `depth` cho AIA 03/12 nhưng không thấy file theo cấu trúc đó; điều này không chứng minh không có nguồn bên thứ ba. Archive fundingRate monthly của AIA 11/2026 có checksum, và Binance có [funding history REST](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data) cùng [market WebSocket streams](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Live-Subscribing-Unsubscribing-to-streams). Chưa thu thập funding hay BBO lịch sử đồng bộ cho toàn cửa sổ; không dùng order book hiện tại để dựng quá khứ. Nếu tiếp tục nghiên cứu, thu thập realtime `bookTicker`, depth diff/snapshot, aggTrade, funding/mark price và local receive timestamp cùng sequence/update ID, đồng bộ đồng hồ và kiểm tra gap trước khi mô phỏng market order.","",
              "## Kết luận","",
              "**Chưa đủ cơ sở nghiên cứu V3 hoặc đánh giá Trading Edge.** EVAA còn thiếu 17 giờ cuối UTC 04/12; market-order fill chưa được xác minh bằng BBO/depth đồng bộ; capital ledger, funding và margin chưa mô phỏng. AIA dương ở latency 500/2000 ms trong sensitivity nhưng cấu hình chính 1000 ms âm, và không được chọn lại latency sau khi xem kết quả. Strict timeout và delayed trade-price proxy phải được đọc song song, không chọn nhánh cho kết quả dương để ra quyết định. Kết quả ATR/turnover chỉ gợi ý cơ chế cần kiểm tra trước trên dữ liệu mới. Không mở Untouched Holdout, không triển khai production bot/Telegram/Risk Manager nâng cao.",""]
    Path("docs/reports/art_phase1_2_execution_volatility.md").write_text("\n".join(lines),encoding="utf-8")


if __name__=="__main__":report()
