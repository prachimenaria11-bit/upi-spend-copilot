# UPI Spend Copilot

> We investigate your spending and you stay in control.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1.3-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-database-003B57?logo=sqlite&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-3.0.6-150458?logo=pandas&logoColor=white)
![Chart.js](https://img.shields.io/badge/Chart.js-4.4.1-FF6384?logo=chartdotjs&logoColor=white)
![pytest](https://img.shields.io/badge/tested_with-pytest-0A9EDC?logo=pytest&logoColor=white)

A Flask web app that reads UPI transaction data from a CSV file, sorts the spending, points out things worth checking, and asks for your approval before creating a reminder.

> **Note:** This is a demo built on synthetic data. It does not connect to any bank or UPI service and never makes a payment.

**Live demo:** _TODO: add the deployed URL, or delete this line_

## Table of Contents

- [About the Project](#about-the-project)
- [Problem Statement](#problem-statement)
- [Proposed Solution](#proposed-solution)
- [Features](#features)
- [Screenshots](#screenshots)
- [Technology Stack](#technology-stack)
- [How the Project Works](#how-the-project-works)
- [System Architecture](#system-architecture)
- [Project Structure](#project-structure)
- [Installation and Setup](#installation-and-setup)
- [Environment Variables](#environment-variables)
- [How to Run the Project](#how-to-run-the-project)
- [Database and Routes](#database-and-routes)
- [Challenges and Solutions](#challenges-and-solutions)
- [What I Learned](#what-i-learned)
- [Future Improvements](#future-improvements)
- [Contributors](#contributors)
- [Acknowledgements](#acknowledgements)

## About the Project

UPI Spend Copilot is a personal finance web app. You upload a transaction CSV, or use the built-in sample data, and the app shows where the money went, which payments look like duplicates or are unusually large, whether failed payments were refunded, and how your budgets and savings goals are doing.

The processing is split into small Python modules called **agents**, run in a fixed order by an **orchestrator**. These agents are **rule-based**. The project does not use a machine learning model or a large language model, so every result can be traced back to a rule in the code and rows in the database.

## Problem Statement

UPI makes small payments so easy that they are hard to keep track of. A month can contain over a hundred of them, and in that list it is easy to miss:

- the same amount paid twice by mistake,
- a payment much larger than you usually make to that merchant,
- a failed payment whose money never came back,
- monthly charges that repeat quietly,
- a category that is about to cross its budget.

## Proposed Solution

The app does the checking and leaves the decisions to the user:

1. **Reads** the CSV and reports every rejected row with a reason.
2. **Sorts** each payment into a category, using your own corrections first.
3. **Raises cases** for duplicates and unusual amounts, with the rule that triggered each one.
4. **Proposes reminders** for monthly payments, and creates one only after you approve it.
5. **Verifies** the write by reading the database back, and records the action in an audit log.

## Features

| Feature | What it does |
|---|---|
| Accounts and demo login | Register with a username and password (stored hashed), or enter the demo account in one click |
| CSV upload with preview | Shows accepted and rejected rows before saving; refuses a file that was already imported |
| Dashboard | Totals, running spend against the previous month, category, weekly and daily charts, and a spending calendar |
| Transaction list | Search and filter by merchant, category, type and date; sort by date or amount |
| Categorisation | Food, Travel, Shopping, Entertainment, Bills and Other, based on merchant keywords |
| Teach the Sorter | Save your own merchant-to-category rules; correcting a transaction also creates a rule |
| Spending cases | Flags duplicate and unusual payments, which you can mark for checking or as normal |
| Budget planner | Monthly limits per category, with suggestions from past spending and a warning at 80% |
| Savings goals | Add goals, top them up and track progress |
| Safe-to-Spend and simulator | Estimates what is left this month and how a planned expense would affect it |
| Refund watcher | Looks for a matching refund within 7 days of a failed payment |
| Subscriptions and reminders | Detects monthly payments and creates reminders after approval |
| Copilot | Answers common money questions in English or basic Hinglish using keyword matching |
| Agent activity | Shows what each agent did in recent runs |
| Audit log | Hash-chained log with a button to verify the chain |
| Themes | Three colour palettes, a light/dark toggle and 3D-style visual effects |

## Screenshots

All screenshots show the running app with synthetic data.

### Login
![Login page with demo login button](docs/screenshots/01-login.png)

### Dashboard
![Dashboard with totals and charts](docs/screenshots/02-dashboard.png)

_Safe-to-Spend is ₹0 here because the month's spending in the sample data is higher than the money received._

| Spending cases | Budget planner |
|---|---|
| ![Unusual payments listed as cases](docs/screenshots/04-spending-cases.png) | ![Budgets with warning and over-budget labels](docs/screenshots/03-budgets.png) |
| **Copilot** | **Goals and simulator** |
| ![Copilot answering a food spending question](docs/screenshots/05-copilot.png) | ![Savings goal and affordability simulation](docs/screenshots/06-goals-simulator.png) |
| **Approvals** | **Subscriptions and refunds** |
| ![Reminder proposals awaiting approval](docs/screenshots/07-approvals.png) | ![Detected subscriptions and refund status](docs/screenshots/08-subscriptions-refunds.png) |

### Agent activity
![Step-by-step record of an agent run](docs/screenshots/09-agent-activity.png)

## Technology Stack

| Technology | Role in this project |
|---|---|
| Python | Application logic, agents and services |
| Flask | Routing, sessions and page rendering |
| Jinja2 | HTML templates |
| Werkzeug | Password hashing and verification |
| SQLite (`sqlite3`) | Stores all data in a single file, using plain SQL |
| pandas | Reads uploaded CSV files |
| python-dotenv | Loads settings from a `.env` file |
| HTML, CSS, JavaScript | Interface, themes and canvas background |
| Chart.js | Dashboard charts (bundled locally) |
| Lucide | Icons (bundled locally) |
| pytest | Automated tests |
| Gunicorn | Production web server for Linux hosting |

## How the Project Works

### The agent pipeline

The orchestrator runs after a data import, after a new sorter rule, when the demo data is loaded, and when you click **Run agents now**.

| Order | Stage | Agent | Job |
|---|---|---|---|
| 1 | Observe | Transaction | Counts records and rows that need review |
| 2 | Analyse | Categorisation | Assigns categories |
| 3 | Analyse | Analysis | Raises duplicate and unusual cases |
| 4 | Analyse | Refund | Matches failed payments with refunds |
| 5 | Plan | Budgeting | Finds budgets near or over their limit |
| 6 | Plan | Goal | Summarises savings goals |
| 7 | Plan | Reminder | Proposes reminders for monthly payments |
| 8 | Await approval | Memory verification | Counts proposals waiting for you |
| 9 | Update | Update | Summarises learned rules and reviewed cases |

Approving a proposal starts a second, short run: **execute** (write the reminder), then **verify** (read it back). If verification fails, the reminder is rolled back.

### Detection rules

| Check | Rule |
|---|---|
| Duplicate | Same merchant and amount within 5 minutes. The later payment is left out of spending totals, not deleted |
| Unusual amount | More than 3 times the average of at least 3 earlier payments to that merchant |
| Monthly payment | At least 3 payments, 27 to 34 days apart, with amounts within 10% of each other |
| Refund | A credit of the same amount within 7 days of a failed debit. More than one match is marked for verification |
| Budget status | Warning from 80% of the limit, Over budget above 100% |

### Safe-to-Spend

```text
Safe-to-Spend = money received - money spent - (remaining goal amount / 3)
```

If nothing was received in the month, the total of the month's budgets is used instead. The result never goes below zero. It is an estimate, not financial advice.

### CSV format

```csv
Date,Time,Paid_To,Amount,Type,Txn_ID,Status
2026-10-01,13:29,Metro Card,63,debit,UPI700000,success
```

- **Required:** `Date`, `Paid_To`, `Amount`, `Type` (`debit` or `credit`)
- **Optional:** `Time` (HH:MM), `Txn_ID`, `Status`, `Note`, `source_row_id`
- **Date formats:** `YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY`
- **Status values:** `success`, `failed`, `pending`, `refunded`, `refund_received`
- **Size limit:** 2 MB

Money is stored as whole **paise** (integers) to avoid floating-point rounding errors.

## System Architecture

```mermaid
flowchart TD
    U[Browser] -->|HTTP requests| F[Flask routes<br/>app.py]
    F --> T[Jinja templates<br/>and static files]
    T --> U
    F --> S[Services<br/>import, analytics, copilot, audit]
    F --> O[Orchestrator]
    O --> A[Agents]
    A --> S
    F --> DB[(SQLite)]
    S --> DB
    A --> DB
    O --> DB
```

The approval flow:

```mermaid
sequenceDiagram
    actor User
    participant App as Flask app
    participant Orch as Orchestrator
    participant DB as SQLite
    User->>App: Approve reminder
    App->>Orch: decide(action, approve)
    Orch->>DB: Insert reminder inside a savepoint
    Orch->>DB: Read the reminder back
    alt Data matches the proposal
        Orch->>DB: Mark action as done
    else Mismatch or error
        Orch->>DB: Roll back and mark as failed
    end
    Orch->>DB: Add audit log entry
    App-->>User: Show the result
```

## Project Structure

```text
upi-spend-copilot/
├── app.py                 # Flask routes, login guard, CSRF check
├── config.py              # App name, categories, keyword rules
├── orchestrator.py        # Runs agents and handles approvals
├── agents/                # One module per agent
├── services/
│   ├── transaction_service.py  # CSV validation, import, duplicates
│   ├── analytics_service.py    # Money calculations and detection
│   ├── copilot_service.py      # Question matching and answers
│   └── audit_service.py        # Hash-chained audit log
├── database/
│   ├── db.py              # Connection and additional tables
│   ├── schema.sql         # Main table definitions
│   └── seed.py            # Demo user and sample data
├── data/                  # Sample CSVs and expected test results
├── scripts/
│   └── generate_sample.py # Generates the synthetic data
├── templates/             # HTML pages
├── static/                # CSS, JavaScript, image, bundled libraries
├── tests/                 # pytest tests
├── utils/money.py         # Indian rupee formatting
├── requirements.txt
└── .env.example
```

## Installation and Setup

**Requirements:** Python 3.11 or newer, and Git.

1. Clone the repository.

   ```bash
   git clone https://github.com/prachimenaria11-bit/upi-spend-copilot.git
   cd upi-spend-copilot
   ```

2. Create a virtual environment and install the dependencies.

   Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

   macOS / Linux:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

3. Optional: create your `.env` file (see below).

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `SECRET_KEY` | No locally, recommended when deployed | Signs the session cookie. If empty, a random key is created at each start, so users are logged out after a restart |

Copy the example file:

```powershell
copy .env.example .env    # Windows
```

```bash
cp .env.example .env      # macOS / Linux
```

Generate a key and paste it after `SECRET_KEY=` in `.env`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Do not commit your `.env` file. Add `.env` to `.gitignore` before creating it.

## How to Run the Project

Windows:

```powershell
.venv\Scripts\python app.py
```

macOS / Linux:

```bash
.venv/bin/python app.py
```

Open <http://127.0.0.1:5000> and click **Instant Demo Login**. The database and sample data are created automatically.

| Demo username | Demo password |
|---|---|
| `demo` | `demo-only-1234` |

To load the demo data manually:

```powershell
.venv\Scripts\python -m database.seed    # Windows
```

```bash
.venv/bin/python -m database.seed        # macOS / Linux
```

To run the tests:

```powershell
.venv\Scripts\python -m pytest    # Windows
```

```bash
.venv/bin/python -m pytest        # macOS / Linux
```

The tests cover CSV validation, duplicate and unusual detection, category results, budget levels, separation between users, approval rollback and audit tamper detection.

For Linux hosting, the app can be served with Gunicorn:

```bash
.venv/bin/gunicorn app:app
```

## Database and Routes

### Database

SQLite, stored in `data/copilot.db` and created on first use.

| Tables | Purpose |
|---|---|
| `users` | Accounts and password hashes |
| `import_batches`, `transactions` | Uploaded files and their rows |
| `budgets`, `savings_goals` | Planning data |
| `merchant_rules` | Rules learned from the user |
| `flags`, `case_decisions` | Spending cases and decisions |
| `refund_records` | Failed payment and refund matches |
| `actions`, `reminders` | Proposals and approved reminders |
| `agent_runs`, `agent_steps` | Agent history |
| `audit_log` | Hash-chained events |
| `copilot_history` | Past questions and answers |

### Web routes

The app renders HTML pages and does not provide a separate JSON API. All routes except `/` require login, and every `POST` requires a CSRF token.

| Route | Methods | Purpose |
|---|---|---|
| `/` | GET, POST | Login, register, demo login |
| `/logout` | POST | End the session |
| `/dashboard` | GET | Overview and charts |
| `/upload` | GET, POST | Import or reset data |
| `/transactions` | GET, POST | View, filter and re-categorise |
| `/sorter` | GET, POST | Manage merchant rules |
| `/cases` | GET, POST | Review spending cases |
| `/budgets` | GET, POST | Set budgets |
| `/goals` | GET, POST | Goals and simulator |
| `/subscriptions` | GET, POST | Subscriptions, reminders, refunds |
| `/approvals` | GET, POST | Approve or reject proposals |
| `/agents` | GET, POST | Agent activity |
| `/audit` | GET | Audit log and verification |
| `/copilot` | GET, POST | Ask questions |

## Challenges and Solutions

| Challenge | Solution |
|---|---|
| Messy CSV input | Check each row separately and report the line number and reason for rejected rows |
| Importing the same data twice | Store a SHA-256 hash of each file for each user, and keep row IDs unique |
| Rounding errors with money | Store amounts as integer paise |
| Automation acting without permission | Agents only propose; the user approves |
| Confirming that a write happened | Read the record back and roll back to a savepoint if it does not match |
| Detecting edits to history | Include the previous entry's hash in each audit entry |
| Testing detection accuracy | Generate data with a fixed random seed and compare results with an answer key |

_TODO: add one or two problems you personally ran into while building this, and how you solved them._

## What I Learned

- Organising a Flask app into routes, services and agents
- Designing a relational schema and writing parameterised SQL
- Using transactions and savepoints for safe writes
- Basic web security: password hashing, CSRF tokens and per-user data checks
- How hash chaining makes a log tamper-evident
- Writing tests against known expected results

_TODO: keep only the points you can explain confidently, and add your own._

## Future Improvements

These are **not implemented yet**:

- Import statements in the formats exported by real UPI apps and banks
- Better Copilot understanding of free-form questions
- Automatic monthly contributions and target-date planning for savings goals
- Notifications for upcoming reminders
- Detection of subscription price changes
- Login rate limiting before any real-world use
- A hosted database for multi-user deployment

## Contributors

| Name | Contribution |
|---|---|
| [Prachi Menaria](https://github.com/prachimenaria11-bit) | _TODO: describe your role_ |
| _TODO: teammate name, or delete this row_ | _TODO: their contribution_ |

## Acknowledgements

- [Flask](https://flask.palletsprojects.com/), [pandas](https://pandas.pydata.org/) and [pytest](https://docs.pytest.org/)
- [Chart.js](https://www.chartjs.org/), MIT License ([copy](static/vendor/LICENSE.md))
- [Lucide](https://lucide.dev/), ISC License ([copy](static/vendor/LUCIDE-LICENSE))
- [Inter](https://fonts.google.com/specimen/Inter) and [DM Serif Display](https://fonts.google.com/specimen/DM+Serif+Display) from Google Fonts
- Background image: _TODO: add the source of `static/img/workspace.jpg`_
- _TODO: mention any mentors, tutorials or AI tools that helped_
