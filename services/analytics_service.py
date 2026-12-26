"""All money calculations. Pages call these functions and never do their own sums."""
import calendar
import re

from config import CATEGORIES, RULES

SPEND = "txn_type='debit' AND status='success' AND is_duplicate_candidate=0"


def category_for(name, conn=None, user_id=None):
    """Checks user-learned merchant rules first, then static RULES, then fallback."""
    if conn is not None and user_id is not None:
        rules = conn.execute(
            "SELECT pattern, category FROM merchant_rules WHERE user_id=? ORDER BY LENGTH(pattern) DESC",
            (user_id,),
        ).fetchall()
        for pattern, category in rules:
            if pattern in name or re.search(rf"\b{re.escape(pattern)}\b", name):
                return category, "learned"
    for category, words in RULES.items():
        if any(re.search(rf"\b{w}\b", name) for w in words):
            return category, "rule"
    return "Other", "fallback"


def process(conn, user_id):
    """Categorise new/fallback rows using historical context, then raise duplicate and unusual-amount cases."""
    normal = {(r[0], r[1]) for r in conn.execute(
        "SELECT t.merchant_normalised, t.amount_paise FROM flags f JOIN transactions t ON t.id=f.transaction_id "
        "WHERE f.user_id=? AND f.case_status='Marked normal'", (user_id,))}
    rows = conn.execute("SELECT * FROM transactions WHERE user_id=? ORDER BY txn_date, txn_time, id", (user_id,)).fetchall()
    history = {}
    for r in rows:
        name, amount = r["merchant_normalised"], r["amount_paise"]
        if not r["category"] or r["category_source"] == "fallback":
            cat, src = category_for(name, conn, user_id)
            if cat != r["category"] or src != r["category_source"]:
                conn.execute("UPDATE transactions SET category=?, category_source=? WHERE id=?", (cat, src, r["id"]))
        if r["txn_type"] != "debit" or r["status"] != "success":
            continue
        past = history.setdefault(name, [])
        if (name, amount) in normal:
            conn.execute("UPDATE transactions SET is_duplicate_candidate=0, is_anomaly=0 WHERE id=?", (r["id"],))
        elif r["is_duplicate_candidate"]:
            matches = [p for p in past if p["amount_paise"] == amount]
            if matches:
                first = matches[-1]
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
        budgets.append({
            "category": category, "limit": limit, "used": used, "status": status,
            "percent": (used * 100 // limit) if limit else 0,
        })

    daily = dict(conn.execute(f"SELECT substr(txn_date,9), SUM(amount_paise)/100.0 {where} AND {SPEND} GROUP BY 1", args).fetchall())
    weekly = {"Week 1": 0.0, "Week 2": 0.0, "Week 3": 0.0, "Week 4": 0.0, "Week 5": 0.0}
    for day_str, val in daily.items():
        day_num = int(day_str)
        bucket = f"Week {min((day_num - 1) // 7 + 1, 5)}"
        weekly[bucket] = round(weekly[bucket] + val, 2)

    spent = one("SUM(amount_paise)", SPEND)
    received = one("SUM(amount_paise)", "txn_type='credit' AND status IN ('success','refund_received')")
    goal_gap = conn.execute(
        "SELECT COALESCE(SUM(MAX(target_paise - saved_paise, 0)), 0) FROM savings_goals WHERE user_id=?",
        (user_id,),
    ).fetchone()[0]
    goal_reserve = goal_gap // 3 if goal_gap else 0
    total_budgeted = sum(b["limit"] for b in budgets)
    baseline_pool = received if received > 0 else total_budgeted
    safe_remaining = max(baseline_pool - spent - goal_reserve, 0)

    days_in_month = 30
    if re.match(r"^\d{4}-\d{2}$", month or ""):
        y, m = map(int, month.split("-"))
        days_in_month = calendar.monthrange(y, m)[1]
    latest_day = max((int(d) for d in daily), default=1)
    days_left = max(days_in_month - latest_day + 1, 1)

    return {
        "spent": spent,
        "received": received,
        "count": one("COUNT(*)"),
        "duplicates": one("COUNT(*)", "is_duplicate_candidate=1"),
        "unusual": one("COUNT(*)", "is_anomaly=1"),
        "categories": cats,
        "budgets": budgets,
        "alerts": [b for b in budgets if b["status"] != "OK"],
        "daily": daily,
        "weekly": weekly,
        "safe": {
            "pool": baseline_pool,
            "goal_reserve": goal_reserve,
            "remaining": safe_remaining,
            "daily_allowance": safe_remaining // days_left,
            "days_left": days_left,
        },
        "recent": conn.execute(f"SELECT * {where} ORDER BY txn_date DESC, txn_time DESC LIMIT 6", args).fetchall(),
    }


def suggest_budgets(conn, user_id):
    """Generates personalised monthly limits from historical category averages."""
    rows = conn.execute(
        f"SELECT category, substr(txn_date,1,7) AS m, SUM(amount_paise) AS s "
        f"FROM transactions WHERE user_id=? AND {SPEND} GROUP BY category, m",
        (user_id,),
    ).fetchall()
    by_cat = {}
    for cat, _, total in rows:
        if cat:
            by_cat.setdefault(cat, []).append(total)
    suggestions = {}
    for cat in CATEGORIES:
        vals = by_cat.get(cat, [])
        if vals:
            avg = sum(vals) // len(vals)
            target = int(avg * 0.95) if cat in ("Food", "Shopping", "Entertainment") else avg
            suggestions[cat] = max(50000, ((target + 9999) // 10000) * 10000)
    return suggestions


def simulate_affordability(conn, user_id, month, amount_paise, category):
    """Estimates impact of a hypothetical expense without making any payment or guarantee."""
    s = summary(conn, user_id, month)
    safe_after = s["safe"]["remaining"] - amount_paise
    budget = next((b for b in s["budgets"] if b["category"] == category), None)
    budget_after_pct = ((budget["used"] + amount_paise) * 100 // budget["limit"]) if (budget and budget["limit"]) else None

    if safe_after < 0:
        verdict = "High strain — exceeds your remaining Safe-to-Spend estimate for this month."
        tone = "bad"
    elif budget_after_pct is not None and budget_after_pct > 100:
        verdict = f"Stretches budget — {category} would reach {budget_after_pct}% of its limit."
        tone = "warn"
    elif budget_after_pct is not None and budget_after_pct >= 80:
        verdict = f"Manageable with caution — {category} moves to {budget_after_pct}% of its limit."
        tone = "warn"
    else:
        verdict = "Comfortable — fits within your current Safe-to-Spend and budget limits."
        tone = "ok"

    return {
        "amount": amount_paise,
        "category": category,
        "safe_before": s["safe"]["remaining"],
        "safe_after": safe_after,
        "budget": budget,
        "budget_after_pct": budget_after_pct,
        "verdict": verdict,
        "tone": tone,
    }
