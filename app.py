"""Web routes: sign-in, checks on input, then call a service."""
import secrets

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

import config
import orchestrator
from database.db import DB_PATH, ROOT, connect
from services import analytics_service, audit_service, copilot_service
from services.transaction_service import import_csv, to_paise
from utils.money import rupees

app = Flask(__name__)
app.config.update(SECRET_KEY=config.SECRET_KEY, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=3 * 1024 * 1024, DB_PATH=DB_PATH)
app.add_template_filter(rupees)


def db():
    if "db" not in g:
        g.db = connect(app.config["DB_PATH"])
    return g.db


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()


def token():
    return session.setdefault("csrf", secrets.token_hex(16))


@app.context_processor
def shared():
    field = lambda: Markup(f'<input type="hidden" name="csrf" value="{token()}">')
    return {"brand": config, "csrf": field}


@app.before_request
def guard():
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf", ""):
        abort(400)
    if request.endpoint not in ("login", "static") and "user" not in session:
        return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name, password = request.form["username"].strip(), request.form["password"]
        if request.form.get("action") == "register":
            if not name or len(password) < 8 or db().execute("SELECT 1 FROM users WHERE username=?", (name,)).fetchone():
                flash("Choose a new username and a password of 8 or more characters.")
                return redirect(url_for("login"))
            with db():
                db().execute("INSERT INTO users(username,password_hash) VALUES(?,?)", (name, generate_password_hash(password)))
        user = db().execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user"] = user["id"]
            return redirect(url_for("dashboard"))
        flash("Wrong username or password.")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def month():
    months = [r[0] for r in db().execute("SELECT DISTINCT substr(txn_date,1,7) FROM transactions WHERE user_id=? ORDER BY 1 DESC",
                                         (session["user"],))] or ["2026-12"]
    chosen = request.values.get("month")
    return (chosen if chosen in months else months[0]), months


@app.get("/dashboard")
def dashboard():
    chosen, months = month()
    older = [m for m in months if m < chosen]
    previous = analytics_service.summary(db(), session["user"], older[0])["daily"] if older else {}
    return render_template("dashboard.html", month=chosen, months=months, previous=previous,
                           s=analytics_service.summary(db(), session["user"], chosen))


def load(name, data):
    report = import_csv(db(), session["user"], name, data)
    orchestrator.run(db(), session["user"], "upload")
    with db():
        audit_service.log(db(), session["user"], "import", file=name, accepted=report["accepted"], rejected=report["rejected"])
    flash(f"Imported {report['accepted']} rows. Rejected {report['rejected']}.")


@app.route("/upload", methods=["GET", "POST"])
def upload():
    user, report = session["user"], None
    pending = ROOT / "data" / f"pending_{user}"
    if request.method == "POST":
        action = request.form["action"]
        try:
            if action == "sample":
                load("synthetic_transactions.csv", (ROOT / "data" / "synthetic_transactions.csv").read_bytes())
            elif action == "reset":
                with db():
                    for table in ("case_decisions", "flags", "refund_records", "reminders", "actions", "transactions", "import_batches"):
                        db().execute(f"DELETE FROM {table} WHERE user_id=?", (user,))
                    audit_service.log(db(), user, "data_reset")
                flash("Your transactions and cases were removed. Budgets and the audit log were kept.")
            elif action == "preview" and request.files.get("file"):
                file = request.files["file"]
                data = file.read()
                report = import_csv(db(), user, file.filename, data, save=False)
                pending.write_bytes(data)
                session["file"] = file.filename
            elif action == "confirm" and pending.exists():
                load(session["file"], pending.read_bytes())
                pending.unlink()
        except (ValueError, UnicodeError) as error:
            flash(str(error))
    return render_template("upload.html", report=report)


@app.route("/transactions", methods=["GET", "POST"])
def transactions():
    user = session["user"]
    if request.method == "POST":
        category = request.form["category"]
        row = db().execute("SELECT * FROM transactions WHERE id=? AND user_id=?", (request.form["id"], user)).fetchone()
        if not row or category not in config.CATEGORIES:
            abort(404)
        with db():
            db().execute("UPDATE transactions SET category=?, category_source='manual' WHERE id=?", (category, row["id"]))
            audit_service.log(db(), user, "category_changed", id=row["id"], old=row["category"], new=category)
        flash("Category saved.")
        return redirect(request.full_path)
    sql, args = "SELECT * FROM transactions WHERE user_id=?", [user]
    for field, clause in [("q", "merchant_raw LIKE ?"), ("category", "category=?"), ("type", "txn_type=?"),
                          ("start", "txn_date>=?"), ("end", "txn_date<=?")]:
        value = request.args.get(field)
        if value:
            sql += " AND " + clause
            args.append(f"%{value}%" if field == "q" else value)
    order = {"amount": "amount_paise DESC"}.get(request.args.get("sort"), "txn_date DESC, txn_time DESC")
    return render_template("transactions.html", rows=db().execute(f"{sql} ORDER BY {order}", args).fetchall())


