"""Reads a CSV, checks every row, and saves the good ones. Bad rows are reported, never dropped silently."""
import hashlib
import io
import re
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

import pandas as pd

MAX_BYTES = 2 * 1024 * 1024
ALIASES = {"date": "txn_date", "time": "txn_time", "paid_to": "merchant", "amount": "amount",
           "type": "txn_type", "txn_id": "upi_ref", "status": "status", "note": "note"}
REQUIRED = ["txn_date", "merchant", "amount", "txn_type"]
STATUSES = {"success", "failed", "pending", "refunded", "refund_received"}


def normalise(name):
    return " ".join(re.sub(r"[^A-Za-z0-9]+", " ", name).split()).upper()


def parse_date(text):
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("date is not valid")


def to_paise(text):
    try:
        value = Decimal(text.replace(",", "").replace("₹", ""))
    except InvalidOperation:
        raise ValueError("amount is missing or not a number")
    if not value.is_finite() or value <= 0 or value * 100 != int(value * 100):
        raise ValueError("amount must be above zero with at most 2 decimals")
    return int(value * 100)


def read_csv(name, data):
    """Returns (good rows, rejected rows). Raises ValueError if the whole file is unusable."""
    if not name.lower().endswith(".csv") or not data or len(data) > MAX_BYTES:
        raise ValueError("Upload a non-empty .csv file of 2 MB or less.")
    frame = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    keys = [c.strip().lower() for c in frame.columns]
    frame.columns = [ALIASES.get(k, k) for k in keys]
    missing = [c for c in REQUIRED if c not in frame.columns]
    if missing:
        raise ValueError("Missing required column: " + ", ".join(missing))
    good, bad = [], []
    for number, raw in enumerate(frame.to_dict("records"), start=2):  # line 1 is the header
        row = {k: v.strip() for k, v in raw.items()}
        if row["txn_date"].lower() in ("date", "txn_date"):
            continue  # a header line repeated inside the file
        try:
            kind, status = row["txn_type"].lower(), row.get("status", "").lower()
            time = row.get("txn_time", "")
            if kind not in ("debit", "credit"):
                raise ValueError("type must be debit or credit")
            if status and status not in STATUSES:
                raise ValueError("status is not recognised")
            if not normalise(row["merchant"]):
                raise ValueError("merchant is missing")
            if time:
                time = datetime.strptime(time, "%H:%M").strftime("%H:%M")
            review = (not status and kind == "credit") or not time
            good.append({
                "source_row_id": row.get("source_row_id") or f"{hashlib.sha256(data).hexdigest()[:12]}-{number}",
                "txn_date": parse_date(row["txn_date"]), "txn_time": time,
                "merchant_raw": row["merchant"], "merchant_normalised": normalise(row["merchant"]),
                "amount_paise": to_paise(row["amount"]), "txn_type": kind,
                "status": status or ("success" if kind == "debit" else "pending"),
                "upi_ref": row.get("upi_ref", ""), "note": "needs review" if review else row.get("note", ""),
                "line": number})
        except ValueError as error:
            bad.append({"line": number, "reason": str(error)})
    return good, bad


def mark_duplicates(conn, user_id):
    """Same merchant and amount within 5 minutes: mark the later one. Nothing is deleted."""
    last = {}
    rows = conn.execute("SELECT * FROM transactions WHERE user_id=? AND txn_type='debit' AND status='success' "
                        "AND txn_time!='' ORDER BY txn_date, txn_time, id", (user_id,)).fetchall()
    for r in rows:
        key = (r["merchant_normalised"], r["amount_paise"])
        when = datetime.fromisoformat(f"{r['txn_date']} {r['txn_time']}")
        if key in last and when - last[key] <= timedelta(minutes=5):
            conn.execute("UPDATE transactions SET is_duplicate_candidate=1 WHERE id=? AND user_id=?", (r["id"], user_id))
        last[key] = when


def import_csv(conn, user_id, name, data, save=True):
    """save=False gives the preview. save=True writes everything in one database transaction."""
    good, bad = read_csv(name, data)
    digest = hashlib.sha256(data).hexdigest()
    if conn.execute("SELECT 1 FROM import_batches WHERE user_id=? AND file_hash=?", (user_id, digest)).fetchone():
        raise ValueError("This file has already been imported.")
    seen = {r[0] for r in conn.execute("SELECT source_row_id FROM transactions WHERE user_id=?", (user_id,))}
    accepted = []
    for row in good:
        if row["source_row_id"] in seen:
            bad.append({"line": row["line"], "reason": "row ID already exists"})
        else:
            seen.add(row["source_row_id"])
            accepted.append(row)
    report = {"received": len(accepted) + len(bad), "accepted": len(accepted), "rejected": len(bad),
              "needs_review": sum(r["note"] == "needs review" for r in accepted),
              "errors": bad, "preview": accepted[:5]}
    if save:
        with conn:  # all or nothing
            batch = conn.execute("INSERT INTO import_batches(user_id,file_hash,file_name,accepted_count,rejected_count) "
                                 "VALUES(?,?,?,?,?)", (user_id, digest, name, len(accepted), len(bad))).lastrowid
            for row in accepted:
                values = {k: v for k, v in row.items() if k != "line"}
                values.update(user_id=user_id, import_batch_id=batch)
                # column names come from the fixed dictionary above, values are parameters
                conn.execute(f"INSERT INTO transactions({','.join(values)}) VALUES({','.join('?' * len(values))})",
                             list(values.values()))
            mark_duplicates(conn, user_id)
    return report
