"""Keyword & intent matching in English and basic Hinglish. Every figure comes from the database."""
import re

from config import CATEGORIES
from services.analytics_service import simulate_affordability, summary
from services.transaction_service import to_paise
from utils.money import rupees

QUESTIONS = [
    "How much did I spend on food this month?",
    "Find my unusual expenses",
    "Which budgets are near the limit?",
    "What is my weekly spending summary?",
    "What subscriptions do I have?",
    "Are any refunds pending?",
    "How much is safe to spend?",
]


def answer(conn, user, text):
    q = text.lower().strip()
    month = conn.execute("SELECT MAX(substr(txn_date,1,7)) FROM transactions WHERE user_id=?", (user,)).fetchone()[0] or ""
    if not month:
        return "No transactions loaded yet. Upload a CSV or load sample data first."
    s = summary(conn, user, month)

    if "afford" in q or "kya main" in q or "le sakta" in q:
        m = re.search(r"(\d[\d,]*(?:\.\d{1,2})?)", q)
        if m:
            try:
                amt = to_paise(m.group(1))
                cat = next((c for c in CATEGORIES if c.lower() in q), "Shopping")
                sim = simulate_affordability(conn, user, month, amt, cat)
                return (f"Simulation for {rupees(amt)} ({cat}): {sim['verdict']} "
                        f"Safe-to-Spend would change from {rupees(sim['safe_before'])} to {rupees(sim['safe_after'])}. "
                        f"(Estimate only, not financial advice.)")
            except ValueError:
                pass

    if "safe" in q or "bacha" in q or "allowance" in q:
        safe = s["safe"]
        return (f"Estimated Safe-to-Spend in {month}: {rupees(safe['remaining'])} "
                f"(about {rupees(safe['daily_allowance'])}/day across {safe['days_left']} remaining days).")

    if "week" in q or "hafte" in q:
        parts = ", ".join(f"{k}: ₹{v:,.2f}" for k, v in s["weekly"].items() if v > 0)
        return f"Weekly spending in {month}: {parts or 'no debits recorded'}."

    if "food" in q or "khana" in q:
        return f"Food in {month}: {rupees(s['categories'].get('Food', 0))}. Sum of successful food debits, duplicates counted once."

    for cat in CATEGORIES:
        if cat.lower() in q:
            return f"{cat} in {month}: {rupees(s['categories'].get(cat, 0))} across successful debits."

    if "unusual" in q or "ajeeb" in q or "anomal" in q:
        rows = conn.execute(
            "SELECT t.merchant_raw, f.observed_paise, t.source_row_id FROM flags f JOIN transactions t ON t.id=f.transaction_id "
            "WHERE f.user_id=? AND flag_type='unusual' AND case_status!='Marked normal'",
            (user,),
        )
        return "; ".join(f"{r[0]} {rupees(r[1])} ({r[2]})" for r in rows) or "No unusual expenses are open."

    if "duplicate" in q:
        rows = conn.execute(
            "SELECT t.merchant_raw, f.observed_paise, t.txn_date FROM flags f JOIN transactions t ON t.id=f.transaction_id "
            "WHERE f.user_id=? AND flag_type='duplicate' AND case_status!='Marked normal'",
            (user,),
        )
        return "; ".join(f"{r[0]} {rupees(r[1])} on {r[2]}" for r in rows) or "No open duplicate cases."

    if "budget" in q or "limit" in q:
        near = [f"{b['category']} {b['percent']}%" for b in s["budgets"] if b["status"] != "OK"]
        return ", ".join(near) or f"No budget is near its limit in {month}."

    if "subscription" in q or "recurring" in q:
        rows = conn.execute("SELECT DISTINCT json_extract(payload_json,'$.merchant') FROM actions WHERE user_id=?", (user,))
        return "Monthly payments found: " + (", ".join(r[0] for r in rows) or "none") + "."

    if "refund" in q:
        count = conn.execute("SELECT COUNT(*) FROM refund_records WHERE user_id=? AND status!='refund_received'", (user,)).fetchone()[0]
        return f"{count} failed payments have no confirmed refund."

    if "goal" in q or "saving" in q or "bachat" in q:
        goals = conn.execute("SELECT title, saved_paise, target_paise FROM savings_goals WHERE user_id=?", (user,)).fetchall()
        if not goals:
            return "You haven't added a savings goal yet. Open Goals & Simulator to create one."
        return "; ".join(f"{g[0]}: {rupees(g[1])} / {rupees(g[2])}" for g in goals)

    if "total" in q or "spend" in q or "kharch" in q or "summary" in q:
        top = max(s["categories"].items(), key=lambda kv: kv[1], default=("None", 0))
        return (f"In {month}, you spent {rupees(s['spent'])} and received {rupees(s['received'])} "
                f"across {s['count']} transactions. Highest category: {top[0]} ({rupees(top[1])}).")

    return "Ask me about food/category spend, weekly summary, unusual or duplicate cases, budgets, subscriptions, refunds, goals, or 'can I afford 2500?'."
