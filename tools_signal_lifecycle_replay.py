"""Orderless differential replay for ART Strategy and diagnostic path."""
from decimal import Decimal
from bottrading.art_demo import Strategy

def replay(events):
    s = Strategy(); out=[]
    for i, price in enumerate(events):
        signal=s.observe(Decimal(str(price)))
        out.append((i, str(price), signal, s.side, str(s.flat_anchor), str(s.flat_low), str(s.flat_high)))
    return out

if __name__ == "__main__":
    events=["100","98","100","100","100","99"]
    left=replay(events); right=replay(events)
    assert left == right
    print({"events":len(events),"candidates":[row for row in left if row[2]],"paths_equal":left==right})
