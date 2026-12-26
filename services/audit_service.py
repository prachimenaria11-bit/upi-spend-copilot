"""Append-only log. Each entry's hash includes the previous one, so edits can be detected."""
import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo


def log(conn, user_id, event, **details):
    last = conn.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    entry = {"user_id": user_id, "timestamp": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
             "event": event, "details_json": json.dumps(details, sort_keys=True),
             "previous_hash": last[0] if last else "0" * 64}
    entry["entry_hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
    conn.execute(f"INSERT INTO audit_log({','.join(entry)}) VALUES({','.join('?' * len(entry))})", list(entry.values()))
