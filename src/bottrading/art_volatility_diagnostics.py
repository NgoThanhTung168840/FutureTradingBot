"""Closed one-minute bar ATR(30) diagnostics from full-resolution trade tapes."""
from __future__ import annotations

from collections import deque
import datetime as dt
import hashlib
import json
from pathlib import Path
import statistics
import time

from .backtest import partitions
from .art import load_tape, replay
from .art_execution_diagnostics import percentile
from .art_targeted import verify_manifest

MINUTE=60_000
WINDOWS={
    "SOLUSDT":(Path("data"),["2026-11-17","2026-11-18"],None,None),
    "DOGEUSDT":(Path("data"),["2026-11-17","2026-11-18"],None,None),
    "AVAXUSDT":(Path("data"),["2026-11-17","2026-11-18"],None,None),
    "AIAUSDT":(Path("data/art_phase1_live/AIAUSDT"),
                ["2026-12-02","2026-12-03","2026-12-04"],"2026-12-02T17:00:00+00:00","2026-12-04T17:00:00+00:00"),
    "EVAAUSDT":(Path("data/art_phase1_live/EVAAUSDT"),
                 ["2026-11-28","2026-11-29","2026-11-30","2026-12-01","2026-12-02","2026-12-03","2026-12-04"],
                 "2026-11-28T17:00:00+00:00", "2026-12-04T17:00:00+00:00"),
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


def source_fingerprint(symbol, spec=None):
    """Hash exact selected partitions and rules; reject missing days before reading."""
    root,days,start,end=spec or WINDOWS[symbol]
    digest=hashlib.sha256()
    digest.update(json.dumps({"symbol":symbol,"days":days,"start":start,"end":end,
                              "atr_bars":30,"rule":"closed-contiguous-1m"},sort_keys=True).encode())
    digest.update(Path(__file__).read_bytes())
    manifest=root/"manifest.jsonl"
    if manifest.exists():digest.update(manifest.read_bytes())
    if symbol in ("AIAUSDT","EVAAUSDT","FIGHTUSDT"):
        issues=verify_manifest(root,symbol,days)
        if issues:raise ValueError("; ".join(issues))
    for day in days:
        folder=root/"normalized"/"aggTrades"/symbol
        found=[p for p in (folder/(day+".csv.gz"),folder/(day+".parquet")) if p.exists()]
        if len(found)!=1:raise FileNotFoundError(f"{symbol} {day}: expected one complete partition, found {len(found)}")
        with found[0].open("rb") as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b""):
                digest.update(chunk)
    return digest.hexdigest()


def profile(symbol):
    root,days,start,end=WINDOWS[symbol]
    start_ms=int(dt.datetime.fromisoformat(start).timestamp()*1000) if start else None
    end_ms=int(dt.datetime.fromisoformat(end).timestamp()*1000) if end else None
    bars=[];minute=None;high=low=close=None
    rows=flips=nonzero=0;prior_price=None;prior_sign=0;prior_ts=None;max_gap=0
    saw_prestart=saw_postend=False;first_inside=last_inside=None
    for row in partitions(root,"aggTrades",symbol,days):
        stamp=int(row["timestamp_ms"])
        if start_ms is not None and stamp<start_ms:saw_prestart=True;continue
        if end_ms is not None and stamp>=end_ms:saw_postend=True;break
        if first_inside is None:first_inside=stamp
        last_inside=stamp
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
    if start_ms is not None and (not saw_prestart or first_inside-start_ms>60_000):
        raise ValueError(f"{symbol}: start coverage not proven")
    if end_ms is not None and (end_ms-last_inside>60_000 or
                               (not saw_postend and not (root/"normalized"/"aggTrades"/symbol/
                                                           (days[-1]+".api.json")).exists())):
        raise ValueError(f"{symbol}: end coverage not proven")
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
            "incomplete_target_window":False}


def main(old_only=False,out=Path("results/art_phase1_2"),symbols=None):
    out.mkdir(parents=True,exist_ok=True)
    for symbol in (() if old_only else (symbols or WINDOWS)):
        path=out/(symbol.lower()+"_volatility.json")
        fingerprint=source_fingerprint(symbol)
        if path.exists():
            cached=json.loads(path.read_text(encoding="utf-8"))
            if cached.get("fingerprint")==fingerprint:continue
            if "fingerprint" not in cached:
                raise ValueError(f"{symbol}: legacy cache lacks fingerprint; use a new output directory")
        t0=time.perf_counter();result=profile(symbol)
        result["fingerprint"]=fingerprint
        result["processing_seconds"]=time.perf_counter()-t0
        path.write_text(json.dumps(result,indent=2),encoding="utf-8")
        print(symbol,result["rows"],result["processing_seconds"],flush=True)
    for symbol in ("SOLUSDT","DOGEUSDT","AVAXUSDT") if old_only or symbols is None else ():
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
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--old-only",action="store_true")
    p.add_argument("--out",type=Path,default=Path("results/art_phase1_2"))
    p.add_argument("--symbols",nargs="+",choices=tuple(WINDOWS))
    a=p.parse_args()
    main(a.old_only,a.out,a.symbols)
