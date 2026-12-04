"""Finite-cash, no-leverage feasibility audit of locked V2 trade-price ledgers.

This audits a hypothetical position quantity; it does not turn aggTrade prices
into executable market-order fills. Quantity is fixed at each entry signal from
information available at that signal, with a fixed 1% notional buffer for this diagnostic.
"""
from __future__ import annotations

from bisect import bisect_left
import csv
import hashlib
import json
import math
from pathlib import Path
import time

from .art_targeted import load_window

COST_BPS=13
MIN_NOTIONAL_BUFFER_BPS=100
CAPITAL_SCENARIOS=(100.0,1000.0,1_000_000.0)
LEDGERS={
    "AIAUSDT":"aiausdt_v2_d100_e200_strict_ledger.csv",
    "FIGHTUSDT":"fightusdt_v2_d100_e200_next_trade_ledger.csv",
}


def quantity_at_signal(signal_price,step,min_qty,min_notional,buffer_bps=MIN_NOTIONAL_BUFFER_BPS):
    """No fill price, future tape extreme or ex-post PnL enters sizing."""
    if min(signal_price,step,min_qty,min_notional)<=0 or buffer_bps<0:
        raise ValueError("Invalid quantity rule")
    target=min_notional*(1+buffer_bps/10_000)
    units=max(math.ceil((target/signal_price-1e-12)/step),math.ceil((min_qty-1e-12)/step))
    return round(units*step,12)


def matched_index(times,prices,stamp,price,after):
    index=bisect_left(times,stamp,lo=after)
    while index<len(times) and times[index]==stamp:
        if math.isclose(prices[index],price,rel_tol=0,abs_tol=1e-12):return index
        index+=1
    raise ValueError(f"Fill event not found in source tape: {stamp} {price}")


def audit_ledger(times,prices,ledger,step,min_qty,min_notional,initial_capital,
                 cost_bps=COST_BPS,buffer_bps=MIN_NOTIONAL_BUFFER_BPS):
    """Mark every trade event while exposed; stop at first order/cash failure."""
    if initial_capital<=0:raise ValueError("initial capital must be positive")
    realized=0.0;peak=initial_capital;max_dd=0.0;min_equity=initial_capital
    prior_exit=0;completed=0;max_required=0.0;rows=[]
    for number,trade in enumerate(ledger,1):
        entry=float(trade["entry"]);exit_price=float(trade["exit"])
        entry_t=int(trade["entry_ms"]);exit_t=int(trade["exit_ms"])
        signal=float(trade["entry_signal_price"]);side=int(trade["side"])
        qty=quantity_at_signal(signal,step,min_qty,min_notional,buffer_bps)
        entry_i=matched_index(times,prices,entry_t,entry,prior_exit)
        exit_i=matched_index(times,prices,exit_t,exit_price,entry_i)
        row={"trade_number":number,"entry_ms":entry_t,"entry_price":entry,
             "signal_price":signal,"side":side,"quantity":qty,
             "entry_notional":qty*entry,"exit_ms":exit_t,"exit_price":exit_price}
        if qty*entry+1e-12<min_notional:
            # MARKET MIN_NOTIONAL uses mark price on Binance, which this tape
            # does not contain. Stop as unverifiable, not an exchange reject.
            row["status"]="trade_price_notional_below_min_proxy";rows.append(row);break
        entry_fee=qty*entry*cost_bps/20_000
        if initial_capital+realized-entry_fee+1e-12<qty*entry:
            row["status"]="insufficient_entry_cash";rows.append(row);break
        stopped=False
        for i in range(entry_i,exit_i+1):
            p=float(prices[i]);t=int(times[i])
            open_net=qty*side*(p-entry)-entry_fee-qty*p*cost_bps/20_000
            equity=initial_capital+realized+open_net
            required_cash=qty*p-realized-open_net
            max_required=max(max_required,required_cash)
            min_equity=min(min_equity,equity)
            peak=max(peak,equity);max_dd=max(max_dd,peak-equity)
            if equity<=0 or equity+1e-12<qty*p:
                row.update({"status":"insufficient_mark_to_market_equity",
                            "stop_ms":t,"stop_price":p,"equity_at_stop":equity,
                            "required_position_notional":qty*p,
                            "realized_net_at_stop":realized+open_net})
                rows.append(row);stopped=True;break
        if stopped:break
        realized+=qty*(side*(exit_price-entry)-(entry+exit_price)*cost_bps/20_000)
        completed+=1;prior_exit=exit_i
        row.update({"status":"completed","realized_equity":initial_capital+realized})
        rows.append(row)
    status="complete" if completed==len(ledger) else rows[-1]["status"]
    return {"status":status,"initial_capital":initial_capital,
            "completed_trades":completed,"total_ledger_trades":len(ledger),
            "end_equity_if_complete":initial_capital+realized if status=="complete" else None,
            "realized_net_before_stop":realized,"min_mark_to_market_equity":min_equity,
            "max_drawdown_cash":max_dd,"max_required_cash_observed_before_stop":max_required,
            "stop_detail":rows[-1] if status!="complete" else None,
            "trade_audit":rows}


