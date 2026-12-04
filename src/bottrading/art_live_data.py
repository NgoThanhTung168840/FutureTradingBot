"""ART read-only bridge for an unpublished UTC daily aggTrades archive.

The official daily ZIP collector is used for published days. This module
captures [00:00, 17:00) UTC on 2026-12-04 through Binance public REST API.
It fails closed on ID/timestamp discontinuity, preserving response order.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import urllib.parse

from .collect import API_BASE, FIELDS, http_bytes

START = int(dt.datetime(2026, 12, 4, tzinfo=dt.timezone.utc).timestamp()*1000)
END = int(dt.datetime(2026, 12, 4, 17, tzinfo=dt.timezone.utc).timestamp()*1000)
SYMBOLS = ("AIAUSDT", "EVAAUSDT", "FIGHTUSDT")


def page(symbol, *, start=None, from_id=None, api_base=API_BASE):
    params={"symbol":symbol,"limit":1000}
    if from_id is None:
        params.update(startTime=start,endTime=min(start+3_600_000-1,END-1))
    else:
        params["fromId"]=from_id
    url=api_base.rstrip("/")+"/fapi/v1/aggTrades?"+urllib.parse.urlencode(params)
    rows=json.loads(http_bytes(url, attempts=5, timeout=30))
    if not isinstance(rows,list): raise ValueError("Unexpected API response")
    return rows


def record(row, sequence):
    aid, first, last, stamp = (int(row[k]) for k in ("a","f","l","T"))
    price, quantity = float(row["p"]), float(row["q"])
    if (aid < 0 or first > last or not math.isfinite(price) or not math.isfinite(quantity)
            or price <= 0 or quantity <= 0 or not isinstance(row["m"], bool)):
        raise ValueError("Invalid aggregate trade")
    return {"sequence":sequence,"event_id":aid,"first_trade_id":first,
            "last_trade_id":last,"timestamp_raw":stamp,"timestamp_unit":"ms",
            "timestamp_ms":stamp,"price":price,"quantity":quantity,
            "quote_quantity":price*quantity,"is_buyer_maker":bool(row["m"])}


def collect_partial(symbol, root, api_base=API_BASE, sleep_seconds=.8):
    if symbol not in SYMBOLS: raise ValueError("Unexpected symbol")
    folder=root/"normalized"/"aggTrades"/symbol
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/"2026-12-04.csv.gz"
    metadata=folder/"2026-12-04.api.json"
    if dest.exists() or metadata.exists():
        raise FileExistsError("Partial API capture exists; inspect before rerun")
    temp=folder/"2026-12-04.csv.gz.part"
    rows_count=0; pages=0; first_id=last_id=first_ts=last_ts=last_trade_id=None
    boundary=None; previous_id=previous_t=previous_trade_id=None
    from_id=None
    try:
        print(f"{symbol} API capture starting",file=sys.stderr,flush=True)
        with gzip.open(temp,"wt",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=FIELDS);writer.writeheader()
            while True:
                batch=page(symbol,start=START,from_id=from_id,api_base=api_base)
                pages+=1
                if not batch:
                    raise ValueError("Empty page before end boundary; cannot prove coverage")
                if from_id is not None and int(batch[0]["a"])!=from_id:
                    raise ValueError(f"API page gap: wanted {from_id}, got {batch[0]['a']}")
                stop=False
                for row in batch:
                    r=record(row,rows_count)
                    aid,t,first_trade=(r["event_id"],r["timestamp_ms"],r["first_trade_id"])
                    if previous_id is not None:
                        if aid!=previous_id+1: raise ValueError(f"aggregate ID gap {previous_id}->{aid}")
                        if t<previous_t: raise ValueError("Timestamp reversal")
                        if first_trade<=previous_trade_id: raise ValueError("Duplicate source trade ID")
                    if t>=END:
                        boundary={"first_excluded_event_id":aid,"first_excluded_timestamp_ms":t}
                        stop=True;break
                    if t<START: raise ValueError("API returned pre-window event")
                    writer.writerow(r);rows_count+=1
                    if first_id is None: first_id=aid;first_ts=t
                    last_id=aid;last_ts=t;last_trade_id=r["last_trade_id"]
                    previous_id=aid;previous_t=t;previous_trade_id=last_trade_id
                if stop:break
                from_id=int(batch[-1]["a"])+1
                if pages>100_000: raise ValueError("Page safety limit")
                if pages%50==0:
                    stream.flush()
                    print(f"{symbol} pages={pages} rows={rows_count} last={last_ts}",file=sys.stderr,flush=True)
                time.sleep(sleep_seconds)
        if rows_count==0 or boundary is None:
            raise ValueError("No proven complete half-open coverage")
        temp.replace(dest)
        h=hashlib.sha256(dest.read_bytes()).hexdigest()
        result={"symbol":symbol,"source":"GET /fapi/v1/aggTrades", "start_ms":START,
                "end_ms_exclusive":END,"rows":rows_count,"pages":pages,
                "first_event_id":first_id,"last_event_id":last_id,
                "first_timestamp_ms":first_ts,"last_timestamp_ms":last_ts,
                "last_trade_id":last_trade_id,"boundary":boundary,
                "normalized_sha256":h,"api_base":api_base,
                "captured_at_utc":dt.datetime.now(dt.timezone.utc).isoformat()}
        metadata.write_text(json.dumps(result,indent=2),encoding="utf-8")
        (root/"api_capture_2026-12-04.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        return result
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("symbol",choices=SYMBOLS)
    p.add_argument("--root",type=Path,default=Path("data/art_phase1_live"))
    p.add_argument("--sleep-seconds",type=float,default=.8)
    a=p.parse_args()
    if a.sleep_seconds<0: p.error("sleep-seconds must be nonnegative")
    result=collect_partial(a.symbol,a.root/a.symbol,sleep_seconds=a.sleep_seconds)
    print(json.dumps(result,indent=2))


if __name__=="__main__":main()
