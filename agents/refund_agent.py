"""Matches each failed debit to a refund of the same amount within 7 days."""


def run(conn, user):
    failed = conn.execute("SELECT * FROM transactions WHERE user_id=? AND txn_type='debit' AND status='failed'", (user,)).fetchall()
    conn.execute("DELETE FROM refund_records WHERE user_id=?", (user,))
    open_count, used = 0, set()
    for f in failed:
        matches = [r[0] for r in conn.execute("SELECT id FROM transactions WHERE user_id=? AND txn_type='credit' AND amount_paise=? "
                   "AND txn_date BETWEEN ? AND date(?, '+7 days')", (user, f["amount_paise"], f["txn_date"], f["txn_date"])) if r[0] not in used]
        status = "refund_received" if len(matches) == 1 else "requires_verification" if matches else "refund_pending"
        if len(matches) == 1:
            used.add(matches[0])
        open_count += status != "refund_received"
        conn.execute("INSERT INTO refund_records(user_id,failed_transaction_id,matched_transaction_id,status,waiting_days) VALUES(?,?,?,?,7)",
                     (user, f["id"], matches[0] if len(matches) == 1 else None, status))
    return {"status": "success", "message": f"{len(failed)} failed payments, {open_count} without a confirmed refund", "data": {}}
