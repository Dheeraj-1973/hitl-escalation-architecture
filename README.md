# Human-in-the-Loop Escalation Architecture for NLU Deployments

A confidence-aware middleware system that evaluates a natural-language request and its extracted information before an automated action is allowed to run.

- **PROCEED**: the request satisfies the decision policy.
- **ESCALATE**: the request goes to a human reviewer because confidence is too low, critical information is missing or malformed, or a safety rule fired.

One reusable decision engine serves four demonstration domains:

| Domain | Operations | Example critical entities |
|---|---|---|
| Travel & Airline | Change Booking, Cancel Ticket, Change Passenger Details | booking_reference, target_date, passenger_name |
| Pizza & Food Ordering | Place Order, Modify Order, Cancel Order | pizza_type, size, quantity, delivery_address, order_reference |
| E-commerce & Shopping | Place or Modify Order, Cancel Order, Request Return | order_reference, product_name, quantity, requested_action |
| Appointment Scheduling | Book, Reschedule, Cancel Appointment | appointment_reference, appointment_date, appointment_time, service_type |

> **Honest scope.** Confidence scores in this project are **simulated or user-provided**. The built-in interpreter is rule-based (keywords and regular expressions) and gives every value it extracts the same fixed score (0.90 by default). No trained NLU model is used and no probabilities are computed from text. All four workflows are demonstrations: no real booking, order, purchase or appointment is ever changed.

---

## 1. What you need

| Software | Version | Notes |
|---|---|---|
| Windows | 10 or 11 | |
| Python | 3.12 | From python.org. Tick **"Add python.exe to PATH"** during install. |
| PostgreSQL | 14 or newer | Remember the password you set for the `postgres` user. pgAdmin is installed with it. |
| Cursor IDE | any | Used only as an editor and terminal. |
| A web browser | Chrome, Edge or Firefox | |

No GPU, no paid API key and no internet connection are needed once dependencies are installed.

## 2. Folder structure

```
hitl-escalation-architecture/
├── README.md                 ← this file
├── FINAL_STATUS.md           ← what was tested, results, what was not verified
├── setup.ps1                 ← one-time setup (venv, dependencies, .env, database)
├── run.ps1                   ← start the app and open the browser
├── run-tests.ps1             ← run the automated tests
├── backend/
│   ├── .env.example          ← copy to .env and add your password
│   ├── requirements.txt      ← runtime dependencies
│   ├── requirements-dev.txt  ← + test dependencies
│   ├── requirements-lock.txt ← exact versions the tests were run with
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py           ← FastAPI app, error handling, serves the dashboard
│   │   ├── config.py         ← settings from .env
│   │   ├── database.py       ← SQLAlchemy engine and sessions
│   │   ├── models.py         ← tables: evaluations, reviews, policy_settings
│   │   ├── schemas.py        ← Pydantic request/response validation
│   │   ├── domains.py        ← loads and validates the domain registry
│   │   ├── validators.py     ← value formats (reference, date, time, number, choice, text)
│   │   ├── engine.py         ← the decision engine (no web/DB code)
│   │   ├── interpreter.py    ← rule-based demo interpreter
│   │   ├── services.py       ← evaluate + store, human-review resolution
│   │   ├── crud.py           ← database queries
│   │   ├── scenarios.py      ← demo scenario loader
│   │   ├── research.py       ← statistics, unsafe-automation labels, threshold sweep
│   │   ├── init_db.py        ← create tables / seed scenarios
│   │   ├── api/              ← HTTP routes
│   │   └── data/
│   │       ├── domains.json  ← the four domains (edit to change rules)
│   │       └── scenarios.json← 23 documented demo scenarios
│   └── tests/                ← pytest suite (139 tests)
├── frontend/                 ← dashboard (HTML, CSS, JavaScript modules; no build step)
│   ├── index.html
│   ├── css/app.css
│   ├── js/                   ← app shell, API client, charts, one file per page
│   └── assets/               ← favicon, architecture diagram
└── docs/
    ├── DEMO_GUIDE.md         ← step-by-step script for the viva / demonstration
    ├── ARCHITECTURE.md       ← components, data model, API, decision policy
    ├── architecture.svg
    ├── RESEARCH_FOUNDATION.md← research question, literature check, metrics, plan
    └── KNOWN_LIMITATIONS.md
```

