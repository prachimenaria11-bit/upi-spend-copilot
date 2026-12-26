import json

import pytest

from app import app
from database.db import ROOT, connect

KEY = json.loads((ROOT / "data" / "answer_key.json").read_text())


@pytest.fixture
def client(tmp_path):
    app.config["DB_PATH"] = tmp_path / "t.db"
    return app.test_client()


def post(client, url, **form):
    with client.session_transaction() as s:
        s["csrf"] = "t"
    return client.post(url, data={"csrf": "t", **form}, follow_redirects=True)


def register(client, name="asha"):
    return post(client, "/", username=name, password="password123", action="register")


def test_pages_need_login_and_posts_need_token(client):
    for path in ["/dashboard", "/transactions", "/cases", "/budgets", "/upload"]:
        assert client.get(path).status_code == 302
    assert client.post("/", data={}).status_code == 400


def test_detection_and_categories_match_answer_key(client):
    register(client)
    post(client, "/upload", action="sample")
    db = connect(app.config["DB_PATH"])
    ids = lambda kind: {r[0] for r in db.execute("SELECT t.source_row_id FROM flags f JOIN transactions t "
                                                 "ON t.id=f.transaction_id WHERE flag_type=?", (kind,))}
    assert ids("unusual") == set(KEY["unusual_ids"])
    assert ids("duplicate") == {p[1] for p in KEY["duplicate_pairs"]}
    for name, category in db.execute("SELECT merchant_raw, category FROM transactions WHERE txn_type='debit'"):
        assert category == KEY["categories"][name]
    for path in ["/dashboard", "/transactions", "/cases", "/budgets"]:
        assert client.get(path).status_code == 200


def test_budget_levels(client):
    from services.analytics_service import summary
    register(client)
    post(client, "/upload", action="sample")
    db = connect(app.config["DB_PATH"])
    used = summary(db, 1, "2026-12")["categories"]["Food"]
    for limit, status in [(used * 2, "OK"), (used * 100 // 80, "Warning"), (used, "Warning"), (used - 1, "Over budget")]:
        post(client, "/budgets", category="Food", month="2026-12", limit=f"{limit / 100:.2f}")
        assert summary(db, 1, "2026-12")["budgets"][0]["status"] == status


def test_users_cannot_touch_each_other_and_correction_is_logged(client):
    register(client)
    post(client, "/upload", action="sample")
    assert post(client, "/transactions", id=1, category="Bills").status_code == 200
    db = connect(app.config["DB_PATH"])
    assert db.execute("SELECT COUNT(*) FROM audit_log WHERE event='category_changed'").fetchone()[0] == 1
    post(client, "/logout")
    register(client, "ravi")
    assert post(client, "/transactions", id=1, category="Food").status_code == 404
    assert "Swiggy" not in client.get("/transactions").get_data(as_text=True)


def test_seeded_demo_account_is_ready_to_use(tmp_path):
    from database.seed import seed
    path = tmp_path / "seed.db"
    seed(path)
    seed(path)
    db = connect(path)
    assert db.execute("SELECT COUNT(*) FROM transactions WHERE category IS NULL").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM flags").fetchone()[0] == len(KEY["unusual_ids"]) + len(KEY["duplicate_pairs"])


def test_approval_verification_rollback_and_audit(client, monkeypatch):
    import orchestrator
    from services import audit_service
    register(client)
    post(client, "/upload", action="sample")
    db = connect(app.config["DB_PATH"])
    ids = [r[0] for r in db.execute("SELECT id FROM actions ORDER BY id")]
    count = lambda: db.execute("SELECT COUNT(*) FROM reminders").fetchone()[0]
    assert len(ids) == 5 and count() == 0
    assert orchestrator.decide(db, 999, ids[0], True) is None
    assert "verified" in orchestrator.decide(db, 1, ids[0], True)
    assert orchestrator.decide(db, 1, ids[0], True) is None and count() == 1
    orchestrator.decide(db, 1, ids[1], False)
    orchestrator.run(db, 1, "manual_recalc")
    assert count() == 1 and db.execute("SELECT COUNT(*) FROM actions").fetchone()[0] == 5
    monkeypatch.setattr(orchestrator.memory_verification_agent, "verify", lambda *a: False)
    assert "failed" in orchestrator.decide(db, 1, ids[2], True) and count() == 1
    assert db.execute("SELECT COUNT(*) FROM agent_steps WHERE status='failed'").fetchone()[0] == 2  # execute and verify
    assert "intact" in audit_service.verify(db)
    with db:
        db.execute("UPDATE audit_log SET event='edited' WHERE id=1")
    assert "broken at entry 1" in audit_service.verify(db)
    for path in ["/approvals", "/agents", "/audit?verify=1", "/copilot?q=food"]:
        assert client.get(path).status_code == 200
