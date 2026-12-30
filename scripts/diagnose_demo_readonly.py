"""Signed GET diagnostics for Binance Demo; never mutates exchange state."""
import json, os, sys
from urllib.error import HTTPError, URLError
from bottrading.art_demo import ReadOnlyDemoClient, now_ms


def safe_error(exc):
    result = {"type": type(exc).__name__}
    if isinstance(exc, HTTPError):
        result["http_status"] = exc.code
        try:
            body = exc.read().decode("utf-8", "replace")
            value = json.loads(body)
            if "code" in value: result["binance_code"] = value["code"]
            if "msg" in value: result["binance_message"] = str(value["msg"])[:300]
        except Exception: result["binance_message"] = "unparseable_error_body"
    elif isinstance(exc, URLError):
        result["reason"] = type(exc.reason).__name__
    else:
        result["message"] = str(exc)[:300]
    return result


def main():
    key, secret = os.environ.get("BINANCE_DEMO_API_KEY"), os.environ.get("BINANCE_DEMO_API_SECRET")
    if not key or not secret:
        print(json.dumps({"status": "BLOCKED_CREDENTIALS"})); return 2
    client = ReadOnlyDemoClient(key, secret)
    checks = [
        ("time", lambda: client.sync_time() or {"clock_offset_ms": client.clock_offset_ms}),
        ("exchangeInfo", client.exchange_info),
        ("positionMode", client.position_mode),
        ("symbolConfig", lambda: client.symbol_config("HEIUSDT")),
        ("account", client.account),
        ("positions", client.positions),
        ("openOrders", lambda: client.open_orders("HEIUSDT")),
        ("openAlgoOrders", lambda: client.open_algo_orders("HEIUSDT")),
    ]
    out = {"endpoint": "https://demo-fapi.binance.com", "symbol": "HEIUSDT", "read_only": True,
           "observed_ms": now_ms(), "checks": {}}
    for name, fn in checks:
        try:
            value = fn()
            if name == "exchangeInfo":
                item = next((s for s in value.get("symbols", []) if s.get("symbol") == "HEIUSDT"), None)
                out["checks"][name] = {"ok": bool(item), "status": item.get("status") if item else None,
                    "contractType": item.get("contractType") if item else None,
                    "orderTypes": item.get("orderTypes", []) if item else []}
            elif name in {"positions", "openOrders", "openAlgoOrders"}:
                rows = value if isinstance(value, list) else []
                out["checks"][name] = {"ok": True, "count": len(rows),
                    "nonzero_positions": [r.get("positionAmt") for r in rows if name == "positions" and r.get("symbol") == "HEIUSDT" and str(r.get("positionAmt")) != "0"]}
            elif name == "account": out["checks"][name] = {"ok": True, "can_read": True}
            else: out["checks"][name] = {"ok": True, "value": value if name == "time" else None}
        except Exception as exc:
            out["checks"][name] = {"ok": False, "error": safe_error(exc)}
    out["status"] = "PASS_READ_ONLY" if all(v.get("ok") for v in out["checks"].values()) else "FAILED_READ_ONLY"
    print(json.dumps(out, indent=2, default=str)); return 0 if out["status"] == "PASS_READ_ONLY" else 1


if __name__ == "__main__": sys.exit(main())
