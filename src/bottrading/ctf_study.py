"""Read-only CTF breakout event study; deliberately separate from reverse Replay."""
from __future__ import annotations
import argparse
import bisect
import csv
import datetime as dt
import gzip
import json
import math
import random
import statistics
import time
from array import array
from collections import Counter, defaultdict
from pathlib import Path
from .opportunity import _peak_rss_bytes

BAR=300_000
HORIZONS=(5,15,30,60)
COSTS=(10,13,20)
LATENCIES=(0,1000)
FILL_WAIT_MS=10_000
MAX_TAPE_GAP_MS=60_000
SYMBOLS=("SOLUSDT","DOGEUSDT","AVAXUSDT")
TRAIN_END="2026-10-22"


def read_volume_partition(path):
    """Volume-aware reader; backtest.read_partition remains unchanged."""
    if path.suffix==".parquet":
        import pyarrow.parquet as pq
        pfile=pq.ParquetFile(path)
        for batch in pfile.iter_batches(batch_size=100_000,columns=["timestamp_ms","price","quantity","quote_quantity","sequence"]):
            yield from batch.to_pylist()
    else:
        with gzip.open(path,"rt",encoding="utf-8",newline="") as stream:
            for row in csv.DictReader(stream):
                yield {"timestamp_ms":int(row["timestamp_ms"]),"price":float(row["price"]),
                       "quantity":float(row["quantity"]),"quote_quantity":float(row["quote_quantity"]),
                       "sequence":int(row["sequence"])}


def volume_partitions(root,symbol,days):
    for day in days:
        folder=root/"normalized"/"aggTrades"/symbol
        found=[p for p in (folder/(day+".csv.gz"),folder/(day+".parquet")) if p.exists()]
        if len(found)!=1: raise FileNotFoundError(f"Expected one partition: {symbol} {day}")
        yield from read_volume_partition(found[0])


def build_tape_and_candles(rows):
    times,prices=array("q"),array("d")
    candles=[]
    current=None
    previous=None
    for row in rows:
        t,p,q,v=int(row["timestamp_ms"]),float(row["price"]),float(row["quantity"]),float(row["quote_quantity"])
        if previous is not None and t<previous: raise ValueError("Nonmonotone timestamp")
        if not(math.isfinite(p) and p>0 and math.isfinite(q) and q>0 and math.isfinite(v) and v>0):
            raise ValueError("Invalid trade price/volume")
        bucket=t//BAR*BAR
        if current is None or bucket!=current["open_ms"]:
            if current is not None:
                candles.append(current)
                for missing in range(current["open_ms"]+BAR,bucket,BAR):
                    candles.append({"open_ms":missing,"valid":False,"reason":"empty_candle"})
            current={"open_ms":bucket,"valid":True,"open":p,"high":p,"low":p,"close":p,
                     "volume":0.0,"quote_volume":0.0,"trades":0,"first_ms":t,"last_ms":t,
                     "max_gap_ms":t-bucket}
        current["high"]=max(current["high"],p)
        current["low"]=min(current["low"],p)
        current["close"]=p
        current["volume"]+=q
        current["quote_volume"]+=v
        current["trades"]+=1
        current["max_gap_ms"]=max(current["max_gap_ms"],t-current["last_ms"])
        current["last_ms"]=t
        times.append(t);prices.append(p);previous=t
    if current is not None: candles.append(current)
    for c in candles:
        if c["valid"]:
            c["max_gap_ms"]=max(c["max_gap_ms"],c["open_ms"]+BAR-c["last_ms"])
            if c["max_gap_ms"]>MAX_TAPE_GAP_MS:
                c["valid"]=False;c["reason"]="candle_trade_gap"
    return (times,prices),candles


