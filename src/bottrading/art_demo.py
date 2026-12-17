"""Fail-closed ART V2 Binance USD-M Demo runner. No production trading URL exists here."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from dataclasses import asdict
from decimal import Decimal, ROUND_DOWN, ROUND_UP
import hashlib
import hmac
import math
import statistics
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from uuid import uuid4

DEMO_REST = "https://demo-fapi.binance.com"
DEMO_WS = "wss://demo-fstream.binance.com"
LIVE_PUBLIC_WS = "wss://fstream.binance.com"
TERMINAL = {"FILLED", "CANCELED", "EXPIRED", "REJECTED", "EXPIRED_IN_MATCH"}
SESSION_MS = 30 * 60 * 1000
MAX_SESSION_MS = 60 * 60 * 1000


class UncertainOrder(RuntimeError):
    pass


class TestEntryCancelled(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    mode: str
    symbol: str
    max_notional: Decimal
    max_session_loss: Decimal
    max_orders: int
    max_fee_budget: Decimal
    fee_bps: Decimal = Decimal("13")
    stale_ms: int = 5000
    entry_bps: int = 200
    trail_bps: int = 100
    db_path: str = "data/art_demo/journal.sqlite3"
    entry_max_spread_ticks: Decimal | None = None
    entry_max_spread_bps: Decimal | None = None
    entry_min_depth_coverage: Decimal = Decimal("1")
    entry_max_estimated_impact_bps: Decimal | None = None
    entry_quote_max_age_ms: int | None = None
    entry_request_budget: int = 1
    max_total_request_attempts: int = 8

    @classmethod
    def load(cls, path: str) -> "Settings":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if raw.get("mode") not in {"DEMO_TRADING", "LIVE_SHADOW"}:
            raise ValueError("mode must be DEMO_TRADING or LIVE_SHADOW")
        if not str(raw.get("symbol", "")).endswith("USDT"):
            raise ValueError("USDT perpetual symbol required")
        if raw.get("entry_bps", 200) != 200 or raw.get("trail_bps", 100) != 100:
            raise ValueError("ART V2 E/D are locked at 200/100 bps")
        result = cls(raw["mode"], raw["symbol"], Decimal(str(raw["max_notional"])),
                     Decimal(str(raw["max_session_loss"])), int(raw["max_orders"]),
                     Decimal(str(raw["max_fee_budget"])), Decimal(str(raw.get("fee_bps", 13))),
                     int(raw.get("stale_ms", 5000)), db_path=raw.get("db_path", "data/art_demo/journal.sqlite3"),
                     entry_max_spread_ticks=(Decimal(str(raw["entry_max_spread_ticks"])) if raw.get("entry_max_spread_ticks") is not None else None),
                     entry_max_spread_bps=(Decimal(str(raw["entry_max_spread_bps"])) if raw.get("entry_max_spread_bps") is not None else None),
                     entry_min_depth_coverage=Decimal(str(raw.get("entry_min_depth_coverage", "1"))),
                     entry_max_estimated_impact_bps=(Decimal(str(raw["entry_max_estimated_impact_bps"])) if raw.get("entry_max_estimated_impact_bps") is not None else None),
                     entry_quote_max_age_ms=(int(raw["entry_quote_max_age_ms"]) if raw.get("entry_quote_max_age_ms") is not None else None),
                     entry_request_budget=int(raw.get("entry_request_budget", 1)),
                     max_total_request_attempts=int(raw.get("max_total_request_attempts", 8)))
        if min(result.max_notional, result.max_session_loss, result.max_fee_budget) <= 0 or result.max_orders <= 0 or result.stale_ms <= 0 or result.entry_request_budget <= 0 or result.max_total_request_attempts <= 0:
            raise ValueError("Risk limits must be positive")
        return result


class Journal:
    @classmethod
    def open_read_only(cls, path: str):
        obj = cls.__new__(cls)
        obj.db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        return obj

    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts_ms INTEGER, kind TEXT, payload TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS intents (client_id TEXT PRIMARY KEY, kind TEXT, status TEXT, created_ms INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS fills (symbol TEXT, order_id TEXT, trade_id TEXT, PRIMARY KEY(symbol,order_id,trade_id))")
        self.db.execute("CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY AUTOINCREMENT, command TEXT NOT NULL, priority INTEGER NOT NULL, status TEXT NOT NULL, created_ms INTEGER NOT NULL, started_ms INTEGER, finished_ms INTEGER, error TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS telemetry (bucket_ms INTEGER NOT NULL, source TEXT NOT NULL, count INTEGER NOT NULL, first_event_ms INTEGER NOT NULL, last_event_ms INTEGER NOT NULL, min_price TEXT, max_price TEXT, last_price TEXT, last_bid TEXT, last_ask TEXT, PRIMARY KEY(bucket_ms,source))")
        self.db.commit()
        self._telemetry = {}
        self._telemetry_count = 0
        self._telemetry_last_flush = time.monotonic()
        self._write_durations = []

    def event(self, kind: str, **payload):
        started = time.perf_counter()
        self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)", (now_ms(), kind, json.dumps(payload, default=str, sort_keys=True)))
        self.db.commit()
        self._write_durations.append((kind, (time.perf_counter() - started) * 1000))

    def telemetry(self, source: str, event_ms: int, *, price=None, bid=None, ask=None):
        """Best-effort one-second summaries; Strategy still receives every source event."""
        bucket = (int(event_ms) // 1000) * 1000
        key = (bucket, source)
        row = self._telemetry.get(key)
        value = Decimal(str(price)) if price is not None else None
        if row is None:
            row = {"count": 0, "first": event_ms, "last": event_ms, "min": value,
                   "max": value, "price": value, "bid": bid, "ask": ask}
            self._telemetry[key] = row
        row["count"] += 1
        row["last"] = event_ms
        if value is not None:
            row["min"] = min(row["min"], value)
            row["max"] = max(row["max"], value)
            row["price"] = value
        if bid is not None: row["bid"] = bid
        if ask is not None: row["ask"] = ask
        self._telemetry_count += 1
        if self._telemetry_count >= 1000 or time.monotonic() - self._telemetry_last_flush >= 1:
            self.flush_telemetry()

    def flush_telemetry(self):
        if not self._telemetry:
            return
        started = time.perf_counter()
        rows = [(bucket, source, row["count"], row["first"], row["last"],
                 str(row["min"]) if row["min"] is not None else None,
                 str(row["max"]) if row["max"] is not None else None,
                 str(row["price"]) if row["price"] is not None else None,
                 str(row["bid"]) if row["bid"] is not None else None,
                 str(row["ask"]) if row["ask"] is not None else None)
                for (bucket, source), row in self._telemetry.items()]
        self.db.executemany("""INSERT INTO telemetry VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(bucket_ms,source) DO UPDATE SET
            count=count+excluded.count, last_event_ms=excluded.last_event_ms,
            min_price=CASE WHEN min_price IS NULL OR CAST(excluded.min_price AS REAL)<CAST(min_price AS REAL) THEN excluded.min_price ELSE min_price END,
            max_price=CASE WHEN max_price IS NULL OR CAST(excluded.max_price AS REAL)>CAST(max_price AS REAL) THEN excluded.max_price ELSE max_price END,
            last_price=excluded.last_price,last_bid=excluded.last_bid,last_ask=excluded.last_ask""", rows)
        self.db.commit()
        self._write_durations.append(("telemetry_flush", (time.perf_counter() - started) * 1000))
        self._telemetry.clear()
        self._telemetry_count = 0
        self._telemetry_last_flush = time.monotonic()

    def enqueue_command(self, command: str) -> int:
        allowed = {"start", "resume", "reconcile", "stop_new_entries", "close_position", "emergency_stop", "reset_emergency", "update_config", "test_entry_long", "test_entry_short", "extend_session"}
        if command not in allowed:
            raise ValueError("Unknown control command")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if command in {"start", "resume", "test_entry_long", "test_entry_short"} and self.get("emergency_latched", False):
                raise RuntimeError("Emergency Stop latched; confirmed reset and reconciliation required")
            if command in {"start", "resume"} and (self.get("test_entry_reserved", False) or self.get("test_only_cycle", False)):
                raise RuntimeError("Test-only cycle reserved; no further start/resume in this journal")
            if command.startswith("test_entry_"):
                if self.get("session_expired", False) or (self.get("session_deadline_ms") is not None and now_ms() >= self.get("session_deadline_ms")):
                    raise RuntimeError("Session expired; a new verified operator decision is required")
                if self.get("test_entry_cancelled", False):
                    raise RuntimeError("Test-only Entry was cancelled in this journal")
                if self.db.execute("SELECT 1 FROM commands WHERE command IN ('test_entry_long','test_entry_short') LIMIT 1").fetchone():
                    raise RuntimeError("One test-only entry command per journal")
                if self.get("operator_armed", False) or self.get("test_only_cycle", False):
                    raise RuntimeError("Strategy must be DISARMED for test-only reservation")
                if self.get("state") != "FLAT" or self.get("orders", 0) or self.get("pending_id") or self.get("stop_id") or self.db.execute("SELECT 1 FROM intents LIMIT 1").fetchone():
                    raise RuntimeError("Test-only reservation requires a clean FLAT journal")
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("test_entry_reserved", "true"))
                self._create_session_in_transaction()
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("test_entry_phase", '"RESERVED"'))
                self.db.execute("UPDATE commands SET status='REJECTED',finished_ms=?,error='invalidated by test-only entry reservation' WHERE command IN ('start','resume') AND status='PENDING'", (now_ms(),))
            if command in {"stop_new_entries", "emergency_stop"}:
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("operator_armed", "false"))
                self.db.execute("UPDATE commands SET status='REJECTED',finished_ms=?,error='invalidated by stop/emergency' WHERE command IN ('start','resume') AND status='PENDING'", (now_ms(),))
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("test_entry_cancelled", "true"))
                if self.get("test_entry_phase") == "DISPATCHING":
                    self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("test_stop_after_dispatch", "true"))
                else:
                    self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("test_entry_phase", '"CANCELLED"'))
                    self.db.execute("UPDATE commands SET status='REJECTED',finished_ms=?,error='cancelled before MARKET dispatch by stop/emergency' WHERE command IN ('test_entry_long','test_entry_short') AND status IN ('PENDING','PROCESSING')", (now_ms(),))
            if command == "emergency_stop":
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("emergency_latched", "true"))
                self.db.execute("UPDATE commands SET status='REJECTED',finished_ms=?,error='invalidated by emergency stop' WHERE command IN ('start','resume','reset_emergency','test_entry_long','test_entry_short') AND status='PENDING'", (now_ms(),))
            cursor = self.db.execute("INSERT INTO commands(command,priority,status,created_ms) VALUES(?,?,?,?)",
                                     (command, 100 if command == "emergency_stop" else 50 if command == "stop_new_entries" else 10 if command == "reset_emergency" else 0, "PENDING", now_ms()))
            cid = cursor.lastrowid
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (now_ms(), "control_requested", json.dumps({"command_id": cid, "command": command})))
            self.db.commit()
            return cid
        except Exception:
            self.db.rollback()
            raise

    def arm_strategy_if_allowed(self, command_id=None):
        """Serialize strategy arming against a test-only reservation."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.get("test_entry_reserved", False) or self.get("test_only_cycle", False) or self.get("emergency_latched", False):
                raise RuntimeError("Strategy arming blocked by test-only reservation or Emergency Stop")
            if self.db.execute("SELECT 1 FROM commands WHERE command IN ('stop_new_entries','emergency_stop') AND id>? LIMIT 1",
                               (command_id if command_id is not None else self.db.execute("SELECT COALESCE(MAX(id),0) FROM commands WHERE command='start'").fetchone()[0],)).fetchone():
                raise RuntimeError("Strategy arming blocked by later stop/emergency command")
            if self.entry_attempts():
                raise RuntimeError("Strategy arming blocked: one Entry already attempted in this journal")
            self._create_session_in_transaction()
            self._require_session_in_transaction()
            self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("operator_armed", "true"))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def begin_test_order_submission(self, cid: str):
        """Last atomic cancellation gate before the MARKET call; never retries after it."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            active = self.db.execute("SELECT 1 FROM commands WHERE command IN ('test_entry_long','test_entry_short') AND status='PROCESSING' LIMIT 1").fetchone()
            if (not active or not self.get("test_entry_reserved", False) or
                    self.get("test_entry_cancelled", False) or self.get("emergency_latched", False)):
                raise TestEntryCancelled("test_only_cancelled")
            if self.get("pending_id") != cid:
                raise RuntimeError("Test-only pending intent changed before dispatch")
            self._require_session_in_transaction()
            self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("test_entry_phase", '"DISPATCHING"'))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (now_ms(), "test_entry_dispatch_gate", json.dumps({"client_id": cid})))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _create_session_in_transaction(self):
        if self.get("session_started_ms") is None:
            current = now_ms()
            for key, value in (("session_started_ms", current), ("session_deadline_ms", current + SESSION_MS),
                               ("session_last_observed_ms", current), ("session_expired", False),
                               ("session_extended", False)):
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (current, "session_started", json.dumps({"deadline_ms": current + SESSION_MS})))

    def _require_session_in_transaction(self):
        current = now_ms()
        deadline = self.get("session_deadline_ms")
        last = self.get("session_last_observed_ms")
        if (deadline is None or self.get("session_expired", False) or current >= deadline or
                (last is not None and current < last - 1000)):
            raise RuntimeError("session_expired_or_clock_rollback")

    def session_tick(self):
        """Durably disarm on expiry or clock rollback; never alter exposure."""
        current = now_ms()
        deadline = self.get("session_deadline_ms")
        if deadline is None or self.get("session_expired", False):
            return False
        last = self.get("session_last_observed_ms", current)
        if current >= deadline or current < last - 1000:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                if not self.get("session_expired", False):
                    reason = "deadline" if current >= deadline else "clock_rollback"
                    for key, value in (("session_expired", True), ("operator_armed", False)):
                        self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))
                    self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                                    (current, "session_expired", json.dumps({"reason": reason, "deadline_ms": deadline})))
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
            return True
        # One durable high-water mark per second bounds clock rollback across restart.
        if current - last >= 1000:
            self.set("session_last_observed_ms", current)
        return False

    def require_session_for_dispatch(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self._require_session_in_transaction()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def extend_session_after_verification(self):
        """Caller must first verify journal and signed exchange FLAT."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            started = self.get("session_started_ms")
            if (started is None or self.get("session_extended", False) or
                    self.get("emergency_latched", False) or self.get("operator_armed", False) or
                    self.get("test_entry_reserved", False) or self.get("test_only_cycle", False) or
                    self.get("state") != "FLAT" or Decimal(str(self.get("position_qty", "0"))) != 0 or
                    self.get("pending_id") or self.get("stop_id") or self.unresolved() or
                    now_ms() >= started + MAX_SESSION_MS):
                raise RuntimeError("Session extension requires DISARMED, verified FLAT journal within 60 minutes")
            current = now_ms()
            if current < self.get("session_last_observed_ms", current) - 1000:
                raise RuntimeError("Clock rollback blocks session extension")
            for key, value in (("session_deadline_ms", started + MAX_SESSION_MS),
                               ("session_extended", True), ("session_expired", False),
                               ("session_last_observed_ms", current)):
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (current, "session_extended", json.dumps({"deadline_ms": started + MAX_SESSION_MS})))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def recover_commands(self):
        """Emergency is safe to retry; other interrupted commands need review."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("UPDATE commands SET status='PENDING',started_ms=NULL WHERE status='PROCESSING' AND command='emergency_stop'")
            self.db.execute("UPDATE commands SET status='UNCERTAIN',finished_ms=?,error='runner stopped during command' WHERE status='PROCESSING' AND command!='emergency_stop'", (now_ms(),))
            legacy = self.get("command")
            if legacy:
                self.db.execute("INSERT INTO commands(command,priority,status,created_ms) VALUES(?,?,?,?)",
                                (legacy, 100 if legacy == "emergency_stop" else 0, "PENDING", now_ms()))
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", ("command", "null"))
            if self.get("emergency_latched", False):
                self.db.execute("UPDATE commands SET status='REJECTED',finished_ms=?,error='invalidated by emergency stop' WHERE command IN ('start','resume','test_entry_long','test_entry_short') AND status='PENDING'", (now_ms(),))
            self.db.execute("UPDATE commands SET status='REJECTED',finished_ms=?,error='test-only command invalidated by restart' WHERE command IN ('test_entry_long','test_entry_short') AND status='PENDING'", (now_ms(),))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def claim_command(self):
        # Avoid a write transaction/commit on every idle event-loop poll.
        if not self.db.execute("SELECT 1 FROM commands WHERE status='PENDING' LIMIT 1").fetchone():
            return None
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT id,command FROM commands WHERE status='PENDING' ORDER BY priority DESC,id ASC LIMIT 1").fetchone()
            if row:
                self.db.execute("UPDATE commands SET status='PROCESSING',started_ms=? WHERE id=?", (now_ms(), row[0]))
            self.db.commit()
            return row
        except Exception:
            self.db.rollback()
            raise

    def finish_command(self, cid: int, *, error=None):
        status = "REJECTED" if error else "DONE"
        self.db.execute("UPDATE commands SET status=?,finished_ms=?,error=? WHERE id=? AND status='PROCESSING'",
                        (status, now_ms(), str(error) if error else None, cid))
        changed = self.db.execute("SELECT changes()").fetchone()[0]
        self.db.commit()
        if changed:
            self.event("control_result", command_id=cid, status=status, error=str(error) if error else None)

    def command_status(self, limit=20):
        return self.db.execute("SELECT id,command,status,created_ms,started_ms,finished_ms,error FROM commands ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def last_event(self, kind: str):
        row = self.db.execute("SELECT ts_ms,payload FROM events WHERE kind=? ORDER BY id DESC LIMIT 1", (kind,)).fetchone()
        return {"ts_ms": row[0], **json.loads(row[1])} if row else None

    def set(self, key: str, value):
        started = time.perf_counter()
        self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value, default=str)))
        self.db.commit()
        self._write_durations.append(("state_set", (time.perf_counter() - started) * 1000))

    def drain_write_timings(self):
        values, self._write_durations = self._write_durations, []
        return values

    def get(self, key: str, default=None):
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def intent(self, kind: str) -> str:
        cid = "art2_" + uuid4().hex[:27]
        self.db.execute("INSERT INTO intents VALUES(?,?,?,?)", (cid, kind, "CREATED", now_ms()))
        self.db.commit()
        self.event("intent", client_id=cid, intent_kind=kind)
        return cid

    def intent_status(self, cid: str, status: str):
        self.db.execute("UPDATE intents SET status=? WHERE client_id=?", (status, cid))
        self.db.commit()
        self.event("intent_status", client_id=cid, status=status)

    def unresolved(self):
        return self.db.execute("SELECT client_id,kind FROM intents WHERE status NOT IN ('FILLED','CANCELED','EXPIRED','EXPIRED_AFTER_FLAT_VERIFIED','REJECTED','EXPIRED_IN_MATCH')").fetchall()

    def intents(self):
        return self.db.execute("SELECT client_id,kind,status FROM intents").fetchall()

    def entry_attempts(self):
        return self.db.execute("SELECT COUNT(*) FROM intents WHERE kind='entry'").fetchone()[0]

    def intent_record(self, cid):
        return self.db.execute("SELECT kind,status FROM intents WHERE client_id=?", (cid,)).fetchone()

    def expected_algo_id(self, cid):
        for (raw,) in self.db.execute("SELECT payload FROM events WHERE kind='stop_ack' ORDER BY id DESC"):
            event = json.loads(raw)
            if event.get("client_id") == cid:
                return event.get("response", {}).get("algoId")
        return None

    def finish_stop_settlement(self, cid, strategy: dict, order: dict, algo: dict):
        """Atomically close the protective intent and local exposure after exchange proof."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.get("stop_id") != cid or self.get("position_qty", "0") == "0":
                raise RuntimeError("stop settlement local state changed")
            self.db.execute("UPDATE intents SET status='FILLED' WHERE client_id=? AND kind='protective_stop' AND status='ACTIVE'", (cid,))
            if self.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise RuntimeError("protective intent not active")
            old_state = self.get("state")
            for key, value in {"stop_id": None, "position_qty": "0", "position_side": 0,
                               "strategy": strategy, "state": "HALTED", "stop_fill_seen": False,
                               "stop_requires_review": False}.items():
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (now_ms(), "stop_settled", json.dumps({"client_id": cid,
                             "order_id": order.get("orderId"), "algo_id": algo.get("algoId"),
                             "quantity": order.get("executedQty"), "price": order.get("avgPrice")})))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (now_ms(), "transition", json.dumps({"old": old_state, "new": "HALTED",
                             "reason": "protective stop filled; exchange flat verified; operator review required"})))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def finish_verified_stop_expiry(self, cid: str, evidence: dict):
        """Local-only, atomic terminal classification after an independent signed audit."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if (self.get("state") != "HALTED" or self.get("stop_id") != cid or
                    Decimal(str(self.get("position_qty", "0"))) != 0 or self.get("pending_id") or
                    self.get("operator_armed", False)):
                raise RuntimeError("local recovery state changed")
            if (self.unresolved() != [(cid, "protective_stop")] or
                    self.db.execute("SELECT 1 FROM commands WHERE status IN ('PENDING','PROCESSING','UNCERTAIN') LIMIT 1").fetchone()):
                raise RuntimeError("competing intent or command during recovery")
            self.db.execute("UPDATE intents SET status='EXPIRED_AFTER_FLAT_VERIFIED' WHERE client_id=? AND kind='protective_stop' AND status='ACTIVE'", (cid,))
            if self.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise RuntimeError("protective stop intent no longer ACTIVE")
            price = Decimal(str(evidence["exit_avg_price"]))
            if price <= 0:
                raise RuntimeError("verified exit price missing")
            strategy = {"side": 0, "entry": None, "high": None, "low": None,
                        "flat_anchor": str(price), "flat_high": str(price), "flat_low": str(price)}
            for key, value in {"stop_id": None, "state": "HALTED", "operator_armed": False,
                               "stop_requires_review": False, "protective_stop_terminal_reason":
                               "EXPIRED_AFTER_FLAT_VERIFIED", "strategy": strategy,
                               "position_side": 0, "position_qty": "0"}.items():
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (now_ms(), "stop_expiry_recovered", json.dumps({"client_id": cid,
                             "terminal_reason": "EXPIRED_AFTER_FLAT_VERIFIED", "exchange_algo_status": "EXPIRED",
                             "delete_outcome": "UNKNOWN", "evidence": evidence}, sort_keys=True)))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def record_fill(self, order: dict):
        """Deduplicate fill and persist fee/PnL/event in one transaction."""
        if any(order.get(key) is None for key in ("s", "i", "t", "c", "l", "L", "n", "rp")) or str(order["t"]) == "0":
            raise ValueError("incomplete trade execution event")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            cursor = self.db.execute("INSERT OR IGNORE INTO fills VALUES(?,?,?)",
                                     (str(order["s"]), str(order["i"]), str(order["t"])))
            if cursor.rowcount == 0:
                self.db.commit()
                return None
            fee = Decimal(str(order["n"]))
            fees = Decimal(str(self.get("fees", "0"))) + fee
            realized = Decimal(str(self.get("realized", "0"))) + Decimal(str(order["rp"])) - fee
            for key, value in (("fees", fees), ("realized", realized)):
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value, default=str)))
            self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)",
                            (now_ms(), "fill", json.dumps({"client_id": order["c"], "order_id": order["i"],
                             "trade_id": order["t"], "quantity": order["l"], "price": order["L"],
                             "fee": str(fee), "realized": order["rp"]}, default=str)))
            self.db.commit()
            return fees, realized
        except Exception:
            self.db.rollback()
            raise


def now_ms() -> int:
    return time.time_ns() // 1_000_000


class DemoClient:
    """Fixed-host signed REST client. HTTP uncertainty is never retried as a new order."""
    def __init__(self, key: str, secret: str, *, transport=None):
        if not key or not secret:
            raise ValueError("Demo credentials required")
        self.key, self.secret = key, secret.encode()
        self.transport = transport or self._urlopen
        self.clock_offset_ms = 0

    @staticmethod
    def _urlopen(method, path, encoded, headers):
        url = DEMO_REST + path + ("?" + encoded if method == "GET" and encoded else "")
        body = encoded.encode() if method != "GET" and encoded else None
        req = Request(url, data=body, headers=headers, method=method)
        with urlopen(req, timeout=10) as response:
            return json.load(response)

    def call(self, method: str, path: str, params=None, *, signed=False, keyed=False):
        if not path.startswith("/fapi/") or method not in {"GET", "POST", "PUT", "DELETE"}:
            raise ValueError("Only Binance USD-M API paths permitted")
        p = dict(params or {})
        if signed:
            p.update(timestamp=now_ms() + self.clock_offset_ms, recvWindow=5000)
        encoded = urlencode(p)
        if signed:
            encoded += "&signature=" + hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()
        headers = {"X-MBX-APIKEY": self.key} if signed or keyed else {}
        try:
            return self.transport(method, path, encoded, headers)
        except (TimeoutError, URLError) as exc:
            if method != "GET":
                raise UncertainOrder(f"Unknown outcome for {path}; reconcile before any new request") from exc
            raise
        except HTTPError as exc:
            if method != "GET" and exc.code >= 500:
                raise UncertainOrder(f"HTTP {exc.code}: unknown order outcome") from exc
            raise

    def sync_time(self):
        before = now_ms()
        server = self.call("GET", "/fapi/v1/time")["serverTime"]
        self.clock_offset_ms = int(server) - (before + now_ms()) // 2
        if abs(self.clock_offset_ms) > 5000:
            raise RuntimeError("Clock skew exceeds recvWindow")

    def exchange_info(self):
        return self.call("GET", "/fapi/v1/exchangeInfo")

    def position_mode(self):
        return self.call("GET", "/fapi/v1/positionSide/dual", signed=True)

    def positions(self):
        return self.call("GET", "/fapi/v3/positionRisk", signed=True)

    def symbol_config(self, symbol):
        return self.call("GET", "/fapi/v1/symbolConfig", {"symbol": symbol}, signed=True)

    def account(self):
        return self.call("GET", "/fapi/v3/account", signed=True)

    def order(self, symbol, cid):
        return self.call("GET", "/fapi/v1/order", {"symbol": symbol, "origClientOrderId": cid}, signed=True)

    def open_orders(self, symbol=None):
        return self.call("GET", "/fapi/v1/openOrders", {"symbol": symbol} if symbol else {}, signed=True)

    def open_algo_orders(self, symbol=None):
        return self.call("GET", "/fapi/v1/openAlgoOrders", {"symbol": symbol} if symbol else {}, signed=True)

    def depth(self, symbol, limit=100):
        return self.call("GET", "/fapi/v1/depth", {"symbol": symbol, "limit": limit})

    def algo_order(self, cid):
        return self.call("GET", "/fapi/v1/algoOrder", {"clientAlgoId": cid}, signed=True)

    def all_orders(self, symbol, start_ms, end_ms):
        return self.call("GET", "/fapi/v1/allOrders", {"symbol": symbol, "startTime": start_ms,
                                                        "endTime": end_ms, "limit": 1000}, signed=True)

    def user_trades(self, symbol, start_ms, end_ms):
        return self.call("GET", "/fapi/v1/userTrades", {"symbol": symbol, "startTime": start_ms,
                                                         "endTime": end_ms, "limit": 1000}, signed=True)

    def market_order(self, symbol, side, quantity, cid, reduce_only=False):
        p = {"symbol": symbol, "side": side, "type": "MARKET", "quantity": str(quantity), "newClientOrderId": cid, "newOrderRespType": "ACK"}
        if reduce_only:
            p["reduceOnly"] = "true"
        return self.call("POST", "/fapi/v1/order", p, signed=True)

    def cancel_order(self, symbol, cid):
        return self.call("DELETE", "/fapi/v1/order", {"symbol": symbol, "origClientOrderId": cid}, signed=True)

    def stop_order(self, symbol, side, stop_price, cid):
        return self.call("POST", "/fapi/v1/algoOrder", {"algoType": "CONDITIONAL", "symbol": symbol,
             "side": side, "type": "STOP_MARKET", "triggerPrice": str(stop_price),
             "closePosition": "true", "workingType": "CONTRACT_PRICE", "clientAlgoId": cid}, signed=True)

    def cancel_algo(self, cid):
        return self.call("DELETE", "/fapi/v1/algoOrder", {"clientAlgoId": cid}, signed=True)

    def listen_key(self):
        return self.call("POST", "/fapi/v1/listenKey", keyed=True)["listenKey"]

    def keepalive(self):
        return self.call("PUT", "/fapi/v1/listenKey", keyed=True)

    def close_listen_key(self):
        return self.call("DELETE", "/fapi/v1/listenKey", keyed=True)


class ReadOnlyDemoClient(DemoClient):
    """Authenticated Demo client restricted to the preflight GET allowlist."""
    READ_ONLY_PATHS = {
        "/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/positionSide/dual",
        "/fapi/v1/symbolConfig", "/fapi/v3/account", "/fapi/v3/positionRisk",
        "/fapi/v1/openOrders", "/fapi/v1/openAlgoOrders", "/fapi/v1/algoOrder",
    }

    def call(self, method: str, path: str, params=None, *, signed=False, keyed=False):
        if method != "GET" or path not in self.READ_ONLY_PATHS:
            raise PermissionError(f"Read-only preflight rejected {method} {path}")
        return super().call(method, path, params, signed=signed, keyed=keyed)


def symbol_rules(info: dict, symbol: str) -> dict:
    item = next((s for s in info["symbols"] if s["symbol"] == symbol), None)
    if not item or item.get("contractType") != "PERPETUAL" or item.get("status") != "TRADING":
        raise ValueError("Symbol unavailable as Demo USDT perpetual")
    if "STOP_MARKET" not in item.get("orderTypes", []):
        raise ValueError("Demo exchangeInfo does not confirm STOP_MARKET capability")
    filters = {f["filterType"]: f for f in item["filters"]}
    market = filters.get("MARKET_LOT_SIZE", {})
    return {"step": Decimal(filters["LOT_SIZE"]["stepSize"]),
            "min_qty": Decimal(filters["LOT_SIZE"]["minQty"]),
            "max_qty": Decimal(filters["LOT_SIZE"].get("maxQty", "Infinity")),
            "market_step": Decimal(market["stepSize"]) if market else None,
            "market_min_qty": Decimal(market["minQty"]) if market else None,
            "market_max_qty": Decimal(market["maxQty"]) if market else None,
            "min_notional": Decimal(str(filters.get("MIN_NOTIONAL", {}).get("notional", "0"))),
            "tick": Decimal(filters["PRICE_FILTER"]["tickSize"])}


def test_market_quantity(rules: dict, price: Decimal, budget: Decimal) -> Decimal:
    """Conservative reference sizing; MARKET fill notional can exceed the budget."""
    lot_step, market_step = rules["step"], rules["market_step"]
    if not market_step or lot_step <= 0 or market_step <= 0 or rules["min_notional"] <= 0:
        raise ValueError("Current MARKET_LOT_SIZE and MIN_NOTIONAL filters are required")
    scale = 10 ** max(-lot_step.as_tuple().exponent, -market_step.as_tuple().exponent, 0)
    common_step = Decimal(math.lcm(int(lot_step * scale), int(market_step * scale))) / scale
    reference_with_buffer = price * Decimal("1.01")
    upper = min(budget / reference_with_buffer, rules["max_qty"], rules["market_max_qty"])
    qty = floor_step(upper, common_step)
    minimum = max(rules["min_qty"], rules["market_min_qty"])
    if qty < minimum or qty * price < rules["min_notional"] or qty * reference_with_buffer > budget:
        raise ValueError("No quantity passes current MARKET_LOT_SIZE, MIN_NOTIONAL and 6 USDT sizing checks")
    return qty


def entry_market_quality_reasons(*, bid, ask, quote_age_ms, tick_size, side, quantity,
                                 depth, max_spread_ticks=None, max_spread_bps=None,
                                 min_depth_coverage=Decimal("1"), max_impact_bps=None,
                                 quote_max_age_ms=None):
    """Fail-closed quality checks for a new MARKET entry; exits never call this."""
    reasons = []
    if bid is None or ask is None:
        return ["ENTRY_BLOCKED_INVALID_QUOTE", "QUOTE_MISSING"]
    if bid <= 0 or ask <= 0:
        return ["ENTRY_BLOCKED_INVALID_QUOTE", "QUOTE_NONPOSITIVE"]
    if ask <= bid:
        return ["ENTRY_BLOCKED_INVALID_QUOTE", "QUOTE_CROSSED"]
    if quote_age_ms is None:
        return ["ENTRY_BLOCKED_INVALID_QUOTE", "QUOTE_TIMESTAMP_INVALID"]
    if quote_max_age_ms is not None and (quote_age_ms is None or quote_age_ms > quote_max_age_ms):
        reasons.append("ENTRY_BLOCKED_STALE_DATA")
    spread_ticks = (ask - bid) / tick_size
    spread_bps = (ask - bid) / ((ask + bid) / 2) * Decimal("10000")
    if max_spread_ticks is not None and spread_ticks > max_spread_ticks:
        reasons.append("ENTRY_SKIPPED_MARKET_QUALITY")
    if max_spread_bps is not None and spread_bps > max_spread_bps:
        reasons.append("ENTRY_SKIPPED_MARKET_QUALITY")
    if not isinstance(depth, dict):
        return reasons + ["ENTRY_BLOCKED_INSUFFICIENT_DEPTH"]
    levels = depth.get("asks" if side == "LONG" else "bids") or []
    if not levels:
        return reasons + ["ENTRY_BLOCKED_INSUFFICIENT_DEPTH"]
    remaining, cost, covered = quantity, Decimal("0"), Decimal("0")
    for raw_price, raw_qty in levels:
        price_level, available = Decimal(str(raw_price)), Decimal(str(raw_qty))
        if price_level <= 0 or available <= 0:
            continue
        take = min(remaining, available)
        cost += take * price_level
        covered += take
        remaining -= take
        if remaining <= 0:
            break
    if remaining > 0:
        return reasons + ["ENTRY_BLOCKED_INSUFFICIENT_DEPTH"]
    coverage = covered / quantity if quantity else Decimal("0")
    if coverage < min_depth_coverage:
        reasons.append("ENTRY_BLOCKED_INSUFFICIENT_DEPTH")
    best = ask if side == "LONG" else bid
    vwap = cost / quantity
    impact = (vwap - best) / best * Decimal("10000") if side == "LONG" else (best - vwap) / best * Decimal("10000")
    if max_impact_bps is not None and impact > max_impact_bps:
        reasons.append("ENTRY_SKIPPED_MARKET_QUALITY")
    return list(dict.fromkeys(reasons))


def collect_test_preflight(client, symbol: str) -> dict:
    """Read-only REST work; safe to run while the market consumer keeps draining."""
    result = {"timings": {}, "values": {}, "completed_ms": None, "error_code": None}
    stages = (
        ("exchange_info", lambda: symbol_rules(client.exchange_info(), symbol)),
        ("position_mode", client.position_mode),
        ("symbol_config", lambda: client.symbol_config(symbol)),
        ("account", lambda: Decimal(str(client.account()["totalMarginBalance"]))),
        ("positions", client.positions),
        ("open_orders", client.open_orders),
        ("open_algo_orders", client.open_algo_orders),
    )
    for name, call in stages:
        started = time.monotonic()
        try:
            result["values"][name] = call()
        except Exception as exc:
            result["error_code"] = f"{name}_failed"
            result["error_type"] = type(exc).__name__
            result["timings"][name] = round((time.monotonic() - started) * 1000)
            break
        result["timings"][name] = round((time.monotonic() - started) * 1000)
        if name in {"account", "positions", "open_orders", "open_algo_orders"}:
            result["values"][name + "_checked_ms"] = now_ms()
    result["completed_ms"] = now_ms()
    return result


def demo_account_safety_gate(position_mode, symbol_config, positions, regular_orders, algo_orders, symbol):
    """Read-only prerequisite check; passing never authorizes an order."""
    config = symbol_config
    if isinstance(config, list):
        config = next((item for item in config if item.get("symbol") == symbol), {})
    reasons = []
    if position_mode.get("dualSidePosition") is not False:
        reasons.append("one_way_mode_required")
    if str(config.get("marginType", "")).upper() != "ISOLATED":
        reasons.append("isolated_margin_required")
    if str(config.get("leverage", "")) != "1":
        reasons.append("one_x_leverage_required")
    if any(Decimal(str(p.get("positionAmt", "0"))) != 0 for p in positions):
        reasons.append("open_position_present")
    if regular_orders:
        reasons.append("open_regular_order_present")
    if algo_orders:
        reasons.append("open_algo_order_present")
    return {"passed": not reasons, "blocking_reasons": reasons,
            "meaning": "read_only_account_prerequisites_only_not_order_authorization"}


def floor_step(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def stream_heartbeat_stale(last_heartbeat_mono: float, current_mono: float, timeout_s: float = 15) -> bool:
    """No trades alone is not a disconnected WebSocket; missing pong/traffic is."""
    return current_mono - last_heartbeat_mono > timeout_s


class DemoQuoteBuffer:
    """Demo bookTicker is telemetry only; never coalesce aggTrade or user events."""
    def __init__(self):
        self.count = 0
        self.first_ms = self.last_ms = None
        self.bid = self.ask = None

    def add(self, raw: str):
        msg = json.loads(raw)
        if msg.get("e") != "bookTicker":
            raise ValueError("Unexpected Demo quote event")
        stamp = int(msg["E"])
        bid, ask = Decimal(msg["b"]), Decimal(msg["a"])
        if bid <= 0 or ask < bid:
            raise ValueError("Invalid Demo quote")
        if not self.count:
            self.first_ms = stamp
        self.count += 1
        self.last_ms, self.bid, self.ask = stamp, bid, ask

    def drain(self):
        if not self.count:
            return None
        value = {"count": self.count, "first_event_ms": self.first_ms,
                 "last_event_ms": self.last_ms, "bid": self.bid, "ask": self.ask}
        self.__init__()
        return value


def latency_summary(values):
    if not values:
        return {"count": 0}
    ordered = sorted(values)
    return {"count": len(values), "median_ms": round(statistics.median(ordered), 2),
            "p95_ms": round(ordered[math.ceil(.95 * len(ordered)) - 1], 2),
            "p99_ms": round(ordered[math.ceil(.99 * len(ordered)) - 1], 2),
            "max_ms": round(ordered[-1], 2)}


class PipelineStats:
    def __init__(self):
        self.samples = {s: {"queue_wait": [], "processing": [], "depth": []}
                        for s in ("market", "quote", "user")}

    def record(self, source, queue_wait_ms, processing_ms, depth):
        row = self.samples[source]
        row["queue_wait"].append(queue_wait_ms)
        row["processing"].append(processing_ms)
        row["depth"].append(depth)

    def drain(self):
        result = {source: {"queue_wait_ms": latency_summary(row["queue_wait"]),
                           "processing_ms": latency_summary(row["processing"]),
                           "max_queue_depth": max(row["depth"], default=0)}
                  for source, row in self.samples.items()}
        self.__init__()
        return result


async def next_stream_item(user_inbox: asyncio.Queue, market_inbox: asyncio.Queue):
    """Prioritize execution events while retaining FIFO order within each source."""
    if not user_inbox.empty():
        return user_inbox.get_nowait()
    try:
        return await asyncio.wait_for(market_inbox.get(), timeout=0.05)
    except asyncio.TimeoutError:
        return user_inbox.get_nowait() if not user_inbox.empty() else None


def process_market_message(engine, msg, received_ms, dequeued_ms, queue_wait_ms, queue_size):
    """Timestamp actual strategy processing in the worker, never WebSocket receive."""
    engine.on_market(Decimal(msg["p"]), int(msg["E"]), received_ms,
                     dequeued_ms=dequeued_ms, queue_wait_ms=queue_wait_ms,
                     queue_size=queue_size, processed_ms=now_ms())


def runner_process_alive(pid: int) -> bool:
    """OS process evidence, combined with a fresh runner heartbeat by status()."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def runtime_status(journal: Journal, cfg: Settings, *, checked_ms=None, process_probe=runner_process_alive):
    checked_ms = checked_ms if checked_ms is not None else now_ms()
    snapshot = journal.get("runtime_snapshot", {})
    heartbeat_ms = snapshot.get("runner_heartbeat_ms")
    age = max(0, checked_ms - heartbeat_ms) if isinstance(heartbeat_ms, int) else None
    alive = bool(age is not None and age <= 3000 and not snapshot.get("runner_stopped") and
                 process_probe(snapshot.get("runner_pid")))
    result = dict(snapshot)
    result.update(mode=cfg.mode, symbol=cfg.symbol, runner_alive=alive,
                  runner_heartbeat_age_ms=age, runner_heartbeat_ms=heartbeat_ms,
                  runtime_snapshot_valid=alive, last_market_issue=journal.get("last_market_issue"),
                  commands=journal.command_status(), unresolved_intents=journal.unresolved())
    result.update(session_status(journal, checked_ms))
    if not alive:
        stop_id = journal.get("stop_id")
        terminal_reason = journal.get("protective_stop_terminal_reason")
        result.update(state=journal.get("state", "HALTED"),
                      position_qty=str(journal.get("position_qty", "0")),
                      position_side=journal.get("position_side", 0),
                      protective_stop_id=stop_id,
                      protective_stop_status=("EXPIRED" if terminal_reason == "EXPIRED_AFTER_FLAT_VERIFIED"
                                              else None if not stop_id else "UNVERIFIED"),
                      protective_stop_terminal_reason=terminal_reason,
                      pending_id=journal.get("pending_id"), pending_order_status=None,
                      orders=journal.get("orders", 0), fees=str(journal.get("fees", "0")),
                      realized=str(journal.get("realized", "0")),
                      emergency_latched=journal.get("emergency_latched", False),
                      new_entries=False, operator_armed=False, entry_eligible=False,
                      exchange_verified=False, needs_fresh_anchor=True,
                      last_valid_market_age_ms=None,
                      entry_blocking_reasons=["runner_not_confirmed"])
    else:
        last_market = snapshot.get("last_valid_market_wall_ms")
        result["last_valid_market_age_ms"] = max(0, checked_ms - last_market) if isinstance(last_market, int) else None
        if not journal.get("operator_armed", False):
            result["operator_armed"] = False
            result["new_entries"] = False
            result["entry_eligible"] = False
            reasons = list(result.get("entry_blocking_reasons", []))
            if "operator_disarmed" not in reasons: reasons.append("operator_disarmed")
            result["entry_blocking_reasons"] = reasons
        if result["last_valid_market_age_ms"] is None or result["last_valid_market_age_ms"] > cfg.stale_ms:
            result["entry_eligible"] = False
            reasons = list(result.get("entry_blocking_reasons", []))
            if "market_price_not_fresh" not in reasons: reasons.append("market_price_not_fresh")
            result["entry_blocking_reasons"] = reasons
        if result["session_expired"]:
            result["entry_eligible"] = False
            result["operator_armed"] = False
            result["new_entries"] = False
            reasons = list(result.get("entry_blocking_reasons", []))
            if "session_expired" not in reasons: reasons.append("session_expired")
            result["entry_blocking_reasons"] = reasons
    return result