def main(root=Path("data/art_phase1_live"),out=Path("results/art_phase1_3"),symbols=None):
    out.mkdir(parents=True,exist_ok=True)
    universe=json.loads((root/"universe_current.json").read_text(encoding="utf-8"))
    by={x["symbol"]:x for x in universe["symbols"]}
    selected={s:(Path("results/art_phase1_2")/name,
                 "strict" if s=="AIAUSDT" else "delayed_next_trade_only")
              for s,name in LEDGERS.items()}
    for label in ("strict","delayed"):
        candidate=out/("evaausdt_"+label+"_ledger.csv")
        if candidate.exists():
            selected["EVAAUSDT"]=(candidate,label if label=="strict" else "delayed_next_trade_only")
            if label=="strict":break
    if symbols is not None and set(symbols)-set(selected):
        raise FileNotFoundError(f"No complete ledger for {sorted(set(symbols)-set(selected))}")
    for symbol,(ledger_path,execution_proxy) in selected.items():
        if symbols is not None and symbol not in symbols:continue
        if not ledger_path.exists():raise FileNotFoundError(ledger_path)
        with ledger_path.open(newline="",encoding="utf-8") as stream:
            ledger=list(csv.DictReader(stream))
        filters=by[symbol]["filters"]
        lot=next(f for f in filters if f["filterType"]=="MARKET_LOT_SIZE")
        minimum=float(next(f["notional"] for f in filters if f["filterType"]=="MIN_NOTIONAL"))
        step,min_qty=float(lot["stepSize"]),float(lot["minQty"])
        tick=float(next(f["tickSize"] for f in filters if f["filterType"]=="PRICE_FILTER"))
        t0=time.perf_counter();times,prices,coverage=load_window(root/symbol,symbol,tick)
        scenarios=[audit_ledger(times,prices,ledger,step,min_qty,minimum,c)
                   for c in CAPITAL_SCENARIOS]
        source=hashlib.sha256(Path(__file__).read_bytes()+ledger_path.read_bytes()+
                              (root/symbol/"manifest.jsonl").read_bytes()).hexdigest()
        (out/(symbol.lower()+"_capital.json")).write_text(json.dumps({
            "symbol":symbol,"strategy":"V2 D100 E200 cost13 latency1000",
            "execution_proxy":execution_proxy,
            "source_fingerprint":source,"market_step":step,"market_min_qty":min_qty,
            "min_notional_current":minimum,"quantity_buffer_bps":MIN_NOTIONAL_BUFFER_BPS,
            "coverage_rows":coverage["rows_in_window"],"scenarios":scenarios,
            "processing_seconds":time.perf_counter()-t0},indent=2),encoding="utf-8")
        print(symbol,[(x["initial_capital"],x["status"],x["completed_trades"]) for x in scenarios],flush=True)


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--symbols",nargs="+",choices=("AIAUSDT","EVAAUSDT","FIGHTUSDT"))
    a=p.parse_args()
    main(symbols=a.symbols)
