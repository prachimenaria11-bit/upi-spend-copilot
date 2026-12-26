"""Runs the agents in order, records each step, and enforces approval before anything is created."""
import json
import time
import uuid

from agents import (analysis_agent, budgeting_agent, categorisation_agent, goal_agent, memory_verification_agent,
                    refund_agent, reminder_agent, transaction_agent, update_agent)
from services import audit_service

PIPELINE = [
    ("observe", transaction_agent),
    ("analyse", categorisation_agent),
    ("analyse", analysis_agent),
    ("analyse", refund_agent),
    ("plan", budgeting_agent),
    ("plan", goal_agent),
    ("plan", reminder_agent),
    ("await_approval", memory_verification_agent),
    ("update", update_agent),
]


def _start(conn, user, trigger):
    run_id = str(uuid.uuid4())
    conn.execute("INSERT INTO agent_runs(user_id,run_id,trigger,started_at) VALUES(?,?,?,datetime('now'))", (user, run_id, trigger))
    return run_id


def _step(conn, run_id, order, stage, agent, status, message, ms=0):
    conn.execute("INSERT INTO agent_steps(run_id,step_order,stage,agent,status,message,details_json,timestamp) "
                 "VALUES(?,?,?,?,?,?,?,datetime('now'))", (run_id, order, stage, agent, status, message, json.dumps({"ms": ms})))


def _finish(conn, run_id, status):
    conn.execute("UPDATE agent_runs SET finished_at=datetime('now'), overall_status=? WHERE run_id=?", (status, run_id))


def run(conn, user, trigger):
    with conn:
        run_id, overall = _start(conn, user, trigger), "success"
        for order, (stage, module) in enumerate(PIPELINE, 1):
            name, began = module.__name__.split(".")[-1], time.perf_counter()
            try:
                result = module.run(conn, user)
            except Exception as error:
                result, overall = {"status": "failed", "message": type(error).__name__}, "failed"
            _step(conn, run_id, order, stage, name, result["status"], result["message"],
                  round((time.perf_counter() - began) * 1000))
        _finish(conn, run_id, overall)
        audit_service.log(conn, user, "agent_run", trigger=trigger, status=overall)


def decide(conn, user, action_id, approve):
    """Only a pending action owned by this user can change. Returns a message, or None."""
    action = conn.execute("SELECT * FROM actions WHERE id=? AND user_id=? AND status='pending'", (action_id, user)).fetchone()
    if not action:
        return None
    payload = json.loads(action["payload_json"])
    with conn:
        if not approve:
            conn.execute("UPDATE actions SET status='rejected', decided_at=datetime('now') WHERE id=?", (action_id,))
            audit_service.log(conn, user, "rejected", action=action_id)
            return "Rejected. Nothing was created."
        conn.execute("UPDATE actions SET status='approved', decided_at=datetime('now') WHERE id=?", (action_id,))
        run_id = _start(conn, user, "approval")
        conn.execute("SAVEPOINT reminder")
        try:
            conn.execute("INSERT INTO reminders(user_id,action_id,merchant,expected_date,amount_paise,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))",
                         (user, action_id, payload["merchant"], payload["expected_date"], payload["amount_paise"]))
            ok = memory_verification_agent.verify(conn, action_id, payload)
        except Exception:
            ok = False
        if not ok:
            conn.execute("ROLLBACK TO reminder")
        conn.execute("RELEASE reminder")
        state, text = ("done", "Reminder created and verified.") if ok else ("failed", "Verification failed. Nothing was saved.")
        conn.execute("UPDATE actions SET status=?, verified_at=datetime('now'), verification_result=? WHERE id=?", (state, text, action_id))
        status = "success" if ok else "failed"
        _step(conn, run_id, 1, "execute", "reminder_agent", status, payload["merchant"])
        _step(conn, run_id, 2, "verify", "memory_verification_agent", status, text)
        _finish(conn, run_id, status)
        audit_service.log(conn, user, "approved_" + state, action=action_id)
    return text
