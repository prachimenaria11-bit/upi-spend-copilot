"""OBSERVE: counts the records and rows needing review."""


def run(conn, user):
    total, review = conn.execute("SELECT COUNT(*), SUM(note='needs review') FROM transactions WHERE user_id=?", (user,)).fetchone()
    return {"status": "success", "message": f"Read {total} transactions, {review or 0} need review", "data": {}}
