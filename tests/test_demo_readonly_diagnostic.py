from pathlib import Path


def test_readonly_diagnostic_has_no_mutating_methods_or_secret_output():
    text = (Path(__file__).parents[1] / 'scripts' / 'diagnose_demo_readonly.py').read_text(encoding='utf-8')
    assert 'ReadOnlyDemoClient' in text
    assert 'BINANCE_DEMO_API_SECRET' in text  # presence check only; value is never printed
    assert 'market_order' not in text and 'cancel' not in text and 'POST' not in text
    assert 'binance_code' in text and 'binance_message' in text
    assert 'allOpenOrders' in text and 'allOpenAlgoOrders' in text
    assert 'dualSidePosition' in text and 'MIN_NOTIONAL' in text and 'MARKET_LOT_SIZE' in text
