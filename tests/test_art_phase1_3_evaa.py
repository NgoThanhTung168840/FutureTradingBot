import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bottrading.art_phase1_3_evaa import run


class EVAALockedRunnerTests(unittest.TestCase):
    def test_missing_verified_archive_produces_no_pnl_or_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            with patch("bottrading.art_phase1_3_evaa.tick_sizes",
                       return_value={"EVAAUSDT":{"tick_size":.0001}}),patch(
                       "bottrading.art_phase1_3_evaa.load_window",
                       side_effect=ValueError("2026-12-04: missing verified archive")):
                result=run(root=out,out=out)
            self.assertEqual(result["status"],"blocked_coverage")
            self.assertIsNone(result["strict"])
            self.assertIsNone(result["delayed"])
            self.assertFalse(list(out.glob("*ledger.csv")))


if __name__=="__main__":unittest.main()
