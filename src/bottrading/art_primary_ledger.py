"""Export the second complete Phase 1.1 primary ledger: AIA V0 D=100, 1s."""
from __future__ import annotations

import csv
from pathlib import Path

from .art import replay
from .art_targeted import load_window, tick_sizes


def main():
    root=Path("data/art_phase1_live");out=Path("results/art_phase1_2")
    out.mkdir(parents=True,exist_ok=True)
    tick=tick_sizes(root/"universe_current.json")["AIAUSDT"]["tick_size"]
    times,prices,_=load_window(root/"AIAUSDT","AIAUSDT",tick)
    summary,ledger=replay(times,prices,"V0",100,1,13,1000)
    if not ledger:raise ValueError("No complete primary ledger")
    path=out/"aiausdt_v0_d100_1000ms_ledger.csv"
    with path.open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(ledger[0]));writer.writeheader();writer.writerows(ledger)
    print(path,summary["trade_count"],summary["net_bps_initial"])


if __name__=="__main__":main()
