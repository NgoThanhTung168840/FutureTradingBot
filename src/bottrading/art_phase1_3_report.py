"""Evidence report for EVAA coverage, locked V2 and finite-cash feasibility gate."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


def fmt(value,places=2):
    return "—" if value is None else f"{value:,.{places}f}"


def report(root=Path("results/art_phase1_3")):
    root.mkdir(parents=True,exist_ok=True)
    prior=json.loads(Path("results/art_phase1_targeted/summary.json").read_text(encoding="utf-8"))
    execution={s:json.loads((Path("results/art_phase1_2")/(s.lower()+"_execution.json")).read_text(encoding="utf-8"))
               for s in ("AIAUSDT","FIGHTUSDT")}
    evaa=json.loads((root/"evaausdt_v2_locked.json").read_text(encoding="utf-8"))
    archive_check=json.loads(Path("data/art_phase1_3/archive_check.json").read_text(encoding="utf-8"))
    capitals={s:json.loads((root/(s.lower()+"_capital.json")).read_text(encoding="utf-8"))
              for s in ("AIAUSDT","EVAAUSDT","FIGHTUSDT") if (root/(s.lower()+"_capital.json")).exists()}
    evaa_blocked=evaa["status"]=="blocked_coverage"
    aia=next(x for x in execution["AIAUSDT"]["rows"] if x["latency_ms"]==1000 and x["policy"]=="strict")
    fight_strict=next(x for x in execution["FIGHTUSDT"]["rows"] if x["latency_ms"]==1000 and x["policy"]=="strict")
    fight_delayed=next(x for x in execution["FIGHTUSDT"]["rows"] if x["latency_ms"]==1000 and x["policy"]=="next_trade")
    lines=["# ART Phase 1.3 — Data Completion & Execution Feasibility Gate","",
           f'Generated {dt.datetime.now(dt.timezone.utc).isoformat()}. Nghiên cứu exploratory, giữ V2 E=200 bps, D=100 bps, cost=13 bps, execution latency=1000 ms. Không dùng kết quả để điều chỉnh E/D, không mở Untouched Holdout hay triển khai V3/bot.',"",
           "## 1. Data completion và coverage","",
           "| Symbol | Window UTC | Dữ liệu | Kiểm chứng |",
           "|---|---|---|---|"]
    for symbol in ("AIAUSDT","EVAAUSDT","FIGHTUSDT"):
        start,end=prior["windows"][symbol]
        if symbol=="EVAAUSDT" and evaa_blocked:
            lines.append(f'| {symbol} | [{start}, {end}) | **BLOCKED** | {evaa["reason"]} |')
        elif symbol=="EVAAUSDT":
            c=evaa["coverage"]
            lines.append(f'| {symbol} | [{start}, {end}) | {c["rows_in_window"]:,} aggTrades | Aggregate ID gaps {c["aggregate_id_gaps"]}, duplicate {c["duplicate_ids"]}, tick violations {c["tick_violations_current_tick"]}; verified manifest/checksum/boundary |')
        else:
            c=prior["coverage"][symbol]
            lines.append(f'| {symbol} | [{start}, {end}) | {c["rows_in_window"]:,} aggTrades | Aggregate ID gaps {c["aggregate_id_gaps"]}, duplicate {c["duplicate_ids"]}, tick violations {c["tick_violations_current_tick"]}; Phase 1.1 manifest/checksum/API boundary |')
    coverage_note=("EVAA 28/11–03/12 UTC: sáu archive và 96.463.495 event đã kiểm checksum/manifest/audit. ZIP và CHECKSUM archive ngày UTC 04/12 đều trả HTTP 404 tại "+archive_check["checked_at_utc"]+"; cần đúng 17 giờ `[00:00,17:00)` của ngày đó. Không dùng ~18,2 triệu event qua hàng chục nghìn API call nếu có archive chính thức. `art_phase1_3_evaa.py` trả `blocked_coverage`, không tính PnL."
                   if evaa_blocked else "EVAA đã đủ bảy archive UTC giao với cửa sổ; manifest/checksum và half-open coverage đã kiểm trước replay.")
    lines += ["", coverage_note+" `art_volatility_diagnostics.py` đã sửa EVAA thành đủ bảy ngày archive và end 17:00; cache mới được băm theo code, quy tắc, manifest và nội dung partition. Khi archive chưa có, chương trình thất bại trước khi quét partial data. Kết quả EVAA thiếu đoạn cuối của Phase 1.2 vẫn được giữ riêng và không bị gắn nhãn đầy đủ.","",
              "## 2. Locked V2: proxy một đơn vị coin","",
              "| Symbol | Strict 10s | Strict net bps/initial one-unit notional | Delayed next-trade | Delayed net bps/initial one-unit notional | Diễn giải |",
              "|---|---|---:|---|---:|---|"]
    atr_path=root/"evaausdt_volatility.json"
    if atr_path.exists():
        atr=json.loads(atr_path.read_text(encoding="utf-8"))
        if evaa_blocked or not atr.get("fingerprint") or atr["end_ms_exclusive"]<evaa["coverage"]["end_ms_exclusive"]:
            raise ValueError("EVAA ATR cache is not full-window and fingerprinted")
        lines.insert(lines.index("## 2. Locked V2: proxy một đơn vị coin"),
                     f'Full-window EVAA ATR(30): {atr["atr_observations"]:,} closed-bar observations, median {fmt(atr["atr_bps"]["median"])} bps, p10 {fmt(atr["atr_bps"]["p10"])} bps, p90 {fmt(atr["atr_bps"]["p90"])} bps, p99 {fmt(atr["atr_bps"]["p99"])} bps. Không dùng ATR này để chọn hệ số V3.')
    lines.append(f'| AIAUSDT | {aia["state"]} | {fmt(aia["summary"]["net_bps_initial"] if aia["summary"] else None)} | complete | {fmt(aia["summary"]["net_bps_initial"] if aia["summary"] else None)} | 203 trade; trade-price proxy, chưa xác nhận market fill |')
    lines.append(f'| EVAAUSDT | {"BLOCKED" if evaa["strict"] is None else evaa["strict"]["status"]} | {fmt(evaa["strict"]["summary"]["net_bps_initial"] if evaa.get("strict") and evaa["strict"].get("summary") else None)} | {"BLOCKED" if evaa["delayed"] is None else evaa["delayed"]["status"]} | {fmt(evaa["delayed"]["summary"]["net_bps_initial"] if evaa.get("delayed") and evaa["delayed"].get("summary") else None)} | {"thiếu dữ liệu ngày 04/12; không nội suy" if evaa_blocked else "full window; trade-price proxy"} |')
    lines.append(f'| FIGHTUSDT | {fight_strict["state"]} | — | {fight_delayed["state"]} | {fmt(fight_delayed["summary"]["net_bps_initial"])} | exit timeout strict; delayed có {fight_delayed["fills_exceed_10s"]} fill quá 10s, không là fill thực |')
    lines += ["", "`net bps/initial one-unit notional` là chuẩn hóa PnL của một đơn vị coin, **không phải return trên tài khoản vốn hữu hạn**. FIGHT strict không có PnL hoàn chỉnh vì exit timeout: trade đầu tiên sau target đến muộn 38.294 mili giây (khoảng 38,3 giây) ở lỗi đầu tiên. Delayed giữ vị thế và lấy giá trade đầu tiên đến muộn nhưng không chứng minh order book có thanh khoản, spread, depth hoặc khả năng khớp market order. AIA strict hoàn tất trên tape nhưng cũng thiếu bằng chứng BBO/fill thực. Funding, slippage theo phía lệnh, market impact và maintenance margin chưa được mô hình hóa.","",
              "## 3. Capital feasibility theo quy tắc sizing đã khóa","",
              "Tại mỗi entry signal: quantity = làm tròn lên theo MARKET_LOT_SIZE để đạt `5 USDT × 1,01` **tại giá signal đã biết**. Không dùng giá fill hoặc cực trị tương lai để chọn quantity. Nếu quantity × giá fill proxy dưới 5 USDT, dừng với `trade_price_notional_below_min_proxy` vì không thể xác nhận order admission. [Quy tắc Binance Futures](https://developers.binance.com/zh-CN/docs/products/derivatives-trading-usds-futures/common-definition) dùng **mark price** để kiểm `MIN_NOTIONAL` của lệnh MARKET; tape hiện không có mark price đồng bộ. Đây không phải bằng chứng sàn đã từ chối lệnh. Mỗi trade event khi có vị thế: equity = initial capital + realized net + gross MTM − entry fee − estimated exit fee; cần equity >0 và equity ≥ quantity × current trade price để duy trì **không đòn bẩy**. Nếu không, dừng ở event đầu tiên và ghi trạng thái; không cho chiến lược tiếp tục giao dịch sau thiếu vốn. Cost 13 bps là proxy chia đôi entry/exit. Bộ lọc quantity/min notional là exchangeInfo hiện tại, chưa chứng minh không đổi trong lịch sử.","",
              "| Symbol | Execution input | Initial USDT | Completed trades before stop | Status | Max required cash on observed prefix | Min MTM equity | First failure / equity |",
              "|---|---|---:|---:|---|---:|---:|---|"]
    for s in ("AIAUSDT","EVAAUSDT","FIGHTUSDT"):
        if s not in capitals:
            lines.append(f'| {s} | — | — | — | not run | — | — | — |');continue
        x=capitals[s]
        for case in x["scenarios"]:
            stop=case["stop_detail"]
            detail=(f'trade {stop["trade_number"]}, signal {stop["signal_price"]}, fill {stop["entry_price"]}, qty {stop["quantity"]}, '
                    f'entry notional {fmt(stop["entry_notional"])} USDT' if stop else
                    f'end equity {fmt(case["end_equity_if_complete"])} USDT')
            if stop and "equity_at_stop" in stop:
                detail+=f', equity {fmt(stop["equity_at_stop"])} vs notional {fmt(stop["required_position_notional"])} USDT'
            lines.append(f'| {s} | {x["execution_proxy"]} | {fmt(case["initial_capital"],0)} | {case["completed_trades"]}/{case["total_ledger_trades"]} | {case["status"]} | {fmt(case["max_required_cash_observed_before_stop"])} | {fmt(case["min_mark_to_market_equity"])} | {detail} |')
    lines += ["", "Max required cash là mức lớn nhất **chỉ trên đoạn trước lần dừng đầu tiên**, không phải vốn cần thiết để giao dịch hết cửa sổ. Mức 1.000.000 USDT chỉ là phép kiểm tra xem lỗi có biến mất khi vốn rất lớn; **không** là khuyến nghị vốn. Proxy dưới 5 USDT không được gọi là order rejection: tăng vốn ban đầu không đổi quantity đã gửi, nhưng mark price lịch sử có thể làm kết quả kiểm lọc khác trade price. Vốn khả dụng thực tế còn phụ thuộc mark price, margin và quy tắc sàn; tape MTM ở đây dùng trade price và kiểm no-leverage bảo thủ. Kết quả không chứng minh toàn bộ chiến lược thiếu vốn, vì đường vốn bị dừng trước khi quét hết ledger. Nếu strict timeout, capital audit trên delayed chỉ là chẩn đoán có điều kiện, không chuyển thành kết quả khả thi.","",
              "## 4. V3: protocol giả thuyết tối thiểu, chưa triển khai","",
              "Giả thuyết cần kiểm tra trên dữ liệu mới: ATR(30) từ nến một phút đã đóng có thể dùng để chuẩn hóa khoảng D và E, với E/D giữ tỷ lệ 2, nhằm **giảm độ phân tán trades/hour giữa coin/trạng thái** so với D=100/E=200 bps cố định. Chọn một mức ATR tham chiếu và giới hạn hợp lệ từ Training chưa dùng cho ART, khóa trước Development; không chọn hệ số dựa trên AIA/EVAA/FIGHT đã xem. Chỉ cập nhật ngưỡng khi FLAT hoặc lúc entry và đóng băng trong vị thế; ATR thiếu warm-up thì abstain. Primary diagnostic là dispersion trades/hour và tỷ lệ thiếu tín hiệu/fill; Net PnL chỉ là safety/outcome phụ, không mặc định cải thiện. Trước mọi implementation phải có archive EVAA đầy đủ, dữ liệu BBO/depth đồng bộ để kiểm tra fill và quy tắc vốn/margin đã khóa.","",
              "## 5. Quyết định","",
              "**No-Go cho triển khai V3 hiện nay; Trading Edge vẫn inconclusive.** "+("Cửa sổ EVAA chưa đủ; " if evaa_blocked else "EVAA đã bổ sung nhưng còn giới hạn execution; ")+"FIGHT strict 1000 ms invalid; AIA chỉ có trade-price proxy và capital check phải dừng theo sizing đã khóa. Delayed proxy và kết quả một đơn vị coin không được gộp thành bằng chứng khả thi với vốn hữu hạn. Giữ nguyên kết quả Phase 1/1.1/1.2 và Untouched Holdout. Chưa triển khai bot production.",""]
    Path("docs/reports/art_phase1_3_feasibility_gate.md").write_text("\n".join(lines),encoding="utf-8")


if __name__=="__main__":report()
