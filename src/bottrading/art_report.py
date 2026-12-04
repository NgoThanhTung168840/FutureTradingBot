"""Generate ART Phase 1 tables and charts from the immutable replay summary."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
import statistics


def svg_chart(path, series, title, ylabel):
    width, height = 920, 380
    all_y = [v for values in series.values() for v in values]
    lo, hi = min([0.0]+all_y), max([0.0]+all_y)
    if hi == lo: hi += 1
    n = max(map(len, series.values()))
    def xy(i, y):
        return f"{55+820*i/max(1,n-1):.1f},{335-280*(y-lo)/(hi-lo):.1f}"
    colors = ["#1976d2", "#ef6c00", "#2e7d32", "#8e24aa"]
    lines = [f'<rect width="100%" height="100%" fill="white"/><text x="55" y="25" font-size="17">{title}</text>',
             '<path d="M55 45V335H875" stroke="black" fill="none"/>',
             f'<path d="M55 {335-280*(0-lo)/(hi-lo):.1f}H875" stroke="#bbb" stroke-dasharray="4 4"/>',
             f'<text x="10" y="190" transform="rotate(-90 10 190)" font-size="12">{ylabel}</text>']
    for (name, values), color in zip(series.items(), colors):
        lines.append(f'<polyline points="{" ".join(xy(i,v) for i,v in enumerate(values))}" stroke="{color}" stroke-width="2" fill="none"/>')
        lines.append(f'<text x="{90+190*(len(lines)//2%4)}" y="365" fill="{color}" font-size="12">{name}</text>')
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="920" height="380">'+''.join(lines)+'</svg>',encoding="utf-8")


def main():
    root = Path("results/art_phase1")
    payload = json.loads((root/"summary.json").read_text(encoding="utf-8"))
    rows = payload["results"]
    monte = json.loads((root/"monte_carlo.json").read_text(encoding="utf-8"))
    columns = [k for k in rows[0] if k != "daily_marks"]
    with (root/"results.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=columns);writer.writeheader()
        writer.writerows({k:v for k,v in r.items() if k!="daily_marks"} for r in rows)
    primary = [r for r in rows if r["cost_bps"]==13]
    table={ (r["symbol"],r["d_bps"],r["version"],r["latency_ms"]):r for r in primary }
    def f(x): return f"{x:+.1f}" if x is not None else "—"
    report=["# ART Phase 1 — Initial Feasibility", "",
      "Ngày 05/12/2026. **Exploratory**, trên SOL/DOGE/AVAX 01/10–04/11/2026 UTC đã xem trong các nghiên cứu trước. Không mở Untouched Holdout. Trade tape là fill proxy, không phải bằng chứng khớp lệnh thực tế.","",
      "## Quy tắc đã khóa trước kết quả","",
      "V0 đảo chiều tại fill exit; V1 đóng về FLAT với E=D; V2 đóng về FLAT với E/D=1,5 hoặc 2. D∈{20,50,100} bps. E tuyệt đối = giá tại lúc bắt đầu chu kỳ FLAT × E/10.000; D tuyệt đối = giá fill entry × D/10.000. E cố định khi FLAT, D cố định trong vị thế. Initial entry của cả ba bản dùng cùng directional change từ giá đầu tiên. Source order và event trùng timestamp được giữ. Không xử lý signal mới trên event fill exit. Latency 0 fill ở chính event signal; latency 1 giây fill ở event đầu tiên sau signal+1 giây, tối đa chờ 10 giây, nếu không thì fail closed. Vị thế chỉ đổi sau fill. Terminal mark và phí exit áp dụng tại event cuối toàn kỳ; không đóng ở biên ngày.","",
      "Cost proxy tổng round trip chia đều theo notional tại entry/exit; 0/10/13/20 bps. Một đơn vị coin, không đòn bẩy. Cash = 0 PnL. Daily MTM dùng trade cuối tại hoặc trước mốc ngày. Drawdown cập nhật ở mọi trade event. Funding, bid/ask, depth, market impact và thanh lý chưa mô phỏng.","",
      "## Kết quả thực tế — cost 13 bps, latency 0 và 1000 ms","",
      "Cấu hình không định giá được ở latency 1000 ms được ghi riêng, không đưa vào bảng lợi nhuận.","",
      "| Coin | D | Version | Latency ms | Trades | Net bps/giá đầu | Gross bps | Cost bps | Max DD bps | Time in market |", "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in primary:
        p0 = r["gross_pnl"]/(r["gross_bps_initial"]/10000) if r["gross_bps_initial"] else None
        cost_bps = r["gross_bps_initial"]-r["net_bps_initial"]
        report.append(f'| {r["symbol"]} | {r["d_bps"]} | {r["version"]} | {r["latency_ms"]} | {r["trade_count"]} | {f(r["net_bps_initial"])} | {f(r["gross_bps_initial"])} | {cost_bps:.1f} | {r["max_drawdown_bps_initial"]:.1f} | {r["time_in_market_fraction"]:.1%} |')
    report += ["", "## Phân rã so với V0 — cùng coin và D", "",
               "Δ Net = Δ Gross − Δ Cost, đơn vị bps trên notional ban đầu. Giảm lỗ do đứng ngoài vẫn là Δ Gross, không tự động là Trading Edge.","",
               "| Coin | D | Version | Latency ms | Δ Gross | Δ Cost | Δ Net |", "|---|---:|---|---:|---:|---:|---:|"]
    for r in primary:
        if r["version"]=="V0": continue
        base=table.get((r["symbol"],r["d_bps"],"V0",r["latency_ms"]))
        if base is None: continue
        dg=r["gross_bps_initial"]-base["gross_bps_initial"]
        dc=(r["gross_bps_initial"]-r["net_bps_initial"])-(base["gross_bps_initial"]-base["net_bps_initial"])
        report.append(f'| {r["symbol"]} | {r["d_bps"]} | {r["version"]} | {r["latency_ms"]} | {f(dg)} | {f(dc)} | {f(dg-dc)} |')
    invalid=payload.get("invalid",[])
    report += ["", "## Cấu hình không định giá được", "",
               f'{len(invalid)} / {len(rows)+len(invalid)} cấu hình bị loại bởi quy tắc fill tối đa 10 giây đã khóa trước khi xem PnL. Không suy kết quả primary từ các cấu hình này. Chi tiết trong `summary.json`.', ""]
    for x in invalid:
        if x["cost_bps"]==13:
            report.append(f'- {x["symbol"]} D={x["d_bps"]} {x["version"]} latency={x["latency_ms"]} ms: {x["error"]}')
    report += ["", "## Monte Carlo", "", "100 đường mỗi quá trình, 2.000 event/đường, cùng đường giá cho V0/V1/V2. Random walk cộng không drift, drift dương, mean reversion và chế độ drift đổi dấu. Bảng là mean gross bps trên giá đầu; standard error theo đường giá. Đây là kiểm tra logic, không là bằng chứng về thị trường Binance.","",
               "| Process | V0 | V1 | V2 E/D=1,5 | V2 E/D=2 |", "|---|---:|---:|---:|---:|"]
    m=defaultdict(list)
    for x in monte: m[(x["process"],x["version"])].append(x["gross_bps_initial"])
    for process in ("random_walk","drift","mean_reverting","regime_switching"):
        cells=[]
        for version in ("V0","V1","V2_1p5","V2_2"):
            v=m[(process,version)];cells.append(f'{statistics.mean(v):+.1f} ± {statistics.stdev(v)/len(v)**.5:.1f}')
        report.append(f'| {process} | '+' | '.join(cells)+' |')
    synthetic=json.loads((root/"synthetic_scenarios.json").read_text(encoding="utf-8"))
    report += ["", "## Đường giá tổng hợp — D=100 bps, cost=0", "",
               "Số trong ô: net PnL giá đơn vị / số trade (kể cả terminal). Cùng đường giá cho mọi phiên bản; các kịch bản dùng để phát hiện sai logic, không được dùng để chọn tham số thị trường.","",
               "| Scenario | V0 | V1 | V2 1,5 | V2 2 |", "|---|---:|---:|---:|---:|"]
    syn={(x["scenario"],x["version"]):x["summary"] for x in synthetic}
    for scenario in dict.fromkeys(x["scenario"] for x in synthetic):
        cells=[]
        for version in ("V0","V1","V2_1p5","V2_2"):
            x=syn[(scenario,version)]
            cells.append(f'{x["net_pnl"]:+.1f} / {x["trade_count"]}')
        report.append(f'| {scenario} | '+' | '.join(cells)+' |')
    report += ["", "## Chẩn đoán kết quả và quyết định", "",
               "- V1/V2 giảm turnover và time in market so với V0, do đó giảm phần lớn chi phí. Nhiều cấu hình vẫn lỗ sâu; tiết kiệm phí không đủ để xác nhận edge.",
               "- Ở primary 13 bps, latency 1000 ms, 3/27 cấu hình định giá được có net dương: SOL +115,1, DOGE +540,9 và AVAX +142,4 bps/giá đầu, đều tại V2 E/D=2, D=100. Đây là cấu hình trong grid khóa trước nhưng được nhận diện sau khi xem kết quả exploratory, không phải kết quả chọn tham số ngoài mẫu.",
               "- Cùng cấu hình tại latency 0 ms: SOL −84,0, DOGE +418,5, AVAX −374,1 bps/giá đầu. Tại cost 20 bps và latency 1000 ms cả ba đều âm (−425,5/−69,8/−874,7). Lợi nhuận mỏng và phụ thuộc fill proxy/chi phí.",
               "- Ở D=100, E/D=2, latency 1000 ms, Δ Gross so V0 dương ở cả ba coin (+1626/+731/+1604 bps), đồng thời Δ Cost âm (−2321/−2394/−3942 bps). Vì vậy cải thiện tương đối có cả thành phần đường giá và tiết kiệm phí; chưa xác định phần nào bền vững ngoài mẫu.",
               "- **Inconclusive cho Trading Edge; No-Go với V3 và production hiện tại.** Hợp lý nhất là khóa riêng cấu hình V2 D=100, E/D=2 và protocol fill/capital trước khi kiểm tra dữ liệu mới độc lập. Không dùng dữ liệu này để mở rộng grid hay chọn k volatility.", "",
               "## Benchmark tài nguyên", "",
               f'- Wall time lượt chạy cuối (resume từ checkpoint 6 cấu hình): {payload["benchmark"]["wall_seconds"]:.1f} s.',
               f'- Peak RSS: {payload["benchmark"]["peak_rss_bytes"]/1024**2:.1f} MiB.',
               "- Thời gian load và replay từng cấu hình có trong results.csv. Mỗi coin được đọc một lần vào array, không giảm độ phân giải.","",
               "## Giới hạn", "",
               "Kết quả chỉ so sánh cấu trúc chiến lược trên dữ liệu exploratory. Cải thiện tương đối so với V0, lợi nhuận dương so với cash và khả năng duy trì ngoài mẫu là ba điều kiện khác nhau. Chưa có kiểm định trên dữ liệu độc lập cho ART. Long-wave capture là proxy tỷ lệ gross thắng trên tổng MFE của trades, dùng hindsight chỉ để mô tả, không làm tín hiệu.","",
               "Không có BBO/depth/funding, stop-market có thể trượt xa hơn giá trade, daily MTM ở trade cuối trước biên ngày, dữ liệu đã xem trước đây, các cấu hình cùng tape phụ thuộc nhau, Monte Carlo process giả định đơn giản. PnL bps chia cho giá đầu của một đơn vị coin, **không phải tỷ suất sinh lời trên vốn tài khoản**; replay không mô phỏng margin/capital adequacy dù không nhân đòn bẩy. Cần khóa vốn dự phòng và kiểm tra khả năng duy trì một đơn vị vị thế trước khi diễn giải kết quả như chiến lược không vay vốn. Chart equity/drawdown dùng latency 0 ms để đủ bốn phiên bản. Kết quả phụ cost/latency có trong CSV/JSON."]
    for symbol in sorted({r["symbol"] for r in primary}):
        subset=[r for r in primary if r["symbol"]==symbol and r["d_bps"]==50 and r["latency_ms"]==0]
        if not subset: continue
        svg_chart(root/f"{symbol.lower()}_equity.svg",{r["version"]:[x["equity"] for x in r["daily_marks"]] for r in subset},f"{symbol} D=50 equity", "PnL per unit")
        svg_chart(root/f"{symbol.lower()}_drawdown.svg",{r["version"]:[max(0,max(x["equity"] for x in r["daily_marks"][:i+1])-r["daily_marks"][i]["equity"]) for i in range(len(r["daily_marks"]))] for r in subset},f"{symbol} D=50 daily drawdown", "PnL per unit")
    report += ["", "## Biểu đồ", ""]
    for symbol in sorted({r["symbol"] for r in primary}):
        lower=symbol.lower()
        report.append(f'- {symbol}: [equity](../../results/art_phase1/{lower}_equity.svg), [daily drawdown](../../results/art_phase1/{lower}_drawdown.svg) tại D=50, cost 13 bps, latency 0 ms; đủ bốn phiên bản để so sánh.')
    Path("docs/reports/art_phase1_feasibility.md").write_text('\n'.join(report)+'\n',encoding="utf-8")


if __name__=="__main__": main()
