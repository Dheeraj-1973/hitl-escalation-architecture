"""Evaluations, human review, scenarios, statistics and export."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import crud
from ..database import get_db
from ..domains import get_registry
from ..research import labels_for, summary, threshold_sweep
from ..scenarios import get_scenario, get_scenarios
from ..schemas import EvaluateRequest, EvaluationOut, EvaluationPage, ReviewRequest
from ..services import evaluate_request, resolve_review

router = APIRouter(prefix="/api", tags=["evaluations"])

DecisionFilter = Optional[Literal["PROCEED", "ESCALATE"]]
ReviewFilter = Optional[Literal["not_required", "pending", "resolved"]]


def _out(ev) -> EvaluationOut:
    return EvaluationOut.model_validate(ev)


# ----------------------------------------------------------------- evaluations

@router.post("/evaluations", response_model=EvaluationOut, status_code=201)
def create_evaluation(body: EvaluateRequest, db: Session = Depends(get_db)):
    return _out(evaluate_request(db, body))


@router.get("/evaluations", response_model=EvaluationPage)
def list_evaluations(
    domain: Optional[str] = None,
    decision: DecisionFilter = None,
    review_status: ReviewFilter = None,
    search: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    total, items = crud.query_evaluations(db, domain, decision, review_status, search, limit, offset)
    return EvaluationPage(total=total, items=[_out(e) for e in items])


@router.get("/evaluations/{evaluation_id}", response_model=EvaluationOut)
def get_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    ev = crud.get_evaluation(db, evaluation_id)
    if ev is None:
        raise HTTPException(404, f"Evaluation {evaluation_id} was not found.")
    return _out(ev)


@router.delete("/evaluations")
def clear_evaluations(confirm: bool = Query(default=False), db: Session = Depends(get_db)):
    if not confirm:
        raise HTTPException(400, "Add ?confirm=true to delete all evaluation records.")
    return {"deleted": crud.delete_all_evaluations(db)}


# ----------------------------------------------------------------- human review

@router.get("/reviews/queue", response_model=EvaluationPage)
def review_queue(domain: Optional[str] = None, db: Session = Depends(get_db)):
    total, items = crud.query_evaluations(db, domain=domain, review_status="pending", limit=None, oldest_first=True)
    return EvaluationPage(total=total, items=[_out(e) for e in items])


@router.post("/evaluations/{evaluation_id}/review", response_model=EvaluationOut)
def submit_review(evaluation_id: int, body: ReviewRequest, db: Session = Depends(get_db)):
    return _out(resolve_review(db, evaluation_id, body))


# ----------------------------------------------------------------- scenarios

@router.get("/scenarios")
def list_scenarios(domain: Optional[str] = None):
    return [s.model_dump() for s in get_scenarios() if domain is None or s.domain == domain]


@router.post("/scenarios/run-all")
def run_all_scenarios(domain: Optional[str] = None, db: Session = Depends(get_db)):
    results = []
    for s in get_scenarios():
        if domain and s.domain != domain:
            continue
        ev = evaluate_request(db, s.to_request(), s.expected_decision, s.ground_truth.model_dump())
        results.append({"scenario_id": s.id, "evaluation_id": ev.id, "decision": ev.decision,
                        "expected_decision": s.expected_decision, "matches_expected": ev.decision == s.expected_decision})
    return {"count": len(results), "matching_expected": sum(r["matches_expected"] for r in results), "results": results}


@router.post("/scenarios/{scenario_id}/run", response_model=EvaluationOut, status_code=201)
def run_scenario(scenario_id: str, db: Session = Depends(get_db)):
    s = get_scenario(scenario_id)
    if s is None:
        raise HTTPException(404, f"Scenario '{scenario_id}' was not found.")
    return _out(evaluate_request(db, s.to_request(), s.expected_decision, s.ground_truth.model_dump()))


# ----------------------------------------------------------------- statistics

@router.get("/stats")
def stats(domain: Optional[str] = None, db: Session = Depends(get_db)):
    _, items = crud.query_evaluations(db, domain=domain, limit=None)
    return summary(items)


@router.get("/research/threshold-sweep")
def sweep(domain: Optional[str] = None, db: Session = Depends(get_db)):
    _, items = crud.query_evaluations(db, domain=domain, limit=None)
    return threshold_sweep(items)


# ----------------------------------------------------------------- export

CSV_COLUMNS = [
    "id", "created_at", "domain", "operation", "request_text", "confidence_source", "threshold",
    "intent_confidence", "decision", "reason_codes", "explanation", "scenario_id", "expected_decision",
    "review_status", "final_outcome", "reviewer", "review_resolution", "reviewed_at", "corrected_entities",
    "changed_entities", "prediction_correct", "unsafe_automation", "unnecessary_escalation", "entities_json",
]


def _record(ev) -> dict:
    out = _out(ev).model_dump(mode="json")
    out["labels"] = labels_for(ev)
    return out


@router.get("/export")
def export(
    format: Literal["csv", "json"] = "csv",
    domain: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if domain and get_registry().get(domain) is None:
        raise HTTPException(404, f"Unknown domain '{domain}'.")
    _, items = crud.query_evaluations(db, domain=domain, limit=None, oldest_first=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if format == "json":
        payload = json.dumps({"exported_at": stamp, "count": len(items), "records": [_record(e) for e in items]}, indent=2)
        return Response(payload, media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="evaluations-{stamp}.json"'})

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for ev in items:
        lab = labels_for(ev)
        r = ev.review
        writer.writerow({
            "id": ev.id, "created_at": ev.created_at.isoformat(), "domain": ev.domain, "operation": ev.operation,
            "request_text": ev.request_text, "confidence_source": ev.confidence_source, "threshold": ev.threshold,
            "intent_confidence": ev.intent_confidence, "decision": ev.decision,
            "reason_codes": ";".join(ev.reason_codes or []), "explanation": ev.explanation,
            "scenario_id": ev.scenario_id or "", "expected_decision": ev.expected_decision or "",
            "review_status": ev.review_status, "final_outcome": ev.final_outcome,
            "reviewer": r.reviewer if r else "", "review_resolution": r.resolution if r else "",
            "reviewed_at": r.reviewed_at.isoformat() if r else "",
            "corrected_entities": json.dumps(r.corrected_entities) if r else "",
            "changed_entities": ";".join(r.changed_entities) if r else "",
            "prediction_correct": "" if lab["prediction_correct"] is None else lab["prediction_correct"],
            "unsafe_automation": "" if lab["unsafe_automation"] is None else lab["unsafe_automation"],
            "unnecessary_escalation": "" if lab["unnecessary_escalation"] is None else lab["unnecessary_escalation"],
            "entities_json": json.dumps(ev.entities),
        })
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="evaluations-{stamp}.csv"'})