## 3. Quick start (scripted)

Open the project folder in Cursor, then open a terminal (**Terminal → New Terminal**, PowerShell).

```powershell
# allow the setup scripts to run in this terminal only
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# one-time setup; replace with your PostgreSQL password
.\setup.ps1 -PostgresPassword "your-postgres-password"

# start the app (add -Seed the first time to load the 23 demo scenarios)
.\run.ps1 -Seed
```

The browser opens **http://localhost:8000**. Stop the server with **Ctrl+C**.

No PostgreSQL yet? `.\setup.ps1 -SQLite` uses a local SQLite file so you can still run the demo. The sidebar then shows "Database: SQLite (fallback)".

## 4. Manual setup (step by step)

Run every command from the project folder in PowerShell.

### 4.1 Virtual environment and dependencies

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first. Your prompt now starts with `(.venv)`.

### 4.2 Environment file

```powershell
Copy-Item .env.example .env
notepad .env
```

Replace `YOUR_PASSWORD` in the `DATABASE_URL` line with your PostgreSQL password and save. If the password contains `@`, `:`, `/` or `#`, write it URL-encoded (for example `@` becomes `%40`).

### 4.3 Create the PostgreSQL database

Either in pgAdmin (right-click **Databases → Create → Database…**, name `hitl_escalation`), or in PowerShell:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h localhost -c "CREATE DATABASE hitl_escalation;"
```

Change `16` to your installed version.

### 4.4 Create the tables (and optionally load the demo scenarios)

```powershell
python -m app.init_db          # create tables
python -m app.init_db --seed   # also evaluate the 23 demo scenarios
python -m app.init_db --reset  # delete all evaluation records
```

### 4.5 Start the backend (it also serves the dashboard)

```powershell
uvicorn app.main:app --reload --port 8000
```

| URL | What |
|---|---|
| http://localhost:8000 | Dashboard |
| http://localhost:8000/docs | Interactive API documentation |
| http://localhost:8000/api/health | Health check (shows which database is connected) |

### 4.6 (Optional) Serve the frontend separately

The backend already serves the dashboard. To run the frontend on its own port, open a second terminal:

```powershell
cd frontend
py -3.12 -m http.server 5500
```

Open http://localhost:5500. The page calls the API at http://localhost:8000, so keep the backend running.

## 5. Tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -v
```

By default the tests use a temporary SQLite file. To run the same tests on PostgreSQL, create an **empty, separate** database `hitl_escalation_test` (the tests delete its contents) and run:

```powershell
$env:TEST_DATABASE_URL = "postgresql://postgres:your-password@localhost:5432/hitl_escalation_test"
python -m pytest -v
Remove-Item Env:TEST_DATABASE_URL
```

Or use `.\run-tests.ps1` / `.\run-tests.ps1 -Postgres "postgresql://…/hitl_escalation_test"` from the project folder.

## 6. How the decision works

The same policy is applied in every domain, in this order. Any failed check escalates.

1. The predicted intent must be one of the domain's operations.
2. Intent confidence ≥ threshold (0.80 by default).
3. Every critical entity of the operation must be present (conditional ones too, e.g. an order reference when the e-commerce action is "modify").
4. Each critical value must be well-formed (reference pattern, real date, 24-hour time, whole number in range, allowed choice).
5. Each critical value's confidence ≥ threshold. **A score exactly equal to the threshold passes.**
6. Configured safety rules must pass (e.g. more than 10 pizzas, or more than 5 units of a product).

