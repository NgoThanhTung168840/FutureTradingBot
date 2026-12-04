"""Locked EVAA V2 D100/E200 replay once its official UTC 04 December archive exists."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from .art import replay
from .art_targeted import load_window,tick_sizes


def run(root=Path("data/art_phase1_live"),out=Path("results/art_phase1_3")):
    out.mkdir(parents=True,exist_ok=True)
    symbol="EVAAUSDT"
    tick=tick_sizes(root/"universe_current.json")[symbol]["tick_size"]
    try:times,prices,coverage=load_window(root/symbol,symbol,tick)
    except (FileNotFoundError,ValueError) as exc:
        result={"symbol":symbol,"status":"blocked_coverage","reason":str(exc),
                "window_utc":["2026-11-28T17:00:00Z","2026-12-04T17:00:00Z"],
                "strict":None,"delayed":None}
        (out/"evaausdt_v2_locked.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        return result
    paths=[Path(__file__),Path(__file__).with_name("art.py"),root/symbol/"manifest.jsonl"]
    fingerprint=hashlib.sha256(b"".join(p.read_bytes() for p in paths)).hexdigest()
    result={"symbol":symbol,"status":"coverage_verified","fingerprint":fingerprint,
            "window_utc":["2026-11-28T17:00:00Z","2026-12-04T17:00:00Z"],
            "coverage":coverage,"strict":None,"delayed":None}
    for policy,label in (("strict","strict"),("next_trade","delayed")):
        diag={}
        try:
            summary,ledger=replay(times,prices,"V2",100,2,13,1000,
                                  fill_policy=policy,diagnostics=diag)
            result[label]={"status":"complete","summary":summary,
                           "fills_exceed_10s":sum(x["exceeded_strict_timeout"] for x in diag["fills"]),
                           "terminal_pending":diag.get("terminal_pending")}
            if ledger:
                with (out/("evaausdt_"+label+"_ledger.csv")).open("w",newline="",encoding="utf-8") as stream:
                    writer=csv.DictWriter(stream,fieldnames=list(ledger[0]));writer.writeheader();writer.writerows(ledger)
        except ValueError as exc:
            result[label]={"status":"invalid_timeout","reason":str(exc),
                           "first_timeout":diag.get("timeouts",[None])[0]}
    (out/"evaausdt_v2_locked.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result


if __name__=="__main__":print(json.dumps(run(),indent=2))
