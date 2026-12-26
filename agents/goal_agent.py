"""PLAN: reports savings goals and progress toward targets."""
from utils.money import rupees


def run(conn, user):
    legacy_count = conn.execute("SELECT COUNT(*) FROM goals WHERE user_id=?", (user,)).fetchone()[0]
    count, saved, target = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(saved_paise),0), COALESCE(SUM(target_paise),0) FROM savings_goals WHERE user_id=?",
        (user,),
    ).fetchone()
    total = legacy_count + count
    return {
        "status": "success",
        "message": f"{total} savings goals recorded ({rupees(saved)} saved of {rupees(target)} target)",
        "data": {},
    }
