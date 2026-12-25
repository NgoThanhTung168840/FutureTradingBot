"""Restricted Windows execution host around the existing ART runner.

The host only accepts fixed structured jobs. It has no Binance client and will
not launch a trading runner unless an external service-account installation,
permit and signed preflight are independently verified.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .art_worker import WorkerPolicyError, authorize


class HostError(RuntimeError):
    pass


def protected_root_check(root: str) -> dict:
    path = Path(root).resolve()
    repo = Path.cwd().resolve()
    if repo == path or repo in path.parents:
        raise HostError("protected root must be outside Codex workspace")
    path.mkdir(parents=True, exist_ok=True)
    probe = path / ".host_self_test_probe"
    probe.write_text("probe", encoding="utf-8")
    probe.unlink()
    return {"protected_root": str(path), "writable": True}


def self_test(root: str) -> dict:
    evidence = protected_root_check(root)
    # Fixed harmless child process; no shell, no network, no order path.
    child = subprocess.run([sys.executable, "-c", "print('execution_host_no_order_self_test')"],
                           capture_output=True, text=True, timeout=10, check=True)
    evidence.update({"child_exit_code": child.returncode, "child_output": child.stdout.strip(),
                     "orders_sent": 0, "network_calls": 0, "passed": True})
    return evidence


def process_job(job: dict, *, protected_root: str) -> dict:
    evidence = protected_root_check(protected_root)
    result = authorize(job)
    if result.get("status") == "READY_FOR_NATIVE_RUNNER_HANDOFF":
        # The host deliberately stops before state-changing execution until the
        # service account and signed preflight are proven by installation.
        result["status"] = "BLOCKED_SERVICE_PROVISIONING_REQUIRED"
        result["blocked_reason"] = "service_account_identity_not_attested"
    return {"host_identity": os.environ.get("ART_WORKER_ACCOUNT", "unknown"),
            "received_at": int(time.time() * 1000), "result": result,
            "protected_root": evidence["protected_root"], "orders_sent": 0}
