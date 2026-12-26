"""Keyword matching in English and basic Hinglish. Every figure comes from the database."""
from services.analytics_service import summary
from utils.money import rupees

QUESTIONS = ["How much did I spend on food this month?", "Find my unusual expenses", "Which budgets are near the limit?",
             "What subscriptions do I have?", "Are any refunds pending?"]


def answer(conn, user, text):
    q = text.lower()
    month = conn.execute("SELECT MAX(substr(txn_date,1,7)) FROM transactions WHERE user_id=?", (user,)).fetchone()[0] or ""
    if "food" in q or "khana" in q:
        return f"Food in {month}: {rupees(summary(conn, user, month)['categories'].get('Food', 0))}. Sum of successful food debits, duplicates counted once."
    if "unusual" in q or "ajeeb" in q:
        rows = conn.execute("SELECT t.merchant_raw, f.observed_paise, t.source_row_id FROM flags f JOIN transactions t ON t.id=f.transaction_id "
                            "WHERE f.user_id=? AND flag_type='unusual' AND case_status!='Marked normal'", (user,))
        return "; ".join(f"{r[0]} {rupees(r[1])} ({r[2]})" for r in rows) or "No unusual expenses are open."
    if "budget" in q or "limit" in q:
        near = [f"{b['category']} {b['percent']}%" for b in summary(conn, user, month)["budgets"] if b["status"] != "OK"]
        return ", ".join(near) or f"No budget is near its limit in {month}."
    if "subscription" in q:
        rows = conn.execute("SELECT DISTINCT json_extract(payload_json,'$.merchant') FROM actions WHERE user_id=?", (user,))
        return "Monthly payments found: " + (", ".join(r[0] for r in rows) or "none") + "."
    if "refund" in q:
        count = conn.execute("SELECT COUNT(*) FROM refund_records WHERE user_id=? AND status!='refund_received'", (user,)).fetchone()[0]
        return f"{count} failed payments have no confirmed refund."
    return "I can currently help with food spending, unusual expenses, budgets, subscriptions and refunds."
