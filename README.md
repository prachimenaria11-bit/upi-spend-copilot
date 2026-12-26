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

## Phase 2 and 3
Run the app, open http://127.0.0.1:5000, log in or create an account, then choose Upload data.

## Data
After installing, run `python -m database.seed` with the .venv Python (same command style as above).
It creates data/copilot.db and loads the synthetic data. Demo credentials (created by the seed command): demo / demo-only-1234.
Chart.js is bundled in static/vendor with its licence.
