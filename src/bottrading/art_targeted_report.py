"""Report exact-window ART comparison without pooling coin returns."""
from __future__ import annotations

from collections import defaultdict
import csv
import json
from pathlib import Path
import statistics

from .art_report import svg_chart
from .art_targeted import HOUR, WINDOWS


def fmt(x): return f"{x:+.2f}" if x is not None else "—"


def report(payload, out):
    rows=payload["results"]
    for x in rows:
        c=payload["coverage"].get(x["symbol"])
        if c:
            observed_ms=c["last_included_ms"]-c["first_included_ms"]
            window_ms=c["end_ms_exclusive"]-c["start_ms"]
            x["time_in_market_window_fraction"]=x["time_in_market_fraction"]*observed_ms/window_ms
            x["time_flat_window_fraction"]=1-x["time_in_market_window_fraction"]
    if rows:
        fields=[k for k in rows[0] if k not in ("hourly_marks","daily_marks")]
        with (out/"results.csv").open("w",newline="",encoding="utf-8") as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            writer.writerows({k:v for k,v in x.items() if k in fields} for x in rows)
    by={(x["symbol"],x["d_bps"],x["version"],x["cost_bps"],x["latency_ms"]):x for x in rows}
    lines=["# ART Phase 1 — ba symbol và khoảng thời gian mới", "",
       "Nghiên cứu exploratory trên **AIAUSDT, EVAAUSDT, FIGHTUSDT** theo đúng cửa sổ Asia/Bangkok mà người dùng chỉ định. Khoảng thời gian half-open; không dùng dữ liệu ngoài cửa sổ để tính PnL. Kết quả ART cũ được giữ nguyên trong `results/art_phase1/`. Không mở Untouched Holdout cũ.","",
       "## Nguồn và coverage", "",
       "Archive aggTrades ngày UTC trước 04/12/2026 tải qua Binance public data, kiểm tra SHA-256 và manifest; phần 04/12 00:00–17:00 UTC lấy qua `GET /fapi/v1/aggTrades`, phân trang theo aggregate ID. Event đầu tiên ngoài 17:00 UTC được ghi làm bằng chứng mốc kết thúc. Dữ liệu API không có checksum do Binance phát hành; SHA-256 của file normalized được lưu để kiểm tra tính toàn vẹn sau thu thập.","",
       "| Symbol | Last-day source | Window UTC | Rows | Median aggTrades/hour | Median quote USDT/hour | Max gap ms | Aggregate ID gaps | Underlying trade ID gaps | Tick violations | Current tick | Min D=20 ticks |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for symbol,(start,end) in WINDOWS.items():
        c=payload["coverage"].get(symbol)
        t=payload["contract_info"].get(symbol,{})
        if c:
            htr=[int(v) for v in c["hourly_trades"].values()]
            hq=[float(v) for v in c["hourly_quote_quantity"].values()]
            min_ticks=c["min_price"]*.002/t["tick_size"]
            lines.append(f'| {symbol} | {c.get("last_day_source","api")} | [{start}, {end}) | {c["rows_in_window"]:,} | {statistics.median(htr):,.0f} | {statistics.median(hq):,.0f} | {c["max_interevent_gap_ms"]:,} | {c["aggregate_id_gaps"]} | {c["trade_id_gaps"]:,} | {c["tick_violations_current_tick"]} | {t.get("tick_size")} | {min_ticks:.1f} |')
        else:lines.append(f'| {symbol} | — | [{start}, {end}) | **BLOCKED** | — | — | — | — | — | — | {t.get("tick_size")} | — |')
    lines.append("")
    for symbol in WINDOWS:
        c=payload["coverage"].get(symbol)
        if c:
            minimum=payload["contract_info"][symbol]["min_notional"]
            lines.append(f'- {symbol}: initial one-unit notional {c["initial_price"]:.6f} USDT versus current minimum {minimum:g} USDT; one-unit proxy {"passes" if c["initial_price"]>=minimum else "fails"} the minimum order notional.')
    lines += ["", "Cả ba contract đều có onboard date trong exchangeInfo trước cửa sổ tương ứng, contractType=PERPETUAL, quoteAsset=USDT và status hiện tại TRADING; thông báo listing chính thức được dẫn ở cuối báo cáo. Aggregate ID liên tiếp là kiểm tra event tape; gap ở underlying trade ID được báo riêng, không tự coi là thiếu event aggTrades. Tick hiện tại từ exchangeInfo chưa chứng minh tick lịch sử không đổi. Thanh khoản được đo bằng số aggTrades và tổng quote quantity theo giờ trong summary JSON; chúng không đo spread, depth hoặc fill probability.","",
       "**Khả năng đặt lệnh:** ExchangeInfo hiện tại ghi min notional 5 USDT cho cả ba mã. Replay dùng một đơn vị coin để chuẩn hóa PnL; giá một đơn vị dưới 5 USDT sẽ không đạt min notional. Có thể nhân toàn bộ PnL và vốn theo một khối lượng cố định đủ lớn cho từng symbol mà không đổi bps, nhưng cần khóa sizing từ thông tin có trước entry và kiểm tra step size/giới hạn vốn trước khi giao dịch thực tế.","",
       "## Cấu hình và kế toán", "",
       "V0 reversal; V1 FLAT với E=D; V2 FLAT với E/D=1,5 hoặc 2. D=20/50/100 bps; cost 0/10/13/20 bps; latency 0/1000 ms. Continuous replay, một đơn vị coin cố định trong từng symbol, không nhân đòn bẩy; terminal close tại event cuối của đúng cửa sổ. Daily MTM theo mốc 00:00 Asia/Bangkok, không reset trạng thái. Cost là proxy round trip, fill là trade đầu tiên sau signal+latency trong tối đa 10 giây. Cấu hình không định giá được được ghi invalid, không nội suy PnL.","",
       "Các giá trị bps chia cho **initial notional của một đơn vị coin**, không phải return trên tài khoản đã cấp vốn. Time in market trong bảng/CSV dùng toàn bộ cửa sổ; khoảng từ start đến event đầu và từ event cuối đến end được coi FLAT. Vì ba coin có giá và độ dài cửa sổ khác nhau, không cộng raw PnL hoặc coi tổng là portfolio.","",
       "## Primary — cost 13 bps, latency 1000 ms", "",
       "| Symbol | D | Version | Trades | Net bps | Net bps/hour | Cost bps/hour | Net expectancy bps/trade | Max DD bps | Market time |", "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    primary=[r for r in rows if r["cost_bps"]==13 and r["latency_ms"]==1000]
    for x in primary:
        lines.append(f'| {x["symbol"]} | {x["d_bps"]} | {x["version"]} | {x["trade_count"]} | {fmt(x["net_bps_initial"])} | {fmt(x["net_bps_per_hour"])} | {x["cost_bps_per_hour"]:.2f} | {fmt(x["net_expectancy_bps"])} | {x["max_drawdown_bps_initial"]:.2f} | {x["time_in_market_window_fraction"]:.1%} |')
    lines += ["", "Các chỉ số primary bổ sung (đơn vị bps trên initial notional, trừ số giao dịch):", "",
              "| Symbol | D | Version | Gross bps | Trading cost bps | Net bps/day | Trades/hour | Gross expectancy bps/trade | Daily MTM bps |",
              "|---|---:|---|---:|---:|---:|---:|---:|---|"]
    for x in primary:
        daily=", ".join(fmt(m["net_bps_initial"]) for m in x["daily_marks"])
        lines.append(f'| {x["symbol"]} | {x["d_bps"]} | {x["version"]} | {fmt(x["gross_bps_initial"])} | {x["gross_bps_initial"]-x["net_bps_initial"]:.2f} | {fmt(x["net_bps_per_day"])} | {x["trades_per_hour"]:.2f} | {fmt(x["gross_expectancy_bps"])} | {daily} |')
    lines += ["", "## Latency sensitivity — cost 13 bps", "",
              "`INVALID` nghĩa là không có fill trong 10 giây, không phải PnL bằng 0.","",
              "| Symbol | D | Version | Net bps 0 ms | Net bps 1000 ms |", "|---|---:|---|---:|---:|"]
    for symbol in WINDOWS:
        if symbol not in payload["coverage"]:continue
        for d in (20,50,100):
            for version in ("V0","V1","V2_1p5","V2_2"):
                a=by.get((symbol,d,version,13,0))
                b=by.get((symbol,d,version,13,1000))
                lines.append(f'| {symbol} | {d} | {version} | {fmt(a["net_bps_initial"]) if a else "INVALID"} | {fmt(b["net_bps_initial"]) if b else "INVALID"} |')
    lines += ["", "## Cost sensitivity — V2 E/D=2, D=100", "",
              "Net bps/initial notional theo từng chi phí, không chọn lại cấu hình bằng bảng này.","",
              "| Symbol | Latency ms | 0 bps | 10 bps | 13 bps | 20 bps |", "|---|---:|---:|---:|---:|---:|"]
    for symbol in WINDOWS:
        if symbol not in payload["coverage"]:continue
        for latency in (0,1000):
            cells=[]
            for cost in (0,10,13,20):
                x=by.get((symbol,100,"V2_2",cost,latency))
                cells.append(fmt(x["net_bps_initial"]) if x else "INVALID")
            lines.append(f'| {symbol} | {latency} | '+" | ".join(cells)+" |")
    lines += ["", "## Phân rã so với V0", "",
              "Cùng symbol, D, cost và latency: Δ Net = Δ Gross − Δ Cost. Cost reduction rate = 1 − cost(strategy)/cost(V0). Không đồng nhất giảm phí với Trading Edge.","",
              "| Symbol | D | Version | Δ Gross bps | Δ Cost bps | Δ Net bps | Cost reduction |", "|---|---:|---|---:|---:|---:|---:|"]
    for x in primary:
        if x["version"]=="V0":continue
        base=by.get((x["symbol"],x["d_bps"],"V0",13,1000))
        if not base:continue
        dg=x["gross_bps_initial"]-base["gross_bps_initial"]
        ca=x["gross_bps_initial"]-x["net_bps_initial"]
        cb=base["gross_bps_initial"]-base["net_bps_initial"]
        dc=ca-cb
        lines.append(f'| {x["symbol"]} | {x["d_bps"]} | {x["version"]} | {fmt(dg)} | {fmt(dc)} | {fmt(dg-dc)} | {1-ca/cb:.1%} |')
    lines += ["", "## Kết quả không định giá được", "",
              f'{len(payload["invalid"])} nhánh/cửa sổ có blocker; mỗi lỗi fill ảnh hưởng đồng thời bốn mức phí vì đường tín hiệu độc lập chi phí.']
    for x in payload["invalid"]:lines.append(f'- {x["symbol"]} {x.get("stage")} D={x.get("d_bps","—")} {x.get("version","—")} latency={x.get("latency_ms","—")}: {x["error"]}')
    lines += ["", "## Giai đoạn biến động mạnh và nhiễu — mô tả hậu nghiệm", "",
              "Phân nhóm giờ trong từng coin theo top quartile của range bps và top quartile của tỷ lệ đảo dấu price change. Ngưỡng được tính từ **toàn cửa sổ**, chỉ dùng phân tích mô tả sau khi replay, tuyệt đối không làm tín hiệu chọn phiên. Bảng dùng V2 E/D=2, D=100, cost 13, latency 1000 ms khi định giá được.","",
              "| Symbol | Group | Hours | Mean hourly net bps/initial notional |", "|---|---|---:|---:|"]
    for symbol in WINDOWS:
        x=by.get((symbol,100,"V2_2",13,1000))
        c=payload["coverage"].get(symbol)
        if not x or not c:continue
        ranges={int(k):v for k,v in c["hourly_range_bps"].items()}
        flips={int(k):v for k,v in c["hourly_price_flip_rate"].items()}
        def q75(values):
            s=sorted(values);return s[int(.75*(len(s)-1))]
        thresholds={"high_range":(ranges,q75(ranges.values())),
                    "high_flip":(flips,q75(flips.values()))}
        for name,(measure,threshold) in thresholds.items():
            subset=[m["net_bps_initial"] for m in x["hourly_marks"]
                    if measure.get((m["end_ms"]-1)//HOUR,0)>=threshold]
            lines.append(f'| {symbol} | {name} | {len(subset)} | {fmt(statistics.mean(subset) if subset else None)} |')
    b=payload["benchmark"]
    missing=[s for s in WINDOWS if s not in payload["coverage"]]
    lines += ["", "## Kết luận", ""]
    if missing:
        lines.append("**BLOCKED cho so sánh đầy đủ ba coin.** Thiếu cửa sổ được xác minh của "+", ".join(missing)+". Kết quả của các coin còn lại là exploratory riêng lẻ; không thay thế hoặc nội suy kết quả coin bị thiếu. Chưa có cơ sở Go cho V3 hay production.")
        if "EVAAUSDT" in missing:
            audit_path=Path("data/art_phase1_live/EVAAUSDT/audit.json")
            if audit_path.exists():
                archive_rows=sum(x.get("rows") or 0 for x in json.loads(audit_path.read_text(encoding="utf-8")))
                lines.append(f"- EVAAUSDT: 6 archive 28/11–03/12 đã tải/chuẩn hóa, {archive_rows:,} aggTrades, checksum và aggregate ID kiểm tra đạt; audit ghi gap underlying trade ID riêng.")
            lines.append("- Archive UTC 04/12 của EVAA trả 404 khi kiểm tra trước chạy. Hai query biên API cho ID 306391887 và 324616705, tương ứng 18.224.818 aggTrades nếu ID liên tục, tối thiểu 18.225 trang ở limit 1.000. Không tạo PnL khi thiếu đoạn này. Bằng chứng và trạng thái trong `data/art_phase1_live/api_feasibility.json`.")
    else:
        lines.append("Ba cửa sổ đã được kiểm tra; mọi kết luận vẫn exploratory, chưa xác nhận lợi nhuận dài hạn. Cần đối chiếu primary với cash, độ nhạy chi phí/latency và coverage fill trước khi quyết định Go/No-Go. Chưa triển khai V3 hay production.")
    for symbol in WINDOWS:
        if symbol not in payload["coverage"]:continue
        valid=[x for x in primary if x["symbol"]==symbol]
        positive=sum(x["net_bps_initial"]>0 for x in valid)
        lines.append(f'- {symbol}: {positive}/{len(valid)} cấu hình primary định giá được có net dương so với cash; đây không phải tỷ lệ thành công ngoài mẫu.')
    lines += ["", "## Tài nguyên và giới hạn", "",
              f'- Backtest wall {b["wall_seconds"]:.1f} s; CPU {b.get("cpu_seconds",0):.1f} s; peak RSS {b["peak_rss_bytes"]/1024**2:.1f} MiB. Archive download/API collection đo riêng qua manifest và metadata. EVAA normalization chạy đồng thời một phần thời gian, nên wall benchmark không phải phép đo throughput cô lập.',
              "- Test, synthetic và Monte Carlo của ART Phase 1 được giữ nguyên; bộ test hiện tại kiểm tra thêm half-open window, pagination, duplicate/gap và daily mark. Không thay đổi grid hoặc state machine sau kết quả cũ.",
              "- Không có BBO/depth, spread lịch sử, funding, market impact, queue, liquidation hoặc capital ledger. Một đơn vị coin chỉ là chuẩn PnL. Replay giữ khối lượng cố định dù lỗ tích lũy có thể vượt initial notional; đây **không phải** mô phỏng một tài khoản không vay vốn có thể tiếp tục đặt lệnh. Cần sizing theo min notional, vốn dự phòng định trước và quy tắc dừng khi không đủ vốn trước khi diễn giải feasibility kinh tế.",
              "- Ba symbol/cửa sổ do người dùng chọn trước phép chạy này nhưng không là mẫu ngẫu nhiên đại diện. Kết quả là exploratory, không phải Untouched Holdout hoặc bằng chứng lợi nhuận dài hạn. Không nghiên cứu V3 hay triển khai production bot.", "",
              "## Nguồn chính thức", "",
              "- [Binance USDⓈ-M market data API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#compressed-aggregate-trades-list): `aggTrades` tối đa 1.000 event/request, IP weight 20.",
              "- [AIAUSDT listing](https://www.binance.com/en/support/announcement/detail/4e7c59d4078e4babbc191c80fe6698e7), [EVAAUSDT listing](https://www.binance.com/en/support/announcement/detail/a77f1232bd7c446796d87a3047e71819), [FIGHTUSDT listing](https://www.binance.com/en/support/announcement/detail/3edd59bc38c147259945b634a1d2c039).",
              "- Archive URL/checksum cụ thể và thời điểm tải nằm trong manifest riêng của từng symbol; API boundary/checksum normalized nằm trong file `2026-12-04.api.json` khi thu thập thành công.", "",
              "## Biểu đồ", ""]
    for symbol in WINDOWS:
        subset=[x for x in rows if x["symbol"]==symbol and x["d_bps"]==50
                and x["cost_bps"]==13 and x["latency_ms"]==0]
        if len(subset)!=4:continue
        series={x["version"]:[m["net_bps_initial"] for m in x["daily_marks"]] for x in subset}
        equity={};drawdown={}
        for version,values in series.items():
            cumulative=[];total=0.0;peak=0.0;dd=[]
            for value in values:
                total+=value;peak=max(peak,total);cumulative.append(total);dd.append(peak-total)
            equity[version]=cumulative;drawdown[version]=dd
        lower=symbol.lower()
        svg_chart(out/f"{lower}_daily_pnl.svg",series,f"{symbol} daily MTM PnL D=50 latency=0", "bps initial notional")
        svg_chart(out/f"{lower}_equity.svg",equity,f"{symbol} daily MTM equity D=50 latency=0", "bps initial notional")
        svg_chart(out/f"{lower}_drawdown.svg",drawdown,f"{symbol} daily MTM drawdown D=50 latency=0", "bps initial notional")
        lines.append(f'- {symbol}: [daily MTM](../../results/art_phase1_targeted/{lower}_daily_pnl.svg), [equity](../../results/art_phase1_targeted/{lower}_equity.svg), [drawdown](../../results/art_phase1_targeted/{lower}_drawdown.svg).')
    Path("docs/reports/art_phase1_targeted_symbols.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def main():
    out=Path("results/art_phase1_targeted")
    report(json.loads((out/"summary.json").read_text(encoding="utf-8")),out)


if __name__=="__main__":main()
