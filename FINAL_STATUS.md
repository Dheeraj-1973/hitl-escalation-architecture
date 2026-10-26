# Final status

Project: **Human-in-the-Loop Escalation Architecture for NLU Deployments**
Version: 2.0.0, packaged 9 October 2026.

## Important note about the Phase-1 project

The Phase-1 ZIP was **not received** in the build session (the upload folder was empty). This project was therefore built from the written specification, not by modifying the Phase-1 code. If table names, API routes or other details of Phase-1 must be preserved, they need to be reconciled manually or in a follow-up session with the original ZIP.

## Verification environment

All checks below were run in a Linux build environment, **not on Windows**.

| Item | Version used |
|---|---|
| Python (tests and server) | 3.13 (see note below) |
| Python 3.12 | Used only for a syntax/bytecode compile check of every backend file: passed |
| PostgreSQL | 16 |
| FastAPI / Starlette / Uvicorn | 0.143.0 / 1.6.0 / 0.53.0 |
| SQLAlchemy | 2.0.54 |
| psycopg | 3.3.6 (pure-Python mode with the system libpq) |
| Pydantic / pydantic-settings | 2.13.5 / 2.15.0 |
| pytest / httpx | 9.1.1 / 0.28.1 |
| Browser for UI checks | Chromium (headless, via Playwright) |

Note: PyPI was not reachable from the build environment, so dependencies were assembled from local caches and official source tags, and the full test run used Python 3.13 (the only interpreter with a compiled Pydantic available). The code uses no 3.13-only features and compiles under 3.12.

## Automated tests (pytest)

| Run | Result |
|---|---|
| SQLite (default test database) | **139 passed**, 0 failed |
| PostgreSQL 16 (`TEST_DATABASE_URL` → `hitl_escalation_test`) | **139 passed**, 0 failed |
| Re-run from the extracted ZIP (SQLite and PostgreSQL) | **139 passed** each |

One warning is printed by the test client library (a deprecation notice inside Starlette's `TestClient`); it does not affect the project.

| File | Tests | Covers |
|---|---|---|
| `tests/test_engine.py` | 62 | All 12 operations proceed when valid, escalate on missing entity, escalate on low entity confidence; intent confidence above/at/below 0.80; entity confidence above/at/below 0.80; value vs. confidence separation; missing score; empty strings; 8 malformed-value cases; normalisation; unsupported intent; safety rule; conditional requirement; optional entities; multiple failures; configurable threshold |
| `tests/test_interpreter_and_scenarios.py` | 37 | Interpreter extraction on 10 example requests across all 4 domains; fixed simulated score; unknowns left empty; year inference; all 23 scenarios give their documented decision; each domain has PROCEED, missing-information, low-confidence and review-resolvable scenarios |
| `tests/test_api.py` | 40 | Health/meta; dashboard served; interpret endpoint labelling; PROCEED and ESCALATE for every operation over HTTP; missing entity; boundary; 10 malformed-request cases (empty text, out-of-range scores, unknown domain/entity, duplicates, bad enums); invalid JSON, 404s, 409s; persistence of all fields in the database; history filters, search and pagination; threshold change affects only new records; review approve with correction, fill-in of missing info, blocked approval, safety acknowledgement, reject, double review, review validation; run-all scenarios and statistics; CSV and JSON export contents; delete-all |

## Manual and end-to-end checks performed

| Check | Result |
|---|---|
| `python -m app.init_db --reset --seed` on PostgreSQL | Tables created; 23/23 scenarios matched their documented decision |
| `python -m app.init_db --seed` with no `DATABASE_URL` (SQLite fallback) | Worked; 23/23 matched |
| Backend start (`uvicorn app.main:app --port 8000`) on PostgreSQL | Started; `/api/health` reports PostgreSQL |
| Dashboard served at `http://localhost:8000` | Loaded with no browser console errors on any page |
| Frontend served separately on port 5500 (`python -m http.server 5500`) | Loaded, connected to the API (CORS verified) |
| Browser end-to-end script (20 checks) | **20/20 passed**: delete-all dialog; run all scenarios; domain card navigation; score 0.79 escalates and is stored as user-provided; score 0.80 proceeds; cleared value escalates as missing; review approve with correction resumes the workflow; approval with missing info is blocked with a clear message; reject; history drawer shows review; decision filter; CSV and JSON downloads; threshold save and reset; free-text interpret + evaluate in all four domains; pending badge |
| Visual review | Screenshots of every page at 1440 px and the evaluate page at 390 px (mobile) were inspected and layout issues fixed |
| ZIP integrity | Archive listed and extracted successfully; contains no `.env`, virtual environment, caches or database files |

## Not verified

- **Windows itself**: `setup.ps1`, `run.ps1`, `run-tests.ps1` and the PowerShell commands in the README were written for Windows PowerShell 5.1 / 7 but could not be executed in the build environment.
- **`pip install` from PyPI**: `requirements.txt` uses version ranges that include the tested versions; `requirements-lock.txt` pins the exact tested versions. Installation from PyPI on Windows was not performed. `psycopg[binary]` on Windows uses the bundled binary library rather than the pure-Python mode used in testing.
- **Python 3.12 runtime**: compiled successfully under 3.12, but the test suite itself ran on 3.13.
- **Browsers other than Chromium** (Edge, Firefox) were not tested.
- **Research claims**: no experiment was run. Statistics in the app describe simulated demo data only. The literature check in `docs/RESEARCH_FOUNDATION.md` is targeted, not systematic, and the research gap is explicitly marked as unverified.

## Known limitations

See `docs/KNOWN_LIMITATIONS.md`. In short: no trained NLU model (rule-based interpreter with a fixed simulated score), simulated/user-provided confidences, demonstration workflows only, a single global threshold, no authentication, no database migrations.

## First thing to do on your laptop

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup.ps1 -PostgresPassword "your-postgres-password"
cd backend; .\.venv\Scripts\python.exe -m pytest -q; cd ..
.\run.ps1 -Seed
```

If all 139 tests pass on your machine, record that output for your submission.
