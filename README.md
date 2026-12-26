# UPI Spend Copilot (Phase 1)
Built so far: Flask app, login page design, dashboard layout, themes. Everything marked "planned" is not built.

Windows PowerShell:

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python app.py

macOS / Linux:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python app.py

Open http://127.0.0.1:5000. Tests: run `python -m pytest` with the same .venv Python.
Fonts load from Google Fonts; offline, system fonts are used.
