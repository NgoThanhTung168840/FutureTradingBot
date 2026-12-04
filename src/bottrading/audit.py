"""Audit manifest completeness and adjacent daily archive boundaries."""
import argparse
import csv
import json
from pathlib import Path


def audit(root):
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    manifest = root / "manifest.jsonl"
    latest = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                latest[(row["symbol"], row["date"], row["kind"])] = row
    from bottrading.collect import days
    dates = list(days(plan["start"], plan["end"]))
    output = []
    for symbol in plan["selected"]:
        previous = None
        for day in dates:
            row = latest.get((symbol, day, plan["kind"]))
            status = row["status"] if row else "not_attempted"
            quality = row.get("quality", {}) if row else {}
            issues = []
            if status != "ok":
                issues.append(status)
            if status == "ok":
                for name in ("duplicate_ids", "missing_trade_ids", "nonmonotone_ids",
                             "nonmonotone_timestamps"):
                    if quality.get(name, 0):
                        issues.append(f"{name}={quality[name]}")
                if previous and previous["status"] == "ok":
                    prev_quality = previous.get("quality", {})
                    first = quality.get("first_event_id")
                    last = prev_quality.get("last_event_id")
                    if first is not None and last is not None:
                        if first <= last:
                            issues.append("cross_day_duplicate_or_nonmonotone_id")
                        elif first > last + 1 and plan["kind"] == "trades":
                            issues.append(f"cross_day_missing_trade_ids={first-last-1}")
                    if (quality.get("first_timestamp_raw") is not None and
                            prev_quality.get("last_timestamp_raw") is not None and
                            quality.get("timestamp_units") == prev_quality.get("timestamp_units") and
                            quality["first_timestamp_raw"] < prev_quality["last_timestamp_raw"]):
                        issues.append("cross_day_timestamp_backwards")
            output.append({"symbol": symbol, "date": day, "status": status,
                           "rows": quality.get("rows"), "issues": issues})
            previous = row
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data"))
    a = p.parse_args()
    rows = audit(a.root)
    (a.root / "audit.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    with (a.root / "audit.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["symbol", "date", "status", "rows", "issues"])
        for row in rows:
            writer.writerow([row["symbol"], row["date"], row["status"], row["rows"],
                             ";".join(row["issues"])])
    bad = sum(bool(row["issues"]) for row in rows)
    print(json.dumps({"days": len(rows), "days_with_issues": bad,
                      "audit": str(a.root / "audit.json")}, indent=2))
    if bad:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
