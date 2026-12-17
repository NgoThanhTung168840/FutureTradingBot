"""Read-only, sanitized journal reader for the PowerShell diagnostics bridge."""
import json
import sqlite3
import sys
import time


def read(path: str) -> dict:
    out = {"exists": True, "read_only": True}
    try:
        con = sqlite3.connect("file:" + path + "?mode=ro", uri=True)
        tables = {row[0] for row in con.execute("select name from sqlite_master where type='table'")}
        if "state" in tables:
            state = dict(con.execute("select key,value from state"))
            snap = json.loads(state.get("runtime_snapshot", "{}")) if state.get("runtime_snapshot") else {}
            keys = ("state", "operator_armed", "new_entries", "entry_eligible", "position_qty",
                    "position_side", "pending_id", "orders", "exchange_verified", "runner_id",
                    "runner_pid", "runner_heartbeat_ms", "last_valid_market_age_ms")
            out["snapshot"] = {key: snap.get(key) for key in keys}
            out["snapshot"]["journal_state"] = state.get("state")
        if "intents" in tables:
            out["unresolved_intents"] = con.execute(
                "select count(*) from intents where status not in ('FILLED','CANCELED','EXPIRED_AFTER_FLAT_VERIFIED')"
            ).fetchone()[0]
        if "commands" in tables:
            out["pending_commands"] = con.execute(
                "select count(*) from commands where status not in ('DONE','REJECTED')"
            ).fetchone()[0]
        if "events" in tables:
            rows = con.execute(
                "select kind,payload,ts_ms from events where ts_ms >= ? order by ts_ms desc limit 100",
                (int(time.time() * 1000) - 120000,),
            ).fetchall()
            kinds = {}
            for kind, _payload, _ts in rows:
                kinds[kind] = kinds.get(kind, 0) + 1
            out["recent_event_counts"] = kinds
            health = []
            for kind, payload, ts in rows:
                if kind != "stream_health":
                    continue
                try:
                    value = json.loads(payload)
                    health.append({"ts_ms": ts, "failed": value.get("failed", []),
                                   "heartbeat_age_ms": value.get("heartbeat_age_ms", {}),
                                   "message_age_ms": value.get("message_age_ms", {}),
                                   "queue_size": value.get("queue_size")})
                except Exception:
                    health.append({"ts_ms": ts, "parse_error": True})
            out["stream_health_events"] = health[-10:]
            out["error_events"] = [{"kind": kind, "ts_ms": ts} for kind, _p, ts in rows
                                    if "error" in kind or "failure" in kind][-20:]
        con.close()
    except Exception as exc:  # explicit NO_GO signal consumed by PowerShell
        out = {"exists": True, "read_only": True, "error": type(exc).__name__}
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(json.dumps({"exists": False, "read_only": True, "error": "invalid_arguments"}))
        raise SystemExit(2)
    print(json.dumps(read(sys.argv[1]), separators=(",", ":")))
