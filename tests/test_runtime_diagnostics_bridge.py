import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "collect_art_demo_runtime.ps1"


def make_journal(path: Path, *, heartbeat=0):
    c = sqlite3.connect(path)
    c.executescript(
        """
        create table state(key text primary key, value text);
        create table commands(id integer primary key, command text, priority integer, status text, created_ms integer, started_ms integer, finished_ms integer, error text);
        create table intents(client_id text primary key, kind text, status text, created_ms integer);
        create table events(id integer primary key, ts_ms integer, kind text, payload text);
        """
    )
    snap = {"state": "FLAT", "operator_armed": False, "new_entries": False,
            "entry_eligible": False, "position_qty": "0", "position_side": 0,
            "pending_id": None, "orders": 0, "exchange_verified": False,
            "runner_pid": 99999, "runner_heartbeat_ms": heartbeat,
            "last_valid_market_age_ms": 100}
    c.execute("insert into state values (?,?)", ("state", '"FLAT"'))
    c.execute("insert into state values (?,?)", ("runtime_snapshot", json.dumps(snap)))
    c.commit(); c.close()


@pytest.mark.skipif(not shutil.which("pwsh"), reason="PowerShell is required")
def test_missing_pid_is_inconclusive_and_journal_is_read_only(tmp_path):
    journal = tmp_path / "diag.sqlite3"
    output = tmp_path / "report.json"
    make_journal(journal)
    before = journal.stat().st_mtime_ns
    cmd = ["pwsh", "-NoProfile", "-File", str(SCRIPT), "-Journal", str(journal),
           "-Output", str(output), "-IntervalSeconds", "0"]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
    report = json.loads(output.read_text(encoding="utf-8-sig"))
    assert report["classification"] in {"INCONCLUSIVE", "NO_GO"}
    assert report["snapshots"] and len(report["snapshots"]) == 4
    assert journal.stat().st_mtime_ns == before


def test_script_is_sanitized_and_fail_closed():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "BINANCE_DEMO_API_KEY" not in text
    assert "BINANCE_DEMO_API_SECRET" not in text
    assert "mode=ro" in (text + (ROOT / "scripts" / "read_art_demo_journal.py").read_text(encoding="utf-8"))
    assert "PASS_READ_ONLY" in text and "INCONCLUSIVE" in text and "NO_GO" in text
    assert "private user-stream execution-event integration" in text
    assert "-m\\s+bottrading\\.art_demo\\b.*\\brun\\s*$" in text
    assert "samePid" in text and "heartbeatProgression" in text
    assert "exchange_verified -eq $true" in text
    assert "'payload':p" not in text


def test_false_positive_requirements_are_present():
    text = SCRIPT.read_text(encoding="utf-8")
    # A single visible PID or a final safe snapshot must not be sufficient.
    assert "processAvailable -and $samePid" in text
    assert "safeSnapshots -notcontains $false" in text
    assert "runner_processes.available" in text
    assert "$allProcesses =" in text
    assert "observedMs" in text and "Parse($item.observed_at)" in text
    assert "pidMatchesJournal" in text and "sameProcessStart" in text
    assert "pid_matches_journal" in text and "same_process_start" in text
    assert "safeFailureReasons" in text and "safe_state_failures" in text


@pytest.mark.skipif(not shutil.which("pwsh"), reason="PowerShell is required")
def test_real_entrypoint_reports_no_go_for_missing_journal(tmp_path):
    output = tmp_path / "missing-report.json"
    cmd = ["pwsh", "-NoProfile", "-File", str(SCRIPT), "-Journal", str(tmp_path / "missing.sqlite3"),
           "-Output", str(output), "-IntervalSeconds", "0"]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
    report = json.loads(output.read_text(encoding="utf-8-sig"))
    assert report["classification"] == "NO_GO"
    assert report["snapshots"] and all("journal" in item for item in report["snapshots"])
