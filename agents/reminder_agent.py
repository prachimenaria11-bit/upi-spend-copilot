"""PLAN: finds monthly payments and proposes reminders. It never creates them itself."""
import json
from datetime import date, timedelta


def run(conn, user):
    history = {}
    for r in conn.execute("SELECT merchant_raw, txn_date, amount_paise FROM transactions WHERE user_id=? AND txn_type='debit' "
                          "AND status='success' AND is_duplicate_candidate=0 ORDER BY txn_date", (user,)):
        history.setdefault(r[0], []).append((date.fromisoformat(r[1]), r[2]))
    known = {json.loads(r[0])["merchant"] for r in conn.execute("SELECT payload_json FROM actions WHERE user_id=?", (user,))}
    new = 0
    for name, items in history.items():
        gaps = [(b[0] - a[0]).days for a, b in zip(items, items[1:])]
        monthly = len(items) >= 3 and all(27 <= g <= 34 for g in gaps) and max(i[1] for i in items) * 10 <= min(i[1] for i in items) * 11
        if monthly and name not in known:
            last, amount = items[-1]
            payload = {"merchant": name, "amount_paise": amount, "expected_date": (last + timedelta(days=gaps[-1])).isoformat()}
            reason = f"Paid {len(items)} times, about a month apart, with a similar amount"
            conn.execute("INSERT INTO actions(user_id,action_type,payload_json,proposal_reason,created_at) VALUES(?,?,?,?,datetime('now'))",
                         (user, "create_reminder", json.dumps(payload), reason))
            new += 1
    return {"status": "success", "message": f"Proposed {new} new reminders", "data": {}}
