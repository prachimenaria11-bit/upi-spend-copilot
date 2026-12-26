"""Builds the synthetic data. A fixed seed means the same files every time."""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
HEAD = ["source_row_id", "Date", "Time", "Paid_To", "Amount", "Type", "Txn_ID", "Status"]
random.seed(27)
rows = []


def add(day, time, who, amount, kind="debit", status="success"):
    rows.append([f"R{len(rows)+1:04}", day.isoformat(), time, who, amount, kind, f"UPI{700000+len(rows)}", status])
    return rows[-1][0]


shops = {"Swiggy": (180, "Food"), "Zomato": (240, "Food"), "Chai Point": (40, "Food"), "Uber": (160, "Travel"),
         "Metro Card": (60, "Travel"), "Amazon": (700, "Shopping"), "Flipkart": (600, "Shopping"),
         "BookMyShow": (350, "Entertainment")}
start = date(2026, 10, 1)
span = (date(2026, 12, 26) - start).days + 1
# at most one everyday payment per shop per day, so there are no accidental duplicates
slots = random.sample([(d, s) for d in range(span) for s in shops], 350)
for d, shop in sorted(slots):
    base = shops[shop][0]
    add(start + timedelta(d), f"{random.randint(8,21):02}:{random.randint(0,59):02}", shop,
        random.randint(int(base * .7), int(base * 1.3)))
for month in (10, 11, 12):
    add(date(2026, month, 1), "09:00", "Salary Credit", 40000, "credit")
    for day, who, amount in [(2, "Netflix", 649), (3, "Spotify", 119), (5, "House Rent", 9000),
                             (7, "Jio Recharge", 299), (9, "Electricity Board", 1200)]:
        add(date(2026, month, day), "10:00", who, amount)
duplicates = []
for i in range(6):  # pairs 2 minutes apart; 23:xx is outside everyday hours
    day = date(2026, 11, 3 + i * 4)
    duplicates.append([add(day, "23:00", "Swiggy", 401 + i), add(day, "23:02", "Swiggy", 401 + i)])
unusual = [add(date(2026, 12, 20 + i), "22:30", shop, shops[shop][0] * 6)
           for i, shop in enumerate(["Zomato", "Uber", "Amazon", "Chai Point", "BookMyShow"])]
unknown = ["RAJU ENT 0392", "MS KIRANA 11", "SHREE TRDRS", "PAYTMQR 88213", "GUPTA GEN STR",
           "VK SERVICES", "NEW BOMBAY STL", "AK MOBILES 7", "SAI AGENCY", "OM SWEETS 45"]
for i, who in enumerate(unknown):
    add(date(2026, 12, 2 + i), "13:00", who, 90 + i * 15)

extra = {r for pair in duplicates for r in pair[1:]}
totals = {}
for r in rows:
    if r[5] == "debit" and r[0] not in extra:
        totals[r[1][:7]] = totals.get(r[1][:7], 0) + r[4] * 100
categories = {name: c for name, (_, c) in shops.items()}
categories.update({"Netflix": "Entertainment", "Spotify": "Entertainment", "House Rent": "Bills",
                   "Jio Recharge": "Bills", "Electricity Board": "Bills"})
categories.update({name: "Other" for name in unknown})
invalid = [["X1", "2026-13-40", "10:00", "Bad Date", 100, "debit", "", "success"],
           ["X2", "2026-12-01", "10:00", "Bad Amount", -5, "debit", "", "success"],
           ["X3", "2026-12-01", "10:00", "Bad Type", 50, "transfer", "", "success"]]


def write(name, body):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([HEAD] + body)


write("synthetic_transactions.csv", rows + invalid)
write("followup_transactions.csv", [
    ["F1", "2026-12-28", "11:00", "Flipkart", 600, "debit", "UPI900001", "failed"],
    ["F2", "2026-12-29", "09:30", "Flipkart", 600, "credit", "UPI900002", "refund_received"],
    ["F3", "2026-12-30", "18:00", "Uber", 220, "debit", "UPI900003", "failed"]])
(DATA / "answer_key.json").write_text(json.dumps(
    {"valid_rows": len(rows), "invalid_rows": len(invalid), "monthly_spend_paise": totals,
     "duplicate_pairs": duplicates, "unusual_ids": unusual, "categories": categories}, indent=2))
print(len(rows), "valid rows")
