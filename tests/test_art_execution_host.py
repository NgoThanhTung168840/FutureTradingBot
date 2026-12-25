import json

from bottrading.art_execution_host import HostError, process_job, self_test


def test_no_order_self_test(tmp_path):
    result = self_test(str(tmp_path / "protected"))
    assert result["passed"] is True
    assert result["orders_sent"] == 0
    assert result["network_calls"] == 0


def test_host_rejects_workspace_protected_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    try:
        self_test(str(tmp_path / "inside"))
    except HostError:
        pass
    else:
        raise AssertionError("workspace root must be rejected")


def test_host_never_executes_demo_from_codex(tmp_path):
    job = {"mode": "VALIDATE", "symbol": "HEIUSDT", "entry_bps": 200, "trail_bps": 100}
    result = process_job(job, protected_root=str(tmp_path / "protected"))
    assert result["orders_sent"] == 0
    assert result["result"]["status"] == "VALIDATE"
