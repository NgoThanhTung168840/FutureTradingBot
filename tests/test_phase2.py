import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import logging
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import contextlib
import sys

from bottrading import audit, backtest, collect


class Phase2Tests(unittest.TestCase):
    def test_normalize_detects_gaps_duplicates_and_preserves_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zpath = root / "TSTUSDT-trades-2026-12-01.zip"
            base = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
            rows = [[1, 100, 1, 100, base, "true"],
                    [2, 101, 1, 101, base, "false"],
                    [2, 101, 1, 101, base, "false"],
                    [4, 102, 1, 102, base + 1, "true"]]
            raw = io.StringIO()
            csv.writer(raw).writerows(rows)
            with zipfile.ZipFile(zpath, "w") as z:
                z.writestr("trades.csv", raw.getvalue())
            output = root / "out.csv.gz"
            stats = collect.normalize(zpath, output, "trades", "2026-12-01")
            self.assertEqual((stats["rows"], stats["duplicate_ids"], stats["missing_trade_ids"]),
                             (4, 1, 1))
            actual = list(backtest.read_partition(output))
            self.assertEqual([r["event_id"] for r in actual], [1, 2, 2, 4])
            self.assertEqual(actual[0]["timestamp_ms"], actual[1]["timestamp_ms"])

    def test_backtest_terminal_equity_and_d_modes(self):
        rows = [{"timestamp_ms": i * 1000, "price": p, "event_id": i}
                for i, p in enumerate([100, 101, 103, 102, 104, 100])]
        absolute = backtest.backtest(iter(rows), 100, "absolute", 10)
        percent = backtest.backtest(iter(rows), 100, "entry_pct", 10)
        self.assertTrue(absolute["terminal_marked_and_costed"])
        self.assertGreater(absolute["max_drawdown_per_unit_including_unrealized"], 0)
        self.assertEqual(absolute["gross_pnl_per_unit"] - absolute["total_cost_per_unit"],
                         absolute["net_pnl_per_unit"])
        self.assertNotEqual(absolute["net_pnl_per_unit"], percent["net_pnl_per_unit"])

    def test_http_checksum_download_cache_and_universe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-12-01"
            symbol = "TSTUSDT"
            urlpath = f"data/futures/um/daily/trades/{symbol}"
            folder = root / urlpath
            folder.mkdir(parents=True)
            zname = f"{symbol}-trades-{day}.zip"
            zpath = folder / zname
            stamp = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
            with zipfile.ZipFile(zpath, "w") as z:
                z.writestr("trades.csv", f"1,100,1,100,{stamp},true\n2,101,1,101,{stamp+1},false\n")
            digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
            (folder / (zname + ".CHECKSUM")).write_text(f"{digest}  {zname}\n")
            api = root / "fapi/v1"
            api.mkdir(parents=True)
            (api / "exchangeInfo").write_text(json.dumps({"symbols": [
                {"symbol": symbol, "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING"},
                {"symbol": "OTHERUSDT", "contractType": "CURRENT_QUARTER", "quoteAsset": "USDT", "status": "TRADING"}]}))
            class Response(io.BytesIO):
                status = 200
                headers = {}

            def fake_urlopen(request, timeout=None):
                url = request.full_url if hasattr(request, "full_url") else request
                relative = url.split("https://test.local/", 1)[1]
                response = Response((root / relative).read_bytes())
                return response

            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                base = "https://test.local"
                self.assertEqual([x["symbol"] for x in collect.fetch_universe(base)], [symbol])
                out = root / "download"
                first = collect.process_one(symbol, day, "trades", out, "csv.gz", base, 2)
                self.assertEqual(first["status"], "ok")
                self.assertEqual(first["download"], "downloaded")
                second = collect.process_one(symbol, day, "trades", out, "csv.gz", base, 2)
                self.assertEqual(second["download"], "verified_cached")
                self.assertEqual(second["normalization"], "cached")

            payload = zpath.read_bytes()
            resumed = root / "resumed.zip"
            partial = resumed.with_suffix(".zip.part")
            partial.write_bytes(payload[:17])

            def ranged_urlopen(request, timeout=None):
                self.assertEqual(request.headers.get("Range"), "bytes=17-")
                response = Response(payload[17:])
                response.status = 206
                response.headers = {"Content-Range": f"bytes 17-{len(payload)-1}/{len(payload)}"}
                return response

            with patch("urllib.request.urlopen", side_effect=ranged_urlopen):
                collect.download_resumable("https://test.local/archive.zip", resumed, 2)
            self.assertEqual(resumed.read_bytes(), payload)

    def test_walk_forward_outputs_both_phases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "normalized/trades/TSTUSDT"
            folder.mkdir(parents=True)
            for day in (1, 2):
                date = f"2026-12-{day:02d}"
                stamp = int(dt.datetime(2026, 12, day, tzinfo=dt.timezone.utc).timestamp() * 1000)
                with gzip.open(folder / (date + ".csv.gz"), "wt", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=["timestamp_raw", "timestamp_ms", "price", "event_id"])
                    writer.writeheader()
                    for i, price in enumerate([100, 101, 103, 102, 104, 100]):
                        writer.writerow({"timestamp_raw": stamp + i * 1000,
                                         "timestamp_ms": stamp + i * 1000,
                                         "price": price, "event_id": i + day * 10})
            out = root / "output"
            args = ["backtest", "--root", str(root), "--symbols", "TSTUSDT",
                    "--start", "2026-12-01", "--window-days", "1", "--folds", "1",
                    "--d-bps", "100", "200", "--cost-bps", "0", "10", "--min-trades", "1",
                    "--out", str(out)]
            with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()):
                backtest.main()
            result = json.loads((out / "results.json").read_text())
            self.assertEqual(len(result), 16)
            self.assertEqual({x["phase"] for x in result}, {"optimization", "validation"})
            self.assertTrue((out / "TSTUSDT_absolute_validation.svg").exists())

    def test_audit_marks_missing_partition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "plan.json").write_text(json.dumps({"start": "2026-12-01",
                "end": "2026-12-02", "kind": "trades", "selected": ["TSTUSDT"]}))
            (root / "manifest.jsonl").write_text(json.dumps({"symbol": "TSTUSDT",
                "date": "2026-12-01", "kind": "trades", "status": "ok",
                "quality": {"rows": 2, "first_event_id": 1, "last_event_id": 2}}) + "\n")
            rows = audit.audit(root)
            self.assertEqual(rows[1]["status"], "not_attempted")
            self.assertTrue(rows[1]["issues"])

    def test_collect_plan_filters_current_perpetuals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = ["collect", "plan", "--root", str(root), "--start", "2026-12-01",
                    "--end", "2026-12-02", "--symbols", "TSTUSDT", "BADUSDT"]
            with (patch.object(sys, "argv", args),
                  patch.object(collect, "fetch_universe", return_value=[{"symbol": "TSTUSDT"}]),
                  patch.object(collect, "estimate", return_value={"estimated_total_zip_bytes": 123}),
                  contextlib.redirect_stdout(io.StringIO())):
                collect.main()
            for handler in list(logging.getLogger().handlers):
                logging.getLogger().removeHandler(handler)
                handler.close()
            plan = json.loads((root / "plan.json").read_text())
            self.assertEqual(plan["selected"], ["TSTUSDT"])
            self.assertEqual(plan["rejected_current"], ["BADUSDT"])
            self.assertEqual(plan["archives"], 2)


if __name__ == "__main__":
    unittest.main()
