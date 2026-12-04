"""ATR uses closed bars and resets across missing minutes."""
import unittest

from bottrading.art_volatility_diagnostics import atr_closed_bars


class ATRTests(unittest.TestCase):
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
