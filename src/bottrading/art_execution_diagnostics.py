"""Fixed V2 D=100, E=200 execution sensitivity on verified ART windows.

Strict failures are retained as failures. The next-trade branch is a price
proxy only; it is never described as an executable market-order fill.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import statistics
import time

from .art import replay
from .art_targeted import load_window, tick_sizes

LATENCIES=(0,100,250,500,1000,2000)


def percentile(values, q):
    if not values:return None
    s=sorted(values)
    return s[min(len(s)-1,int(q*(len(s)-1)))]


def fingerprint(root,symbol):
    folder=root/symbol
    paths=[Path(__file__),Path(__file__).with_name("art.py"),
           Path(__file__).with_name("art_targeted.py"),folder/"manifest.jsonl",
           folder/"normalized"/"aggTrades"/symbol/"2026-12-04.api.json"]
    digest=hashlib.sha256()
    for path in paths:
        digest.update(str(path).encode());digest.update(path.read_bytes())
    digest.update(json.dumps({"symbol":symbol,"d":100,"e":200,"cost":13,
                              "latencies":LATENCIES,"policies":["strict","next_trade"]}).encode())
    return digest.hexdigest()


def run(root=Path("data/art_phase1_live"),out=Path("results/art_phase1_2")):
    out.mkdir(parents=True,exist_ok=True)
    ticks=tick_sizes(root/"universe_current.json")
    rows=[]
    for symbol in ("AIAUSDT","FIGHTUSDT"):
        fp=fingerprint(root,symbol)
        target=out/(symbol.lower()+"_execution.json")
        if target.exists():
            previous=json.loads(target.read_text(encoding="utf-8"))
            if previous.get("fingerprint")!=fp:raise ValueError(f"{symbol} diagnostic fingerprint mismatch")
            rows.extend(previous["rows"]);continue
        started=time.perf_counter()
        times,prices,coverage=load_window(root/symbol,symbol,ticks[symbol]["tick_size"])
        symbol_rows=[]
        for latency in LATENCIES:
            for policy in ("strict","next_trade"):
                diag={};t0=time.perf_counter()
                try:
                    summary,ledger=replay(times,prices,"V2",100,2,13,latency,
                                          fill_policy=policy,diagnostics=diag)
                    state="complete";problem=None
                except ValueError as exc:
                    summary=None;ledger=[];state="timeout";problem=str(exc)
                fills=diag.get("fills",[]);wait=[x["wait_ms"] for x in fills]
                slip=[x["price_delta_bps"] for x in fills]
                row={"symbol":symbol,"latency_ms":latency,"policy":policy,
                     "state":state,"problem":problem,"runtime_seconds":time.perf_counter()-t0,
                     "filled_signals":len(fills),"timeout_count":len(diag.get("timeouts",[])),
                     "timeout_detail":diag.get("timeouts",[]),
                     "wait_ms_median":statistics.median(wait) if wait else None,
                     "wait_ms_p90":percentile(wait,.9),"wait_ms_p99":percentile(wait,.99),
                     "wait_ms_max":max(wait) if wait else None,
                     "price_delta_bps_median":statistics.median(slip) if slip else None,
                     "price_delta_bps_p90_abs":percentile([abs(x) for x in slip],.9),
                     "fills_exceed_10s":sum(x["exceeded_strict_timeout"] for x in fills),
                     "pending_exit_mfe_max":max((x["pending_mfe"] for x in fills
                         if x["action"]=="exit"),default=None),
                     "summary":summary}
                if summary:
                    row["break_even_cost_bps"]=(summary["gross_pnl"]/
                        summary["turnover_notional"]*20_000 if
                        summary["turnover_notional"] else None)
                    row["return_drawdown_ratio"]=(summary["net_bps_initial"]/
                        summary["max_drawdown_bps_initial"] if
                        summary["max_drawdown_bps_initial"] else None)
                    if latency==1000:
                        ledger_path=out/(symbol.lower()+"_v2_d100_e200_"+policy+"_ledger.csv")
                        with ledger_path.open("w",newline="",encoding="utf-8") as stream:
                            writer=csv.DictWriter(stream,fieldnames=list(ledger[0]) if ledger else [])
                            if ledger:writer.writeheader();writer.writerows(ledger)
                symbol_rows.append(row);rows.append(row)
                print(symbol,latency,policy,state,row["runtime_seconds"],flush=True)
        target.write_text(json.dumps({"fingerprint":fp,"coverage_rows":coverage["rows_in_window"],
                                      "load_seconds":time.perf_counter()-started,
                                      "rows":symbol_rows},indent=2),encoding="utf-8")
    (out/"execution_summary.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")


if __name__=="__main__":run()
