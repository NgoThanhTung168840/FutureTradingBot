"""Generate CTF Phase 1 tables, figures, and Markdown from immutable summary JSON."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path


def num(x,d=2):return "—" if x is None else f"{x:.{d}f}"
def pct(x):return "—" if x is None else f"{100*x:.1f}%"
def ci(x):return "—" if x is None else f"[{num(x[0])}, {num(x[1])}]"


def svg_chart(path,series,title,ylabel):
    colors={"A":"#1565c0","B":"#e65100","C_A":"#2e7d32","MFE A":"#1565c0","MAE A":"#b71c1c",
            "MFE B":"#ef6c00","MAE B":"#6a1b9a"}
    points=[v for values in series.values() for v in values.values() if v is not None]
    low=min([0]+points) if points else -1
    high=max([0]+points) if points else 1
    if low==high:high+=1
    def y(v):return 300-(v-low)/(high-low)*240
    xs={5:90,15:220,30:390,60:560}
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="390" viewBox="0 0 760 390">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="45" y="28" font-size="18">{title}</text>',
           '<path d="M60 60V300H620" fill="none" stroke="#222"/>',
           f'<path d="M60 {y(0):.1f}H620" stroke="#aaa" stroke-dasharray="4 4"/>',
           f'<text x="15" y="170" transform="rotate(-90 15 170)" font-size="12">{ylabel}</text>']
    for h,x in xs.items():lines.append(f'<text x="{x}" y="320" text-anchor="middle" font-size="12">{h}m</text>')
    for j,(name,values) in enumerate(series.items()):
        color=colors.get(name,"#555")
        pts=" ".join(f"{xs[h]},{y(v):.1f}" for h,v in sorted(values.items()) if v is not None)
        if pts:lines.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
        lines.append(f'<text x="635" y="{90+j*25}" fill="{color}" font-size="13">{name}</text>')
    lines.append(f'<text x="55" y="52" font-size="11">{num(high,1)}</text>')
    lines.append(f'<text x="55" y="300" font-size="11">{num(low,1)}</text>')
    lines.append('</svg>')
    path.write_text("\n".join(lines),encoding="utf-8")


def generate(data,out,report):
    rows=data["summary"];comparison=data["comparisons"]
    out.mkdir(parents=True,exist_ok=True);report.parent.mkdir(parents=True,exist_ok=True)
    primary=[r for r in rows if r["phase"]=="Development" and r["horizon_min"]==30 and
             r["cost_bps"]==13 and r["latency_ms"]==1000 and r["group"] in ("A","B","C_A")]
    horizon=[r for r in rows if r["phase"]=="Development" and r["symbol"]=="ALL" and
             r["side"]=="ALL" and r["cost_bps"]==13 and r["latency_ms"]==1000 and
             r["group"] in ("A","B","C_A")]
    with (out/"comparison_table.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(horizon[0]) if horizon else [])
        writer.writeheader();writer.writerows(horizon)
    hseries={g:{r["horizon_min"]:r["net_expectancy_bps"] for r in horizon if r["group"]==g}
             for g in ("A","B","C_A")}
    svg_chart(out/"forward_return.svg",hseries,"Development net forward return, 13 bps / 1 s","bps / event")
    mfe={f"{label} {g}":{r["horizon_min"]:r[f"{label.lower()}_mean_bps"]
           for r in horizon if r["group"]==g} for g in ("A","B") for label in ("MFE","MAE")}
    svg_chart(out/"mfe_mae.svg",mfe,"Development MFE / MAE, reference path","bps excursion")
    primary_all={(r["group"],r["phase"]):r for r in rows if r["symbol"]=="ALL" and r["side"]=="ALL" and
                 r["horizon_min"]==30 and r["cost_bps"]==13 and r["latency_ms"]==1000}
    comp=next(x for x in comparison if x["phase"]=="Development" and x["symbol"]=="ALL" and
              x["side"]=="ALL" and x["horizon_min"]==30 and x["cost_bps"]==13 and x["latency_ms"]==1000)
    dev_a=primary_all[("A","Development")]
    dev_b=primary_all[("B","Development")]
    # The exploratory decision is intentionally conservative; never call this confirmatory Go.
    positive_hint=(dev_a["net_expectancy_bps"] is not None and dev_a["net_expectancy_bps"]>0 and
                   comp["A_minus_C"]["mean_net_difference_bps"] is not None and
                   comp["A_minus_C"]["mean_net_difference_bps"]>0)
    conclusion="Inconclusive — tín hiệu sơ bộ cần protocol xác nhận mới" if positive_hint else "No-Go cho việc phát triển chiến lược/bot ở cấu hình hiện tại"
    lines=["# CTF Phase 1 — Momentum Edge Experiment","",
           "Ngày 04/12/2026. **Exploratory research**, không phải confirmatory holdout. SOL/DOGE/AVAX 01/10–04/11/2026 từng được xem trong nghiên cứu cũ; Untouched Holdout cũ không được mở. Đây là trade-tape reference, không phải fill có thể thực thi.","",
           "## Quy tắc và dữ liệu","",
           "Nến 5 phút dựng từ full-resolution aggTrades; close nến đã đóng vượt high/low 12 nến trước, RVOL = volume nến tín hiệu / mean 24 nến trước, filter ≥1,5. Event lặp trong 60 phút bị chặn. Fill proxy là trade đầu tại/sau tín hiệu hoặc exit horizon cộng latency; chờ tối đa 10 giây, loại gap trade >60 giây. Chi phí trọn vòng 10/13/20 bps; 0/1000 ms latency. Horizon chính 30 phút, 13 bps, 1000 ms. [Protocol](../research/conditional_trend_following_event_study.md).","",
           "| Coin | Nến | Breakout không chồng lấn | Control unmatched | Ngày có nến hợp lệ |", "|---|---:|---:|---:|---:|"]
    for symbol,d in data["diagnostics"].items():
        lines.append(f"| {symbol} | {d['candles']:,} | {d['events']:,} | {d['unmatched']:,} | {d['valid_candle_days']} |")
    lines += ["","## Primary 30 phút: 13 bps, 1000 ms — Development","",
              "CI 95% được resample theo ngày UTC chung cho ba coin. B là tập con A, không phải mẫu độc lập. C_A là control matched của A; các cặp unmatched và unpriced không bị gán return 0.","",
              "| Coin | Hướng | Nhóm | Event / priced | Net mean (bps) | CI 95% | Net win rate | False breakout gross |", "|---|---|---|---:|---:|---|---:|---:|"]
    for r in primary:
        lines.append(f"| {r['symbol']} | {r['side']} | {r['group']} | {r['events']}/{r['priced']} | {num(r['net_expectancy_bps'])} | {ci(r['net_ci95_day_block_bps'])} | {pct(r['net_positive_rate'])} | {pct(r['false_breakout_gross_rate'])} |")
    lines += ["","## Horizon comparison — Development, cả ba coin/hướng","",
              "| Horizon | A net | B net | C matched net | A count | B count | A−C paired net | B−(A\\B) net |", "|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for h in (5,15,30,60):
        group={r["group"]:r for r in horizon if r["horizon_min"]==h}
        cc=next(x for x in comparison if x["phase"]=="Development" and x["symbol"]=="ALL" and x["side"]=="ALL" and
                x["horizon_min"]==h and x["cost_bps"]==13 and x["latency_ms"]==1000)
        lines.append(f"| {h}m | {num(group['A']['net_expectancy_bps'])} | {num(group['B']['net_expectancy_bps'])} | {num(group['C_A']['net_expectancy_bps'])} | {group['A']['priced']} | {group['B']['priced']} | {num(cc['A_minus_C']['mean_net_difference_bps'])} | {num(cc['B_minus_A_without_B']['mean_net_difference_bps'])} |")
    lines += ["","![Net forward return](../../results/ctf_phase1/forward_return.svg)","",
              "![MFE and MAE](../../results/ctf_phase1/mfe_mae.svg)","",
              "MFE/MAE chỉ mô tả đường giá, không phải giá thoát có thể khớp. Bảng đầy đủ theo coin/hướng/horizon/cost/latency, distribution, concentration, unmatched/unpriced và CI trong [summary.json](../../results/ctf_phase1/summary.json); [event ledger](../../results/ctf_phase1/event_ledger.csv) và [match ledger](../../results/ctf_phase1/match_ledger.csv) cho phép đối chiếu từng event.","",
              "## Primary comparisons và sensitivity","",
              f"Development A gross/net {num(dev_a['gross_expectancy_bps'])}/{num(dev_a['net_expectancy_bps'])} bps/event, net CI {ci(dev_a['net_ci95_day_block_bps'])}; B gross/net {num(dev_b['gross_expectancy_bps'])}/{num(dev_b['net_expectancy_bps'])}, net CI {ci(dev_b['net_ci95_day_block_bps'])}. Paired A−C: {num(comp['A_minus_C']['mean_net_difference_bps'])} bps, CI {ci(comp['A_minus_C']['ci95_common_day_block_bps'])}, {comp['A_minus_C']['pairs']} cặp. B−(A\\B): {num(comp['B_minus_A_without_B']['mean_net_difference_bps'])} bps, CI {ci(comp['B_minus_A_without_B']['ci95_common_day_block_bps'])}.","",
              f"A: mean MFE/MAE {num(dev_a['mfe_mean_bps'])}/{num(dev_a['mae_mean_bps'])} bps; net p10/median/p90 {num(dev_a['net_p10_bps'])}/{num(dev_a['net_median_bps'])}/{num(dev_a['net_p90_bps'])} bps. Top 1%/5% event lời chiếm {pct(dev_a['top_1pct_positive_share'])}/{pct(dev_a['top_5pct_positive_share'])} tổng net dương. B: mean MFE/MAE {num(dev_b['mfe_mean_bps'])}/{num(dev_b['mae_mean_bps'])} bps, top 5% chiếm {pct(dev_b['top_5pct_positive_share'])}. A có {dev_a['unpriced']} unpriced {dev_a['unpriced_reasons']}; C_A có {primary_all[('C_A','Development')]['unpriced']} unpriced.","",
              "| Cost | Latency | A net | B net | C matched net | A−C |", "|---:|---:|---:|---:|---:|---:|"]
    for cost in (10,13,20):
        for latency in (0,1000):
            scoped={r["group"]:r for r in rows if r["phase"]=="Development" and r["symbol"]=="ALL" and
                    r["side"]=="ALL" and r["horizon_min"]==30 and r["cost_bps"]==cost and r["latency_ms"]==latency}
            cc=next(x for x in comparison if x["phase"]=="Development" and x["symbol"]=="ALL" and x["side"]=="ALL" and
                    x["horizon_min"]==30 and x["cost_bps"]==cost and x["latency_ms"]==latency)
            lines.append(f"| {cost} | {latency} ms | {num(scoped['A']['net_expectancy_bps'])} | {num(scoped['B']['net_expectancy_bps'])} | {num(scoped['C_A']['net_expectancy_bps'])} | {num(cc['A_minus_C']['mean_net_difference_bps'])} |")
    lines += ["","## Tính hợp lệ và giới hạn","",
              "Match cùng symbol, hướng, giờ UTC, volatility tercile học trên Training; chọn control gần ngày nhất trong cùng split, không nhìn forward return. Hướng control được gán từ breakout ở mốc khác: C chỉ là benchmark thống kê, không phải chính sách giao dịch độc lập. Một breakout có thể xuất hiện **sau mốc control trong forward horizon**; loại các control đó sẽ dùng tương lai, nên chênh lệch A−C có thể bị ảnh hưởng bởi sự kiện tiếp theo. A−cash âm là phép đo trực tiếp hơn. Control có thể thuộc ngày khác; bootstrap dùng ngày quan sát của từng leg trên lịch UTC chung across coins. Event ở biên split bị ghi unpriced. Mỗi coin có 30 **mốc xét signal** bị loại vì nến hiện tại hoặc 24 nến warm-up không hợp lệ; 35 ngày có nến hợp lệ không có nghĩa mọi nến trong ngày đều đầy đủ. Không coi event cùng ngày, hai hướng hay các horizon là độc lập. CI resample 5.000 lần ở cấu hình primary, 1.000 lần ở secondary, seed cố định; Development 14 ngày còn dưới feasibility floor đề xuất 20 ngày, và các CI chưa điều chỉnh cho mọi bảng phụ. Kết quả này không có holdout sạch.","",
              f"Benchmark tài nguyên: wall {num(data['wall_seconds'],1)} giây, CPU {num(data['cpu_seconds'],1)} giây, peak RSS {data['peak_rss_bytes']/1e6:.1f} MB trên máy local. Số liệu là một lượt xử lý, không ngoại suy tuyến tính cho 19 coin.","",
              "## Kết luận","",f"**{conclusion}.** Cash benchmark = 0 bps. A và B primary đều âm, paired A−C âm, nên **không chạy human decision delay sensitivity**: điều kiện kích hoạt ở yêu cầu Phase 1 không đạt. Không chọn lại timeframe/lookback/RVOL/horizon theo lát cắt phụ. Human delay khác execution latency đã đo; nếu một protocol mới từng yêu cầu nó, tín hiệu vẫn ở T và exit horizon neo T+h+L. Chưa xây trailing exit, TP/SL, sizing hay bot. Nếu cần xác nhận một giả thuyết khác, phải khóa protocol và lấy dữ liệu mới độc lập.",""]
    report.write_text("\n".join(lines),encoding="utf-8")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--summary",type=Path,default=Path("results/ctf_phase1/summary.json"))
    p.add_argument("--out",type=Path,default=Path("results/ctf_phase1"))
    p.add_argument("--report",type=Path,default=Path("docs/reports/ctf_phase1_momentum_edge.md"))
    a=p.parse_args();generate(json.loads(a.summary.read_text(encoding="utf-8")),a.out,a.report)


if __name__=="__main__":main()
