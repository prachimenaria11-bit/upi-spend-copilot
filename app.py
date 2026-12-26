"""Web routes: sign-in, auto-seed demo on fresh DB, checks on input, then call a service."""
import secrets

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

import config
import orchestrator
from database.db import DB_PATH, ROOT, connect
from database.seed import seed
from services import analytics_service, audit_service, copilot_service
from services.transaction_service import import_csv, normalise, to_paise
from utils.money import rupees

app = Flask(__name__)
app.config.update(SECRET_KEY=config.SECRET_KEY, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=3 * 1024 * 1024, DB_PATH=DB_PATH)
app.add_template_filter(rupees)
_seeded_paths = set()


def db():
    if "db" not in g:
        g.db = connect(app.config["DB_PATH"])
    return g.db


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()


def ensure_demo_ready():
    """Automatically seeds the demo user and sample data on first boot of the live DB."""
    path = app.config["DB_PATH"]
    if app.testing or path != DB_PATH or str(path) in _seeded_paths:
        return
    conn = connect(path)
    try:
        has_demo = conn.execute("SELECT id FROM users WHERE username='demo'").fetchone()
        has_txns = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    finally:
        conn.close()
    if not has_demo or has_txns == 0:
        seed(path)
    _seeded_paths.add(str(path))


def token():
    return session.setdefault("csrf", secrets.token_hex(16))


@app.context_processor
def shared():
    field = lambda: Markup(f'<input type="hidden" name="csrf" value="{token()}">')
    alerts, pending_approvals = [], 0
    if "user" in session:
        user = session["user"]
        latest = db().execute("SELECT MAX(substr(txn_date,1,7)) FROM transactions WHERE user_id=?", (user,)).fetchone()[0]
        if latest:
            alerts = analytics_service.summary(db(), user, latest)["alerts"]
        pending_approvals = db().execute("SELECT COUNT(*) FROM actions WHERE user_id=? AND status='pending'", (user,)).fetchone()[0]
    return {"brand": config, "csrf": field, "budget_alerts": alerts, "pending_approvals": pending_approvals}


@app.before_request
def guard():
    ensure_demo_ready()
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf", ""):
        abort(400)
    if request.endpoint not in ("login", "static") and "user" not in session:
        return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action = request.form.get("action", "login")
        if action == "demo":
            seed(app.config["DB_PATH"])
            user = db().execute("SELECT * FROM users WHERE username='demo'").fetchone()
            if user:
                session.clear()
                session["user"] = user["id"]
                flash("Signed in to Demo Account with synthetic UPI data.")
                return redirect(url_for("dashboard"))
        name, password = request.form.get("username", "").strip(), request.form.get("password", "")
        if action == "register":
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
            elif action == "followup":
                load("followup_transactions.csv", (ROOT / "data" / "followup_transactions.csv").read_bytes())
            elif action == "reset":
                with db():
                    for table in ("case_decisions", "flags", "refund_records", "reminders", "actions",
                                  "transactions", "import_batches", "copilot_history"):
                        db().execute(f"DELETE FROM {table} WHERE user_id=?", (user,))
                    audit_service.log(db(), user, "data_reset")
                flash("Your transactions and cases were removed. Budgets, learned rules, and the audit log were kept.")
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
            db().execute(
                "INSERT INTO merchant_rules(user_id,pattern,category) VALUES(?,?,?) "
                "ON CONFLICT(user_id,pattern) DO UPDATE SET category=excluded.category",
                (user, row["merchant_normalised"], category),
            )
            audit_service.log(db(), user, "category_changed", id=row["id"], old=row["category"], new=category)
        flash(f"Category saved and remembered for {row['merchant_raw']}.")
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


@app.route("/sorter", methods=["GET", "POST"])
def sorter():
    user = session["user"]
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            pattern = normalise(request.form.get("pattern", ""))
            category = request.form.get("category", "")
            if not pattern or category not in config.CATEGORIES:
                flash("Enter a merchant keyword and valid category.")
            else:
                with db():
                    db().execute(
                        "INSERT INTO merchant_rules(user_id,pattern,category) VALUES(?,?,?) "
                        "ON CONFLICT(user_id,pattern) DO UPDATE SET category=excluded.category",
                        (user, pattern, category),
                    )
                    audit_service.log(db(), user, "rule_saved", pattern=pattern, category=category)
                orchestrator.run(db(), user, "sorter_rule")
                flash(f"Rule saved: '{pattern}' -> {category}.")
        elif action == "delete":
            with db():
                db().execute("DELETE FROM merchant_rules WHERE id=? AND user_id=?", (request.form.get("id"), user))
            flash("Rule removed.")
        return redirect(url_for("sorter"))

    rules = db().execute("SELECT * FROM merchant_rules WHERE user_id=? ORDER BY id DESC", (user,)).fetchall()
    unknowns = db().execute(
        "SELECT merchant_raw, merchant_normalised, COUNT(*) AS cnt, SUM(amount_paise) AS total "
        "FROM transactions WHERE user_id=? AND category='Other' AND txn_type='debit' "
        "GROUP BY merchant_normalised ORDER BY total DESC LIMIT 12",
        (user,),
    ).fetchall()
    return render_template("sorter.html", rules=rules, unknowns=unknowns)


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
    user = session["user"]
    if request.method == "POST":
        if request.form.get("action") == "suggest":
            suggestions = analytics_service.suggest_budgets(db(), user)
            if not suggestions:
                flash("Load transactions first so we can base budgets on your spending history.")
            else:
                with db():
                    for cat, limit in suggestions.items():
                        db().execute(
                            "INSERT INTO budgets(user_id,category,month,monthly_limit_paise) VALUES(?,?,?,?) "
                            "ON CONFLICT(user_id,category,month) DO UPDATE SET monthly_limit_paise=excluded.monthly_limit_paise",
                            (user, cat, chosen, limit),
                        )
                    audit_service.log(db(), user, "budgets_auto_suggested", month=chosen, count=len(suggestions))
                flash(f"Applied {len(suggestions)} personalised budgets for {chosen}.")
            return redirect(url_for("budgets", month=chosen))

        category = request.form["category"]
        try:
            limit = to_paise(request.form["limit"])
            if category not in config.CATEGORIES:
                abort(404)
            with db():
                db().execute("INSERT INTO budgets(user_id,category,month,monthly_limit_paise) VALUES(?,?,?,?) "
                             "ON CONFLICT(user_id,category,month) DO UPDATE SET monthly_limit_paise=excluded.monthly_limit_paise",
                             (user, category, chosen, limit))
                audit_service.log(db(), user, "budget_saved", category=category, month=chosen, paise=limit)
            flash("Budget saved.")
        except ValueError as error:
            flash(str(error))
        return redirect(url_for("budgets", month=chosen))
    return render_template("budgets.html", month=chosen, months=months,
                           s=analytics_service.summary(db(), user, chosen))


