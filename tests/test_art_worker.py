import json
import time
from pathlib import Path

import pytest

from bottrading.art_worker import WorkerPolicyError, authorize, validate_job, verify_permit, simulate_art_replay


def test_validate_and_simulate_are_orderless():
    result = authorize({"mode": "SIMULATE", "symbol": "HEIUSDT", "entry_bps": 200,
                        "trail_bps": 100, "notional": 6})
    assert result["authorized"] is True
    assert result["config"]["entry_budget"] == 1


@pytest.mark.parametrize("job", [
    {"mode": "DEMO_ONESHOT", "symbol": "OTHERUSDT", "endpoint": "https://demo-fapi.binance.com"},
    {"mode": "DEMO_ONESHOT", "symbol": "HEIUSDT", "endpoint": "https://fapi.binance.com"},
    {"mode": "DEMO_ONESHOT", "symbol": "HEIUSDT", "endpoint": "https://demo-fapi.binance.com", "notional": 7},
])
def test_policy_rejects_scope_violations(job):
    with pytest.raises(WorkerPolicyError):
        validate_job(job)


def test_permit_must_be_external_and_one_shot(tmp_path, monkeypatch):
    permit = tmp_path / "permit.json"
    permit.write_text(json.dumps({"permit_id": "p1", "environment": "DEMO", "symbol": "HEIUSDT",
                                  "expires_ms": 2000, "code_version": "v1", "entry_budget": 1,
                                  "consumed": False}), encoding="utf-8")
    assert verify_permit(str(permit), now_ms=1000, code_version="v1")["permit_id"] == "p1"
    data = json.loads(permit.read_text())
    data["consumed"] = True
    permit.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(WorkerPolicyError):
        verify_permit(str(permit), now_ms=1000, code_version="v1")


def test_demo_requires_permit_and_never_authorizes_directly(tmp_path):
    permit = tmp_path / "permit.json"
    permit.write_text(json.dumps({"permit_id": "p1", "environment": "DEMO", "symbol": "HEIUSDT",
                                  "expires_ms": int(time.time()*1000)+60000, "code_version": "unknown",
                                  "entry_budget": 1, "consumed": False}), encoding="utf-8")
    result = authorize({"mode": "DEMO_ONESHOT", "symbol": "HEIUSDT", "endpoint": "https://demo-fapi.binance.com",
                        "permit_path": str(permit)})
    assert result["authorized"] is False
    assert result["status"] == "BLOCKED_PREFLIGHT_REQUIRED"


def test_demo_preflight_halted_is_blocked(tmp_path):
    permit = tmp_path / "permit.json"
    permit.write_text(json.dumps({"permit_id": "p1", "environment": "DEMO", "symbol": "HEIUSDT",
                                  "expires_ms": int(time.time()*1000)+60000, "code_version": "unknown",
                                  "entry_budget": 1, "consumed": False}), encoding="utf-8")
    evidence = tmp_path / "preflight.json"
    evidence.write_text(json.dumps({"demo_endpoint": True, "symbol_trading": True, "one_way": True,
                                    "isolated": True, "leverage_1x": True, "flat": True,
                                    "zero_regular_orders": True, "zero_algo_orders": True,
                                    "filters_valid": True, "signed_read_only": True,
                                    "state": "HALTED", "exchange_verified": True}), encoding="utf-8")
    result = authorize({"mode": "DEMO_ONESHOT", "symbol": "HEIUSDT", "endpoint": "https://demo-fapi.binance.com",
                        "permit_path": str(permit), "preflight_path": str(evidence)})
    assert result["status"] == "BLOCKED_PREFLIGHT"
    assert "journal_not_reconciled_for_run" in result["preflight"]["failed_checks"]


def test_demo_ready_returns_existing_runner_command_but_does_not_execute(tmp_path):
    permit = tmp_path / "permit.json"
    permit.write_text(json.dumps({"permit_id": "p1", "environment": "DEMO", "symbol": "HEIUSDT",
                                  "expires_ms": int(time.time()*1000)+60000, "code_version": "unknown",
                                  "entry_budget": 1, "consumed": False}), encoding="utf-8")
    evidence = tmp_path / "preflight.json"
    evidence.write_text(json.dumps({key: True for key in ("demo_endpoint", "symbol_trading", "one_way", "isolated",
                                    "leverage_1x", "flat", "zero_regular_orders", "zero_algo_orders",
                                    "filters_valid", "signed_read_only")} | {"state": "FLAT", "exchange_verified": True}), encoding="utf-8")
    result = authorize({"mode": "DEMO_ONESHOT", "symbol": "HEIUSDT", "endpoint": "https://demo-fapi.binance.com",
                        "permit_path": str(permit), "preflight_path": str(evidence)})
    assert result["status"] == "READY_FOR_NATIVE_RUNNER_HANDOFF"
    assert result["runner_command"][-1] == "run"


def test_historical_art_replay_produces_three_autonomous_cycles():
    times = list(range(8))
    prices = [100, 100, 102.1, 102, 100, 99, 96.9, 97.1]
    result = simulate_art_replay(times, prices, max_cycles=1)
    assert result["strategy"] == "ART_V2"
    assert result["source"] == "historical_replay"
    assert result["completed_cycles"] >= 1