def signal_at(candles,i):
    if i<24:return None,"warmup"
    current=candles[i]
    prior=candles[i-24:i]
    if not current["valid"] or any(not x["valid"] for x in prior):
        return None,"incomplete_candle"
    threshold_high=max(x["high"] for x in prior[-12:])
    threshold_low=min(x["low"] for x in prior[-12:])
    long=current["close"]>threshold_high
    short=current["close"]<threshold_low
    if long and short: raise AssertionError("Contradictory breakout")
    volume_mean=sum(x["volume"] for x in prior)/24
    if volume_mean<=0:return None,"zero_prior_volume"
    feature={"rvol":current["volume"]/volume_mean,
             "prior_range_bps":(threshold_high-threshold_low)/prior[-1]["close"]*10000,
             "high_threshold":threshold_high,"low_threshold":threshold_low}
    if long:feature["side"]=1
    elif short:feature["side"]=-1
    else:feature["side"]=0
    return feature,None


def detect(candles,symbol):
    events,controls,exclusions=[],[],Counter()
    locked_until=-1
    for i,c in enumerate(candles):
        feature,reason=signal_at(candles,i)
        if reason:
            exclusions[reason]+=1
            continue
        signal_ms=c["open_ms"]+BAR
        row={"symbol":symbol,"signal_ms":signal_ms,
             "signal_day":dt.datetime.fromtimestamp(signal_ms/1000,dt.timezone.utc).date().isoformat(),
             "hour_utc":(signal_ms//3_600_000)%24,**feature}
        if signal_ms<=locked_until:
            if feature["side"]:exclusions["suppressed_repeat_overlap"]+=1
            continue
        if feature["side"]:
            events.append(row)
            locked_until=signal_ms+60*60_000
        else:controls.append(row)
    return events,controls,dict(exclusions)


def training_range_bounds(controls,events):
    values=sorted(x["prior_range_bps"] for x in controls+events if x["signal_day"]<TRAIN_END)
    if len(values)<3:raise ValueError("Insufficient Training volatility features")
    return values[len(values)//3],values[2*len(values)//3]


def regime(value,bounds):
    return 0 if value<=bounds[0] else 1 if value<=bounds[1] else 2


def match_controls(events,controls,bounds):
    """No forward outcome or future no-breakout condition enters the match."""
    buckets=defaultdict(list)
    for c in controls:
        phase="Training" if c["signal_day"]<TRAIN_END else "Development"
        for side in (-1,1):
            buckets[(phase,c["symbol"],c["hour_utc"],regime(c["prior_range_bps"],bounds),side)].append(c)
    used=set()
    pairs=[]
    for event in events:
        phase="Training" if event["signal_day"]<TRAIN_END else "Development"
        key=(phase,event["symbol"],event["hour_utc"],regime(event["prior_range_bps"],bounds),event["side"])
        candidates=buckets[key]
        chosen=min((c for c in candidates if c["signal_ms"] not in used),
                   key=lambda c:(abs(c["signal_ms"]-event["signal_ms"]),c["signal_ms"]),default=None)
        if chosen is None:pairs.append((event,None))
        else:
            used.add(chosen["signal_ms"])
            pairs.append((event,{**chosen,"side":event["side"]}))
    return pairs


def first_fill(times,target):
    i=bisect.bisect_left(times,target)
    return i if i<len(times) and times[i]-target<=FILL_WAIT_MS else None


def evaluate(tape,event,horizon_min,latency_ms,cost_bps):
    times,prices=tape
    signal=event["signal_ms"]
    entry_target=signal+latency_ms
    exit_target=signal+horizon_min*60_000+latency_ms
    a,b=first_fill(times,entry_target),first_fill(times,exit_target)
    base={"signal_ms":signal,"signal_day":event["signal_day"],"symbol":event["symbol"],
          "side":event["side"],"rvol":event["rvol"],"prior_range_bps":event["prior_range_bps"],
          "horizon_min":horizon_min,"latency_ms":latency_ms,"cost_bps":cost_bps}
    phase_end=int(dt.datetime.fromisoformat(
        (TRAIN_END if event["signal_day"]<TRAIN_END else "2026-11-05")+"T00:00:00+00:00").timestamp()*1000)
    if exit_target>=phase_end:
        return base|{"status":"unpriced","reason":"split_boundary"}
    if a is None or b is None:
        return base|{"status":"unpriced","reason":"entry_fill_timeout" if a is None else "exit_fill_timeout"}
    if a>=b:return base|{"status":"unpriced","reason":"entry_not_before_exit"}
    if any(times[i]-times[i-1]>MAX_TAPE_GAP_MS for i in range(a+1,b+1)):
        return base|{"status":"unpriced","reason":"forward_trade_gap"}
    entry,exit=prices[a],prices[b]
    signed=event["side"]*(exit-entry)/entry*10000
    segment=prices[a:b+1]
    if event["side"]==1:
        mfe=(max(segment)-entry)/entry*10000
        mae=(entry-min(segment))/entry*10000
    else:
        mfe=(entry-min(segment))/entry*10000
        mae=(max(segment)-entry)/entry*10000
    return base|{"status":"priced","reason":None,"entry_ms":times[a],"exit_ms":times[b],
                 "entry_price":entry,"exit_price":exit,"gross_bps":signed,
                 "net_bps":signed-cost_bps,"mfe_bps":mfe,"mae_bps":mae,
                 "false_breakout_gross":signed<=0,"net_nonpositive":signed-cost_bps<=0}


def day_bootstrap(rows,metric,days,reps=5000,seed=2301):
    """Resample UTC days jointly across assets; control outcomes use own day."""
    if not rows or len(days)<2:return None
    # Collapse to day blocks once; bootstrap cost then depends on days, not trades.
    blocks={day:[0.0,0] for day in days}
    for row in rows:
        value,count=metric(row,{row["signal_day"]:1})
        blocks[row["signal_day"]][0]+=value
        blocks[row["signal_day"]][1]+=count
    packed=list(blocks.values())
    rng=random.Random(seed)
    vals=[]
    for _ in range(reps):
        chosen=rng.choices(packed,k=len(days))
        numerator=sum(x[0] for x in chosen)
        denominator=sum(x[1] for x in chosen)
        if denominator:vals.append(numerator/denominator)
    if not vals:return None
    vals.sort()
    return [vals[int(.025*(len(vals)-1))],vals[int(.975*(len(vals)-1))]]


def summarize_group(rows,days):
    valid=[r for r in rows if r["status"]=="priced"]
    gross=[r["gross_bps"] for r in valid]
    net=[r["net_bps"] for r in valid]
    positive=sorted((x for x in net if x>0),reverse=True)
    def q(p):return sorted(net)[int(p*(len(net)-1))] if net else None
    primary=bool(rows and rows[0]["horizon_min"]==30 and rows[0]["cost_bps"]==13 and rows[0]["latency_ms"]==1000)
    return {"events":len(rows),"priced":len(valid),"unpriced":len(rows)-len(valid),
            "unpriced_reasons":dict(Counter(r["reason"] for r in rows if r["status"]!="priced")),
            "valid_signal_days":len({r["signal_day"] for r in valid}),
            "gross_expectancy_bps":statistics.mean(gross) if gross else None,
            "net_expectancy_bps":statistics.mean(net) if net else None,
            "net_ci95_day_block_bps":day_bootstrap(valid,lambda r,c:(c[r["signal_day"]]*r["net_bps"],c[r["signal_day"]]),days,
                                                   5000 if primary else 1000),
            "gross_positive_rate":sum(x>0 for x in gross)/len(gross) if gross else None,
            "net_positive_rate":len(positive)/len(net) if net else None,
            "false_breakout_gross_rate":sum(x<=0 for x in gross)/len(gross) if gross else None,
            "mfe_mean_bps":statistics.mean(r["mfe_bps"] for r in valid) if valid else None,
            "mae_mean_bps":statistics.mean(r["mae_bps"] for r in valid) if valid else None,
            "net_p10_bps":q(.1),"net_median_bps":q(.5),"net_p90_bps":q(.9),
            "top_1pct_positive_share":sum(positive[:max(1,math.ceil(.01*len(positive)))])/sum(positive) if positive else None,
            "top_5pct_positive_share":sum(positive[:max(1,math.ceil(.05*len(positive)))])/sum(positive) if positive else None}


def difference_ci(left,right,days,reps=1000,seed=2301):
    """Common calendar-day resampling; each leg follows its own observed day."""
    if not left or not right or len(days)<2:return None
    blocks={d:[0.0,0,0.0,0] for d in days}
    for r in left:
        x=blocks[r["signal_day"]];x[0]+=r["net_bps"];x[1]+=1
    for r in right:
        x=blocks[r["signal_day"]];x[2]+=r["net_bps"];x[3]+=1
    packed=list(blocks.values());rng=random.Random(seed);values=[]
    for _ in range(reps):
        sample=rng.choices(packed,k=len(days))
        a=sum(x[0] for x in sample);na=sum(x[1] for x in sample)
        b=sum(x[2] for x in sample);nb=sum(x[3] for x in sample)
        if na and nb:values.append(a/na-b/nb)
    if not values:return None
    values.sort()
    return [values[int(.025*(len(values)-1))],values[int(.975*(len(values)-1))]]


def comparisons(rows,days):
    a={r["event_id"]:r for r in rows if r["group"]=="A" and r["status"]=="priced"}
    c={r["event_id"]:r for r in rows if r["group"]=="C" and r["status"]=="priced"}
    paired=[(a[k],c[k]) for k in a.keys()&c.keys()]
    b=[r for r in a.values() if r["rvol_pass"]]
    low=[r for r in a.values() if not r["rvol_pass"]]
    out={}
    for label,pairs in (("A_minus_C",paired),("B_minus_C",[(x,y) for x,y in paired if x["rvol_pass"]])):
        left=[x for x,_ in pairs];right=[y for _,y in pairs]
        out[label]={"pairs":len(pairs),"event_days":len({x["signal_day"] for x in left}),
                    "control_days":len({x["signal_day"] for x in right}),
                    "mean_net_difference_bps":statistics.mean(x["net_bps"]-y["net_bps"] for x,y in pairs) if pairs else None,
                    "ci95_common_day_block_bps":difference_ci(left,right,days,
                        5000 if rows and rows[0]["horizon_min"]==30 and rows[0]["cost_bps"]==13 and rows[0]["latency_ms"]==1000 else 1000)}
    out["B_minus_A_without_B"]={"B_count":len(b),"A_without_B_count":len(low),
        "mean_net_difference_bps":statistics.mean(x["net_bps"] for x in b)-statistics.mean(x["net_bps"] for x in low)
            if b and low else None,
        "ci95_common_day_block_bps":difference_ci(b,low,days,
            5000 if rows and rows[0]["horizon_min"]==30 and rows[0]["cost_bps"]==13 and rows[0]["latency_ms"]==1000 else 1000)}
    return out


def write_csv(path,rows):
    if not rows:return
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=sorted({k for r in rows for k in r}))
        writer.writeheader();writer.writerows(rows)


def run(root,out,days):
    started=time.perf_counter();cpu=time.process_time()
    all_rows=[];all_pairs=[];diagnostics={}
    for symbol in SYMBOLS:
        tape,candles=build_tape_and_candles(volume_partitions(root,symbol,days))
        events,controls,excluded=detect(candles,symbol)
        bounds=training_range_bounds(controls,events)
        pairs=match_controls(events,controls,bounds)
        diagnostics[symbol]={"candles":len(candles),"events":len(events),"controls_available":len(controls),
                             "unmatched":sum(c is None for _,c in pairs),"excluded":excluded,
                             "valid_candle_days":len({dt.datetime.fromtimestamp(c["open_ms"]/1000,dt.timezone.utc).date().isoformat()
                                                      for c in candles if c["valid"]}),
                             "training_volatility_bounds_bps":bounds}
        for event,control in pairs:
            event_id=f"{symbol}-{event['signal_ms']}"
            all_pairs.append({"event_id":event_id,"symbol":symbol,"event_day":event["signal_day"],
                              "event_ms":event["signal_ms"],"control_day":control["signal_day"] if control else None,
                              "control_ms":control["signal_ms"] if control else None})
            for label,item in (("A",event),("C",control)):
                if item is None:continue
                for h in HORIZONS:
                    for latency in LATENCIES:
                        base=evaluate(tape,item,h,latency,0)
                        for cost in COSTS:
                            row={**base,"event_id":event_id,"group":label,"cost_bps":cost,
                                 "rvol_pass":event["rvol"]>=1.5,"event_day":event["signal_day"],
                                 "control_day":control["signal_day"] if control else None}
                            if row["status"]=="priced":
                                row["net_bps"]=row["gross_bps"]-cost
                                row["net_nonpositive"]=row["net_bps"]<=0
                            all_rows.append(row)
        print(f"processed {symbol}: {len(events)} events, {len(candles)} candles",flush=True)
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/"event_ledger.csv",all_rows)
    write_csv(out/"match_ledger.csv",all_pairs)
    # Group A, its B subset, A-minus-B and C matched to either A or B.
    summary=[];compare=[]
    for phase in ("Training","Development","All exploratory"):
        phase_rows=[r for r in all_rows if phase=="All exploratory" or
                    (r["event_day"]<TRAIN_END)==(phase=="Training")]
        phase_days=sorted({r["event_day"] for r in phase_rows}|
                          {r["signal_day"] for r in phase_rows})
        for symbol in (*SYMBOLS,"ALL"):
            scope=[r for r in phase_rows if symbol=="ALL" or r["symbol"]==symbol]
            for side in (-1,1,0):
                directed=[r for r in scope if side==0 or r["side"]==side]
                for h in HORIZONS:
                    for latency in LATENCIES:
                        for cost in COSTS:
                            base=[r for r in directed if r["horizon_min"]==h and r["latency_ms"]==latency and r["cost_bps"]==cost]
                            for group in ("A","B","A_without_B","C_A","C_B"):
                                subset=[r for r in base if (r["group"]=="A" and (group=="A" or group=="B" and r["rvol_pass"] or group=="A_without_B" and not r["rvol_pass"])) or
                                        (r["group"]=="C" and (group=="C_A" or group=="C_B" and r["rvol_pass"]))]
                                s=summarize_group(subset,phase_days)
                                summary.append({"phase":phase,"symbol":symbol,"side":"ALL" if side==0 else "LONG" if side==1 else "SHORT",
                                                "horizon_min":h,"latency_ms":latency,"cost_bps":cost,"group":group,**s})
                            compare.append({"phase":phase,"symbol":symbol,"side":"ALL" if side==0 else "LONG" if side==1 else "SHORT",
                                            "horizon_min":h,"latency_ms":latency,"cost_bps":cost,
                                            **comparisons(base,phase_days)})
    result={"config":{"symbols":SYMBOLS,"days":days,"bar_ms":BAR,"breakout_lookback":12,"rvol_lookback":24,
                      "rvol_threshold":1.5,"horizons_min":HORIZONS,"costs_bps":COSTS,"latencies_ms":LATENCIES,
                      "fill_wait_ms":FILL_WAIT_MS,"max_tape_gap_ms":MAX_TAPE_GAP_MS,
                      "bootstrap_reps_primary":5000,"bootstrap_reps_secondary":1000,
                      "overlap_rule":"next signal strictly after prior signal + 60 min"},
            "diagnostics":diagnostics,"summary":summary,"comparisons":compare,
            "wall_seconds":time.perf_counter()-started,
            "cpu_seconds":time.process_time()-cpu,"peak_rss_bytes":_peak_rss_bytes()}
    (out/"summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("data/phase2_2"))
    p.add_argument("--out",type=Path,default=Path("results/ctf_phase1"))
    a=p.parse_args()
    first=dt.date(2026,10,1)
    days=[(first+dt.timedelta(days=i)).isoformat() for i in range(35)]
    result=run(a.root,a.out,days)
    print(json.dumps({"wall_seconds":result["wall_seconds"],"cpu_seconds":result["cpu_seconds"],
                      "diagnostics":result["diagnostics"]},indent=2))


if __name__=="__main__":main()