def session_status(journal: Journal, checked_ms: int | None = None):
    current = checked_ms if checked_ms is not None else now_ms()
    started = journal.get("session_started_ms")
    deadline = journal.get("session_deadline_ms")
    expired = bool(journal.get("session_expired", False) or
                   (deadline is not None and current >= deadline) or
                   (journal.get("session_last_observed_ms") is not None and
                    current < journal.get("session_last_observed_ms") - 1000))
    return {"session_started_ms": started, "session_deadline_ms": deadline,
            "session_remaining_ms": max(0, deadline - current) if deadline is not None and not expired else 0 if deadline is not None else None,
            "session_expired": expired, "session_extended": journal.get("session_extended", False)}


def publish_runtime(engine, runner_id: str, *, stopped=False):
    snapshot = engine.status()
    snapshot.update(runner_id=runner_id, runner_pid=os.getpid(),
                    runner_heartbeat_ms=now_ms(), runner_stopped=stopped)
    engine.journal.set("runtime_snapshot", snapshot)


def stop_trigger(entry: Decimal, tick: Decimal, side: int) -> Decimal:
    raw = entry * (Decimal("0.99") if side == 1 else Decimal("1.01"))
    rounding = ROUND_DOWN if side == 1 else ROUND_UP
    return (raw / tick).to_integral_value(rounding=rounding) * tick


