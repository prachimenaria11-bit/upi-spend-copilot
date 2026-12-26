"""All money calculations. Pages call these functions and never do their own sums."""
import re

from config import RULES

SPEND = "txn_type='debit' AND status='success' AND is_duplicate_candidate=0"


def category_for(name):
    for category, words in RULES.items():
        if any(re.search(rf"\b{w}\b", name) for w in words):
            return category, "rule"
    return "Other", "fallback"


def process(conn, user_id):
    """Categorise new rows, then raise duplicate and unusual-amount cases."""
    normal = {(r[0], r[1]) for r in conn.execute(
        "SELECT t.merchant_normalised, t.amount_paise FROM flags f JOIN transactions t ON t.id=f.transaction_id "
        "WHERE f.user_id=? AND f.case_status='Marked normal'", (user_id,))}
    rows = conn.execute("SELECT * FROM transactions WHERE user_id=? ORDER BY txn_date, txn_time, id", (user_id,)).fetchall()
    history = {}
    for r in rows:
        name, amount = r["merchant_normalised"], r["amount_paise"]
        if not r["category"]:
            conn.execute("UPDATE transactions SET category=?, category_source=? WHERE id=?", (*category_for(name), r["id"]))
        if r["txn_type"] != "debit" or r["status"] != "success":
            continue
        past = history.setdefault(name, [])
        if (name, amount) in normal:
            conn.execute("UPDATE transactions SET is_duplicate_candidate=0, is_anomaly=0 WHERE id=?", (r["id"],))
        elif r["is_duplicate_candidate"]:
            first = [p for p in past if p["amount_paise"] == amount][-1]
            _flag(conn, user_id, "duplicate", r, first["id"], "Same merchant and amount within 5 minutes",
                  f"Paid twice at {first['txn_time']} and {r['txn_time']}", amount, amount)
        elif len(past) >= 3 and amount * len(past) > 3 * sum(p["amount_paise"] for p in past):
            average = sum(p["amount_paise"] for p in past) // len(past)
            conn.execute("UPDATE transactions SET is_anomaly=1 WHERE id=?", (r["id"],))
            _flag(conn, user_id, "unusual", r, None, "Above 3 times the average of earlier payments",
                  f"Compared with {len(past)} earlier payments to this merchant", average, amount)
        if not r["is_duplicate_candidate"]:
            past.append(r)


def _flag(conn, user_id, kind, row, related, rule, reason, baseline, observed):
    if not conn.execute("SELECT 1 FROM flags WHERE flag_type=? AND transaction_id=?", (kind, row["id"])).fetchone():
        conn.execute("INSERT INTO flags(user_id,flag_type,transaction_id,related_transaction_id,rule_name,reason,"
                     "baseline_paise,observed_paise,ratio) VALUES(?,?,?,?,?,?,?,?,?)",
                     (user_id, kind, row["id"], related, rule, reason, baseline, observed, round(observed / baseline, 1)))


def summary(conn, user_id, month):
    args = (user_id, month + "%")
    where = "FROM transactions WHERE user_id=? AND txn_date LIKE ?"
    def one(select, extra="1"):
        return conn.execute(f"SELECT {select} {where} AND {extra}", args).fetchone()[0] or 0
    cats = dict(conn.execute(f"SELECT category, SUM(amount_paise) {where} AND {SPEND} GROUP BY category", args).fetchall())
    limits = conn.execute("SELECT category, monthly_limit_paise FROM budgets WHERE user_id=? AND month=?", (user_id, month))
    budgets = []
    for category, limit in limits.fetchall():
        used = cats.get(category, 0)
        status = "Over budget" if used > limit else "Warning" if used * 100 >= limit * 80 else "OK"
        budgets.append({"category": category, "limit": limit, "used": used, "status": status,
                        "percent": used * 100 // limit})
    return {"spent": one("SUM(amount_paise)", SPEND),
            "received": one("SUM(amount_paise)", "txn_type='credit' AND status IN ('success','refund_received')"),
            "count": one("COUNT(*)"), "duplicates": one("COUNT(*)", "is_duplicate_candidate=1"),
            "unusual": one("COUNT(*)", "is_anomaly=1"), "categories": cats, "budgets": budgets,
            "daily": dict(conn.execute(f"SELECT substr(txn_date,9), SUM(amount_paise)/100.0 {where} AND {SPEND} GROUP BY 1", args).fetchall()),
            "recent": conn.execute(f"SELECT * {where} ORDER BY txn_date DESC, txn_time DESC LIMIT 6", args).fetchall()}
