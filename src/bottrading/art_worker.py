"""Bounded local worker policy for ART V2.

This module validates structured jobs and an operator-provisioned one-shot
permit. It intentionally has no Binance client and no arbitrary command/code
execution path; DEMO_ONESHOT remains blocked until the existing production
runner is explicitly wired after signed preflight.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

ALLOWED_MODES = {"VALIDATE", "SIMULATE", "DEMO_ONESHOT"}
DEMO_ENDPOINT = "https://demo-fapi.binance.com"
SYMBOL = "HEIUSDT"
CODE_VERSION = os.environ.get("ART_WORKER_CODE_VERSION", "unknown")


class WorkerPolicyError(ValueError):
    pass


def validate_job(job: dict) -> dict:
    if not isinstance(job, dict):
        raise WorkerPolicyError("job must be an object")
    allowed = {"mode", "symbol", "endpoint", "entry_bps", "trail_bps", "notional", "permit_path", "preflight_path"}
    unknown = set(job) - allowed
    if unknown:
        raise WorkerPolicyError("unknown job fields")
    mode = job.get("mode")
    if mode not in ALLOWED_MODES:
        raise WorkerPolicyError("unsupported mode")
    if job.get("symbol", SYMBOL) != SYMBOL:
        raise WorkerPolicyError("symbol is not approved")
    if mode == "DEMO_ONESHOT" and job.get("endpoint") != DEMO_ENDPOINT:
        raise WorkerPolicyError("Demo endpoint required")
    if job.get("endpoint") and job["endpoint"] != DEMO_ENDPOINT:
        raise WorkerPolicyError("only Demo endpoint permitted")
    if int(job.get("entry_bps", 200)) != 200 or int(job.get("trail_bps", 100)) != 100:
        raise WorkerPolicyError("ART V2 parameters are fixed")
    if float(job.get("notional", 6)) > 6 or float(job.get("notional", 6)) <= 0:
        raise WorkerPolicyError("notional outside bound")
    return {"mode": mode, "symbol": SYMBOL, "endpoint": job.get("endpoint", DEMO_ENDPOINT),
            "entry_bps": 200, "trail_bps": 100, "notional": float(job.get("notional", 6)),
            "entry_budget": 1, "reentry": False, "leverage": 1, "margin": "ISOLATED",
            "position_mode": "ONE_WAY"}


def verify_permit(path: str, *, now_ms: int | None = None, code_version: str = CODE_VERSION) -> dict:
    """Validate an external permit without modifying it or exposing secrets."""
    if not path:
        raise WorkerPolicyError("external permit required")
    p = Path(path).resolve()
    repo = Path.cwd().resolve()
    if repo == p or repo in p.parents:
        raise WorkerPolicyError("permit must be outside repository")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise WorkerPolicyError("permit unreadable") from exc
    required = {"permit_id", "environment", "symbol", "expires_ms", "code_version", "entry_budget", "consumed"}
    if not required <= data.keys():
        raise WorkerPolicyError("permit schema incomplete")
    now = int(time.time() * 1000) if now_ms is None else now_ms
    if data["environment"] != "DEMO" or data["symbol"] != SYMBOL or data["entry_budget"] != 1:
        raise WorkerPolicyError("permit scope mismatch")
    if data["code_version"] != code_version or int(data["expires_ms"]) <= now:
        raise WorkerPolicyError("permit expired or code mismatch")
    if data["consumed"] is not False:
        raise WorkerPolicyError("permit already consumed")
    return {"permit_id": str(data["permit_id"]), "environment": "DEMO", "symbol": SYMBOL,
            "expires_ms": int(data["expires_ms"]), "entry_budget": 1,
            "permit_digest": hashlib.sha256(p.read_bytes()).hexdigest()}


def authorize(job: dict, *, now_ms: int | None = None) -> dict:
    cfg = validate_job(job)
    if cfg["mode"] == "DEMO_ONESHOT":
        permit = verify_permit(job.get("permit_path"), now_ms=now_ms)
        evidence_path = job.get("preflight_path")
        if not evidence_path:
            return {"authorized": False, "status": "BLOCKED_PREFLIGHT_REQUIRED", "config": cfg, "permit": permit}
        evidence = verify_preflight(evidence_path)
        if not evidence["passed"]:
            return {"authorized": False, "status": "BLOCKED_PREFLIGHT", "config": cfg,
                    "permit": permit, "preflight": evidence}
        return {"authorized": False, "status": "READY_FOR_NATIVE_RUNNER_HANDOFF", "config": cfg,
                "permit": permit, "preflight": evidence,
                "runner_command": ["python", "-m", "bottrading.art_demo", "--config",
                                   "config/art_demo.local.json", "run"]}
    return {"authorized": True, "status": cfg["mode"], "config": cfg, "permit": None}


def verify_preflight(path: str) -> dict:
    """Validate sanitized signed-preflight evidence; never contacts Binance."""
    p = Path(path).resolve()
    if Path.cwd().resolve() in p.parents:
        raise WorkerPolicyError("preflight evidence must be outside repository")
    try:
        value = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise WorkerPolicyError("preflight evidence unreadable") from exc
    checks = ("demo_endpoint", "symbol_trading", "one_way", "isolated", "leverage_1x",
              "flat", "zero_regular_orders", "zero_algo_orders", "filters_valid", "signed_read_only")
    failures = [key for key in checks if value.get(key) is not True]
    if value.get("state") == "HALTED" or value.get("exchange_verified") is not True:
        failures.append("journal_not_reconciled_for_run")
    return {"passed": not failures, "failed_checks": failures,
            "evidence_digest": hashlib.sha256(p.read_bytes()).hexdigest()}


def simulate_art_replay(times, prices, *, max_cycles: int = 3) -> dict:
    """Run existing ART V2 replay and return autonomous lifecycle evidence."""
    from .art import replay

    summary, trades = replay(times, prices, "V2", d_bps=100, e_ratio=2.0,
                             cost_bps=13, latency_ms=0)
    cycles = [{"cycle": i + 1, "entry_ms": row["entry_ms"], "exit_ms": row["exit_ms"],
               "side": row["side"], "entry": row["entry"], "exit": row["exit"],
               "terminal": row["terminal"]} for i, row in enumerate(trades[:max_cycles])]
    return {"strategy": "ART_V2", "entry_bps": 200, "trail_bps": 100,
            "source": "historical_replay", "cycles": cycles,
            "completed_cycles": len(cycles), "accepted": len(cycles) >= max_cycles,
            "summary": {"completed_trades": summary.get("completed_trades"),
                        "net_expectancy_bps": summary.get("net_expectancy_bps")}}
