"""ART empirical replay for the user-specified Asia/Bangkok windows only."""
from __future__ import annotations

from array import array
from collections import defaultdict
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time

from .art import COSTS, D_GRID, LATENCIES, RATIOS, replay
from .backtest import date_range
from .opportunity import _peak_rss_bytes

UTC=dt.timezone.utc
HOUR=3_600_000
WINDOWS={
    "AIAUSDT": ("2026-12-02T17:00:00+00:00", "2026-12-04T17:00:00+00:00"),
    "EVAAUSDT": ("2026-11-28T17:00:00+00:00", "2026-12-04T17:00:00+00:00"),
    "FIGHTUSDT": ("2026-11-28T17:00:00+00:00", "2026-12-04T17:00:00+00:00"),
}


def ms(value): return int(dt.datetime.fromisoformat(value).timestamp()*1000)


def tick_sizes(universe_path):
    data=json.loads(universe_path.read_text(encoding="utf-8"))
    result={}
    for s in data["symbols"]:
        if s["symbol"] in WINDOWS:
            tick=next(f["tickSize"] for f in s["filters"] if f["filterType"]=="PRICE_FILTER")
            result[s["symbol"]]={"tick_size":float(tick),"onboard_date_ms":s["onboardDate"],
                                   "contract_type":s["contractType"],"status":s["status"],
                                   "min_notional":float(next(f.get("notional",5) for f in s["filters"]
                                                             if f["filterType"]=="MIN_NOTIONAL"))}
    if set(result)!=set(WINDOWS): raise ValueError("Requested symbol missing from current USD-M perpetual universe")
    return result


def verify_manifest(root,symbol,days):
    manifest=root/"manifest.jsonl"
    latest={}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        x=json.loads(line)
        latest[(x["symbol"],x["date"])]=x
    issues=[]
    for day in days[:-1]:
        x=latest.get((symbol,day))
        if x is None or x["status"]!="ok" or x.get("sha256_actual")!=x.get("sha256_expected"):
            issues.append(f"{day}: archive/checksum unavailable")
        elif x["quality"].get("nonmonotone_timestamps",0) or x["quality"].get("duplicate_ids",0):
            issues.append(f"{day}: duplicate or nonmonotone archive")
    api=root/"normalized"/"aggTrades"/symbol/(days[-1]+".api.json")
    if api.exists():
        meta=json.loads(api.read_text(encoding="utf-8"))
        partition=api.with_name(days[-1]+".csv.gz")
        if not partition.exists() or hashlib.sha256(partition.read_bytes()).hexdigest()!=meta["normalized_sha256"]:
            issues.append(f"{days[-1]}: API partition hash mismatch")
        if meta["end_ms_exclusive"]!=ms(WINDOWS[symbol][1]) or meta["boundary"]["first_excluded_timestamp_ms"]<meta["end_ms_exclusive"]:
            issues.append(f"{days[-1]}: API end coverage not proven")
    else:
        x=latest.get((symbol,days[-1]))
        if x is None or x["status"]!="ok" or x.get("sha256_actual")!=x.get("sha256_expected"):
            issues.append(f"{days[-1]}: neither verified archive nor complete API partition")
    return issues


