# Architecture

![Architecture diagram](architecture.svg)

## Layers

| Layer | Files | Responsibility |
|---|---|---|
| Presentation | `frontend/` | Dashboard. Plain HTML/CSS and JavaScript modules, no build step, no CDN (works offline). Talks only to `/api`. |
| API | `app/main.py`, `app/api/routes_meta.py`, `app/api/routes_evaluations.py` | HTTP routes, CORS, uniform error responses (`{"detail": "..."}`), serves the dashboard. |
| Validation | `app/schemas.py` | Pydantic models: rejects empty text, scores outside 0–1, unknown fields, wrong enums (HTTP 422). |
| Services | `app/services.py` | Builds engine input, checks entity names against the domain, stores results, resolves reviews. Maps business errors to HTTP status codes. |
| Decision engine | `app/engine.py`, `app/validators.py` | Pure Python, no web or database imports. One policy for all domains. |
| Configuration | `app/data/domains.json`, `app/domains.py`, `app/config.py` | Domains, operations, critical entities, formats, conditional requirements, safety rules; settings from `.env`. |
| Demo interpreter | `app/interpreter.py` | Rule-based extraction for pre-filling the form. Fixed simulated score. Replaceable by a real NLU model. |
| Persistence | `app/database.py`, `app/models.py`, `app/crud.py` | SQLAlchemy 2.x, PostgreSQL (SQLite fallback for quick demos and tests). |
| Research support | `app/research.py`, `app/scenarios.py`, `app/data/scenarios.json` | Statistics, ground-truth labels, threshold sweep, reproducible scenarios. |

## Request flow

```mermaid
flowchart LR
    A[Select domain] --> B[Enter request]
    B --> C[Interpret<br/>rule-based, simulated scores]
    C --> D[Review and edit<br/>values + confidence]
    D --> E{Decision engine}
    E -->|all checks pass| F[PROCEED<br/>demo workflow continues]
    E -->|any check fails| G[ESCALATE<br/>reasons stored]
    G --> H[Human review queue]
    H -->|approve + corrections| I[Re-validate with<br/>human-verified values]
    I --> J[RESUMED_AFTER_REVIEW]
    H -->|reject| K[REJECTED_BY_REVIEWER]
    F --> L[(PostgreSQL)]
    J --> L
    K --> L
```

## Decision policy

`engine.evaluate(domain, intent, intent_confidence, entities, threshold)` returns a `DecisionResult` with the decision, every check performed (`passed`, `detail`), the failed reasons with stable codes, and a plain-language explanation.

| Order | Check | Reason code on failure |
|---|---|---|
| 1 | Intent is an operation of the domain | `INTENT_UNSUPPORTED` |
| 2 | Intent confidence ≥ threshold | `INTENT_LOW_CONFIDENCE` |
| 3 | Each critical (and triggered conditional) entity is present | `MISSING_CRITICAL_ENTITY` |
| 4 | Each present critical value is well-formed | `INVALID_ENTITY_VALUE` |
| 5 | Each well-formed critical value has confidence ≥ threshold | `LOW_ENTITY_CONFIDENCE` |
| 6 | Safety rules pass | `SAFETY_RULE` |

All checks are run and all failures reported (not just the first). Optional entities are validated for display but never cause escalation. An empty string counts as missing. A present value without a score counts as low confidence.

### Review re-validation

Approving a review re-runs the same engine with the reviewer's values at confidence 1.0 (human-verified). Missing, malformed or unsupported values still block resumption (HTTP 422). A safety-rule failure does not block: approving records that the reviewer acknowledged it.

## Data model

```
evaluations                         reviews (0..1 per evaluation)
-----------                         -------
id (PK)                             id (PK)
created_at                          evaluation_id (FK, unique)
domain, operation                   reviewed_at, reviewer
request_text                        resolution  (approve | reject)
intent_confidence                   notes
entities (JSON: name, label,        corrected_intent
  value, normalized_value,          corrected_entities (JSON)
  confidence, critical, status)     changed_entities (JSON)
confidence_source                   revalidation_checks (JSON)
  (simulated | scenario | user-provided)
threshold                           policy_settings
decision (PROCEED | ESCALATE)       ---------------
reason_codes, reasons, checks (JSON) id = 1, threshold, updated_at
explanation
scenario_id, expected_decision, ground_truth (JSON)   ← demo scenarios only
review_status (not_required | pending | resolved)
final_outcome (AUTO_PROCEEDED | PENDING_REVIEW |
               RESUMED_AFTER_REVIEW | REJECTED_BY_REVIEWER)
```

JSON columns keep the schema identical across domains, which keeps one table usable for cross-domain analysis.

## Adding a domain

1. Add an object to `backend/app/data/domains.json` with entities and operations. The loader checks that every referenced entity exists, every reference has a pattern and every alias points to a valid option.
2. Optionally add scenarios to `scenarios.json`.
3. Restart the backend. The dashboard picks up the new domain (add a colour and one of the icon names `plane`, `pizza`, `bag`, `calendar`).
4. Add tests in `backend/tests/helpers.py` (`VALID` values) so the parametrised tests cover it.

## Replacing the demo interpreter

A real NLU component only needs to produce, for a domain and text: a predicted operation id, an intent confidence, and for each entity a value and a confidence. Return them in the `InterpretResult` shape in `interpreter.py`, set `confidence_source` to a new label (e.g. `"model"`, after adding it to `schemas.ConfidenceSource`), and the rest of the system works unchanged. Calibration of those scores should be measured before relying on a threshold.
