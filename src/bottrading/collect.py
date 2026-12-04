"""Download, verify and stream-normalize official Binance USD-M daily archives.

Read-only public endpoints. Standard library; optional pyarrow for Parquet.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import logging
import math
import os
import random
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

DATA_BASE = "https://data.binance.vision"
API_BASE = "https://fapi.binance.com"
LOG = logging.getLogger("bottrading.collect")
PILOT = Path("config/pilot_symbols.json")


def http_bytes(url, attempts=4, timeout=30):
    for n in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise
            if exc.code not in (408, 429, 500, 502, 503, 504) or n == attempts - 1:
                raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if n == attempts - 1:
                raise
        delay = min(20, 0.6 * 2 ** n) + random.random() * 0.2
        LOG.warning("retry %s in %.1fs", url, delay)
        time.sleep(delay)
    raise AssertionError("unreachable")


def fetch_universe(api_base=API_BASE):
    data = json.loads(http_bytes(api_base.rstrip("/") + "/fapi/v1/exchangeInfo"))
    rows = []
    for s in data["symbols"]:
        if (s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT"
                and s.get("status") == "TRADING"):
            rows.append({"symbol": s["symbol"], "onboardDate": s.get("onboardDate"),
                         "status": s["status"], "contractType": s["contractType"],
                         "quoteAsset": s["quoteAsset"], "filters": s.get("filters", [])})
    return sorted(rows, key=lambda x: x["symbol"])


def days(start, end):
    first, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if first > last:
        raise ValueError("start must be <= end")
    while first <= last:
        yield first.isoformat()
        first += dt.timedelta(days=1)


def archive_url(symbol, date, kind="trades", base=DATA_BASE):
    return f"{base.rstrip('/')}/data/futures/um/daily/{kind}/{symbol}/{symbol}-{kind}-{date}.zip"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def checksum_digest(content, filename):
    text = content.decode("utf-8-sig").strip()
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line.strip())
        if match and Path(match.group(2)).name == filename:
            return match.group(1).lower()
    raise ValueError(f"No SHA-256 for {filename} in CHECKSUM")


def download_resumable(url, target, attempts=4):
    part = target.with_suffix(target.suffix + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    for n in range(attempts):
        existing = part.stat().st_size if part.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={existing}-"} if existing else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                status = response.status
                cr = response.headers.get("Content-Range", "")
                if existing and not (status == 206 and cr.startswith(f"bytes {existing}-")):
                    # Server ignored/changed Range: restart safely, never append wrong bytes.
                    existing = 0
                mode = "ab" if existing else "wb"
                with part.open(mode) as f:
                    while chunk := response.read(1024 * 1024):
                        f.write(chunk)
            part.replace(target)
            return target
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise
            if exc.code == 416:
                part.unlink(missing_ok=True)
            elif exc.code not in (408, 429, 500, 502, 503, 504) or n == attempts - 1:
                raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if n == attempts - 1:
                raise
        delay = min(20, 0.6 * 2 ** n) + random.random() * 0.2
        LOG.warning("retry download %s in %.1fs; partial=%s", url, delay,
                    part.stat().st_size if part.exists() else 0)
        time.sleep(delay)
    raise AssertionError("unreachable")


def parse_timestamp(value):
    raw = int(value)
    if raw >= 10**17:
        return raw, "ns", raw // 1_000_000
    if raw >= 10**14:
        return raw, "us", raw // 1_000
    return raw, "ms", raw


def normalized_records(zipped, kind, date):
    expected_day = dt.date.fromisoformat(date)
    with zipfile.ZipFile(zipped) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise ValueError("Archive must contain exactly one CSV")
        with archive.open(names[0]) as raw:
            rows = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
            first = True
            sequence = 0
            for row in rows:
                if not row:
                    continue
                if first and not row[0].strip().isdigit():
                    first = False
                    continue
                first = False
                if kind == "trades":
                    if len(row) < 6:
                        raise ValueError("Invalid trades row")
                    event_id, price, qty, quote_qty, stamp, maker = row[:6]
                    first_id = last_id = int(event_id)
                else:
                    if len(row) < 7:
                        raise ValueError("Invalid aggTrades row")
                    event_id, price, qty, first_id, last_id, stamp, maker = row[:7]
                    quote_qty = str(float(price) * float(qty))
                    first_id, last_id = int(first_id), int(last_id)
                stamp_raw, unit, stamp_ms = parse_timestamp(stamp)
                record_day = dt.datetime.fromtimestamp(stamp_ms / 1000, dt.timezone.utc).date()
                if record_day != expected_day:
                    raise ValueError(f"Timestamp outside archive date: {record_day} vs {date}")
                px, amount = float(price), float(qty)
                if not (math.isfinite(px) and math.isfinite(amount) and px > 0 and amount > 0):
                    raise ValueError("Non-positive price/quantity")
                quote_amount = float(quote_qty)
                if not (math.isfinite(quote_amount) and quote_amount > 0) or maker.strip().lower() not in ("true", "false"):
                    raise ValueError("Invalid quote quantity or maker flag")
                yield {"sequence": sequence, "event_id": int(event_id),
                       "first_trade_id": first_id, "last_trade_id": last_id,
                       "timestamp_raw": stamp_raw, "timestamp_unit": unit,
                       "timestamp_ms": stamp_ms, "price": px, "quantity": amount,
                       "quote_quantity": quote_amount,
                       "is_buyer_maker": maker.strip().lower() == "true"}
                sequence += 1


FIELDS = ["sequence", "event_id", "first_trade_id", "last_trade_id",
          "timestamp_raw", "timestamp_unit", "timestamp_ms", "price", "quantity",
          "quote_quantity", "is_buyer_maker"]


def normalize(zipped, output, kind, date, fmt="csv.gz"):
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".part")
    stats = {"rows": 0, "duplicate_ids": 0, "missing_trade_ids": 0,
             "nonmonotone_ids": 0, "nonmonotone_timestamps": 0,
             "first_timestamp_raw": None, "last_timestamp_raw": None,
             "first_event_id": None, "last_event_id": None, "timestamp_units": []}
    units = set()
    prev_id = prev_last = prev_ts = None
    if fmt == "parquet":
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError as exc:
            raise RuntimeError("Parquet requested: install pyarrow, or use csv.gz") from exc
        writer = None
        batch = []
    else:
        stream = gzip.open(temp, "wt", encoding="utf-8", newline="")
        csv_writer = csv.DictWriter(stream, fieldnames=FIELDS)
        csv_writer.writeheader()
    try:
        for r in normalized_records(zipped, kind, date):
            eid, first_id, last_id, ts = (r["event_id"], r["first_trade_id"],
                                          r["last_trade_id"], r["timestamp_raw"])
            if prev_id is not None:
                if eid == prev_id or first_id <= prev_last:
                    stats["duplicate_ids"] += 1
                if eid < prev_id:
                    stats["nonmonotone_ids"] += 1
                if first_id > prev_last + 1:
                    stats["missing_trade_ids"] += first_id - prev_last - 1
                if ts < prev_ts:
                    stats["nonmonotone_timestamps"] += 1
            if stats["first_event_id"] is None:
                stats["first_event_id"] = eid
                stats["first_timestamp_raw"] = ts
            stats["last_event_id"] = eid
            stats["last_timestamp_raw"] = ts
            stats["rows"] += 1
            units.add(r["timestamp_unit"])
            prev_id, prev_last, prev_ts = eid, last_id, ts
            if fmt == "parquet":
                batch.append(r)
                if len(batch) >= 100_000:
                    table = pa.Table.from_pylist(batch)
                    if writer is None:
                        writer = pq.ParquetWriter(temp, table.schema, compression="zstd")
                    writer.write_table(table)
                    batch.clear()
            else:
                csv_writer.writerow(r)
        if fmt == "parquet":
            if batch:
                table = pa.Table.from_pylist(batch)
                if writer is None:
                    writer = pq.ParquetWriter(temp, table.schema, compression="zstd")
                writer.write_table(table)
            if writer:
                writer.close()
            else:
                raise ValueError("Empty archive")
        else:
            stream.close()
        if stats["rows"] == 0:
            raise ValueError("Empty archive")
        stats["timestamp_units"] = sorted(units)
        temp.replace(output)
        return stats
    except Exception:
        if fmt == "parquet" and writer:
            writer.close()
        elif fmt != "parquet":
            stream.close()
        temp.unlink(missing_ok=True)
        raise


def process_one(symbol, date, kind, root, fmt, base, retries):
    url = archive_url(symbol, date, kind, base)
    folder = root / "raw" / kind / symbol
    zipped = folder / Path(url).name
    checksum = folder / (zipped.name + ".CHECKSUM")
    suffix = ".parquet" if fmt == "parquet" else ".csv.gz"
    normalized = root / "normalized" / kind / symbol / (date + suffix)
    quality_file = normalized.with_name(normalized.name + ".quality.json")
    result = {"symbol": symbol, "date": date, "kind": kind, "url": url,
              "raw": str(zipped), "normalized": str(normalized),
              "checked_at_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        checksum.parent.mkdir(parents=True, exist_ok=True)
        checksum.write_bytes(http_bytes(url + ".CHECKSUM", attempts=retries))
        digest = checksum_digest(checksum.read_bytes(), zipped.name)
        result["sha256_expected"] = digest
        if zipped.exists() and sha256_file(zipped) == digest:
            result["download"] = "verified_cached"
        else:
            if zipped.exists():
                zipped.unlink()
            download_resumable(url, zipped, attempts=retries)
            actual = sha256_file(zipped)
            if actual != digest:
                zipped.unlink(missing_ok=True)
                raise ValueError(f"SHA-256 mismatch: {actual} != {digest}")
            result["download"] = "downloaded"
        result["sha256_actual"] = digest
        try:
            cached_quality = json.loads(quality_file.read_text(encoding="utf-8")) if quality_file.exists() else {}
        except json.JSONDecodeError:
            cached_quality = {}
        if (normalized.exists() and normalized.stat().st_size > 0 and
                cached_quality.get("source_sha256") == digest):
            result["normalization"] = "cached"
            result["quality"] = cached_quality["quality"]
        else:
            result["quality"] = normalize(zipped, normalized, kind, date, fmt)
            quality_temp = quality_file.with_suffix(quality_file.suffix + ".part")
            quality_temp.write_text(json.dumps({"source_sha256": digest,
                                                "quality": result["quality"]}, indent=2), encoding="utf-8")
            quality_temp.replace(quality_file)
            result["normalization"] = "created"
        result["status"] = "ok"
    except urllib.error.HTTPError as exc:
        result.update(status="missing" if exc.code == 404 else "error", error=f"HTTP {exc.code}")
    except Exception as exc:
        result.update(status="error", error=f"{type(exc).__name__}: {exc}")
    LOG.info("%s %s %s %s", symbol, date, result["status"], result.get("download", ""))
    return result


def estimate(symbols, dates, kind, base, sample=3):
    sizes = []
    for symbol in symbols[:sample]:
        url = archive_url(symbol, dates[0], kind, base)
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=15) as response:
                length = response.headers.get("Content-Length")
                if length:
                    sizes.append(int(length))
        except Exception as exc:
            LOG.warning("size probe failed %s: %s", url, exc)
    return {"sample_bytes": sizes, "estimated_total_zip_bytes":
            round(sum(sizes) / len(sizes) * len(symbols) * len(dates)) if sizes else None,
            "warning": "Sample-based compressed-size estimate; symbol/day size can vary greatly."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["universe", "plan", "download"])
    p.add_argument("--start", help="First UTC date YYYY-MM-DD")
    p.add_argument("--end", help="Last UTC date YYYY-MM-DD, inclusive")
    p.add_argument("--symbols", nargs="*", help="Explicit symbol list; default pilot file")
    p.add_argument("--pilot", default=str(PILOT))
    p.add_argument("--kind", choices=["trades", "aggTrades"], default="trades")
    p.add_argument("--root", type=Path, default=Path("data"))
    p.add_argument("--format", choices=["csv.gz", "parquet"], default="csv.gz")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--retries", type=int, default=4)
    p.add_argument("--data-base", default=DATA_BASE)
    p.add_argument("--api-base", default=API_BASE)
    p.add_argument("--skip-universe-check", action="store_true",
                   help="Offline archival processing only; mark symbols unverified")
    a = p.parse_args()
    if not 1 <= a.workers <= 8 or not 1 <= a.retries <= 10:
        p.error("workers must be 1..8 and retries 1..10")
    a.root.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(a.root / "collect.log", encoding="utf-8")])
    if a.command == "universe":
        universe = fetch_universe(a.api_base)
        destination = a.root / "universe_current.json"
        destination.write_text(json.dumps({"observed_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                                           "source": a.api_base, "symbols": universe}, indent=2), encoding="utf-8")
        print(f"{len(universe)} current USDT perpetual symbols -> {destination}")
        return
    if not a.start or not a.end:
        p.error("plan/download require --start and --end")
    date_list = list(days(a.start, a.end))
    if a.symbols:
        requested = [s.upper() for s in a.symbols]
    else:
        pilot = json.loads(Path(a.pilot).read_text(encoding="utf-8"))
        requested = pilot["benchmarks"] + pilot["altcoins"]
    requested = list(dict.fromkeys(requested))
    if not a.skip_universe_check:
        universe = fetch_universe(a.api_base)
        allowed = {s["symbol"] for s in universe}
        selected = [s for s in requested if s in allowed]
        rejected = sorted(set(requested) - allowed)
        if rejected:
            LOG.warning("not currently trading USDT perpetual: %s", rejected)
    else:
        selected, rejected = requested, []
    plan = {"generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "start": a.start, "end": a.end, "kind": a.kind,
            "requested": requested, "selected": selected, "rejected_current": rejected,
            "universe_verified_current": not a.skip_universe_check,
            "historical_membership_verified": False,
            "archives": len(selected) * len(date_list),
            "estimate": estimate(selected, date_list, a.kind, a.data_base) if selected else {}}
    (a.root / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(json.dumps(plan, indent=2))
    if a.command == "plan":
        return
    if not selected:
        p.error("No selected symbols")
    jobs = [(s, day) for s in selected for day in date_list]
    manifest = a.root / "manifest.jsonl"
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool, manifest.open("a", encoding="utf-8") as out:
        futures = [pool.submit(process_one, s, day, a.kind, a.root, a.format,
                               a.data_base, a.retries) for s, day in jobs]
        for index, future in enumerate(concurrent.futures.as_completed(futures), 1):
            result = future.result()
            out.write(json.dumps(result, ensure_ascii=False) + "\n")
            out.flush()
            LOG.info("progress %s/%s", index, len(jobs))


if __name__ == "__main__":
    main()
