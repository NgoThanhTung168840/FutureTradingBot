"""Fail-closed ART V2 Binance USD-M Demo runner. No production trading URL exists here."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from dataclasses import asdict
from decimal import Decimal, ROUND_DOWN
import hashlib
import hmac
import json
import os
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


class UncertainOrder(RuntimeError):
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
                     int(raw.get("stale_ms", 5000)), db_path=raw.get("db_path", "data/art_demo/journal.sqlite3"))
        if min(result.max_notional, result.max_session_loss, result.max_fee_budget) <= 0 or result.max_orders <= 0 or result.stale_ms <= 0:
            raise ValueError("Risk limits must be positive")
        return result


class Journal:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts_ms INTEGER, kind TEXT, payload TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS intents (client_id TEXT PRIMARY KEY, kind TEXT, status TEXT, created_ms INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS fills (symbol TEXT, order_id TEXT, trade_id TEXT, PRIMARY KEY(symbol,order_id,trade_id))")
        self.db.commit()

    def event(self, kind: str, **payload):
        self.db.execute("INSERT INTO events(ts_ms,kind,payload) VALUES(?,?,?)", (now_ms(), kind, json.dumps(payload, default=str, sort_keys=True)))
        self.db.commit()

    def set(self, key: str, value):
        self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value, default=str)))
        self.db.commit()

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
        return self.db.execute("SELECT client_id,kind FROM intents WHERE status NOT IN ('FILLED','CANCELED','EXPIRED','REJECTED','EXPIRED_IN_MATCH')").fetchall()

    def mark_fill(self, symbol, order_id, trade_id) -> bool:
        cursor = self.db.execute("INSERT OR IGNORE INTO fills VALUES(?,?,?)", (str(symbol), str(order_id), str(trade_id)))
        self.db.commit()
        return cursor.rowcount == 1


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

    def algo_order(self, cid):
        return self.call("GET", "/fapi/v1/algoOrder", {"clientAlgoId": cid}, signed=True)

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


def symbol_rules(info: dict, symbol: str) -> dict:
    item = next((s for s in info["symbols"] if s["symbol"] == symbol), None)
    if not item or item.get("contractType") != "PERPETUAL" or item.get("status") != "TRADING":
        raise ValueError("Symbol unavailable as Demo USDT perpetual")
    filters = {f["filterType"]: f for f in item["filters"]}
    return {"step": Decimal(filters["LOT_SIZE"]["stepSize"]),
            "min_qty": Decimal(filters["LOT_SIZE"]["minQty"]),
            "min_notional": Decimal(str(filters.get("MIN_NOTIONAL", {}).get("notional", "0"))),
            "tick": Decimal(filters["PRICE_FILTER"]["tickSize"])}


def floor_step(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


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
        self.rules = None
        self.position_qty = Decimal("0")
        self.pending_id = None
        self.stop_id = None
        self.last_market_ms = 0
        self.last_price = None
        self.orders = int(journal.get("orders", 0))
        self.fees = Decimal(str(journal.get("fees", "0")))
        self.realized = Decimal(str(journal.get("realized", "0")))
        self.session_start_equity = None
        self.new_entries = False
        self.shadow_pending = None
        self.shadow_entry = None
        self.shadow_pnl = Decimal(str(journal.get("shadow_pnl", "0")))

    def transition(self, state: str, reason: str):
        old = self.state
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
        positions = self.client.positions()
        active = [p for p in positions if Decimal(str(p["positionAmt"])) != 0]
        if active or self.journal.unresolved():
            self.transition("HALTED", "Existing position/order intent requires reconciliation")
            return
        self.transition("FLAT", "account reconciled")

    def on_user_event(self, msg: dict):
        self.journal.event("user_stream", message=msg)
        if msg.get("e") == "ORDER_TRADE_UPDATE":
            order = msg.get("o", {})
            if order.get("x") == "TRADE" and self.journal.mark_fill(order.get("s"), order.get("i"), order.get("t")):
                fee = Decimal(str(order.get("n", "0")))
                self.fees += fee
                self.realized += Decimal(str(order.get("rp", "0"))) - fee
                self.journal.set("fees", self.fees)
                self.journal.set("realized", self.realized)
                self.journal.event("fill", client_id=order.get("c"), order_id=order.get("i"),
                                   trade_id=order.get("t"), quantity=order.get("l"),
                                   price=order.get("L"), fee=fee, realized=order.get("rp"))
            if self.stop_id and order.get("c") == self.stop_id and order.get("X") in TERMINAL:
                self.stop_id = None
                self.stop_new_entries()
                self.transition("HALTED", "protective stop changed; reconcile position")
            if self.pending_id and order.get("c") == self.pending_id:
                self.reconcile_pending()
        elif msg.get("e") == "ACCOUNT_UPDATE":
            if msg.get("a", {}).get("m") == "FUNDING_FEE":
                self.journal.event("funding", event_ms=msg.get("E"), balances=msg.get("a", {}).get("B", []))
            for balance in msg.get("a", {}).get("B", []):
                if balance.get("a") == "USDT":
                    self.journal.event("balance", balance=balance)
            self.journal.event("position_update", positions=msg.get("a", {}).get("P", []))
        elif msg.get("e") == "listenKeyExpired":
            self.stop_new_entries()
            self.transition("HALTED", "user stream expired")
        elif msg.get("e") in {"ALGO_UPDATE", "STRATEGY_UPDATE", "CONDITIONAL_ORDER_TRIGGER_REJECT"}:
            self.stop_new_entries()
            self.transition("HALTED", "protective order update requires reconciliation")

    def start(self):
        if self.state != "FLAT" or self.strategy.flat_anchor is None:
            raise RuntimeError("Start requires reconciled FLAT state and fresh market anchor")
        self.new_entries = True
        self.journal.event("control", command="start")

    def update_config(self, new_settings: Settings):
        if self.state != "FLAT" or self.position_qty or self.pending_id:
            raise RuntimeError("Config update requires confirmed FLAT state")
        if new_settings.mode != self.cfg.mode or new_settings.symbol != self.cfg.symbol:
            raise RuntimeError("Mode/symbol change requires a new process and journal")
        if new_settings.db_path != self.cfg.db_path:
            raise RuntimeError("Journal path cannot change in a running process")
        self.cfg = new_settings
        self.journal.event("control", command="update_config", settings=new_settings.__dict__)

    def stop_new_entries(self):
        self.new_entries = False
        self.journal.event("control", command="stop_new_entries")

    def _risk_ok(self, price: Decimal):
        if self.orders >= self.cfg.max_orders or self.fees >= self.cfg.max_fee_budget:
            return False
        if self.cfg.mode == "DEMO_TRADING":
            equity = Decimal(str(self.client.account()["totalMarginBalance"]))
            if self.session_start_equity - equity >= self.cfg.max_session_loss:
                return False
            if equity < self.cfg.max_notional:
                return False
        return True

    def on_market(self, price: Decimal, event_ms: int, received_ms: int | None = None):
        received_ms = received_ms or now_ms()
        if price <= 0 or event_ms > received_ms + 1000 or received_ms - event_ms > self.cfg.stale_ms:
            self.stop_new_entries()
            self.journal.event("stale_market", event_ms=event_ms, received_ms=received_ms)
            return
        self.last_market_ms, self.last_price = received_ms, price
        self.journal.event("market", price=price, event_ms=event_ms, received_ms=received_ms)
        if self.state not in {"FLAT", "LONG", "SHORT"}:
            return
        signal = self.strategy.observe(price)
        if not signal:
            return
        self.journal.event("signal", signal=signal, price=price, event_ms=event_ms)
        if signal == "EXIT":
            if self.cfg.mode == "DEMO_TRADING":
                self.close_position()
            else:
                self.shadow_pending = ("EXIT", received_ms + 1000)
                self.transition("EXIT_PENDING", "shadow exit waits for quote")
            return
        if not self.new_entries or not self._risk_ok(price):
            return
        if self.cfg.mode == "LIVE_SHADOW":
            self.shadow_pending = (signal, received_ms + 1000)
            self.transition("ENTRY_PENDING", "shadow entry waits for quote")
            return
        qty = floor_step(self.cfg.max_notional / price, self.rules["step"])
        if qty < self.rules["min_qty"] or qty * price < self.rules["min_notional"]:
            self.transition("HALTED", "Demo symbol filters prevent minimum order")
            return
        cid = self.journal.intent("entry")
        self.pending_id = cid
        self.transition("ENTRY_PENDING", "entry submitted")
        self.orders += 1; self.journal.set("orders", self.orders)
        try:
            side = "BUY" if signal == "LONG" else "SELL"
            self.journal.event("order_request", client_id=cid, action="entry", side=side, quantity=qty,
                               signal_event_ms=event_ms, request_ms=now_ms())
            response = self.client.market_order(self.cfg.symbol, side, qty, cid)
            self.journal.event("order_ack", client_id=cid, response=response)
            self.reconcile_pending()
        except Exception as exc:
            self.transition("HALTED", f"entry outcome unresolved: {type(exc).__name__}")
            self.journal.event("error", error_kind="entry", client_id=cid, error=str(exc))

    def on_quote(self, bid: Decimal, ask: Decimal, event_ms: int, received_ms: int | None = None):
        received_ms = received_ms or now_ms()
        self.journal.event("quote", bid=bid, ask=ask, event_ms=event_ms, received_ms=received_ms)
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

    def reconcile_pending(self):
        if not self.pending_id:
            return
        order = self.client.order(self.cfg.symbol, self.pending_id)
        self.journal.event("order_query", client_id=self.pending_id, order=order)
        status = order["status"]
        qty = Decimal(str(order.get("executedQty", "0")))
        if status == "FILLED":
            if self.state == "ENTRY_PENDING":
                self.position_qty = qty
                self.journal.set("position_qty", self.position_qty)
                side = 1 if order["side"] == "BUY" else -1
                price = Decimal(str(order["avgPrice"]))
                self.strategy.filled_entry(side, price)
                self.journal.intent_status(self.pending_id, status)
                self.pending_id = None
                self.transition("LONG" if side == 1 else "SHORT", "entry fill confirmed")
                self.install_stop()
            elif self.state == "EXIT_PENDING":
                if qty != self.position_qty:
                    self.transition("HALTED", "partial exit requires position reconciliation")
                    return
                self.position_qty = Decimal("0")
                self.journal.set("position_qty", self.position_qty)
                self.strategy.flat(Decimal(str(order["avgPrice"])))
                self.journal.intent_status(self.pending_id, status)
                self.pending_id = None
                self.transition("FLAT", "exit fill confirmed")
                self.cancel_stop()
        elif qty > 0:
            self.stop_new_entries()
            self.transition("HALTED", "partial fill; cancel remainder and protect exposure")
            if self.state == "HALTED" and self.position_qty == 0:
                self.position_qty = qty
                self.journal.set("position_qty", qty)
                side = 1 if order["side"] == "BUY" else -1
                self.strategy.filled_entry(side, Decimal(str(order["avgPrice"])))
                self.install_stop()
            try:
                if status not in TERMINAL:
                    self.client.cancel_order(self.cfg.symbol, self.pending_id)
                final = self.client.order(self.cfg.symbol, self.pending_id)
                self.journal.event("partial_final", order=final)
                final_qty = Decimal(str(final.get("executedQty", "0")))
                if final_qty != self.position_qty:
                    self.position_qty = final_qty
                    self.journal.set("position_qty", final_qty)
                if final["status"] in TERMINAL:
                    self.journal.intent_status(self.pending_id, final["status"])
                    self.pending_id = None
                self.transition("HALTED", "partial order requires manual position reconciliation")
            except Exception as exc:
                self.journal.event("error", error_kind="partial_cancel", error=str(exc))
                self.transition("HALTED", "partial remainder cancellation uncertain")
        elif status in TERMINAL:
            self.journal.intent_status(self.pending_id, status)
            self.pending_id = None
            self.transition("HALTED", "order ended without fill")

    def install_stop(self):
        # Disaster stop at the initial D threshold; local trailing exit remains authoritative.
        side = "SELL" if self.strategy.side == 1 else "BUY"
        raw = self.strategy.entry * (Decimal("0.99") if self.strategy.side == 1 else Decimal("1.01"))
        trigger = floor_step(raw, self.rules["tick"])
        cid = self.journal.intent("protective_stop")
        self.stop_id = cid
        self.orders += 1
        self.journal.set("orders", self.orders)
        try:
            self.journal.event("stop_request", client_id=cid, side=side, trigger=trigger, close_position=True)
            response = self.client.stop_order(self.cfg.symbol, side, trigger, cid)
            self.journal.event("stop_ack", client_id=cid, response=response)
            confirmed = self.client.algo_order(cid)
            if confirmed.get("algoStatus") not in {"NEW", "WORKING"}:
                raise RuntimeError("Protective stop not confirmed active")
            self.journal.intent_status(cid, "ACTIVE")
        except Exception as exc:
            self.transition("HALTED", "unprotected position")
            self.journal.event("error", error_kind="protective_stop", error=str(exc))
            self.close_position()

    def cancel_stop(self):
        if not self.stop_id:
            return
        cid = self.stop_id
        try:
            self.client.cancel_algo(cid)
            self.journal.intent_status(cid, "CANCELED")
            self.stop_id = None
        except Exception as exc:
            self.transition("HALTED", "stop cancellation uncertain")
            self.journal.event("error", error_kind="cancel_stop", error=str(exc))

    def close_position(self, *, manual=False):
        if manual:
            self.stop_new_entries()
        if self.cfg.mode != "DEMO_TRADING" or self.position_qty <= 0 or self.pending_id:
            return
        cid = self.journal.intent("exit")
        self.pending_id = cid
        self.transition("EXIT_PENDING", "reduce-only exit submitted")
        self.orders += 1; self.journal.set("orders", self.orders)
        try:
            side = "SELL" if self.strategy.side == 1 else "BUY"
            self.journal.event("order_request", client_id=cid, action="exit", side=side,
                               quantity=self.position_qty, reduce_only=True, request_ms=now_ms())
            response = self.client.market_order(self.cfg.symbol, side, self.position_qty, cid, reduce_only=True)
            self.journal.event("order_ack", client_id=cid, response=response)
            self.reconcile_pending()
        except Exception as exc:
            self.transition("HALTED", "exit outcome unknown; reconcile")
            self.journal.event("error", error_kind="exit", client_id=cid, error=str(exc))

    def emergency_stop(self):
        self.stop_new_entries()
        self.journal.event("control", command="emergency_stop")
        if self.position_qty > 0 and not self.pending_id:
            self.close_position(manual=True)
        self.transition("HALTED", "emergency stop")

    def status(self):
        return {"mode": self.cfg.mode, "symbol": self.cfg.symbol, "state": self.state,
                "new_entries": self.new_entries, "position_qty": str(self.position_qty),
                "pending_id": self.pending_id, "protective_stop_id": self.stop_id,
                "orders": self.orders, "fees": str(self.fees), "realized": str(self.realized)}

    def reconcile(self):
        if self.cfg.mode != "DEMO_TRADING":
            return
        positions = self.client.positions()
        actual = [p for p in positions if Decimal(str(p["positionAmt"])) != 0]
        if any(p["symbol"] != self.cfg.symbol for p in actual) or len(actual) > 1:
            self.transition("HALTED", "unexpected account position")
            return
        if actual and self.position_qty and abs(Decimal(str(actual[0]["positionAmt"]))) != self.position_qty:
            self.stop_new_entries()
            self.transition("HALTED", "exchange quantity differs from journal")
            return
        if self.pending_id:
            try:
                self.reconcile_pending()
            except Exception as exc:
                self.transition("HALTED", "pending order query failed")
                self.journal.event("error", error_kind="reconcile", error=str(exc))
        if actual and not self.stop_id:
            self.transition("HALTED", "position has no confirmed protective stop")
        if actual and self.stop_id:
            try:
                stop = self.client.algo_order(self.stop_id)
                if stop.get("algoStatus") not in {"NEW", "WORKING"}:
                    self.stop_new_entries()
                    self.transition("HALTED", "protective stop inactive")
            except Exception as exc:
                self.stop_new_entries()
                self.transition("HALTED", "protective stop query failed")
                self.journal.event("error", error_kind="stop_reconcile", error=str(exc))
        if not actual and self.position_qty:
            self.position_qty = Decimal("0")
            self.journal.set("position_qty", self.position_qty)
            self.stop_new_entries()
            self.transition("HALTED", "exchange position flat; stop/exit reconciliation required")


async def run_stream(engine: Engine, engine_config_path: str):
    import websockets
    symbol = engine.cfg.symbol.lower()
    market_base = DEMO_WS if engine.cfg.mode == "DEMO_TRADING" else LIVE_PUBLIC_WS
    backoff = 1
    first_connection = True
    while True:
        try:
            if engine.cfg.mode == "DEMO_TRADING":
                if first_connection:
                    engine.initialize()
                else:
                    engine.reconcile()
                key = engine.client.listen_key()
                user_url = f"{DEMO_WS}/private/ws/{key}"
            else:
                if first_connection:
                    engine.initialize()
                user_url = None
            first_connection = False
            market_url = f"{market_base}/market/ws/{symbol}@aggTrade"
            quote_url = f"{market_base}/public/ws/{symbol}@bookTicker"
            async with websockets.connect(market_url, ping_interval=20) as market, websockets.connect(quote_url, ping_interval=20) as quotes:
                inbox = asyncio.Queue(maxsize=10000)
                async def read_loop(ws, source):
                    async for raw in ws:
                        inbox.put_nowait((source, raw))
                async def user_loop():
                    if not user_url:
                        return
                    async with websockets.connect(user_url, ping_interval=20) as user:
                        async for raw in user:
                            msg = json.loads(raw)
                            engine.on_user_event(msg)
                task = asyncio.create_task(user_loop())
                market_task = asyncio.create_task(read_loop(market, "market"))
                quote_task = asyncio.create_task(read_loop(quotes, "quote"))
                last_keepalive = time.monotonic()
                last_reconcile = time.monotonic()
                try:
                    while True:
                        try:
                            source, raw = await asyncio.wait_for(inbox.get(), timeout=engine.cfg.stale_ms / 1000)
                        except asyncio.TimeoutError:
                            engine.stop_new_entries()
                            engine.transition("HALTED", "market stream stale")
                            raise RuntimeError("market stream stale")
                        if engine.cfg.mode == "DEMO_TRADING" and time.monotonic() - last_keepalive > 1800:
                            engine.client.keepalive(); last_keepalive = time.monotonic()
                        if engine.cfg.mode == "DEMO_TRADING" and time.monotonic() - last_reconcile > 30:
                            engine.reconcile(); last_reconcile = time.monotonic()
                        control = engine.journal.get("command")
                        if control:
                            engine.journal.set("command", None)
                            if control == "start":
                                try:
                                    engine.start()
                                except RuntimeError as exc:
                                    engine.journal.event("control_rejected", command=control, reason=str(exc))
                            elif control == "stop_new_entries": engine.stop_new_entries()
                            elif control == "close_position": engine.close_position(manual=True)
                            elif control == "emergency_stop": engine.emergency_stop()
                            elif control == "update_config":
                                try: engine.update_config(Settings.load(engine_config_path))
                                except Exception as exc:
                                    engine.journal.event("control_rejected", command=control, reason=str(exc))
                        msg = json.loads(raw)
                        if msg.get("e") == "aggTrade":
                            engine.on_market(Decimal(msg["p"]), int(msg["E"]))
                        elif msg.get("e") == "bookTicker":
                            engine.on_quote(Decimal(msg["b"]), Decimal(msg["a"]), int(msg["E"]))
                        if task.done() and user_url:
                            raise RuntimeError("User stream disconnected")
                        if market_task.done() or quote_task.done():
                            raise RuntimeError("Market or quote stream disconnected")
                finally:
                    task.cancel()
                    market_task.cancel()
                    quote_task.cancel()
        except (Exception, KeyboardInterrupt) as exc:
            engine.stop_new_entries()
            engine.transition("HALTED", "stream disconnected")
            engine.journal.event("error", error_kind="stream", error=str(exc))
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("command", choices=["run", "status", "positions", "performance", "start", "stop-new-entries", "close-position", "emergency-stop", "update-config"])
    args = parser.parse_args()
    cfg = Settings.load(args.config)
    journal = Journal(cfg.db_path)
    if args.command in {"start", "stop-new-entries", "close-position", "emergency-stop", "update-config"}:
        journal.set("command", args.command.replace("-", "_"))
        journal.event("control_requested", command=args.command)
        print("Command queued; inspect status and journal for confirmed outcome.")
        return
    if args.command == "status":
        print(json.dumps({"mode": cfg.mode, "symbol": cfg.symbol, "state": journal.get("state", "HALTED"),
                          "orders": journal.get("orders", 0), "fees": journal.get("fees", "0"),
                          "realized": journal.get("realized", "0"),
                          "position_qty": journal.get("position_qty", "0"),
                          "unresolved_intents": journal.unresolved()}, indent=2))
        return
    if args.command == "performance":
        print(json.dumps({"mode": cfg.mode, "orders": journal.get("orders", 0),
                          "fee_usdt": journal.get("fees", "0"),
                          "realized_after_fee_usdt": journal.get("realized", "0"),
                          "shadow_price_unit_pnl": journal.get("shadow_pnl", "0")}, indent=2))
        return
    if args.command == "positions":
        if cfg.mode == "LIVE_SHADOW":
            print(json.dumps({"state": journal.get("state", "HALTED"), "exchange_positions": "unavailable in shadow"}, indent=2))
        else:
            client = DemoClient(os.environ.get("BINANCE_DEMO_API_KEY", ""), os.environ.get("BINANCE_DEMO_API_SECRET", ""))
            client.sync_time()
            print(json.dumps([p for p in client.positions() if p.get("symbol") == cfg.symbol], indent=2))
        return
    client = None
    if cfg.mode == "DEMO_TRADING":
        client = DemoClient(os.environ.get("BINANCE_DEMO_API_KEY", ""), os.environ.get("BINANCE_DEMO_API_SECRET", ""))
    engine = Engine(cfg, journal, client)
    asyncio.run(run_stream(engine, args.config))


if __name__ == "__main__":
    main()
