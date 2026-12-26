"""ANALYSE: gives every new transaction a category."""
from services.analytics_service import category_for


def run(conn, user):
    rows = conn.execute("SELECT id, merchant_normalised FROM transactions WHERE user_id=? AND category IS NULL", (user,)).fetchall()
    for r in rows:
        conn.execute("UPDATE transactions SET category=?, category_source=? WHERE id=?", (*category_for(r[1]), r[0]))
    return {"status": "success", "message": f"Categorised {len(rows)} new transactions", "data": {}}
