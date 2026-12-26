"""Creates the database, a demo user and loads the sample data. Run: python -m database.seed"""
from werkzeug.security import generate_password_hash

from database.db import DB_PATH, ROOT, connect
from services import analytics_service
from services.transaction_service import import_csv


def seed(path=DB_PATH):
    conn = connect(path)
    with conn:
        conn.execute("INSERT OR IGNORE INTO users(username,password_hash) VALUES(?,?)",
                     ("demo", generate_password_hash("demo-only-1234")))
    user = conn.execute("SELECT id FROM users WHERE username='demo'").fetchone()[0]
    sample = ROOT / "data" / "synthetic_transactions.csv"
    try:
        report = import_csv(conn, user, sample.name, sample.read_bytes())
    except ValueError as error:
        report = str(error)
    with conn:  # categorise and raise cases; safe to run again
        analytics_service.process(conn, user)
    conn.close()
    return report


if __name__ == "__main__":
    result = seed()
    if isinstance(result, dict):
        result.pop("preview")
    print(result)