@app.route("/cases", methods=["GET", "POST"])
def cases():
    user = session["user"]
    if request.method == "POST":
        status = {"check": "Under review", "normal": "Marked normal"}.get(request.form["decision"])
        flag = db().execute("SELECT * FROM flags WHERE id=? AND user_id=?", (request.form["id"], user)).fetchone()
        if not flag or not status:
            abort(404)
        with db():
            db().execute("UPDATE flags SET case_status=? WHERE id=?", (status, flag["id"]))
            db().execute("INSERT INTO case_decisions(user_id,flag_id,decision,decided_at) VALUES(?,?,?,datetime('now'))",
                         (user, flag["id"], status))
            analytics_service.process(db(), user)
            audit_service.log(db(), user, "case_decision", flag=flag["id"], decision=status)
        return redirect(url_for("cases"))
    rows = db().execute("SELECT f.*, t.merchant_raw, t.txn_date, t.source_row_id, o.source_row_id AS other FROM flags f "
                        "JOIN transactions t ON t.id=f.transaction_id LEFT JOIN transactions o ON o.id=f.related_transaction_id "
                        "WHERE f.user_id=? ORDER BY t.txn_date DESC", (user,)).fetchall()
    return render_template("cases.html", rows=rows)


@app.route("/budgets", methods=["GET", "POST"])
def budgets():
    chosen, months = month()
    if request.method == "POST":
        category = request.form["category"]
        try:
            limit = to_paise(request.form["limit"])
            if category not in config.CATEGORIES:
                abort(404)
            with db():
                db().execute("INSERT INTO budgets(user_id,category,month,monthly_limit_paise) VALUES(?,?,?,?) "
                             "ON CONFLICT(user_id,category,month) DO UPDATE SET monthly_limit_paise=excluded.monthly_limit_paise",
                             (session["user"], category, chosen, limit))
                audit_service.log(db(), session["user"], "budget_saved", category=category, month=chosen, paise=limit)
            flash("Budget saved.")
        except ValueError as error:
            flash(str(error))
        return redirect(url_for("budgets", month=chosen))
    return render_template("budgets.html", month=chosen, months=months,
                           s=analytics_service.summary(db(), session["user"], chosen))


@app.route("/approvals", methods=["GET", "POST"])
def approvals():
    if request.method == "POST":
        message = orchestrator.decide(db(), session["user"], request.form["id"], request.form["decision"] == "approve")
        if message is None:
            abort(404)
        flash(message)
        return redirect(url_for("approvals"))
    rows = db().execute("SELECT *, json_extract(payload_json,'$.merchant') AS merchant, json_extract(payload_json,'$.amount_paise') AS amount, "
                        "json_extract(payload_json,'$.expected_date') AS due FROM actions WHERE user_id=? ORDER BY status!='pending', id",
                        (session["user"],)).fetchall()
    return render_template("approvals.html", rows=rows)


@app.route("/agents", methods=["GET", "POST"])
def agents():
    if request.method == "POST":
        orchestrator.run(db(), session["user"], "manual_recalc")
        return redirect(url_for("agents"))
    runs = db().execute("SELECT * FROM agent_runs WHERE user_id=? ORDER BY id DESC LIMIT 5", (session["user"],)).fetchall()
    steps = {r["run_id"]: db().execute("SELECT * FROM agent_steps WHERE run_id=? ORDER BY step_order", (r["run_id"],)).fetchall() for r in runs}
    return render_template("agents.html", runs=runs, steps=steps)


@app.get("/audit")
def audit():
    rows = db().execute("SELECT * FROM audit_log WHERE user_id=? ORDER BY id DESC LIMIT 20", (session["user"],)).fetchall()
    return render_template("audit.html", rows=rows, result=audit_service.verify(db()) if "verify" in request.args else None)


@app.get("/copilot")
def copilot():
    question = request.args.get("q", "").strip()
    reply = copilot_service.answer(db(), session["user"], question) if question else None
    return render_template("copilot.html", questions=copilot_service.QUESTIONS, question=question, reply=reply)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