The predicted value and the confidence in that value are separate inputs. *Predicted date 2026-09-20 with confidence 0.71* is escalated because 0.71 < 0.80, even though the date itself is valid.

Change the rules in `backend/app/data/domains.json` (restart the backend afterwards). Change the threshold on the **Domains and Rules** page or with `ESCALATION_THRESHOLD` in `.env`. Every stored evaluation keeps the threshold it was decided with.

## 7. Using the dashboard

| Page | What you can do |
|---|---|
| Overview | Totals, coverage and escalation rate, the four domain cards, charts, threshold-sensitivity replay, "Run all demo scenarios" |
| Evaluate Request | Pick a domain, type a request, interpret it, edit values and confidence sliders (with the 0.80 rule drawn through every bar), evaluate |
| Human Review | Queue of escalated cases; confirm or correct values, approve to resume, or reject |
| Evaluation History | Filter, search, open full records, export CSV / JSON, delete all records |
| Domains and Rules | Change the threshold; see every operation's critical entities, formats and safety rules |
| About Project | Scope, architecture diagram, research direction |

`docs/DEMO_GUIDE.md` has a ready-made 10-minute demonstration script.

## 8. API summary

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status and database type |
| GET / PUT | `/api/policy` | Read / change the threshold |
| GET | `/api/domains`, `/api/domains/{id}` | Domain registry |
| POST | `/api/interpret` | Rule-based demo interpretation (simulated scores) |
| POST | `/api/evaluations` | Evaluate and store a request |
| GET | `/api/evaluations` | History (filters: `domain`, `decision`, `review_status`, `search`, `limit`, `offset`) |
| GET | `/api/evaluations/{id}` | One record |
| DELETE | `/api/evaluations?confirm=true` | Delete all records |
| GET | `/api/reviews/queue` | Escalated cases awaiting review |
| POST | `/api/evaluations/{id}/review` | Approve (resume) or reject, with corrections |
| GET | `/api/scenarios` | Demo scenarios |
| POST | `/api/scenarios/{id}/run`, `/api/scenarios/run-all` | Evaluate scenarios |
| GET | `/api/stats` | Summary statistics |
| GET | `/api/research/threshold-sweep` | Replay stored data at other thresholds |
| GET | `/api/export?format=csv\|json` | Export records |

## 9. Common problems

| Symptom | Fix |
|---|---|
| `py` or `python` is not recognised | Reinstall Python 3.12 with "Add python.exe to PATH", then open a new terminal. |
| `running scripts is disabled on this system` | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` (applies to the current terminal only). |
| `password authentication failed for user "postgres"` | The password in `backend\.env` is wrong. Fix the `DATABASE_URL` line. |
| `database "hitl_escalation" does not exist` | Create it (section 4.3). |
| `connection refused` on port 5432 | Start PostgreSQL: **Win+R → services.msc →** start *postgresql-x64-16*. |
| Sidebar says **API offline** | The backend is not running. Start it (section 4.5). |
| Sidebar says **SQLite (fallback)** | `DATABASE_URL` is empty or `.env` is missing; PostgreSQL is not being used. |
| `[Errno 10048] address already in use` | Port 8000 is taken. Close the other server or use `--port 8001` and open that port. |
| `ModuleNotFoundError: No module named 'app'` | Run commands from the `backend` folder with the venv active. |
| Dependency installation fails | `pip install -r requirements-lock.txt` installs the exact tested versions. |
| Blank page when opening `index.html` by double-clicking | Use http://localhost:8000 (browsers block JavaScript modules on `file://`). |
| Tests fail against PostgreSQL | Make sure `TEST_DATABASE_URL` points to an existing, separate test database. |

## 10. Further documents

- `FINAL_STATUS.md`: test results and what could not be verified.
- `docs/ARCHITECTURE.md`: components, data model and diagram.
- `docs/RESEARCH_FOUNDATION.md`: candidate research question, literature check, metrics and experiment plan.
- `docs/KNOWN_LIMITATIONS.md`: what the project does not do.
