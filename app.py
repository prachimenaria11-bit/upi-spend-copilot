"""Web routes only. Money calculations will live in services/ from Phase 3."""
from flask import Flask, render_template
import config

app = Flask(__name__)
app.config.update(SECRET_KEY=config.SECRET_KEY, SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax")


@app.context_processor
def brand():
    """Makes the brand text available inside every template."""
    return {"brand": config}


@app.get("/")
def login():
    return render_template("login.html")


@app.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
