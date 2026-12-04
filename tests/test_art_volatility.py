"""ATR uses closed bars and resets across missing minutes."""
import unittest
import gzip
from pathlib import Path
import tempfile
from unittest.mock import patch

from bottrading.art_volatility_diagnostics import atr_closed_bars,source_fingerprint,WINDOWS,main


class ATRTests(unittest.TestCase):
    def test_evaa_full_target_window(self):
        _,days,start,end=WINDOWS["EVAAUSDT"]
        self.assertEqual(days[-1],"2026-12-04")
        self.assertEqual((start,end),("2026-11-28T17:00:00+00:00",
                                      "2026-12-04T17:00:00+00:00"))

    def test_cache_fingerprint_changes_with_partition_and_rejects_missing_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"normalized"/"aggTrades"/"SOLUSDT"
            folder.mkdir(parents=True)
            spec=(root,["2026-11-17"],None,None)
            with self.assertRaises(FileNotFoundError):source_fingerprint("SOLUSDT",spec)
            path=folder/"2026-11-17.csv.gz"
            with gzip.open(path,"wb") as f:f.write(b"a")
            first=source_fingerprint("SOLUSDT",spec)
            with gzip.open(path,"wb") as f:f.write(b"b")
            self.assertNotEqual(first,source_fingerprint("SOLUSDT",spec))

    def test_cache_is_recomputed_when_fingerprint_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            with patch("bottrading.art_volatility_diagnostics.source_fingerprint",
                       side_effect=["first","first","second"]),patch(
                       "bottrading.art_volatility_diagnostics.profile",
                       return_value={"symbol":"SOLUSDT","rows":1}) as build:
                for _ in range(3):main(out=out,symbols=["SOLUSDT"])
            self.assertEqual(build.call_count,2)

    def test_legacy_cache_cannot_be_silently_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            (out/"solusdt_volatility.json").write_text('{"symbol":"SOLUSDT"}')
            with patch("bottrading.art_volatility_diagnostics.source_fingerprint",return_value="new"):
                with self.assertRaisesRegex(ValueError,"legacy cache"):
                    main(out=out,symbols=["SOLUSDT"])

    def test_exact_thirtieth_closed_bar(self):
        bars=[(i,101,99,100) for i in range(29)]
        self.assertEqual(atr_closed_bars(bars),[])
        bars.append((29,103,99,100))
        result=atr_closed_bars(bars)
        self.assertEqual(len(result),1)
        self.assertAlmostEqual(result[0]["atr_bps"], (29*2+4)/30/100*10_000)

    def test_gap_resets_warmup(self):
        bars=[(i,101,99,100) for i in range(29)]+[(31,101,99,100)]
        self.assertEqual(atr_closed_bars(bars),[])


if __name__=="__main__":unittest.main()