@app.route("/goals", methods=["GET", "POST"])
def goals():
    user = session["user"]
    chosen, months = month()
    sim = None
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "add":
                title = request.form.get("title", "").strip()
                target = to_paise(request.form.get("target", ""))
                saved = to_paise(request.form.get("saved", "0")) if request.form.get("saved", "").strip() not in ("", "0", "0.00") else 0
                if not title:
                    raise ValueError("Enter a goal name.")
                with db():
                    db().execute(
                        "INSERT INTO savings_goals(user_id,title,target_paise,saved_paise,target_date) VALUES(?,?,?,?,?)",
                        (user, title, target, saved, request.form.get("target_date", "")),
                    )
                    audit_service.log(db(), user, "goal_created", title=title, target=target)
                flash(f"Goal '{title}' created.")
                return redirect(url_for("goals", month=chosen))
            elif action == "topup":
                amt = to_paise(request.form.get("amount", ""))
                with db():
                    db().execute(
                        "UPDATE savings_goals SET saved_paise = saved_paise + ? WHERE id=? AND user_id=?",
                        (amt, request.form.get("id"), user),
                    )
                flash("Savings added to goal.")
                return redirect(url_for("goals", month=chosen))
            elif action == "delete":
                with db():
                    db().execute("DELETE FROM savings_goals WHERE id=? AND user_id=?", (request.form.get("id"), user))
                flash("Goal removed.")
                return redirect(url_for("goals", month=chosen))
            elif action == "simulate":
                amt = to_paise(request.form.get("amount", ""))
                cat = request.form.get("category", "Shopping")
                if cat not in config.CATEGORIES:
                    abort(404)
                sim = analytics_service.simulate_affordability(db(), user, chosen, amt, cat)
        except ValueError as error:
            flash(str(error))

    goal_rows = db().execute("SELECT * FROM savings_goals WHERE user_id=? ORDER BY id DESC", (user,)).fetchall()
    return render_template("goals.html", month=chosen, months=months, goals=goal_rows, sim=sim,
                           s=analytics_service.summary(db(), user, chosen))


@app.route("/subscriptions", methods=["GET", "POST"])
def subscriptions():
    user = session["user"]
    if request.method == "POST" and request.form.get("action") == "followup":
        try:
            load("followup_transactions.csv", (ROOT / "data" / "followup_transactions.csv").read_bytes())
        except ValueError as error:
            flash(str(error))
        return redirect(url_for("subscriptions"))

    subs = db().execute(
        "SELECT json_extract(payload_json,'$.merchant') AS merchant, "
        "json_extract(payload_json,'$.amount_paise') AS amount, "
        "json_extract(payload_json,'$.expected_date') AS expected_date, status "
        "FROM actions WHERE user_id=? ORDER BY merchant",
        (user,),
    ).fetchall()
    reminders = db().execute("SELECT * FROM reminders WHERE user_id=? ORDER BY expected_date", (user,)).fetchall()
    refunds = db().execute(
        "SELECT r.status, r.waiting_days, t.merchant_raw, t.amount_paise, t.txn_date AS failed_date, t.source_row_id, "
        "m.txn_date AS refund_date, m.source_row_id AS refund_id "
        "FROM refund_records r JOIN transactions t ON t.id=r.failed_transaction_id "
        "LEFT JOIN transactions m ON m.id=r.matched_transaction_id "
        "WHERE r.user_id=? ORDER BY t.txn_date DESC",
        (user,),
    ).fetchall()
    return render_template("subscriptions.html", subs=subs, reminders=reminders, refunds=refunds)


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


@app.route("/copilot", methods=["GET", "POST"])
def copilot():
    user = session["user"]
    if request.method == "POST" and request.form.get("action") == "clear":
        with db():
            db().execute("DELETE FROM copilot_history WHERE user_id=?", (user,))
        return redirect(url_for("copilot"))
    question = request.args.get("q", "").strip()
    reply = None
    if question:
        reply = copilot_service.answer(db(), user, question)
        with db():
            db().execute("INSERT INTO copilot_history(user_id,question,answer) VALUES(?,?,?)", (user, question, reply))
    history = db().execute("SELECT * FROM copilot_history WHERE user_id=? ORDER BY id DESC LIMIT 8", (user,)).fetchall()
    return render_template("copilot.html", questions=copilot_service.QUESTIONS, question=question, reply=reply, history=history)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
