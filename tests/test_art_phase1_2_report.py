import unittest

from bottrading.art_phase1_2_report import capital_proxy


class CapitalProxyTests(unittest.TestCase):
    def test_quantity_rounds_to_market_step_and_covers_min_notional(self):
        x=capital_proxy(.003,.03,1,1,5,.6)
        self.assertEqual(x["fixed_qty"],1667)
        self.assertGreaterEqual(x["min_order_notional_at_low"],5)
        self.assertAlmostEqual(x["conservative_cash_proxy"],1667*.63)


if __name__=="__main__":unittest.main()
