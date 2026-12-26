"""VERIFY: reads the database back to confirm a write really happened."""


def verify(conn, action_id, payload):
    rows = conn.execute("SELECT merchant, amount_paise, expected_date FROM reminders WHERE action_id=?", (action_id,)).fetchall()
    return len(rows) == 1 and tuple(rows[0]) == (payload["merchant"], payload["amount_paise"], payload["expected_date"])


def run(conn, user):
    total = conn.execute("SELECT COUNT(*) FROM actions WHERE user_id=? AND status='pending'", (user,)).fetchone()[0]
    return {"status": "success", "message": f"{total} proposals waiting for your approval", "data": {}}
