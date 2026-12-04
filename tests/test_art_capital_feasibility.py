import unittest
from array import array

from bottrading.art_capital_feasibility import audit_ledger,matched_index,quantity_at_signal


def trade(side=1,signal=10,entry=10,exit_price=12):
    return {"side":side,"entry_signal_price":signal,"entry":entry,"entry_ms":1,
            "exit":exit_price,"exit_ms":3}


class CapitalFeasibilityTests(unittest.TestCase):
    def test_quantity_uses_signal_and_market_step(self):
        self.assertEqual(quantity_at_signal(2,0.1,0.1,5),2.6)
        self.assertEqual(quantity_at_signal(10,1,1,5),1)

    def test_complete_positive_trade_and_equity(self):
        times=array("q",[0,1,2,3]);prices=array("d",[10,10,11,12])
        x=audit_ledger(times,prices,[trade()],1,1,5,100)
        self.assertEqual((x["status"],x["completed_trades"]),("complete",1))
        self.assertAlmostEqual(x["end_equity_if_complete"],100+2-(10+12)*13/20_000)

    def test_trade_price_notional_flag_at_fill(self):
        times=array("q",[0,1,2,3]);prices=array("d",[10,4,4.5,5])
        x=audit_ledger(times,prices,[trade(signal=10,entry=4,exit_price=5)],1,1,5,100)
        self.assertEqual(x["status"],"trade_price_notional_below_min_proxy")
        self.assertEqual(x["completed_trades"],0)

    def test_insufficient_entry_cash(self):
        times=array("q",[0,1,2,3]);prices=array("d",[10,10,11,12])
        x=audit_ledger(times,prices,[trade()],1,1,5,10)
        self.assertEqual(x["status"],"insufficient_entry_cash")

    def test_short_stops_when_mtm_equity_cannot_cover_notional(self):
        times=array("q",[0,1,2,3]);prices=array("d",[10,10,20,12])
        x=audit_ledger(times,prices,[trade(side=-1)],1,1,5,15)
        self.assertEqual(x["status"],"insufficient_mark_to_market_equity")
        self.assertEqual(x["stop_detail"]["stop_ms"],2)
        self.assertEqual(x["completed_trades"],0)

    def test_equal_timestamp_fill_price_match(self):
        times=array("q",[0,1,1,1]);prices=array("d",[10,11,12,13])
        self.assertEqual(matched_index(times,prices,1,12,0),2)


if __name__=="__main__":unittest.main()