class Strategy:
    """ART V2 signal logic; all thresholds anchored to observed flat/entry prices."""
    def __init__(self):
        self.flat_anchor = self.flat_high = self.flat_low = None
        self.side = 0
        self.entry = self.high = self.low = None

    def flat(self, price: Decimal):
        self.side = 0
        self.entry = self.high = self.low = None
        self.flat_anchor = self.flat_high = self.flat_low = price

    def filled_entry(self, side: int, price: Decimal):
        self.side = side
        self.entry = self.high = self.low = price

    def observe(self, price: Decimal):
        if self.flat_anchor is None:
            self.flat(price)
            return None
        if self.side == 0:
            self.flat_high = max(self.flat_high, price)
            self.flat_low = min(self.flat_low, price)
            threshold = self.flat_anchor * Decimal("0.02")
            long = price - self.flat_low >= threshold
            short = self.flat_high - price >= threshold
            return "LONG" if long and not short else "SHORT" if short and not long else None
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        threshold = self.entry * Decimal("0.01")
        if self.side == 1 and price <= self.high - threshold:
            return "EXIT"
        if self.side == -1 and price >= self.low + threshold:
            return "EXIT"
        return None


class Engine:
    def __init__(self, settings: Settings, journal: Journal, client: DemoClient | None = None):
        self.cfg, self.journal, self.client = settings, journal, client
        if settings.mode == "DEMO_TRADING" and client is None:
            raise ValueError("Demo client required")
        if settings.mode == "LIVE_SHADOW" and client is not None:
            raise ValueError("Shadow must have no authenticated client")
        self.strategy = Strategy()
        self.state = "HALTED"
        self.prior_state = journal.get("state")
        self.rules = None
        self.position_qty = Decimal(str(journal.get("position_qty", "0")))
        self.position_side = int(journal.get("position_side", 0))
        self.pending_id = journal.get("pending_id")
        self.pending_kind = journal.get("pending_kind")
        self.pending_created_ms = journal.get("pending_created_ms")
        self.stop_id = journal.get("stop_id")
        self.exchange_verified = False
        self.periodic_reconcile_pending = False
        self.protective_stop_status = None
        self.pending_order_status = None
        self.last_market_ms = 0
        self.last_market_mono = 0.0
        self.last_market_event_ms = 0
        self.last_price = None
        self.quote_bid = None
        self.quote_ask = None
        self.quote_event_ms = 0
        self.quote_received_ms = 0
        self.entry_quality_pending = False
        self._entry_guard_lock = threading.RLock()
        self._entry_guard_cancel = threading.Event()
        self._entry_guard_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="entry-quality")
        self._entry_quality_future = None
        self.needs_fresh_anchor = True
        self.consecutive_stale_market = 0
        self.orders = int(journal.get("orders", 0))
        self.entry_requests = int(journal.get("entry_requests", 0))
        self.request_attempts = int(journal.get("request_attempts", 0))
        self.fees = Decimal(str(journal.get("fees", "0")))
        self.realized = Decimal(str(journal.get("realized", "0")))
        self.session_start_equity = None
        self.new_entries = False
        self.operator_armed = False
        self.shadow_pending = None
        self.shadow_entry = None
        self.shadow_pnl = Decimal(str(journal.get("shadow_pnl", "0")))
        saved = journal.get("strategy", {})
        for key in ("flat_anchor", "flat_high", "flat_low", "entry", "high", "low"):
            if saved.get(key) is not None:
                setattr(self.strategy, key, Decimal(saved[key]))
        self.strategy.side = int(saved.get("side", 0))

    def record_request_attempt(self, kind: str):
        self.request_attempts += 1
        self.journal.set("request_attempts", self.request_attempts)
        if kind == "entry":
            self.entry_requests += 1
            self.journal.set("entry_requests", self.entry_requests)

    def save_strategy(self):
        self.journal.set("strategy", {key: str(getattr(self.strategy, key)) if getattr(self.strategy, key) is not None else None
                                      for key in ("flat_anchor", "flat_high", "flat_low", "entry", "high", "low")} |
                         {"side": self.strategy.side})

    def set_pending(self, cid=None, kind=None):
        self.pending_id, self.pending_kind = cid, kind
        self.pending_created_ms = now_ms() if cid else None
        self.journal.set("pending_id", cid)
        self.journal.set("pending_kind", kind)
        self.journal.set("pending_created_ms", self.pending_created_ms)

    def set_stop(self, cid=None):
        self.stop_id = cid
        self.journal.set("stop_id", cid)

    def expected_stop_side(self, cid):
        """Use the durable placement intent, including after local exposure becomes flat."""
        row = self.journal.db.execute(
            "SELECT payload FROM events WHERE kind='stop_request' AND json_extract(payload,'$.client_id')=? ORDER BY id DESC LIMIT 1",
            (cid,)).fetchone()
        return json.loads(row[0]).get("side") if row else None

    def set_position(self, signed: Decimal):
        self.position_qty = abs(signed)
        self.position_side = 1 if signed > 0 else -1 if signed < 0 else 0
        self.journal.set("position_qty", self.position_qty)
        self.journal.set("position_side", self.position_side)

    def halt(self, reason: str):
        self.new_entries = False
        self.operator_armed = False
        self.journal.set("operator_armed", False)
        self.exchange_verified = False
        self.transition("HALTED", reason)

    def transition(self, state: str, reason: str):
        old = self.state
        if state == "HALTED":
            self.new_entries = False
            self.operator_armed = False
            self.journal.set("operator_armed", False)
            self.exchange_verified = False
        self.state = state
        self.journal.set("state", state)
        self.journal.event("transition", old=old, new=state, reason=reason)

    def initialize(self):
        cfg_data = {k: str(v) for k, v in asdict(self.cfg).items()}
        self.journal.event("run_metadata", strategy_version="ART_V2_E200_D100",
                           config_version=hashlib.sha256(json.dumps(cfg_data, sort_keys=True).encode()).hexdigest()[:16],
                           environment=self.cfg.mode, symbol=self.cfg.symbol, config=cfg_data)
        if self.cfg.mode == "LIVE_SHADOW":
            self.transition("FLAT", "shadow start")
            return
        self.client.sync_time()
        self.rules = symbol_rules(self.client.exchange_info(), self.cfg.symbol)
        if self.client.position_mode().get("dualSidePosition") is not False:
            raise RuntimeError("One-way position mode required; no automatic account changes")
        symbol_config = self.client.symbol_config(self.cfg.symbol)
        if isinstance(symbol_config, list):
            symbol_config = next((x for x in symbol_config if x.get("symbol") == self.cfg.symbol), {})
        if symbol_config.get("marginType", "").lower() != "isolated" or int(symbol_config.get("leverage", 0)) != 1:
            raise RuntimeError("Configure isolated margin and 1x leverage in Demo before starting")
        account = self.client.account()
        self.session_start_equity = Decimal(str(account["totalMarginBalance"]))
        if self.journal.get("emergency_latched", False):
            self.halt("Emergency Stop latched; reset requires supervised reconciliation")
        elif self.reconcile() and self.position_qty == 0 and not self.pending_id and self.prior_state is None:
            self.transition("FLAT", "exchange flat and reconciled; entries disabled")
        else:
            self.halt("restart requires explicit resume after reconciliation")

    def on_user_event(self, msg: dict):
        self.journal.event("user_stream", message=msg)
        if msg.get("e") == "ORDER_TRADE_UPDATE":
            order = msg.get("o", {})
            known = self.journal.intent_record(order.get("c"))
            if order.get("x") == "TRADE" and (order.get("s") != self.cfg.symbol or known is None):
                self.halt("unmatched execution event; supervised reconciliation")
                return
            if self.stop_id and order.get("c") == self.stop_id and (
                    order.get("s") != self.cfg.symbol or
                    order.get("S") != self.expected_stop_side(self.stop_id) or
                    order.get("R") is not True or order.get("cp") is not True):
                self.journal.set("stop_requires_review", True)
                self.halt("protective stop execution identity mismatch")
                return
            if order.get("x") == "TRADE" and order.get("s") == self.cfg.symbol:
                try:
                    recorded = self.journal.record_fill(order)
                    if recorded is not None:
                        self.fees, self.realized = recorded
                except Exception as exc:
                    self.halt("fill journal uncertain; supervised reconciliation")
                    self.journal.event("error", error_kind="fill_journal", error=str(exc))
                    return
            if self.stop_id and order.get("c") == self.stop_id:
                if order.get("X") == "FILLED":
                    self.journal.set("stop_fill_seen", True)
                    self.halt("protective stop filled; verifying exchange terminal state")
                    self.settle_protective_stop()
                elif order.get("X") in TERMINAL or order.get("X") == "PARTIALLY_FILLED":
                    self.journal.set("stop_requires_review", True)
                    self.halt("protective stop partial or terminal outcome requires supervised review")
            if self.pending_id and order.get("c") == self.pending_id:
                self.reconcile_pending()
        elif msg.get("e") == "ACCOUNT_UPDATE":
            if msg.get("a", {}).get("m") == "FUNDING_FEE":
                self.journal.event("funding", event_ms=msg.get("E"), balances=msg.get("a", {}).get("B", []))
            for balance in msg.get("a", {}).get("B", []):
                if balance.get("a") == "USDT":
                    self.journal.event("balance", balance=balance)
            changed = msg.get("a", {}).get("P", [])
            self.journal.event("position_update", positions=changed)
            if any(p.get("s") == self.cfg.symbol for p in changed) and self.cfg.mode == "DEMO_TRADING" and not self.pending_id:
                if self.stop_id and any(p.get("s") == self.cfg.symbol and Decimal(str(p.get("pa", "0"))) == 0 for p in changed):
                    self.halt("flat account update before protective stop terminal proof")
                    if not self.journal.get("stop_fill_seen", False):
                        self.journal.set("stop_requires_review", True)
                    self.settle_protective_stop()
                else:
                    self.reconcile()
        elif msg.get("e") == "listenKeyExpired":
            self.halt("user stream expired")
        elif msg.get("e") == "ALGO_UPDATE":
            algo = msg.get("o", {})
            if not self.stop_id:
                completed = self.journal.intent_record(algo.get("caid"))
                if (completed == ("protective_stop", "FILLED") and algo.get("X") in {"TRIGGERING", "TRIGGERED", "FINISHED"}) or (
                        completed == ("protective_stop", "CANCELED") and algo.get("X") == "CANCELED") or (
                        completed == ("protective_stop", "EXPIRED_AFTER_FLAT_VERIFIED") and algo.get("X") == "EXPIRED"):
                    return  # late duplicate event after verified fill or local cancellation
            if not self.stop_id or algo.get("caid") != self.stop_id or algo.get("s") != self.cfg.symbol:
                self.halt("unmatched Algo update; supervised reconciliation")
                return
            if (algo.get("o") != "STOP_MARKET" or algo.get("cp") is not True or
                    algo.get("S") != self.expected_stop_side(self.stop_id) or
                    (self.journal.expected_algo_id(self.stop_id) is not None and
                     str(algo.get("aid")) != str(self.journal.expected_algo_id(self.stop_id)))):
                self.halt("protective Algo identity/side mismatch")
                return
            status = algo.get("X")
            if status in {"NEW", "WORKING"}:
                return
            if status in {"TRIGGERING", "TRIGGERED", "FINISHED"}:
                self.halt("protective Algo triggered; verifying exchange terminal state")
                self.settle_protective_stop()
                return
            self.halt("protective Algo rejected/canceled/expired or unknown status")
        elif msg.get("e") in {"STRATEGY_UPDATE", "CONDITIONAL_ORDER_TRIGGER_REJECT"}:
            self.halt("protective order update requires reconciliation")
            if self.cfg.mode == "DEMO_TRADING":
                self.reconcile()

    def settle_protective_stop(self, *, allow_review=False):
        """Close local exposure only from matching terminal exchange evidence; never send an order."""
        if self.cfg.mode != "DEMO_TRADING" or not self.stop_id or not self.position_qty or self.pending_id:
            return False
        if not allow_review and (self.journal.get("stop_requires_review", False) or
                                 not self.journal.get("stop_fill_seen", False)):
            return False
        cid = self.stop_id
        try:
            algo = self.client.algo_order(cid)
            if algo.get("algoStatus") != "FINISHED":
                return False
            order = self.client.order(self.cfg.symbol, cid)
            positions = [p for p in self.client.positions() if Decimal(str(p["positionAmt"])) != 0]
            regular = self.client.open_orders()
            algos = self.client.open_algo_orders()
            self.journal.event("stop_settlement_snapshot", algo=algo, order=order,
                               positions=positions, open_orders=regular, open_algos=algos)
            if (algo.get("clientAlgoId") != cid or algo.get("algoStatus") != "FINISHED" or
                    algo.get("orderType") != "STOP_MARKET" or algo.get("closePosition") is not True or
                    algo.get("side") != self.expected_stop_side(cid) or
                    (self.journal.expected_algo_id(cid) is not None and
                     str(algo.get("algoId")) != str(self.journal.expected_algo_id(cid)))):
                return False
            if (order.get("clientOrderId") != cid or order.get("status") != "FILLED" or
                    order.get("side") != algo.get("side") or order.get("reduceOnly") is not True or
                    Decimal(str(order.get("executedQty", "0"))) != self.position_qty or
                    Decimal(str(order.get("avgPrice", "0"))) <= 0):
                return False
            if positions or regular or algos:
                return False
            flat_strategy = Strategy()
            flat_strategy.__dict__.update(self.strategy.__dict__)
            flat_strategy.flat(Decimal(str(order["avgPrice"])))
            saved_strategy = {key: str(getattr(flat_strategy, key)) if getattr(flat_strategy, key) is not None else None
                              for key in ("flat_anchor", "flat_high", "flat_low", "entry", "high", "low")}
            saved_strategy["side"] = flat_strategy.side
            self.journal.finish_stop_settlement(cid, saved_strategy, order, algo)
            self.strategy = flat_strategy
            self.stop_id = None
            self.position_qty = Decimal("0")
            self.position_side = 0
            self.new_entries = False
            self.exchange_verified = False
            self.state = "HALTED"
            return True
        except Exception as exc:
            self.halt("protective stop settlement uncertain; supervised recovery")
            self.journal.event("error", error_kind="stop_settlement", error=str(exc))
            return False

    def start(self, command_id=None):
        if self.journal.get("test_entry_reserved", False) or self.journal.get("test_only_cycle", False):
            raise RuntimeError("Start blocked: test-only cycle reserved in this journal")
        if self.journal.get("emergency_latched", False):
            raise RuntimeError("Emergency Stop latched; confirmed reset and reconciliation required")
        if self.state != "FLAT":
            raise RuntimeError(f"Start blocked: state={self.state}; explicit recovery/resume required")
        if self.cfg.mode == "DEMO_TRADING" and self.journal.entry_attempts():
            raise RuntimeError("Start blocked: one Entry already attempted in this journal")
        if self.journal.get("session_expired", False) or (self.journal.get("session_deadline_ms") is not None and now_ms() >= self.journal.get("session_deadline_ms")):
            raise RuntimeError("Start blocked: session_expired")
        if self.needs_fresh_anchor or self.strategy.flat_anchor is None:
            raise RuntimeError("Start blocked: fresh market anchor missing")
        if not self.last_market_mono or (time.monotonic() - self.last_market_mono) * 1000 > self.cfg.stale_ms:
            raise RuntimeError("Start blocked: latest valid market price is not fresh")
        if self.cfg.mode == "DEMO_TRADING" and not self.reconcile():
            raise RuntimeError("Start blocked: exchange reconciliation failed")
        if self.state != "FLAT" or self.pending_id or not self.exchange_verified and self.cfg.mode == "DEMO_TRADING":
            raise RuntimeError("Start blocked: FLAT state or exchange verification changed during reconciliation")
        self.journal.arm_strategy_if_allowed(command_id)
        self.new_entries = True
        self.operator_armed = True
        self.journal.event("control", command="start")

    def update_config(self, new_settings: Settings):
        if self.state != "FLAT" or self.position_qty or self.pending_id or self.needs_fresh_anchor:
            raise RuntimeError("Config update requires confirmed FLAT state and fresh market anchor")
        if new_settings.mode != self.cfg.mode or new_settings.symbol != self.cfg.symbol:
            raise RuntimeError("Mode/symbol change requires a new process and journal")
        if new_settings.db_path != self.cfg.db_path:
            raise RuntimeError("Journal path cannot change in a running process")
        self.cfg = new_settings
        self.journal.event("control", command="update_config", settings=new_settings.__dict__)

    def stop_new_entries(self):
        self.new_entries = False
        self.operator_armed = False
        self.journal.set("operator_armed", False)
        self.journal.event("control", command="stop_new_entries")

    def session_tick(self):
        if self.cfg.mode != "DEMO_TRADING":
            return
        if self.journal.session_tick():
            self.new_entries = False
            self.operator_armed = False

    def extend_session(self):
        if self.cfg.mode != "DEMO_TRADING" or self.state != "FLAT" or self.new_entries or self.operator_armed:
            raise RuntimeError("Extension requires DISARMED Demo FLAT state")
        if self.position_qty or self.pending_id or self.stop_id or self.journal.unresolved():
            raise RuntimeError("Extension requires clean FLAT journal")
        if not self.reconcile() or not self.exchange_verified or self.state != "FLAT":
            raise RuntimeError("Extension requires signed exchange FLAT reconciliation")
        self.journal.extend_session_after_verification()

    def risk_blocking_reasons(self, equity: Decimal | None = None):
        reasons = []
        if self.orders >= self.cfg.max_orders: reasons.append("order_limit_reached")
        if self.fees >= self.cfg.max_fee_budget: reasons.append("fee_budget_reached")
        if self.cfg.mode == "DEMO_TRADING":
            equity = equity if equity is not None else Decimal(str(self.client.account()["totalMarginBalance"]))
            if self.session_start_equity - equity >= self.cfg.max_session_loss: reasons.append("session_loss_limit")
            if equity < self.cfg.max_notional: reasons.append("insufficient_equity")
        return reasons

    def _risk_ok(self, price: Decimal):
        return not self.risk_blocking_reasons()

    def test_dispatch_reasons(self, cid: str):
        reasons = []
        if self.state != "ENTRY_PENDING" or self.pending_id != cid: reasons.append("entry_intent_changed")
        if self.position_qty or self.stop_id: reasons.append("exchange_exposure_changed")
        if not self.exchange_verified: reasons.append("exchange_not_verified")
        if self.journal.get("test_entry_cancelled", False) or self.journal.get("emergency_latched", False):
            reasons.append("test_only_cancelled")
        if self.operator_armed or self.new_entries: reasons.append("strategy_armed")
        if session_status(self.journal)["session_expired"]: reasons.append("session_expired")
        if self.needs_fresh_anchor or self.last_price is None or not self.last_market_mono or (time.monotonic() - self.last_market_mono) * 1000 > self.cfg.stale_ms:
            reasons.append("market_price_not_fresh")
        if {pending for pending, _ in self.journal.unresolved()} - {cid}:
            reasons.append("competing_intent")
        return reasons

    def strategy_dispatch_reasons(self, cid: str):
        reasons = []
        if self.state != "ENTRY_PENDING" or self.pending_id != cid: reasons.append("entry_intent_changed")
        if not self.operator_armed or not self.new_entries or not self.journal.get("operator_armed", False):
            reasons.append("operator_disarmed")
        if self.journal.get("emergency_latched", False): reasons.append("emergency_latched")
        if not self.exchange_verified or self.position_qty or self.stop_id: reasons.append("exchange_not_flat_verified")
        if self.needs_fresh_anchor or not self.last_market_mono or (time.monotonic() - self.last_market_mono) * 1000 > self.cfg.stale_ms:
            reasons.append("market_price_not_fresh")
        if self.journal.entry_attempts() != 1 or {pending for pending, _ in self.journal.unresolved()} - {cid}:
            reasons.append("competing_or_repeat_entry")
        # The current request is already reserved/accounted when this final
        # dispatch gate runs; reject only requests beyond the budget.
        if self.entry_requests > self.cfg.entry_request_budget: reasons.append("entry_request_budget_exhausted")
        return reasons

    def invalidate_market(self, reason: str, *, force_halt=False):
        self.needs_fresh_anchor = True
        self.last_market_ms = 0
        self.last_market_mono = 0.0
        if force_halt or self.state in {"LONG", "SHORT", "ENTRY_PENDING", "EXIT_PENDING"}:
            self.halt(reason)

    def market_inactive(self, checked_ms: int):
        if self.last_market_ms and checked_ms - self.last_market_ms > self.cfg.stale_ms and not self.needs_fresh_anchor:
            self.invalidate_market("market has no fresh trade price")
            self.journal.set("last_market_issue", {"reason": "market_inactive", "checked_ms": checked_ms,
                                                   "last_event_ms": self.last_market_event_ms})
            self.journal.event("market_inactive", last_event_ms=self.last_market_event_ms,
                               last_processed_ms=self.last_market_ms, checked_ms=checked_ms)

    def on_market(self, price: Decimal, event_ms: int, received_ms: int | None = None,
                  *, dequeued_ms: int | None = None, queue_wait_ms: int = 0, queue_size: int = 0,
                  processed_ms: int | None = None):
        processed_ms = processed_ms if processed_ms is not None else received_ms if received_ms is not None else now_ms()
        received_ms = received_ms if received_ms is not None else processed_ms
        offset = getattr(self.client, "clock_offset_ms", 0) if self.client else 0
        age_ms = processed_ms + offset - event_ms
        invalid = price <= 0 or age_ms < -1000
        out_of_order = bool(self.last_market_event_ms and event_ms < self.last_market_event_ms)
        stale = age_ms > self.cfg.stale_ms
        backlog = queue_wait_ms > self.cfg.stale_ms
        if invalid or out_of_order or stale or backlog:
            self.consecutive_stale_market += 1
            reason = "invalid_clock_or_price" if invalid else "out_of_order" if out_of_order else "queue_backlog" if backlog else "event_too_old"
            self.invalidate_market("market event invalid/stale", force_halt=invalid or backlog or self.consecutive_stale_market >= 3)
            self.journal.set("last_market_issue", {"reason": reason, "event_ms": event_ms,
                                                   "processed_ms": processed_ms, "total_age_ms": age_ms})
            self.journal.event("stale_market", reason=reason, event_ms=event_ms,
                               received_ms=received_ms, dequeued_ms=dequeued_ms,
                               processed_ms=processed_ms, exchange_to_receive_ms=received_ms + offset - event_ms,
                               queue_wait_ms=queue_wait_ms, dequeue_to_process_ms=(processed_ms - dequeued_ms if dequeued_ms is not None else None),
                               total_age_ms=age_ms, clock_offset_ms=offset, queue_size=queue_size,
                               consecutive=self.consecutive_stale_market)
            return
        if self.needs_fresh_anchor and self.state == "FLAT":
            self.strategy.flat(price)
            self.save_strategy()
        self.needs_fresh_anchor = False
        self.consecutive_stale_market = 0
        self.last_market_ms, self.last_market_event_ms, self.last_price = processed_ms, event_ms, price
        self.last_market_mono = time.monotonic()
        self.journal.telemetry("market", event_ms, price=price)
        if self.state not in {"FLAT", "LONG", "SHORT"}:
            return
        if self.cfg.mode == "DEMO_TRADING" and not self.exchange_verified:
            if not self.periodic_reconcile_pending:
                self.halt("market signal before exchange verification")
                return
            if self.state == "FLAT":
                return  # Keep the anchor current, but never open from an unverified snapshot.
        signal = self.strategy.observe(price)
        if not signal:
            return
        if signal == "EXIT":
            self.journal.event("signal", signal=signal, price=price, event_ms=event_ms)
            if self.cfg.mode == "DEMO_TRADING":
                self.close_position()
            else:
                self.shadow_pending = ("EXIT", received_ms + 1000)
                self.transition("EXIT_PENDING", "shadow exit waits for quote")
            return
        if self.entry_blocking_reasons():
            return
        self.journal.event("signal", signal=signal, price=price, event_ms=event_ms)
        self.submit_entry(signal, price, event_ms, received_ms=processed_ms)

    def _entry_quality_enabled(self):
        return self.cfg.mode == "DEMO_TRADING" and any((
            self.cfg.entry_max_spread_ticks is not None,
            self.cfg.entry_max_spread_bps is not None,
            self.cfg.entry_max_estimated_impact_bps is not None,
            self.cfg.entry_quote_max_age_ms is not None))

    def _quality_worker(self, signal, event_ms, received_ms):
        snapshot_ms = now_ms()
        diagnostics = {
            "candidate_event_ms": event_ms,
            "side": signal,
            "last_price_present": False,
            "quote_bid_present": False,
            "quote_ask_present": False,
            "quote_receive_age_ms": None,
            "quote_event_age_ms": None,
            "quote_revision": None,
            "worker_snapshot_ms": snapshot_ms,
            "worker_scheduling_delay_ms": max(0, snapshot_ms - received_ms) if received_ms else None,
            "depth_attempted": False,
        }
        try:
            if self._entry_guard_cancel.is_set():
                return (["entry_guard_cancelled"], event_ms, received_ms, diagnostics)
            with self._entry_guard_lock:
                quote = (self.quote_bid, self.quote_ask, self.quote_event_ms)
                quote_received_ms = self.quote_received_ms
                price = self.last_price
            diagnostics.update({
                "last_price_present": price is not None,
                "quote_bid_present": quote[0] is not None,
                "quote_ask_present": quote[1] is not None,
                "quote_revision": quote[2] or None,
                "quote_receive_age_ms": max(0, snapshot_ms - quote_received_ms) if quote_received_ms else None,
                "quote_event_age_ms": max(0, snapshot_ms - quote[2]) if quote[2] else None,
            })
            if price is None:
                return (["ENTRY_BLOCKED_INVALID_QUOTE", "QUOTE_PRICE_MISSING"], event_ms, received_ms, diagnostics)
            if quote[0] is None or quote[1] is None:
                return (["ENTRY_BLOCKED_INVALID_QUOTE", "QUOTE_MISSING"], event_ms, received_ms, diagnostics)
            else:
                qty = floor_step(self.cfg.max_notional / price, self.rules["step"])
                diagnostics["depth_attempted"] = True
                depth = self.client.depth(self.cfg.symbol, 100)
                if self._entry_guard_cancel.is_set():
                    return (["entry_guard_cancelled"], event_ms, received_ms, diagnostics)
                with self._entry_guard_lock:
                    # Re-read the quote after network I/O; a changed quote is not reused.
                    bid, ask, quote_ms = self.quote_bid, self.quote_ask, self.quote_event_ms
                    quality = entry_market_quality_reasons(
                        bid=bid, ask=ask,
                        quote_age_ms=now_ms() - quote_ms if quote_ms else None,
                        tick_size=self.rules["tick"], side=signal, quantity=qty, depth=depth,
                        max_spread_ticks=self.cfg.entry_max_spread_ticks,
                        max_spread_bps=self.cfg.entry_max_spread_bps,
                        min_depth_coverage=self.cfg.entry_min_depth_coverage,
                        max_impact_bps=self.cfg.entry_max_estimated_impact_bps,
                        quote_max_age_ms=self.cfg.entry_quote_max_age_ms or self.cfg.stale_ms)
                    diagnostics.update({
                        "worker_snapshot_ms": now_ms(),
                        "quote_revision": quote_ms or None,
                        "quote_receive_age_ms": max(0, now_ms() - self.quote_received_ms) if self.quote_received_ms else None,
                        "quote_event_age_ms": max(0, now_ms() - quote_ms) if quote_ms else None,
                    })
                    return (quality, event_ms, received_ms, diagnostics)
        except Exception as exc:
            diagnostics["depth_error_type"] = type(exc).__name__
            return (["ENTRY_BLOCKED_INSUFFICIENT_DEPTH"], event_ms, received_ms, diagnostics)

    def cancel_entry_quality(self):
        self._entry_guard_cancel.set()
        self.entry_quality_pending = False

    def shutdown_entry_quality(self):
        self.cancel_entry_quality()
        self._entry_guard_executor.shutdown(wait=False, cancel_futures=True)

    def submit_entry(self, signal: str, price: Decimal, event_ms: int, *, origin="strategy", received_ms=None,
                     risk_equity: Decimal | None = None) -> bool:
        """Shared strategy/test execution path; every gate is checked at submission."""
        if origin == "strategy" and self._entry_quality_enabled():
            with self._entry_guard_lock:
                if self._entry_quality_future is not None:
                    if not self._entry_quality_future.done():
                        return False
                    result = self._entry_quality_future.result()
                    self._entry_quality_future = None
                    self.entry_quality_pending = False
                    reasons = result[0]
                    diagnostics = result[3] if len(result) > 3 and isinstance(result[3], dict) else {}
                    if reasons:
                        self.journal.event("entry_market_quality", passed=False, reason_codes=reasons, **diagnostics)
                        return False
                    # The consumer thread owns journal writes and rechecks state before dispatch.
                    return self.submit_entry(signal, self.last_price or price, event_ms,
                                             origin="strategy_guarded", received_ms=received_ms,
                                             risk_equity=risk_equity)
                self.entry_quality_pending = True
                self._entry_guard_cancel.clear()
                self._entry_quality_future = self._entry_guard_executor.submit(
                    self._quality_worker, signal, event_ms, received_ms)
            return False
        gate_started = time.monotonic()
        reasons = (["invalid_side"] if signal not in {"LONG", "SHORT"} else
                   self.entry_blocking_reasons(for_test=origin == "test_only"))
        if reasons:
            if origin == "test_only":
                self.last_test_reject_reason = "entry_ineligible:" + ",".join(reasons)
                self.journal.event("test_preflight_gate", step="final_eligibility", passed=False, reason_codes=reasons,
                                   duration_ms=round((time.monotonic() - gate_started) * 1000))
            return False
        if origin == "test_only":
            self.journal.event("test_preflight_gate", step="final_eligibility", passed=True, reason_codes=[],
                               duration_ms=round((time.monotonic() - gate_started) * 1000))
        risk_started = time.monotonic()
        risk_reasons = self.risk_blocking_reasons(risk_equity)
        if risk_reasons:
            if origin == "test_only":
                self.last_test_reject_reason = "risk:" + ",".join(risk_reasons)
                self.journal.event("test_preflight_gate", step="account_risk", passed=False, reason_codes=risk_reasons,
                                   duration_ms=round((time.monotonic() - risk_started) * 1000))
            return False
        if origin == "strategy_guarded":
            state_reasons = self.entry_blocking_reasons()
            if state_reasons:
                self.journal.event("entry_market_quality", passed=False, reason_codes=["entry_state_changed"] + state_reasons)
                return False
        if origin == "test_only":
            self.journal.event("test_preflight_gate", step="account_risk", passed=True, reason_codes=[],
                               duration_ms=round((time.monotonic() - risk_started) * 1000))
        if self.cfg.mode == "LIVE_SHADOW":
            self.shadow_pending = (signal, (received_ms if received_ms is not None else now_ms()) + 1000)
            self.transition("ENTRY_PENDING", "shadow entry waits for quote")
            return True
        sizing_started = time.monotonic()
        try:
            qty = (test_market_quantity(self.rules, price, self.cfg.max_notional) if origin == "test_only"
                   else floor_step(self.cfg.max_notional / price, self.rules["step"]))
        except (ValueError, KeyError, ArithmeticError) as exc:
            if origin == "test_only":
                self.last_test_reject_reason = "sizing:" + type(exc).__name__
                self.journal.event("test_preflight_gate", step="sizing", passed=False,
                                   reason_codes=[self.last_test_reject_reason],
                                   duration_ms=round((time.monotonic() - sizing_started) * 1000))
            self.halt(f"Demo test order sizing failed: {exc}")
            return False
        if qty < self.rules["min_qty"] or qty * price < self.rules["min_notional"] or qty * price > self.cfg.max_notional:
            if origin == "test_only":
                self.last_test_reject_reason = "sizing:filters_or_notional"
                self.journal.event("test_preflight_gate", step="sizing", passed=False,
                                   reason_codes=[self.last_test_reject_reason],
                                   duration_ms=round((time.monotonic() - sizing_started) * 1000))
            self.transition("HALTED", "Demo symbol filters prevent minimum order")
            return False
        if origin == "test_only":
            self.journal.event("test_preflight_gate", step="sizing", passed=True, reason_codes=[],
                               quantity=qty, reference_notional=qty * price,
                               duration_ms=round((time.monotonic() - sizing_started) * 1000))
            self.journal.set("test_only_cycle", True)
            self.journal.event("test_only_entry", side=signal, quantity=qty, price_reference=price,
                               notional_reference=qty * price, sizing_buffer_percent="1",
                               note="MARKET fill may slip beyond 6 USDT; reference sizing is not an absolute cap")
        cid = self.journal.intent("entry")
        self.set_pending(cid, "entry")
        self.transition("ENTRY_PENDING", "entry submitted")
        self.record_request_attempt("entry")
        self.orders += 1; self.journal.set("orders", self.orders)
        dispatch_started = time.monotonic()
        try:
            side = "BUY" if signal == "LONG" else "SELL"
            if origin == "test_only":
                final_reasons = self.test_dispatch_reasons(cid)
                if final_reasons:
                    raise TestEntryCancelled(",".join(final_reasons))
                gate_started = time.monotonic()
                self.journal.begin_test_order_submission(cid)
                self.journal.event("test_preflight_gate", step="final_dispatch_gate", passed=True,
                                   duration_ms=round((time.monotonic() - gate_started) * 1000), reason_codes=[])
            else:
                final_reasons = self.strategy_dispatch_reasons(cid)
                if final_reasons:
                    raise TestEntryCancelled(",".join(final_reasons))
            self.journal.event("order_request", client_id=cid, action="entry", side=side, quantity=qty,
                               signal_event_ms=event_ms, request_ms=now_ms(), origin=origin)
            try:
                self.journal.require_session_for_dispatch()
            except RuntimeError as exc:
                raise TestEntryCancelled(str(exc)) from exc
            if origin == "strategy":
                final_reasons = self.strategy_dispatch_reasons(cid)
                if final_reasons:
                    raise TestEntryCancelled(",".join(final_reasons))
            response = self.client.market_order(self.cfg.symbol, side, qty, cid)
            self.journal.event("order_ack", client_id=cid, response=response)
            self.reconcile_pending()
        except TestEntryCancelled as exc:
            self.last_test_reject_reason = "final_dispatch:" + str(exc)
            self.journal.event("test_preflight_gate", step="final_dispatch_gate", passed=False,
                               reason_codes=str(exc).split(","),
                               duration_ms=round((time.monotonic() - dispatch_started) * 1000))
            self.journal.intent_status(cid, "CANCELED")
            self.set_pending()
            self.orders -= 1; self.journal.set("orders", self.orders)
            self.halt("Entry cancelled before MARKET dispatch")
            self.journal.event("test_entry_cancelled" if origin == "test_only" else "entry_dispatch_blocked",
                               client_id=cid, reason=str(exc))
            return False
        except Exception as exc:
            self.halt(f"entry outcome unresolved: {type(exc).__name__}")
            self.journal.event("error", error_kind="entry", client_id=cid, error=str(exc))
        return True

    def test_entry(self, side: str, preflight: dict | None = None):
        self.last_test_reject_reason = None
        if self.cfg.mode != "DEMO_TRADING":
            raise RuntimeError("Test entry is restricted to Binance Demo")
        if side not in {"LONG", "SHORT"}:
            raise ValueError("Test entry side must be LONG or SHORT")
        if self.cfg.max_notional > Decimal("6") or self.cfg.max_orders != 2:
            raise RuntimeError("Test entry requires <=6 USDT notional and exactly 2 order slots")
        if self.orders or self.journal.intents() or self.journal.get("test_only_cycle", False):
            raise RuntimeError("Test journal already contains an entry/order; no second cycle")
        if not self.journal.get("test_entry_reserved", False) or self.operator_armed or self.new_entries:
            raise RuntimeError("Test entry requires a reservation and DISARMED strategy")
        initial_reasons = []
        if self.state != "FLAT": initial_reasons.append("state_not_flat")
        if self.journal.get("emergency_latched", False): initial_reasons.append("emergency_latched")
        if self.journal.get("test_entry_cancelled", False): initial_reasons.append("test_only_cancelled")
        self.journal.event("test_preflight_gate", step="initial", passed=not initial_reasons,
                           reason_codes=initial_reasons, duration_ms=0)
        if initial_reasons:
            raise RuntimeError("Test entry preflight blocked: " + ",".join(initial_reasons))
        preflight = preflight if preflight is not None else collect_test_preflight(self.client, self.cfg.symbol)
        for stage, duration in preflight["timings"].items():
            self.journal.event("test_preflight_step", step=stage, duration_ms=duration,
                               passed=preflight.get("error_code") != f"{stage}_failed")
        if preflight.get("error_code"):
            self.last_test_reject_reason = preflight["error_code"]
            raise RuntimeError("Test entry preflight failed: " + preflight["error_code"])
        values = preflight["values"]
        snapshot_ages = {name: now_ms() - values[name + "_checked_ms"]
                         for name in ("account", "positions", "open_orders", "open_algo_orders")}
        result_age = now_ms() - preflight["completed_ms"]
        if result_age > 2000:
            self.last_test_reject_reason = "preflight_result_too_old"
            self.journal.event("test_preflight_gate", step="snapshot_freshness", passed=False,
                               reason_codes=[self.last_test_reject_reason], result_age_ms=result_age,
                               source_ages_ms=snapshot_ages)
            raise RuntimeError("Test entry preflight failed: preflight_result_too_old")
        if any(age > 2000 for age in snapshot_ages.values()):
            self.last_test_reject_reason = "exchange_snapshot_too_old"
            self.journal.event("test_preflight_gate", step="snapshot_freshness", passed=False,
                               reason_codes=[self.last_test_reject_reason], result_age_ms=result_age,
                               source_ages_ms=snapshot_ages)
            raise RuntimeError("Test entry preflight failed: exchange_snapshot_too_old")
        self.journal.event("test_preflight_gate", step="snapshot_freshness", passed=True,
                           reason_codes=[], result_age_ms=result_age, source_ages_ms=snapshot_ages)
        self.rules = values["exchange_info"]
        recon_started = time.monotonic()
        reconciled = self.reconcile(values)
        self.journal.event("test_preflight_step", step="reconciliation", passed=reconciled,
                           duration_ms=round((time.monotonic() - recon_started) * 1000))
        if not reconciled:
            self.last_test_reject_reason = "exchange_reconciliation_failed"
            raise RuntimeError("Test entry preflight failed: exchange_reconciliation_failed")
        safety_started = time.monotonic()
        safety = demo_account_safety_gate(values["position_mode"], values["symbol_config"],
                                          values["positions"], values["open_orders"],
                                          values["open_algo_orders"], self.cfg.symbol)
        self.journal.event("test_preflight_step", step="safety_gate", passed=safety["passed"],
                           reason_codes=safety["blocking_reasons"],
                           duration_ms=round((time.monotonic() - safety_started) * 1000))
        if not safety["passed"]:
            self.halt("Demo account safety gate failed during test-only Entry")
            raise RuntimeError("Demo account safety gate failed: " + ",".join(safety["blocking_reasons"]))
        try:
            if not self.submit_entry(side, self.last_price, self.last_market_event_ms,
                                     origin="test_only", risk_equity=values["account"]):
                raise RuntimeError("Test entry rejected: " + str(self.last_test_reject_reason))
        finally:
            self.stop_new_entries()
        if self.journal.get("test_stop_after_dispatch", False):
            self.reconcile()
            self.halt("Test-only stop arrived after MARKET dispatch began; supervised recovery")
            raise RuntimeError("Test-only MARKET outcome requires supervised recovery; stop was not a cancellation")
        if self.state not in {"LONG", "SHORT"} or not self.stop_id or not self.exchange_verified:
            raise RuntimeError("Test entry outcome requires supervised reconciliation")

    def on_quote(self, bid: Decimal, ask: Decimal, event_ms: int, received_ms: int | None = None):
        received_ms = received_ms or now_ms()
        # Keep the complete quote snapshot atomic with the worker's read.  A
        # worker must never observe bid/ask from different bookTicker events.
        with self._entry_guard_lock:
            self.quote_bid, self.quote_ask = bid, ask
            self.quote_event_ms, self.quote_received_ms = event_ms, received_ms
        self.journal.telemetry("quote", event_ms, bid=bid, ask=ask)
        if self.cfg.mode != "LIVE_SHADOW" or not self.shadow_pending:
            return
        if bid <= 0 or ask < bid or received_ms - event_ms > self.cfg.stale_ms:
            self.transition("HALTED", "shadow quote stale/invalid")
            self.shadow_pending = None
            return
        signal, due = self.shadow_pending
        if received_ms < due:
            return
        self.shadow_pending = None
        if signal in {"LONG", "SHORT"}:
            side = 1 if signal == "LONG" else -1
            fill = ask if side == 1 else bid
            self.shadow_entry = fill
            self.strategy.filled_entry(side, fill)
            self.transition(signal, "shadow quote proxy")
            self.journal.event("shadow_fill", action="entry", side=side, price=fill, due_ms=due, received_ms=received_ms)
        else:
            side = self.strategy.side
            fill = bid if side == 1 else ask
            gross = Decimal(side) * (fill - self.shadow_entry)
            cost = (fill + self.shadow_entry) * self.cfg.fee_bps / Decimal("20000")
            net = gross - cost
            self.shadow_pnl += net
            self.journal.set("shadow_pnl", self.shadow_pnl)
            self.journal.event("shadow_fill", action="exit", price=fill, gross=gross, cost=cost, net=net,
                               due_ms=due, received_ms=received_ms)
            self.strategy.flat(fill)
            self.transition("FLAT", "shadow quote proxy exit")

    def reconcile_pending(self, *, force_cancel=False):
        if not self.pending_id:
            return
        cid, kind = self.pending_id, self.pending_kind
        if kind not in {"entry", "exit"}:
            self.halt("pending order kind missing")
            return
        try:
            order = self.client.order(self.cfg.symbol, cid)
            self.journal.event("order_query", client_id=cid, order=order)
            status = order["status"]
            self.pending_order_status = status
            cumulative = Decimal(str(order.get("executedQty", "0")))
            if status not in TERMINAL and (cumulative > 0 or force_cancel):
                self.halt(f"partial {kind}: cancelling remainder")
                self.client.cancel_order(self.cfg.symbol, cid)
                order = self.client.order(self.cfg.symbol, cid)
                status = order["status"]
                cumulative = Decimal(str(order.get("executedQty", "0")))
                self.journal.event("partial_final", order=order)
            positions = [p for p in self.client.positions() if Decimal(str(p["positionAmt"])) != 0]
            if len(positions) > 1 or any(p["symbol"] != self.cfg.symbol for p in positions):
                raise RuntimeError("unexpected exchange position during pending order")
            signed = Decimal(str(positions[0]["positionAmt"])) if positions else Decimal("0")
            if kind == "entry":
                expected_side = 1 if order["side"] == "BUY" else -1
                if signed and (signed * expected_side <= 0 or abs(signed) != cumulative):
                    raise RuntimeError("entry fill differs from signed exchange position")
                if signed:
                    if self.strategy.side not in (0, expected_side):
                        raise RuntimeError("entry strategy side mismatch")
                    self.set_position(signed)
                    self.strategy.filled_entry(expected_side, Decimal(str(order["avgPrice"])))
                    self.save_strategy()
                    if not self.stop_id:
                        self.install_stop()
                if status in TERMINAL:
                    self.journal.intent_status(cid, status)
                    self.set_pending()
                if status == "FILLED" and signed and self.stop_id and self.reconcile():
                    self.transition("LONG" if expected_side > 0 else "SHORT", "entry and stop verified")
                else:
                    self.halt("entry partial/terminal requires supervised reconciliation")
            else:
                original_side = self.position_side
                if original_side == 0 or signed * original_side < 0 or abs(signed) > self.position_qty:
                    raise RuntimeError("exit produced opposite/increased exposure")
                # cumulative is the EXIT order fill, never the remaining position.
                if self.position_qty - cumulative != abs(signed):
                    raise RuntimeError("exit cumulative fill differs from remaining exchange position")
                self.set_position(signed)
                if status in TERMINAL:
                    self.journal.intent_status(cid, status)
                    self.set_pending()
                if signed == 0:
                    if status not in TERMINAL:
                        self.halt("flat but exit still open")
                        return
                    if not self.cancel_stop():
                        self.halt("flat position has orphan/unknown stop")
                        return
                    self.strategy.flat(Decimal(str(order.get("avgPrice") or self.last_price or self.strategy.entry)))
                    self.save_strategy()
                    if self.reconcile() and status == "FILLED":
                        self.transition("FLAT", "exit fill and flat exchange verified")
                    else:
                        self.halt("exit/stop race requires supervised resume")
                else:
                    # Keep the original entry and trailing watermarks; stop closes all remaining exposure.
                    self.halt("partial exit leaves protected position; manual reconciliation")
        except Exception as exc:
            self.halt(f"pending {kind} unresolved: {exc}")
            self.journal.event("error", error_kind="pending_reconcile", client_id=cid, error=str(exc))

    def install_stop(self):
        # Disaster stop at the initial D threshold; local trailing exit remains authoritative.
        side = "SELL" if self.strategy.side == 1 else "BUY"
        trigger = stop_trigger(self.strategy.entry, self.rules["tick"], self.strategy.side)
        cid = self.journal.intent("protective_stop")
        self.journal.set("stop_fill_seen", False)
        self.journal.set("stop_requires_review", False)
        self.set_stop(cid)
        self.record_request_attempt("protective_stop")
        self.orders += 1
        self.journal.set("orders", self.orders)
        try:
            self.journal.event("stop_request", client_id=cid, side=side, trigger=trigger, close_position=True)
            response = self.client.stop_order(self.cfg.symbol, side, trigger, cid)
            self.journal.event("stop_ack", client_id=cid, response=response)
            confirmed = self.client.algo_order(cid)
            self.protective_stop_status = confirmed.get("algoStatus")
            if (confirmed.get("algoStatus") not in {"NEW", "WORKING"} or
                    confirmed.get("side") != side or confirmed.get("closePosition") is not True or
                    Decimal(str(confirmed.get("triggerPrice", "0"))) != trigger):
                raise RuntimeError("Protective stop not confirmed active")
            self.journal.intent_status(cid, "ACTIVE")
        except Exception as exc:
            self.halt("protective stop placement/verification unresolved")
            self.journal.event("error", error_kind="protective_stop", error=str(exc))
            # Never delete an uncertain stop or duplicate it. Supervised recovery required.

    def cancel_stop(self):
        if not self.stop_id:
            return True
        cid = self.stop_id
        try:
            if any(Decimal(str(p["positionAmt"])) != 0 for p in self.client.positions() if p["symbol"] == self.cfg.symbol):
                raise RuntimeError("cannot cancel protective stop while exposure remains")
            self.record_request_attempt("cancel_stop")
            response = self.client.cancel_algo(cid)
            self.journal.event("stop_cancel_ack", client_id=cid, response=response)
            terminal = self.client.algo_order(cid)
            self.journal.event("stop_cancel_query", client_id=cid, algo=terminal)
            if (terminal.get("clientAlgoId") != cid or terminal.get("algoStatus") != "CANCELED" or
                    terminal.get("symbol") != self.cfg.symbol or terminal.get("side") != self.expected_stop_side(cid) or
                    (self.journal.expected_algo_id(cid) is not None and
                     str(terminal.get("algoId")) != str(self.journal.expected_algo_id(cid)))):
                raise RuntimeError("protective stop cancellation lacks matching terminal CANCELED proof")
            if any(o["clientAlgoId"] == cid for o in self.client.open_algo_orders(self.cfg.symbol)):
                raise RuntimeError("protective stop still active after cancel")
            self.journal.intent_status(cid, "CANCELED")
            self.set_stop()
            self.protective_stop_status = "CANCELED"
            return True
        except Exception as exc:
            self.halt("stop cancellation uncertain")
            self.journal.event("error", error_kind="cancel_stop", error=str(exc))
            return False

    def close_position(self, *, manual=False, force=False):
        if manual:
            self.stop_new_entries()
        if self.cfg.mode != "DEMO_TRADING" or self.pending_id:
            return False
        if force:
            actual = [p for p in self.client.positions() if Decimal(str(p["positionAmt"])) != 0]
            if len(actual) > 1 or any(p["symbol"] != self.cfg.symbol for p in actual):
                self.halt("emergency position ambiguous; use Demo UI")
                return False
            self.set_position(Decimal(str(actual[0]["positionAmt"])) if actual else Decimal("0"))
        elif not self.reconcile():
            return False
        if self.position_qty <= 0:
            return False
        cid = self.journal.intent("exit")
        self.set_pending(cid, "exit")
        self.transition("EXIT_PENDING", "reduce-only exit submitted")
        self.record_request_attempt("exit")
        self.orders += 1; self.journal.set("orders", self.orders)
        try:
            side = "SELL" if self.position_side == 1 else "BUY"
            self.journal.event("order_request", client_id=cid, action="exit", side=side,
                               quantity=self.position_qty, reduce_only=True, request_ms=now_ms())
            response = self.client.market_order(self.cfg.symbol, side, self.position_qty, cid, reduce_only=True)
            self.journal.event("order_ack", client_id=cid, response=response)
            self.reconcile_pending()
        except Exception as exc:
            self.halt("exit outcome unknown; reconcile")
            self.journal.event("error", error_kind="exit", client_id=cid, error=str(exc))
        return (self.state == "FLAT" and self.exchange_verified and self.position_qty == 0 and
                not self.stop_id and not self.pending_id and
                self.pending_order_status == "FILLED" and not self.journal.unresolved())

    def emergency_stop(self):
        self.journal.set("emergency_latched", True)
        self.stop_new_entries()
        self.journal.event("control", command="emergency_stop")
        if self.cfg.mode == "DEMO_TRADING" and not self.pending_id:
            self.close_position(manual=True, force=True)
        self.halt("emergency stop")

    def status(self):
        return {"mode": self.cfg.mode, "symbol": self.cfg.symbol, "state": self.state,
                **session_status(self.journal),
                "emergency_latched": self.journal.get("emergency_latched", False),
                "new_entries": self.new_entries, "operator_armed": self.operator_armed,
                "entry_eligible": not self.entry_blocking_reasons(),
                "entry_blocking_reasons": self.entry_blocking_reasons(),
                "needs_fresh_anchor": self.needs_fresh_anchor,
                "last_valid_market_wall_ms": self.last_market_ms or None,
                "last_valid_market_age_ms": (round((time.monotonic() - self.last_market_mono) * 1000)
                                             if self.last_market_mono else None),
                "position_qty": str(self.position_qty),
                "position_side": self.position_side, "exchange_verified": self.exchange_verified,
                "pending_id": self.pending_id, "pending_order_status": self.pending_order_status,
                "protective_stop_id": self.stop_id, "protective_stop_status": self.protective_stop_status,
                "last_transition": self.journal.last_event("transition"),
                "last_reconciliation_failure": self.journal.last_event("reconcile_failure"),
                "orders": self.orders, "fees": str(self.fees), "realized": str(self.realized)}

    def entry_blocking_reasons(self, *, for_test=False):
        reasons = []
        if self.cfg.mode == "DEMO_TRADING" and session_status(self.journal)["session_expired"]: reasons.append("session_expired")
        if self.cfg.mode == "DEMO_TRADING" and self.journal.entry_attempts(): reasons.append("session_entry_limit_reached")
        if self.journal.get("test_entry_reserved", False) and not for_test: reasons.append("test_only_entry_reserved")
        if for_test:
            if not self.journal.get("test_entry_reserved", False): reasons.append("test_only_reservation_missing")
            if self.journal.get("test_entry_cancelled", False): reasons.append("test_only_cancelled")
            if self.operator_armed or self.new_entries: reasons.append("strategy_armed")
        elif not self.operator_armed or (self.cfg.mode == "DEMO_TRADING" and not self.journal.get("operator_armed", False)):
            reasons.append("operator_disarmed")
        if self.state != "FLAT": reasons.append("state_not_flat")
        if self.needs_fresh_anchor or self.strategy.flat_anchor is None: reasons.append("fresh_anchor_missing")
        if not self.last_market_mono or (time.monotonic() - self.last_market_mono) * 1000 > self.cfg.stale_ms:
            reasons.append("market_price_not_fresh")
        if self.cfg.mode == "DEMO_TRADING" and not self.exchange_verified: reasons.append("exchange_not_verified")
        if self.journal.get("emergency_latched", False): reasons.append("emergency_latched")
        if self.position_qty or self.pending_id or self.stop_id: reasons.append("exposure_or_pending_order")
        if self.entry_requests >= self.cfg.entry_request_budget: reasons.append("entry_request_budget_exhausted")
        if self.request_attempts >= self.cfg.max_total_request_attempts: reasons.append("request_attempt_budget_exhausted")
        # Backward-compatible active-slot guard: in Demo mode max_orders still
        # reserves the Entry and its protective stop.  It is not a cap on the
        # subsequent reduce-only exit/recovery request.
        if self.cfg.mode == "DEMO_TRADING" and self.orders + 2 > self.cfg.max_orders:
            reasons.append("protective_stop_order_slot_missing")
        if self.fees >= self.cfg.max_fee_budget: reasons.append("fee_budget_reached")
        return reasons

    def reconcile(self, snapshot=None):
        if self.cfg.mode != "DEMO_TRADING":
            return True
        self.exchange_verified = False
        started = time.monotonic()
        try:
            positions = [p for p in (snapshot["positions"] if snapshot is not None else self.client.positions())
                         if Decimal(str(p["positionAmt"])) != 0]
            regular = snapshot["open_orders"] if snapshot is not None else self.client.open_orders()
            algos = snapshot["open_algo_orders"] if snapshot is not None else self.client.open_algo_orders()
            self.journal.event("exchange_snapshot", positions=positions, open_orders=regular, open_algos=algos)
            if len(positions) > 1 or any(p["symbol"] != self.cfg.symbol or p.get("positionSide", "BOTH") != "BOTH" for p in positions):
                raise RuntimeError("unexpected exchange position or hedge mode")
            signed = Decimal(str(positions[0]["positionAmt"])) if positions else Decimal("0")
            if signed != Decimal(self.position_side) * self.position_qty:
                raise RuntimeError(f"signed position mismatch: exchange={signed}, journal={self.position_side * self.position_qty}")
            regular_ids = {o["clientOrderId"] for o in regular}
            algo_ids = {o["clientAlgoId"] for o in algos}
            if regular_ids - ({self.pending_id} if self.pending_id else set()):
                raise RuntimeError("orphan regular order")
            if algo_ids - ({self.stop_id} if self.stop_id else set()):
                raise RuntimeError("orphan algo order")
            if self.stop_id:
                stop = next((o for o in algos if o["clientAlgoId"] == self.stop_id), None)
                self.protective_stop_status = stop.get("algoStatus") if stop else "MISSING"
                if not stop:
                    raise RuntimeError("stale or missing protective stop")
                expected_side = "SELL" if signed > 0 else "BUY"
                if signed == 0 or stop.get("side") != expected_side or stop.get("orderType") != "STOP_MARKET" or stop.get("closePosition") is not True or stop.get("algoStatus") not in {"NEW", "WORKING"}:
                    raise RuntimeError("protective stop does not cover signed position")
            if signed != 0 and not self.stop_id:
                raise RuntimeError("position without protective stop")
            if self.pending_id and self.pending_id not in regular_ids:
                order = self.client.order(self.cfg.symbol, self.pending_id)
                self.pending_order_status = order.get("status")
                if order["status"] not in TERMINAL:
                    raise RuntimeError("pending order absent from openOrders but not terminal")
            unresolved = {cid for cid, _ in self.journal.unresolved()}
            if unresolved - {x for x in (self.pending_id, self.stop_id) if x}:
                raise RuntimeError("orphan SQLite intent")
            if signed and (self.strategy.side != self.position_side or self.strategy.entry is None):
                raise RuntimeError("strategy state differs from exchange position")
            if self.pending_id:
                matching = next((o for o in regular if o.get("clientOrderId") == self.pending_id), None)
                if matching: self.pending_order_status = matching.get("status")
            self.exchange_verified = True
            return True
        except Exception as exc:
            self.halt(f"reconciliation failed: {exc}")
            self.journal.event("error", error_kind="reconcile", error=str(exc))
            self.journal.event("reconcile_failure", reason=str(exc))
            return False
        finally:
            self.journal.event("reconcile_timing", duration_ms=round((time.monotonic() - started) * 1000),
                               verified=self.exchange_verified)

    def reconciliation_revision(self):
        """Order/position evidence that must not change while a REST snapshot is in flight."""
        row = self.journal.db.execute(
            "SELECT MAX(id) FROM events WHERE kind IN "
            "('transition','order_request','order_ack','stop_request','stop_ack',"
            "'stop_cancel_ack','user_stream','control','reconcile_failure')").fetchone()
        return (self.state, self.position_qty, self.position_side, self.pending_id,
                self.stop_id, self.orders, self.journal.get("emergency_latched", False), row[0])

    def resume(self):
        if self.journal.get("test_entry_reserved", False) or self.journal.get("test_only_cycle", False):
            raise RuntimeError("Test-only cycle reserved; no resume in this journal")
        if self.journal.get("emergency_latched", False):
            raise RuntimeError("Emergency Stop latched; confirmed reset and reconciliation required")
        if not self.reconcile() or self.pending_id:
            raise RuntimeError("Cannot resume with unverified exchange or pending order")
        if self.position_qty:
            raise RuntimeError("Open position after gap: keep protective stop; supervised close required")
        if (self.last_price is None or self.needs_fresh_anchor or not self.last_market_mono or
                (time.monotonic() - self.last_market_mono) * 1000 > self.cfg.stale_ms):
            raise RuntimeError("Fresh market price required before flat resume")
        self.strategy.flat(self.last_price)
        self.save_strategy()
        self.transition("FLAT", "manual flat resume after reconciliation")
        self.new_entries = False
        self.operator_armed = False
        self.journal.set("operator_armed", False)

    def reset_emergency(self):
        if not self.journal.get("emergency_latched", False):
            raise RuntimeError("No Emergency Stop latch to reset")
        if self.state != "HALTED" or self.position_qty or self.pending_id:
            raise RuntimeError("Emergency reset requires HALTED and no local exposure or pending order")
        if not self.reconcile() or self.position_qty or self.pending_id:
            raise RuntimeError("Emergency reset requires verified flat exchange and no open orders")
        self.journal.set("emergency_latched", False)
        self.journal.event("control", command="reset_emergency", result="latch_cleared_entries_disabled")