def load_window(root,symbol,tick):
    start,end=map(ms,WINDOWS[symbol])
    days=date_range(dt.datetime.fromtimestamp(start/1000,UTC).date().isoformat(),
                    (dt.datetime.fromtimestamp(end/1000,UTC).date()-dt.datetime.fromtimestamp(start/1000,UTC).date()).days+1)
    issues=verify_manifest(root,symbol,days)
    if issues: raise ValueError("; ".join(issues))
    times,prices=array("q"),array("d")
    last_t=last_id=last_trade_id=None
    id_gaps=trade_id_gaps=duplicate_ids=timestamp_reversals=tick_violations=0
    prestart=False;postend=False;rows_by_day={};included_by_day=defaultdict(int)
    quote_by_hour=defaultdict(float); trades_by_hour=defaultdict(int)
    hour_price={};hour_last={};hour_sign={};hour_flips=defaultdict(int);hour_nonzero=defaultdict(int)
    max_gap=0; first_inside=last_inside=None; min_price=math.inf;max_price=0.0
    for day in days:
        path=root/"normalized"/"aggTrades"/symbol/(day+".csv.gz")
        n=0
        with gzip.open(path,"rt",encoding="utf-8",newline="") as stream:
            for row in csv.DictReader(stream):
                t,eid,first_id,last_trade=(int(row[k]) for k in
                                           ("timestamp_ms","event_id","first_trade_id","last_trade_id"))
                p=float(row["price"]);q=float(row["quote_quantity"])
                if last_t is not None:
                    if t<last_t:timestamp_reversals+=1
                    if eid<=last_id:duplicate_ids+=1
                    elif eid>last_id+1:id_gaps+=eid-last_id-1
                    if first_id>last_trade_id+1:trade_id_gaps+=first_id-last_trade_id-1
                last_t=t;last_id=eid;last_trade_id=last_trade;n+=1
                if t<start:prestart=True;continue
                if t>=end:postend=True;break
                if first_inside is None:first_inside=t
                if last_inside is not None:max_gap=max(max_gap,t-last_inside)
                last_inside=t
                if abs(round(p/tick)*tick-p)>tick*1e-5:tick_violations+=1
                min_price=min(min_price,p);max_price=max(max_price,p)
                times.append(t);prices.append(p)
                included_by_day[day]+=1
                hour=t//HOUR
                trades_by_hour[hour]+=1;quote_by_hour[hour]+=q
                if hour not in hour_price:hour_price[hour]=[p,p,p]
                else:
                    hour_price[hour][1]=max(hour_price[hour][1],p)
                    hour_price[hour][2]=min(hour_price[hour][2],p)
                    delta=p-hour_last[hour]
                    if delta:
                        sign=1 if delta>0 else -1
                        hour_flips[hour]+=int(hour_sign.get(hour,sign)!=sign)
                        hour_sign[hour]=sign;hour_nonzero[hour]+=1
                hour_last[hour]=p
        rows_by_day[day]=n
    if not prestart or not times or first_inside-start>60_000 or end-last_inside>60_000:
        issues.append("Edge coverage exceeds 60 seconds or no pre-start observation")
    if not postend and not (root/"normalized"/"aggTrades"/symbol/(days[-1]+".api.json")).exists():
        issues.append("No first event at/after end boundary")
    if id_gaps or duplicate_ids or timestamp_reversals:
        issues.append(f"aggregate IDs/timestamps: gaps={id_gaps}, duplicate={duplicate_ids}, backwards={timestamp_reversals}")
    if issues: raise ValueError("; ".join(issues))
    coverage={"symbol":symbol,"start_ms":start,"end_ms_exclusive":end,
              "last_day_source":"api" if (root/"normalized"/"aggTrades"/symbol/(days[-1]+".api.json")).exists() else "archive",
              "rows_in_window":len(times),"source_rows_scanned_by_utc_day":rows_by_day,
              "included_rows_by_utc_day":dict(included_by_day),
              "first_included_ms":first_inside,"last_included_ms":last_inside,
              "initial_price":prices[0],"min_price":min_price,"max_price":max_price,
              "max_interevent_gap_ms":max_gap,"aggregate_id_gaps":id_gaps,
              "trade_id_gaps":trade_id_gaps,"duplicate_ids":duplicate_ids,
              "timestamp_reversals":timestamp_reversals,"tick_violations_current_tick":tick_violations,
              "hourly_trades":dict(trades_by_hour),"hourly_quote_quantity":dict(quote_by_hour),
              "hourly_range_bps":{h:(x[1]-x[2])/x[0]*10_000 for h,x in hour_price.items()},
              "hourly_price_flip_rate":{h:hour_flips[h]/hour_nonzero[h] if hour_nonzero[h] else 0
                                        for h in hour_price}}
    return times,prices,coverage


