import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from bottrading import art_live_data as live


def row(a, t, trade_id=None):
    n=a if trade_id is None else trade_id
    return {"a":a,"p":"1.25","q":"2","f":n,"l":n,"T":t,"m":False}


def test_api_half_open_order_and_boundary():
    batches=[[row(10,live.START),row(11,live.START+1)],
             [row(12,live.END-1),row(13,live.END)]]
    with tempfile.TemporaryDirectory() as directory, patch.object(live,"page",side_effect=batches) as api:
        out=live.collect_partial("AIAUSDT",Path(directory),sleep_seconds=0)
        assert out["rows"]==3 and out["last_event_id"]==12
        assert out["boundary"]["first_excluded_event_id"]==13
        assert api.call_args_list[1].kwargs["from_id"]==12
        from bottrading.backtest import read_partition
        prices=list(read_partition(Path(directory)/"normalized/aggTrades/AIAUSDT/2026-12-04.csv.gz"))
        assert [x["event_id"] for x in prices]==[10,11,12]


def test_api_gap_rejected_without_output():
    batches=[[row(10,live.START)], [row(12,live.END)]]
    with tempfile.TemporaryDirectory() as directory, patch.object(live,"page",side_effect=batches):
        with pytest.raises(ValueError,match="API page gap"):
            live.collect_partial("AIAUSDT",Path(directory),sleep_seconds=0)
        assert not (Path(directory)/"normalized/aggTrades/AIAUSDT/2026-12-04.csv.gz").exists()


@pytest.mark.parametrize("bad, message", [
    ([row(10,live.START),row(10,live.START+1)],"aggregate ID gap"),
    ([row(10,live.START+1),row(11,live.START)],"Timestamp reversal"),
])
def test_duplicate_and_time_reversal_rejected(bad,message):
    with tempfile.TemporaryDirectory() as directory, patch.object(live,"page",return_value=bad):
        with pytest.raises(ValueError,match=message):
            live.collect_partial("AIAUSDT",Path(directory),sleep_seconds=0)
