"""PLAN: checks budgets in the latest month."""
from services.analytics_service import summary


def run(conn, user):
    month = conn.execute("SELECT MAX(substr(txn_date,1,7)) FROM transactions WHERE user_id=?", (user,)).fetchone()[0] or ""
    near = [b["category"] for b in summary(conn, user, month)["budgets"] if b["status"] != "OK"]
    return {"status": "success", "message": "Near or over limit: " + ", ".join(near) if near else "No budget is near its limit", "data": {}}