def hourly_metrics(marks,start,end,p0):
    marks=sorted(marks,key=lambda x:x["day_end_ms"])
    hourly=[]; prior=0.0
    for x in marks:
        boundary=x["day_end_ms"]
        if boundary<=start:continue
        hourly.append({"end_ms":boundary,"net_pnl":x["equity"]-prior,
                       "net_bps_initial":(x["equity"]-prior)/p0*10_000})
        prior=x["equity"]
    days=[];prior=0.0
    for index,x in enumerate(marks):
        boundary=x["day_end_ms"]
        if index==len(marks)-1 or (boundary-start)%86_400_000==0:
            days.append({"end_ms":end if index==len(marks)-1 else boundary,
                         "net_pnl":x["equity"]-prior,
                         "net_bps_initial":(x["equity"]-prior)/p0*10_000})
            prior=x["equity"]
    return hourly,days


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("data/art_phase1_live"))
    p.add_argument("--out",type=Path,default=Path("results/art_phase1_targeted"))
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    ticks=tick_sizes(a.root/"universe_current.json")
    all_rows=[]; invalid=[]; coverage={};began=time.perf_counter();cpu_began=time.process_time()
    checkpoint=a.out/"replay.partial.jsonl"
    fingerprint_path=a.out/"replay.partial.fingerprint.json"
    fingerprint_input={"windows":WINDOWS,"d_grid":D_GRID,"ratios":RATIOS,
                       "costs":COSTS,"latencies":LATENCIES,
                       "source_sha256":hashlib.sha256(Path(__file__).read_bytes()+
                           (Path(__file__).with_name("art.py")).read_bytes()).hexdigest(),
                       "manifest_sha256":{s:hashlib.sha256((a.root/s/"manifest.jsonl").read_bytes()).hexdigest()
                           for s in WINDOWS},
                       "api_sha256":{s:hashlib.sha256((a.root/s/"normalized"/"aggTrades"/s/
                           "2026-12-04.api.json").read_bytes()).hexdigest() if
                           (a.root/s/"normalized"/"aggTrades"/s/"2026-12-04.api.json").exists()
                           else None for s in WINDOWS}}
    fingerprint=hashlib.sha256(json.dumps(fingerprint_input,sort_keys=True).encode()).hexdigest()
    if checkpoint.exists() and checkpoint.stat().st_size:
        if not fingerprint_path.exists() or json.loads(fingerprint_path.read_text(encoding="utf-8")).get("sha256")!=fingerprint:
            raise ValueError("Checkpoint fingerprint mismatch or missing; isolate old checkpoint before replay")
    fingerprint_path.write_text(json.dumps({"sha256":fingerprint,"inputs":fingerprint_input},indent=2),encoding="utf-8")
    done=set()
    if checkpoint.exists():
        for line in checkpoint.read_text(encoding="utf-8").splitlines():
            try: x=json.loads(line)
            except json.JSONDecodeError: continue
            done.add(tuple(x["key"]))
            all_rows.extend(x.get("rows",[]))
            if "invalid" in x:invalid.append(x["invalid"])
    for symbol in WINDOWS:
        root=a.root/symbol
        started=time.perf_counter()
        try: times,prices,c=load_window(root,symbol,ticks[symbol]["tick_size"])
        except Exception as exc:
            invalid.append({"symbol":symbol,"stage":"coverage","error":str(exc)})
            continue
        coverage[symbol]=c; load_seconds=time.perf_counter()-started
        p0=prices[0];duration_h=(c["end_ms_exclusive"]-c["start_ms"])/HOUR
        for d in D_GRID:
            for version,ratio in RATIOS:
                for latency in LATENCIES:
                    key=(symbol,d,version,latency)
                    if key in done: continue
                    t0=time.perf_counter()
                    try:
                        summaries,_=replay(times,prices,"V2" if version.startswith("V2") else version,
                                           d,ratio,COSTS,latency,daily=True,mark_interval_ms=HOUR)
                    except ValueError as exc:
                        problem={"symbol":symbol,"stage":"fill","d_bps":d,
                                 "version":version,"latency_ms":latency,"costs":COSTS,
                                 "error":str(exc)}
                        invalid.append(problem)
                        with checkpoint.open("a",encoding="utf-8") as out:
                            out.write(json.dumps({"key":key,"invalid":problem})+"\n")
                        done.add(key)
                        print(f"{symbol} D={d} {version} latency={latency}: INVALID {exc}",file=sys.stderr,flush=True)
                        continue
                    replay_seconds=time.perf_counter()-t0
                    path_rows=[]
                    for cost,summary in summaries.items():
                        marks=summary.pop("daily_marks")
                        hourly,days=hourly_metrics(marks,c["start_ms"],c["end_ms_exclusive"],p0)
                        path_rows.append({"symbol":symbol,"version":version,"d_bps":d,"e_bps":d*ratio,
                                         "cost_bps":cost,"latency_ms":latency,"duration_hours":duration_h,
                                         "net_bps_per_hour":summary["net_bps_initial"]/duration_h,
                                         "net_bps_per_day":summary["net_bps_initial"]/(duration_h/24),
                                         "trades_per_hour":summary["trade_count"]/duration_h,
                                         "cost_bps_per_hour":(summary["gross_bps_initial"]-summary["net_bps_initial"])/duration_h,
                                         "load_seconds":load_seconds,"replay_seconds":replay_seconds,
                                         **summary,"hourly_marks":hourly,"daily_marks":days})
                    all_rows.extend(path_rows)
                    with checkpoint.open("a",encoding="utf-8") as out:
                        out.write(json.dumps({"key":key,"rows":path_rows})+"\n")
                    done.add(key)
                    print(f"{symbol} D={d} {version} latency={latency}: {replay_seconds:.1f}s",file=sys.stderr,flush=True)
        del times,prices
    reference={(x["symbol"],x["d_bps"],x["cost_bps"],x["latency_ms"]):x
               for x in all_rows if x["version"]=="V0"}
    for x in all_rows:
        base=reference.get((x["symbol"],x["d_bps"],x["cost_bps"],x["latency_ms"]))
        x["cost_reduction_rate"]=(1-x["total_cost"]/base["total_cost"]
                                  if base and base["total_cost"]>0 else None)
    result={"windows":WINDOWS,"contract_info":ticks,"coverage":coverage,
            "results":all_rows,"invalid":invalid,
            "benchmark":{"wall_seconds":time.perf_counter()-began,
                         "cpu_seconds":time.process_time()-cpu_began,
                         "peak_rss_bytes":_peak_rss_bytes()}}
    (a.out/"summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    if all_rows:
        fields=[k for k in all_rows[0] if k not in ("hourly_marks","daily_marks")]
        with (a.out/"results.csv").open("w",newline="",encoding="utf-8") as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            writer.writerows({k:v for k,v in x.items() if k in fields} for x in all_rows)
    print(json.dumps({"results":len(all_rows),"invalid":len(invalid),
                      "coverage":{s:x["rows_in_window"] for s,x in coverage.items()}},indent=2))


if __name__=="__main__":main()
