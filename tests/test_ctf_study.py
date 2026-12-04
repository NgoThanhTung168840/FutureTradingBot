import csv
import gzip
import datetime as dt
from array import array

from bottrading import ctf_study as c


def candle(i, price=100, volume=10, valid=True, origin=0):
    return {"open_ms":origin+i*c.BAR,"valid":valid,"open":price,"high":price,
            "low":price,"close":price,"volume":volume,"quote_volume":price*volume,
            "trades":1,"first_ms":origin+i*c.BAR,"last_ms":origin+(i+1)*c.BAR-1,
            "max_gap_ms":0}


def test_volume_reader_and_ohlcv_preserve_source_order(tmp_path):
    path=tmp_path/"x.csv.gz"
    fields=["timestamp_ms","price","quantity","quote_quantity","sequence"]
    with gzip.open(path,"wt",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        writer.writerows([
            dict(timestamp_ms=0,price=100,quantity=2,quote_quantity=200,sequence=0),
            dict(timestamp_ms=0,price=101,quantity=3,quote_quantity=303,sequence=1),
            dict(timestamp_ms=299999,price=99,quantity=1,quote_quantity=99,sequence=2)])
    tape,bars=c.build_tape_and_candles(c.read_volume_partition(path))
    assert list(tape[1])==[100,101,99]
    assert (bars[0]["open"],bars[0]["high"],bars[0]["low"],bars[0]["close"])==(100,101,99,99)
    assert bars[0]["volume"]==6 and bars[0]["quote_volume"]==602


def test_long_short_rvol_and_current_candle_excluded_from_breakout_threshold():
    bars=[candle(i) for i in range(26)]
    bars[24].update(high=200,close=101,volume=15)
    bars[25].update(low=1,close=99,volume=20)
    long,_=c.signal_at(bars,24)
    short,_=c.signal_at(bars,25)
    assert long["side"]==1 and long["high_threshold"]==100 and long["rvol"]==1.5
    assert short["side"]==-1 and short["low_threshold"]==100
    # The current high=200 must not disqualify the close=101 breakout.


def test_signal_timestamp_is_after_closed_candle_and_repeats_are_suppressed():
    bars=[candle(i) for i in range(40)]
    bars[24].update(high=101,close=101)
    bars[25].update(high=102,close=102)
    events,_,excluded=c.detect(bars,"X")
    assert events[0]["signal_ms"]==25*c.BAR
    assert excluded["suppressed_repeat_overlap"]>=1
    assert all(e["signal_ms"]>events[0]["signal_ms"]+60*60_000 for e in events[1:])


def test_latency_forward_return_cost_and_excursions():
    t0=int(dt.datetime(2026,10,22,tzinfo=dt.timezone.utc).timestamp()*1000)
    event={"signal_ms":t0,"signal_day":"2026-10-22","symbol":"X",
           "side":1,"rvol":2,"prior_range_bps":100}
    times=array("q",[t0,t0+1000,t0+1200,t0+60_000,t0+120_000,
                     t0+180_000,t0+240_000,t0+300_000,t0+5*60_000+1000])
    prices=array("d",[100,101,103,103,103,103,103,103,102])
    zero=c.evaluate((times,prices),event,5,0,13)
    delayed=c.evaluate((times,prices),event,5,1000,13)
    assert zero["entry_price"]==100 and delayed["entry_price"]==101
    assert round(delayed["gross_bps"],8)==round(10000/101,8)
    assert round(delayed["net_bps"],8)==round(10000/101-13,8)
    assert round(delayed["mfe_bps"],8)==round(20000/101,8)
    assert delayed["mae_bps"]==0


def test_missing_candle_warmup_and_fill_timeout():
    bars=[candle(i) for i in range(25)]
    assert c.signal_at(bars,23)[1]=="warmup"
    bars[10]["valid"]=False
    assert c.signal_at(bars,24)[1]=="incomplete_candle"
    event={"signal_ms":1_780_000_000_000,"signal_day":"2026-10-22",
           "symbol":"X","side":-1,"rvol":1,"prior_range_bps":50}
    tape=(array("q",[event["signal_ms"]+11000]),array("d",[100]))
    assert c.evaluate(tape,event,5,0,13)["reason"]=="entry_fill_timeout"


def test_midnight_warmup_uses_previous_day_candles():
    origin=1_780_000_000_000//c.BAR*c.BAR
    bars=[candle(i,origin=origin) for i in range(25)]
    bars[24].update(high=101,close=101)
    assert c.signal_at(bars,24)[0]["side"]==1


def test_matching_uses_past_features_and_can_match_other_day():
    event={"symbol":"X","signal_ms":100000000,"signal_day":"2026-10-22",
           "hour_utc":3,"prior_range_bps":50,"side":1,"rvol":2}
    control={"symbol":"X","signal_ms":200000000,"signal_day":"2026-10-23",
             "hour_utc":3,"prior_range_bps":50,"side":0,"rvol":1}
    pairs=c.match_controls([event],[control],(40,60))
    assert pairs[0][1]["signal_ms"]==control["signal_ms"]
    assert pairs[0][1]["side"]==1
    assert c.match_controls([event],[],(40,60))[0][1] is None


def test_day_block_ci_and_cross_day_control():
    left=[{"signal_day":"2026-10-22","net_bps":10},
          {"signal_day":"2026-10-23","net_bps":20}]
    right=[{"signal_day":"2026-10-23","net_bps":0},
           {"signal_day":"2026-10-22","net_bps":0}]
    ci=c.difference_ci(left,right,["2026-10-22","2026-10-23"],100,1)
    assert ci[0]<=10 and ci[1]>=20


def test_split_boundary_does_not_look_into_next_phase():
    t0=int(dt.datetime(2026,10,21,23,55,tzinfo=dt.timezone.utc).timestamp()*1000)
    event={"signal_ms":t0,"signal_day":"2026-10-21","symbol":"X",
           "side":1,"rvol":2,"prior_range_bps":50}
    tape=(array("q",[t0,t0+60*60_000]),array("d",[100,110]))
    assert c.evaluate(tape,event,60,0,13)["reason"]=="split_boundary"


def test_short_forward_return_and_mfe_mae():
    t0=int(dt.datetime(2026,10,22,tzinfo=dt.timezone.utc).timestamp()*1000)
    event={"signal_ms":t0,"signal_day":"2026-10-22","symbol":"X",
           "side":-1,"rvol":1,"prior_range_bps":50}
    times=array("q",[t0+i*60_000 for i in range(6)])
    prices=array("d",[100,99,98,101,98,97])
    result=c.evaluate((times,prices),event,5,0,10)
    assert result["gross_bps"]==300
    assert result["net_bps"]==290
    assert result["mfe_bps"]==300 and result["mae_bps"]==100


def test_forward_gap_is_unpriced_instead_of_zero_return():
    t0=int(dt.datetime(2026,10,22,tzinfo=dt.timezone.utc).timestamp()*1000)
    event={"signal_ms":t0,"signal_day":"2026-10-22","symbol":"X",
           "side":1,"rvol":1,"prior_range_bps":50}
    tape=(array("q",[t0,t0+5*60_000]),array("d",[100,110]))
    result=c.evaluate(tape,event,5,0,13)
    assert result["status"]=="unpriced" and result["reason"]=="forward_trade_gap"
    assert "net_bps" not in result


def test_day_block_matched_difference_uses_control_own_day():
    days=["2026-10-22","2026-10-23"]
    left=[{"signal_day":days[0],"net_bps":10},{"signal_day":days[1],"net_bps":20}]
    right=[{"signal_day":days[1],"net_bps":0},{"signal_day":days[0],"net_bps":0}]
    result=c.difference_ci(left,right,days,200,7)
    assert result[0]<=10 and result[1]>=20


def test_summary_keeps_unpriced_in_denominator_but_not_expectancy():
    rows=[{"status":"priced","signal_day":"2026-10-22","gross_bps":20,
           "net_bps":7,"mfe_bps":30,"mae_bps":5,"horizon_min":30,
           "cost_bps":13,"latency_ms":1000},
          {"status":"unpriced","reason":"exit_fill_timeout","signal_day":"2026-10-23",
           "horizon_min":30,"cost_bps":13,"latency_ms":1000}]
    result=c.summarize_group(rows,["2026-10-22","2026-10-23"])
    assert result["events"]==2 and result["priced"]==1 and result["unpriced"]==1
    assert result["net_expectancy_bps"]==7
    assert result["unpriced_reasons"]=={"exit_fill_timeout":1}