def collect_periodic_snapshot(client):
    """Only signed GETs; the worker never reads or mutates Engine or SQLite."""
    started = time.monotonic()
    positions = client.positions()
    regular = client.open_orders()
    algos = client.open_algo_orders()
    return {"positions": positions, "open_orders": regular, "open_algo_orders": algos,
            "duration_ms": round((time.monotonic() - started) * 1000)}


class PeriodicReconciliation:
    """Fetch concurrently with streams; apply only on the serialized consumer."""
    def __init__(self, engine):
        self.engine = engine
        self.task = None
        self.revision = None
        self.started = 0.0
        self.needs_retry = False

    def start(self):
        if self.task is not None:
            return False
        self.revision = self.engine.reconciliation_revision()
        self.engine.exchange_verified = False
        self.engine.periodic_reconcile_pending = True
        self.started = time.monotonic()
        self.task = asyncio.create_task(asyncio.to_thread(collect_periodic_snapshot, self.engine.client))
        return True

    def poll(self):
        if self.task is None or not self.task.done():
            return False
        task, self.task = self.task, None
        self.engine.periodic_reconcile_pending = False
        try:
            snapshot = task.result()
            if self.engine.reconciliation_revision() != self.revision:
                self.engine.exchange_verified = False
                self.needs_retry = True
                self.engine.journal.event("periodic_reconcile_discarded", reason="engine_revision_changed",
                                          duration_ms=snapshot["duration_ms"])
                return False
            if snapshot["duration_ms"] > 10_000:
                raise RuntimeError("periodic reconciliation snapshot too old")
            # reconcile() and its journal writes run on the sole consumer, never in the REST worker.
            self.engine.reconcile(snapshot)
        except Exception as exc:
            self.engine.halt("periodic reconciliation failed; supervised recovery")
            self.engine.journal.event("reconcile_failure", reason=str(exc))
        finally:
            self.engine.journal.event("periodic_reconcile_timing",
                                      duration_ms=round((time.monotonic() - self.started) * 1000),
                                      verified=self.engine.exchange_verified)
        return True

    async def shutdown(self):
        if self.task is not None:
            # A cancelled to_thread task does not stop its HTTP worker. Drain it before
            # reconnecting so another periodic GET cannot overlap the old request.
            cancelled = 0
            try:
                while not self.task.done():
                    try:
                        await asyncio.shield(self.task)
                    except asyncio.CancelledError:
                        cancelled += 1
                        asyncio.current_task().uncancel()
                    except Exception:
                        break
                try:
                    self.task.result()
                except Exception:
                    pass
            finally:
                for _ in range(cancelled):
                    asyncio.current_task().cancel()
            self.task = None
            self.engine.periodic_reconcile_pending = False


