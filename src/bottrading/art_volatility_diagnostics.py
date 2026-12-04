"""Closed one-minute bar ATR(30) diagnostics from full-resolution trade tapes."""
from __future__ import annotations

from collections import deque
import datetime as dt
import json
from pathlib import Path
import statistics
import time

from .backtest import partitions
from .art import load_tape, replay
from .art_execution_diagnostics import percentile

MINUTE=60_000
WINDOWS={
    "SOLUSDT":(Path("data"),["2026-11-17","2026-11-18"],None,None),
    "DOGEUSDT":(Path("data"),["2026-11-17","2026-11-18"],None,None),
    "AVAXUSDT":(Path("data"),["2026-11-17","2026-11-18"],None,None),
    "AIAUSDT":(Path("data/art_phase1_live/AIAUSDT"),
                ["2026-12-02","2026-12-03","2026-12-04"],"2026-12-02T17:00:00+00:00","2026-12-04T17:00:00+00:00"),
    "EVAAUSDT":(Path("data/art_phase1_live/EVAAUSDT"),
                 ["2026-11-28","2026-11-29","2026-11-30","2026-12-01","2026-12-02","2026-12-03"],
                 "2026-11-28T17:00:00+00:00", "2026-12-04T00:00:00+00:00"),
    "FIGHTUSDT":(Path("data/art_phase1_live/FIGHTUSDT"),
                  ["2026-11-28","2026-11-29","2026-11-30","2026-12-01","2026-12-02","2026-12-03","2026-12-04"],
                  "2026-11-28T17:00:00+00:00","2026-12-04T17:00:00+00:00"),
}


def atr_closed_bars(bars):
    """ATR at bar close uses current and 29 prior closed true ranges."""
    result=[];window=deque(maxlen=30);prior_close=None;prior_minute=None
    for minute,high,low,close in bars:
        if prior_minute is not None and minute!=prior_minute+1:
            window.clear();prior_close=None
        tr=max(high-low,abs(high-prior_close),abs(low-prior_close)) if prior_close is not None else high-low
        window.append(tr)
        if len(window)==30:result.append({"minute":minute,"atr_bps":statistics.fmean(window)/close*10_000})
        prior_close=close;prior_minute=minute
    return result


def profile(symbol):
    root,days,start,end=WINDOWS[symbol]
    start_ms=int(dt.datetime.fromisoformat(start).timestamp()*1000) if start else None
    end_ms=int(dt.datetime.fromisoformat(end).timestamp()*1000) if end else None
    bars=[];minute=None;high=low=close=None
    rows=flips=nonzero=0;prior_price=None;prior_sign=0;prior_ts=None;max_gap=0
    for row in partitions(root,"aggTrades",symbol,days):
        stamp=int(row["timestamp_ms"])
        if start_ms is not None and stamp<start_ms:continue
        if end_ms is not None and stamp>=end_ms:break
        price=float(row["price"]);m=stamp//MINUTE
        if minute!=m:
            if minute is not None:bars.append((minute,high,low,close))
            minute=m;high=low=price
        else:high=max(high,price);low=min(low,price)
        close=price;rows+=1
        if prior_price is not None:
            sign=(price>prior_price)-(price<prior_price)
            if sign:
                nonzero+=1
                if prior_sign and sign!=prior_sign:flips+=1
                prior_sign=sign
            max_gap=max(max_gap,stamp-prior_ts)
        prior_price=price;prior_ts=stamp
    if minute is not None:bars.append((minute,high,low,close))
    if not bars:raise ValueError(f"No rows for {symbol}")
    atr=atr_closed_bars(bars);values=[x["atr_bps"] for x in atr]
    duration_h=(bars[-1][0]-bars[0][0]+1)/60
    return {"symbol":symbol,"days":days,"source_root":str(root),
            "start_ms":bars[0][0]*MINUTE,"end_ms_exclusive":(bars[-1][0]+1)*MINUTE,
            "rows":rows,"closed_minute_bars":len(bars),"atr_observations":len(values),
            "atr_bps":{"p10":percentile(values,.1),"median":statistics.median(values),
                       "p90":percentile(values,.9),"p99":percentile(values,.99)},
            "d100_over_atr_median":statistics.median([100/v for v in values if v>0]) if values else None,
            "e200_over_atr_median":statistics.median([200/v for v in values if v>0]) if values else None,
            "directional_changes":flips,"nonzero_price_changes":nonzero,
            "directional_change_fraction":flips/nonzero if nonzero else None,
            "directional_changes_per_hour":flips/duration_h,
            "max_interevent_gap_ms":max_gap,
            "incomplete_target_window":symbol=="EVAAUSDT"}


def main(old_only=False):
    out=Path("results/art_phase1_2");out.mkdir(parents=True,exist_ok=True)
    for symbol in (() if old_only else WINDOWS):
        path=out/(symbol.lower()+"_volatility.json")
        if path.exists():continue
        t0=time.perf_counter();result=profile(symbol)
        result["processing_seconds"]=time.perf_counter()-t0
        path.write_text(json.dumps(result,indent=2),encoding="utf-8")
        print(symbol,result["rows"],result["processing_seconds"],flush=True)
    for symbol in ("SOLUSDT","DOGEUSDT","AVAXUSDT"):
        path=out/(symbol.lower()+"_v2_replay.json")
        if path.exists():continue
        t0=time.perf_counter()
        times,prices=load_tape(Path("data"),symbol,["2026-11-17","2026-11-18"])
        summary,_=replay(times,prices,"V2",100,2,13,0)
        path.write_text(json.dumps({"symbol":symbol,"days":["2026-11-17","2026-11-18"],
                                    "latency_ms":0,"d_bps":100,"e_bps":200,
                                    "summary":summary,"runtime_seconds":time.perf_counter()-t0},
                                   indent=2),encoding="utf-8")
        print(symbol,"replay",summary["trade_count"],flush=True)


if __name__=="__main__":
    import sys
    main("--old-only" in sys.argv)
