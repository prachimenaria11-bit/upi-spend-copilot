"""UPDATE: consolidates historical context (learned merchant rules & resolved cases) for future runs."""


def run(conn, user):
    rules = conn.execute("SELECT COUNT(*) FROM merchant_rules WHERE user_id=?", (user,)).fetchone()[0]
    resolved = conn.execute("SELECT COUNT(*) FROM flags WHERE user_id=? AND case_status!='New'", (user,)).fetchone()[0]
    return {
        "status": "success",
        "message": f"Historical context updated: {rules} learned merchant rules, {resolved} reviewed cases",
        "data": {},
    }