async def run_stream(engine: Engine, engine_config_path: str):
    import websockets
    engine.journal.recover_commands()
    runner_id = uuid4().hex
    publish_runtime(engine, runner_id)
    last_runtime_publish = time.monotonic()
    symbol = engine.cfg.symbol.lower()
    market_base = DEMO_WS if engine.cfg.mode == "DEMO_TRADING" else LIVE_PUBLIC_WS
    backoff = 1
    first_connection = True
    while True:
        try:
            if engine.cfg.mode == "DEMO_TRADING":
                if first_connection:
                    await asyncio.to_thread(engine.initialize)
                else:
                    await asyncio.to_thread(engine.reconcile)
                key = await asyncio.to_thread(engine.client.listen_key)
                user_url = f"{DEMO_WS}/private/ws/{key}"
            else:
                if first_connection:
                    await asyncio.to_thread(engine.initialize)
                user_url = None
            first_connection = False
            market_url = f"{market_base}/market/ws/{symbol}@aggTrade"
            quote_url = f"{market_base}/public/ws/{symbol}@bookTicker"
            async with websockets.connect(market_url, ping_interval=20) as market, websockets.connect(quote_url, ping_interval=20) as quotes:
                inbox = asyncio.Queue(maxsize=10000)
                user_inbox = asyncio.Queue(maxsize=1000)
                quote_buffer = DemoQuoteBuffer()
                pipeline_stats = PipelineStats()
                preflight_jobs = []
                periodic_reconcile = PeriodicReconciliation(engine)
                heartbeat = {source: time.monotonic() for source in ("market", "quote", "user")}
                last_message = dict(heartbeat)
                async def read_loop(ws, source):
                    while True:
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=10)
                            stamp_mono = time.monotonic()
                            stamp_ms = now_ms()
                            heartbeat[source] = last_message[source] = stamp_mono
                            if source == "quote" and engine.cfg.mode == "DEMO_TRADING":
                                parse_started = time.perf_counter()
                                quote_buffer.add(raw)
                                pipeline_stats.record("quote", 0, (time.perf_counter() - parse_started) * 1000, 0)
                            elif source == "user":
                                user_inbox.put_nowait((source, raw, stamp_ms, stamp_mono))
                            else:
                                inbox.put_nowait((source, raw, stamp_ms, stamp_mono))
                        except asyncio.TimeoutError:
                            pong = await ws.ping()
                            await asyncio.wait_for(pong, timeout=5)
                            heartbeat[source] = time.monotonic()
                async def user_loop():
                    if not user_url:
                        return
                    async with websockets.connect(user_url, ping_interval=20) as user:
                        await read_loop(user, "user")
                task = asyncio.create_task(user_loop())
                market_task = asyncio.create_task(read_loop(market, "market"))
                quote_task = asyncio.create_task(read_loop(quotes, "quote"))
                last_keepalive = time.monotonic()
                last_reconcile = time.monotonic()
                last_health_report = time.monotonic()
                last_quote_flush = time.monotonic()
                backlog_reported = False
                try:
                    while True:
                        item = None
                        dequeued_ms = None
                        dequeued_mono = None
                        item = await next_stream_item(user_inbox, inbox)
                        if item:
                            dequeued_ms, dequeued_mono = now_ms(), time.monotonic()
                        for source, reader in (("market", market_task), ("quote", quote_task), ("user", task)):
                            if source == "user" and not user_url:
                                continue
                            if reader.done():
                                cause = reader.exception() if not reader.cancelled() else None
                                raise RuntimeError(f"{source} WebSocket reader stopped: {type(cause).__name__ if cause else 'Cancelled'}")
                        if item and item[0] == "user":
                            _, raw, _, enqueued_mono = item
                            wait_ms = max(0, round((dequeued_mono - enqueued_mono) * 1000))
                            if wait_ms > engine.cfg.stale_ms:
                                await asyncio.to_thread(engine.halt, "User-stream queue item delayed")
                                engine.journal.event("queue_backlog", source="user", queue_wait_ms=wait_ms,
                                                     queue_size=user_inbox.qsize())
                            user_started = time.monotonic()
                            await asyncio.to_thread(engine.on_user_event, json.loads(raw))
                            pipeline_stats.record("user", wait_ms, round((time.monotonic() - user_started) * 1000),
                                                  inbox.qsize() + user_inbox.qsize())
                            item = None
                        current_mono = time.monotonic()
                        sources = ("market", "quote", "user") if user_url else ("market", "quote")
                        failed = [source for source in sources if stream_heartbeat_stale(heartbeat[source], current_mono)]
                        if failed:
                            engine.journal.event("stream_health", failed=failed,
                                                 heartbeat_age_ms={s: round((current_mono - heartbeat[s]) * 1000) for s in sources},
                                                 message_age_ms={s: round((current_mono - last_message[s]) * 1000) for s in sources},
                                                 queue_size=inbox.qsize() + user_inbox.qsize())
                            raise RuntimeError("market, quote or user WebSocket heartbeat failed")
                        if current_mono - last_health_report >= 30:
                            engine.journal.event("stream_health", failed=[],
                                                 heartbeat_age_ms={s: round((current_mono - heartbeat[s]) * 1000) for s in sources},
                                                 message_age_ms={s: round((current_mono - last_message[s]) * 1000) for s in sources},
                                                 queue_size=inbox.qsize() + user_inbox.qsize())
                            writes = engine.journal.drain_write_timings()
                            by_kind = {}
                            for kind, duration in writes:
                                by_kind.setdefault(kind, []).append(duration)
                            engine.journal.event("pipeline_stats", sources=pipeline_stats.drain(),
                                                 sqlite_write_ms={k: latency_summary(v) for k, v in by_kind.items()},
                                                 market_queue_depth=inbox.qsize(), user_queue_depth=user_inbox.qsize())
                            last_health_report = current_mono
                        if engine.cfg.mode == "DEMO_TRADING" and current_mono - last_quote_flush >= 5:
                            batch = quote_buffer.drain()
                            if batch:
                                await asyncio.to_thread(engine.journal.event, "quote_batch", **batch)
                            last_quote_flush = time.monotonic()
                        await asyncio.to_thread(engine.market_inactive, now_ms())
                        await asyncio.to_thread(engine.session_tick)
                        if (inbox.qsize() > inbox.maxsize // 2 or user_inbox.qsize() > user_inbox.maxsize // 2) and not backlog_reported:
                            await asyncio.to_thread(engine.halt, "WebSocket queue backlog uncontrolled")
                            engine.journal.event("queue_backlog", queue_size=inbox.qsize(), user_queue_size=user_inbox.qsize(), max_size=inbox.maxsize)
                            backlog_reported = True
                        elif inbox.qsize() < inbox.maxsize // 4:
                            backlog_reported = False
                        if engine.cfg.mode == "DEMO_TRADING" and time.monotonic() - last_keepalive > 1800:
                            await asyncio.to_thread(engine.client.keepalive); last_keepalive = time.monotonic()
                        if engine.cfg.mode == "DEMO_TRADING" and not preflight_jobs and time.monotonic() - last_reconcile > 30:
                            if periodic_reconcile.start():
                                last_reconcile = time.monotonic()
                        if (engine.cfg.mode == "DEMO_TRADING" and engine.pending_id and engine.pending_created_ms and
                                now_ms() - engine.pending_created_ms > 10_000):
                            await asyncio.to_thread(engine.reconcile_pending, force_cancel=True)
                        await process_control(engine, engine_config_path, preflight_jobs)
                        if item:
                            source, raw, ws_received_ms, enqueued_mono = item
                            queue_wait_ms = max(0, round((dequeued_mono - enqueued_mono) * 1000))
                            if queue_wait_ms > engine.cfg.stale_ms and source != "market" and not backlog_reported:
                                await asyncio.to_thread(engine.halt, "WebSocket queue item delayed")
                                engine.journal.event("queue_backlog", source=source, queue_wait_ms=queue_wait_ms,
                                                     queue_size=inbox.qsize())
                                backlog_reported = True
                            msg = json.loads(raw)
                            processing_started = time.monotonic()
                            if source == "market" and msg.get("e") == "aggTrade":
                                await asyncio.to_thread(process_market_message, engine, msg, ws_received_ms,
                                                        dequeued_ms, queue_wait_ms, inbox.qsize())
                            elif source == "quote" and msg.get("e") == "bookTicker":
                                await asyncio.to_thread(engine.on_quote, Decimal(msg["b"]), Decimal(msg["a"]), int(msg["E"]))
                            elif source == "user":
                                await asyncio.to_thread(engine.on_user_event, msg)
                            processing_ms = round((time.monotonic() - processing_started) * 1000)
                            pipeline_stats.record(source, queue_wait_ms, processing_ms,
                                                  inbox.qsize() + user_inbox.qsize())
                            if processing_ms > 250:
                                engine.journal.event("slow_event_processing", source=source,
                                                     duration_ms=processing_ms, queue_size=inbox.qsize())
                        await complete_test_preflights(engine, preflight_jobs, inbox, user_inbox)
                        periodic_reconcile.poll()
                        if periodic_reconcile.needs_retry:
                            # A discarded snapshot must be refreshed before any new Entry.
                            periodic_reconcile.needs_retry = False
                            last_reconcile = min(last_reconcile, time.monotonic() - 30)
                        if time.monotonic() - last_runtime_publish >= 1:
                            publish_runtime(engine, runner_id)
                            last_runtime_publish = time.monotonic()
                finally:
                    engine.shutdown_entry_quality()
                    await periodic_reconcile.shutdown()
                    for command_id, _, preflight_task in preflight_jobs:
                        preflight_task.cancel()
                        engine.journal.finish_command(command_id, error="stream ended during test preflight; supervised review")
                    task.cancel()
                    market_task.cancel()
                    quote_task.cancel()
        except asyncio.CancelledError:
            await asyncio.to_thread(engine.halt, "graceful shutdown; protective stop retained")
            engine.journal.flush_telemetry()
            publish_runtime(engine, runner_id, stopped=True)
            raise
        except Exception as exc:
            await asyncio.to_thread(engine.halt, "stream disconnected; protective stop retained")
            engine.journal.flush_telemetry()
            engine.journal.event("error", error_kind="stream", error=str(exc))
            deadline = time.monotonic() + backoff
            while time.monotonic() < deadline:
                await asyncio.to_thread(engine.session_tick)
                await process_control(engine, engine_config_path)
                if time.monotonic() - last_runtime_publish >= 1:
                    publish_runtime(engine, runner_id)
                    last_runtime_publish = time.monotonic()
                await asyncio.sleep(0.25)
            backoff = min(backoff * 2, 30)


async def complete_test_preflights(engine: Engine, jobs: list, market_inbox: asyncio.Queue, user_inbox: asyncio.Queue):
    if not jobs or not jobs[0][2].done():
        return
    if not market_inbox.empty() or not user_inbox.empty():
        try:
            completed_ms = jobs[0][2].result()["completed_ms"]
        except Exception:
            completed_ms = now_ms()
        if now_ms() - completed_ms > 2000:
            command_id, _, _ = jobs.pop(0)
            engine.journal.finish_command(command_id, error="preflight_result_too_old: market/user queue not drained")
        return
    command_id, side, task = jobs.pop(0)
    try:
        preflight = task.result()
        await asyncio.to_thread(engine.test_entry, side, preflight)
        engine.journal.finish_command(command_id)
    except Exception as exc:
        engine.journal.finish_command(command_id, error=exc)


async def process_control(engine: Engine, config_path: str, preflight_jobs: list | None = None):
    """Poll independent of market events; REST work runs outside the event loop."""
    claimed = engine.journal.claim_command()
    if not claimed:
        return
    command_id, control = claimed
    try:
        if control == "start": await asyncio.to_thread(engine.start, command_id)
        elif control == "resume": await asyncio.to_thread(engine.resume)
        elif control == "reconcile":
            if not await asyncio.to_thread(engine.reconcile):
                raise RuntimeError("Exchange reconciliation failed; bot remains HALTED")
        elif control == "stop_new_entries":
            await asyncio.to_thread(engine.stop_new_entries)
            if engine.journal.get("test_stop_after_dispatch", False):
                await asyncio.to_thread(engine.reconcile)
                await asyncio.to_thread(engine.halt, "Test-only stop after MARKET dispatch; supervised recovery")
                raise RuntimeError("Test-only MARKET may have been sent; stop did not cancel it")
        elif control == "close_position":
            completed = await asyncio.to_thread(engine.close_position, manual=True)
            if not completed:
                raise RuntimeError("Close lifecycle incomplete: verify exit FILLED, stop CANCELED and exchange FLAT; supervised recovery")
        elif control == "emergency_stop":
            await asyncio.to_thread(engine.emergency_stop)
            if engine.position_qty or engine.pending_id:
                raise RuntimeError("Emergency HALTED; exposure or pending order remains, use Demo UI")
        elif control == "reset_emergency": await asyncio.to_thread(engine.reset_emergency)
        elif control == "extend_session": await asyncio.to_thread(engine.extend_session)
        elif control in {"test_entry_long", "test_entry_short"}:
            side = "LONG" if control.endswith("long") else "SHORT"
            if preflight_jobs is not None:
                preflight_jobs.append((command_id, side,
                                       asyncio.create_task(asyncio.to_thread(collect_test_preflight,
                                                                             engine.client, engine.cfg.symbol))))
                return
            await asyncio.to_thread(engine.test_entry, side)
        elif control == "update_config": await asyncio.to_thread(engine.update_config, Settings.load(config_path))
        else: raise ValueError("Unknown control command")
        engine.journal.finish_command(command_id)
    except Exception as exc:
        engine.journal.finish_command(command_id, error=exc)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--algo-client-id")
    parser.add_argument("--confirm-emergency-reset", action="store_true")
    parser.add_argument("--confirm-session-extension", action="store_true")
    parser.add_argument("command", choices=["run", "status", "positions", "performance", "verify-demo", "start", "resume", "reconcile", "stop-new-entries", "close-position", "emergency-stop", "reset-emergency", "extend-session", "update-config"])
    args = parser.parse_args()
    cfg = Settings.load(args.config)
    if args.command in {"status", "performance", "positions"}:
        if not Path(cfg.db_path).exists():
            raise SystemExit("Journal does not exist; runner status is unverified")
        journal = Journal.open_read_only(cfg.db_path)
    elif args.command == "verify-demo":
        journal = None
    else:
        journal = Journal(cfg.db_path)
    if args.command == "reset-emergency" and not args.confirm_emergency_reset:
        raise ValueError("reset-emergency requires --confirm-emergency-reset after checking Demo UI")
    if args.command == "extend-session" and not args.confirm_session_extension:
        raise ValueError("extend-session requires --confirm-session-extension after reviewing FLAT Demo account")
    if args.command in {"start", "resume", "reconcile", "stop-new-entries", "close-position", "emergency-stop", "reset-emergency", "extend-session", "update-config"}:
        cid = journal.enqueue_command(args.command.replace("-", "_"))
        print(f"Command {cid} queued; inspect status and journal for confirmed outcome.")
        return
    if args.command == "status":
        print(json.dumps(runtime_status(journal, cfg), indent=2))
        return
    if args.command == "performance":
        test_only = journal.get("test_only_cycle", False)
        print(json.dumps({"mode": cfg.mode, "test_only_cycle": test_only,
                          "strategy_orders": 0 if test_only else journal.get("orders", 0),
                          "strategy_fee_usdt": "0" if test_only else journal.get("fees", "0"),
                          "strategy_realized_after_fee_usdt": "0" if test_only else journal.get("realized", "0"),
                          "test_cycle_orders": journal.get("orders", 0) if test_only else 0,
                          "test_cycle_realized_after_fee_usdt": journal.get("realized", "0") if test_only else "0",
                          "shadow_price_unit_pnl": journal.get("shadow_pnl", "0")}, indent=2))
        return
    if args.command == "positions":
        if cfg.mode == "LIVE_SHADOW":
            print(json.dumps({"state": journal.get("state", "HALTED") if journal else "HALTED", "exchange_positions": "unavailable in shadow"}, indent=2))
        else:
            client = DemoClient(os.environ.get("BINANCE_DEMO_API_KEY", ""), os.environ.get("BINANCE_DEMO_API_SECRET", ""))
            client.sync_time()
            print(json.dumps([p for p in client.positions() if p.get("symbol") == cfg.symbol], indent=2))
        return
    if args.command == "verify-demo":
        if cfg.mode != "DEMO_TRADING":
            raise ValueError("verify-demo requires DEMO_TRADING config")
        client = ReadOnlyDemoClient(os.environ.get("BINANCE_DEMO_API_KEY", ""), os.environ.get("BINANCE_DEMO_API_SECRET", ""))
        client.sync_time()
        rules = symbol_rules(client.exchange_info(), cfg.symbol)
        mode = client.position_mode()
        margin = client.symbol_config(cfg.symbol)
        account = client.account()
        positions = client.positions()
        regular = client.open_orders()
        algos = client.open_algo_orders()
        safety_gate = demo_account_safety_gate(mode, margin, positions, regular, algos, cfg.symbol)
        algo = client.algo_order(args.algo_client_id) if args.algo_client_id else None
        print(json.dumps({"symbol": cfg.symbol, "rules": rules, "position_mode": mode,
              "symbol_config": margin, "account_can_read": bool(account),
              "nonzero_positions": [p for p in positions if Decimal(str(p["positionAmt"])) != 0],
              "open_order_count": len(regular), "open_algo_order_count": len(algos),
              "queried_algo": algo, "private_ws_connectivity": "NOT_VERIFIED_READ_ONLY_POLICY",
              "user_stream_execution_event_integration": "not_tested_no_order",
              "demo_account_safety_gate": safety_gate}, default=str, indent=2))
        return
    client = None
    if cfg.mode == "DEMO_TRADING":
        client = DemoClient(os.environ.get("BINANCE_DEMO_API_KEY", ""), os.environ.get("BINANCE_DEMO_API_SECRET", ""))
    engine = Engine(cfg, journal, client)
    asyncio.run(run_stream(engine, args.config))


if __name__ == "__main__":
    main()
