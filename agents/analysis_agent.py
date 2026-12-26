"""ANALYSE: raises duplicate and unusual-amount cases."""
from services.analytics_service import process


def run(conn, user):
    process(conn, user)
    count = conn.execute("SELECT COUNT(*) FROM flags WHERE user_id=? AND case_status='New'", (user,)).fetchone()[0]
    return {"status": "success", "message": f"{count} new spending cases", "data": {}}
