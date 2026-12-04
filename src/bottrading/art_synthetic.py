"""Deterministic ART path fixtures, shared between all versions."""
from __future__ import annotations

from array import array
import json
from pathlib import Path

from .art import RATIOS, replay


SCENARIOS = {
    "uptrend": [100, 101, 102, 103, 104, 105, 106],
    "downtrend": [100, 99, 98, 97, 96, 95, 94],
    "wide_sideway": [100, 102, 98, 102, 98, 102, 100],
    "narrow_sideway": [100, 100.2, 99.8, 100.1, 99.9, 100],
    "pullback_trend": [100, 102, 104, 102, 105, 103, 107, 105, 110],
    "whipsaw": [100, 101, 100, 99, 100, 101, 100, 99],
    "spike_gap": [100, 101, 105, 90, 92, 100],
    "regime_change": [100, 100.1, 99.9, 101, 103, 100, 97, 100, 96],
}


def main():
    rows=[]
    for name, values in SCENARIOS.items():
        times=array("q", range(len(values)))
        prices=array("d", values)
        for label, ratio in RATIOS:
            summary,trades=replay(times,prices,"V2" if label.startswith("V2") else label,
                                  100,ratio,0,0)
            summary.pop("daily_marks")
            rows.append({"scenario":name,"version":label,"summary":summary,"trades":trades})
    target=Path("results/art_phase1/synthetic_scenarios.json")
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(rows,indent=2),encoding="utf-8")


if __name__=="__main__": main()
