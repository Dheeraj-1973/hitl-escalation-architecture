# Submission and demonstration guide

A script for a 10–12 minute live demonstration and viva. Every step uses a documented scenario, so the outcome is reproducible.

## Before the demo (5 minutes)

1. Start PostgreSQL (it usually runs as a Windows service).
2. In the project folder:
   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   cd backend
   .\.venv\Scripts\Activate.ps1
   python -m app.init_db --reset      # start from an empty history
   uvicorn app.main:app --port 8000
   ```
3. Open http://localhost:8000. Check the sidebar: **API connected**, **Database: PostgreSQL**, **Threshold: 0.80**.
4. Optional: run the tests once so you can show the result (`python -m pytest -q` in a second terminal).

## The demonstration

### 1. The problem (1 minute, Overview page)

Say: "An NLU model can misread a booking reference or a date. If the system acts on it automatically, it may cancel the wrong ticket. This middleware sits between the NLU output and the action and decides PROCEED or ESCALATE."

Point at the four domain cards: one engine, four configured domains.

### 2. A clear request proceeds (1 minute)

1. Click the **Travel & Airline** card.
2. Type `Change booking ABC123 to November 20.` and click **Interpret request**.
3. Show the interpreter note: values were extracted by rules, scores are *simulated* (0.90 each).
4. Point at the dashed **80% threshold** rule through every confidence bar.
5. Click **Evaluate request** → green **PROCEED**, with the explanation and "All 8 checks".

### 3. Same value, low confidence escalates (1.5 minutes)

1. Click scenario chip **TRV-02 Approximate travel date**.
2. Show that the predicted date is still `2026-11-20`, but its confidence is 0.71.
3. Say: "The value is the prediction; the confidence is a separate score. 0.71 is below 0.80."
4. Evaluate → orange **ESCALATE**, reason *Low entity confidence*.

### 4. Boundary case (1 minute, Appointment Scheduling)

1. Select **Appointment Scheduling**, load **APPT-05 Exactly at the threshold**. Every score is 0.80.
2. Evaluate → **PROCEED** ("≥ threshold passes").
3. Drag the date slider to 0.79 and evaluate again → **ESCALATE**. Note the source changes to *user-provided*.

### 5. Missing and malformed information (1.5 minutes)

- **Pizza & Food**: load **FOOD-03** ("Deliver the pizza to the address I mentioned earlier") → escalated for missing address, type and size.
- **Pizza & Food**: load **FOOD-04** (25 pizzas) → all scores are high, but the bulk-order *safety rule* escalates.
- **Travel**: load **TRV-07** (`AB12`) → high confidence, but the *malformed value* rule escalates.

### 6. Human review resolves a case (2 minutes)

1. Load **SHOP-02** in **E-commerce** and evaluate (order reference ORD123 at 0.62). Click **Open in review**.
2. Show the original request, the reason and the scenario guidance.
3. Correct the order reference to `ORD132`, enter a reviewer name and a note, click **Approve and resume workflow**.
4. The outcome panel shows the corrected value and "Workflow resumed after human review. This is a demonstration…"
5. Optional: open **APPT-03** from the queue and click Approve without entering a reference → the system refuses ("Cannot resume the workflow yet"). Then **Reject request**.

### 7. History, export and statistics (1.5 minutes)

1. **Evaluation History**: filter by *ESCALATE*, open a record, show the review section.
2. Click **Export CSV**; open it in Excel to show domain, operation, scores, reasons and review fields.
3. **Overview** → **Run all demo scenarios**: 23 scenarios, all matching their documented decision.
4. Explain the threshold-sensitivity chart: it replays stored simulated scores at other thresholds. Two scenarios (TRV-08, SHOP-05) are deliberately *confident but wrong*; they proceed and are counted as unsafe automation. "A threshold cannot catch an overconfident model; that is why calibration and domain-specific analysis are the research direction."

### 8. Configuration (30 seconds)

**Domains and Rules**: show the critical entities per operation and change the threshold (then reset it to 0.80).

## Likely viva questions

| Question | Short answer |
|---|---|
| Is the confidence real? | No. It is simulated or user-provided, and the UI and API label it so. The interpreter is rule-based. A real model would plug in behind the same interface (`interpreter.py`). |
| Why 0.80? | It is the configured baseline. It is a policy parameter, stored with every evaluation, and the sweep shows how coverage and errors change with it. Choosing it from data is future work. |
| Why "≥" and not ">"? | It is a documented design choice, tested at exactly 0.80. |
| Why one engine for four domains? | Domain differences are configuration (entities, formats, safety rules), so the policy can be compared fairly across domains. |
| What does "unsafe automation" mean here? | The system proceeded although the prediction differed from the hand-written ground truth of a scenario. It is only computed for the 23 demo scenarios. |
| What happens to a real booking? | Nothing. All workflows are demonstrations. |
| How is the data stored? | PostgreSQL via SQLAlchemy: `evaluations`, `reviews`, `policy_settings`. |
| How do you know it works? | 139 automated tests (engine, every operation, boundaries, missing/malformed input, API errors, persistence, review, export), run on SQLite and PostgreSQL. See `FINAL_STATUS.md`. |

## Submission checklist

- [ ] Project ZIP without `.venv`, `.env`, `__pycache__` or database files
- [ ] `README.md`, `FINAL_STATUS.md`, `docs/` included
- [ ] Screenshots of: Overview, PROCEED, ESCALATE, Human Review, History, Export (take them on your own laptop)
- [ ] Test output from your own laptop (`python -m pytest -v > test-results.txt`)
- [ ] Report chapter on limitations (copy from `docs/KNOWN_LIMITATIONS.md`)
