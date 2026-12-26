"""PLAN: reports savings goals. Goal editing is planned."""


def run(conn, user):
    count = conn.execute("SELECT COUNT(*) FROM goals WHERE user_id=?", (user,)).fetchone()[0]
    return {"status": "success", "message": f"{count} savings goals recorded", "data": {}}
