# Known limitations

## Scope and honesty

1. **No real NLU model.** The interpreter is rule-based (keywords and regular expressions). It does not compute probabilities. It gives every value it extracts the same simulated confidence (`DEMO_DEFAULT_CONFIDENCE`, 0.90 by default).
2. **Confidence scores are simulated or user-provided.** Scenario scores were set by hand and documented with a rationale. Every stored record says where its scores came from (`simulated`, `scenario`, `user-provided`).
3. **Demonstration workflows only.** PROCEED and "resume after review" do not call any airline, restaurant, shop or clinic system. Nothing real is booked, ordered, cancelled or refunded.
4. **Demo statistics are not results.** Coverage, unsafe automation and the threshold sweep describe the stored demo data. Two scenarios (TRV-08, SHOP-05) are deliberately confident-but-wrong to illustrate unsafe automation.

## Interpreter coverage

5. The interpreter understands the example phrasing and common variants: explicit references, month-name and ISO dates, 12/24-hour times, number words up to twenty, menu items, services and a small product catalogue. It does **not** resolve relative dates ("next Tuesday"), coreference ("the address I mentioned"), multiple items in one order, corrections within a sentence ("two, or maybe three") or other languages. Unresolved values are left empty, which the policy treats as missing; you can fill them in by hand.
6. Dates without a year are assumed to be the next occurrence on or after today.
7. Intent detection picks the operation with the longest matching keywords. Ambiguous requests may pick the wrong operation; the user can change it before evaluating.

## Policy

8. One global threshold applies to the intent and every critical entity. Per-domain or per-entity thresholds are not implemented (see `docs/RESEARCH_FOUNDATION.md`).
9. Safety rules support one type: an upper limit on a numeric entity.
10. A reviewer can approve a safety-rule escalation; the approval is recorded as an acknowledgement. There is no second-level sign-off.
11. Changing `domains.json` requires a backend restart.

## Application

12. No authentication or user roles. The reviewer name is typed in and stored as given. Do not expose the server to a network.
13. Each evaluation has at most one review. A resolved review cannot be reopened through the UI.
14. Tables are created with `create_all`; there are no migrations. If you change `models.py`, run `python -m app.init_db --reset` on a fresh database, or drop and recreate the database.
15. The threshold is stored in the database. Changing `ESCALATION_THRESHOLD` in `.env` only sets the default for a new database; use the Domains and Rules page (or `PUT /api/policy`) afterwards.
16. Times are stored in UTC and shown in the browser's local time.
17. The dashboard needs a modern browser (it uses JavaScript modules and CSS `color-mix`). It must be opened over http (not by double-clicking `index.html`).
