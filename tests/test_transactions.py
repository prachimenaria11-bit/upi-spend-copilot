import json

import pytest

from database.db import ROOT, connect
from services.transaction_service import import_csv

SAMPLE = (ROOT / "data" / "synthetic_transactions.csv").read_bytes()
KEY = json.loads((ROOT / "data" / "answer_key.json").read_text())


@pytest.fixture
def db(tmp_path):
    conn = connect(tmp_path / "test.db")
    conn.execute("INSERT INTO users(id,username,password_hash) VALUES(1,'a','x'),(2,'b','x')")
    conn.commit()
    yield conn
    conn.close()


def test_valid_and_invalid_rows(db):
    report = import_csv(db, 1, "s.csv", SAMPLE)
    assert (report["accepted"], report["rejected"]) == (KEY["valid_rows"], KEY["invalid_rows"])
    assert all(e["line"] and e["reason"] for e in report["errors"])


def test_preview_saves_nothing(db):
    import_csv(db, 1, "s.csv", SAMPLE, save=False)
    assert db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0


def test_same_file_twice_is_refused_but_another_user_may_import(db):
    import_csv(db, 1, "s.csv", SAMPLE)
    with pytest.raises(ValueError, match="already"):
        import_csv(db, 1, "s.csv", SAMPLE)
    assert import_csv(db, 2, "s.csv", SAMPLE)["accepted"] == KEY["valid_rows"]


@pytest.mark.parametrize("name,data", [("a.txt", b"x"), ("a.csv", b""), ("a.csv", b"Date,Amount\n1,2\n")])
def test_bad_files_are_refused(db, name, data):
    with pytest.raises(ValueError):
        import_csv(db, 1, name, data)


def test_duplicates_and_totals_match_answer_key(db):
    import_csv(db, 1, "s.csv", SAMPLE)
    found = {r[0] for r in db.execute("SELECT source_row_id FROM transactions WHERE is_duplicate_candidate=1")}
    assert found == {pair[1] for pair in KEY["duplicate_pairs"]}
    totals = dict(db.execute("SELECT substr(txn_date,1,7), SUM(amount_paise) FROM transactions WHERE user_id=1 "
                             "AND txn_type='debit' AND is_duplicate_candidate=0 GROUP BY 1"))
    assert totals == KEY["monthly_spend_paise"]
