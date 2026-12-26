"""ANALYSE: gives every new or fallback transaction a category using learned and static rules."""
from services.analytics_service import category_for


def run(conn, user):
    rows = conn.execute(
        "SELECT id, merchant_normalised, category, category_source FROM transactions "
        "WHERE user_id=? AND (category IS NULL OR category_source='fallback')",
        (user,),
    ).fetchall()
    updated = 0
    for r in rows:
        cat, src = category_for(r[1], conn, user)
        if cat != r[2] or src != r[3]:
            conn.execute("UPDATE transactions SET category=?, category_source=? WHERE id=?", (cat, src, r[0]))
            updated += 1
    return {"status": "success", "message": f"Categorised {updated} transactions with rules & learned memory", "data": {}}
