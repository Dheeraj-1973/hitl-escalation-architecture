"""Application services: glue between the API, the engine and the database."""
from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from . import crud
from .domains import DomainSpec, get_registry
from .engine import (
    ESCALATE,
    INTENT_UNSUPPORTED,
    INVALID_ENTITY_VALUE,
    MISSING_CRITICAL_ENTITY,
    PROCEED,
    SAFETY_RULE,
    EntityInput,
    evaluate,
)
from .models import Evaluation, Review
from .schemas import EvaluateRequest, ReviewRequest
from .validators import is_missing


class ServiceError(Exception):
    """An error that maps to an HTTP status code."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def require_domain(domain_id: str) -> DomainSpec:
    domain = get_registry().get(domain_id)
    if domain is None:
        raise ServiceError(404, f"Unknown domain '{domain_id}'. Valid domains: {', '.join(get_registry().ids)}.")
    return domain


def _entity_inputs(domain: DomainSpec, req: EvaluateRequest) -> dict[str, EntityInput]:
    seen: dict[str, EntityInput] = {}
    for e in req.entities:
        if domain.entity(e.name) is None:
            raise ServiceError(422, f"Entity '{e.name}' does not belong to the {domain.name} domain.")
        if e.name in seen:
            raise ServiceError(422, f"Entity '{e.name}' was supplied more than once.")
        seen[e.name] = EntityInput(value=e.value, confidence=e.confidence)
    return seen


def evaluate_request(
    db: Session,
    req: EvaluateRequest,
    expected_decision: Optional[str] = None,
    ground_truth: Optional[dict] = None,
) -> Evaluation:
    domain = require_domain(req.domain)
    entities = _entity_inputs(domain, req)
    threshold = crud.get_threshold(db)
    result = evaluate(domain, req.intent, req.intent_confidence, entities, threshold)

    # Keep every supplied entity (including non-required ones) for the record.
    data = result.to_dict()
    evaluation = Evaluation(
        domain=domain.id,
        operation=req.intent,
        request_text=req.text,
        intent_confidence=req.intent_confidence,
        entities=data["entities"],
        confidence_source=req.confidence_source,
        threshold=threshold,
        decision=result.decision,
        reason_codes=data["reason_codes"],
        reasons=data["reasons"],
        checks=data["checks"],
        explanation=result.explanation,
        scenario_id=req.scenario_id,
        expected_decision=expected_decision,
        ground_truth=ground_truth,
        review_status="pending" if result.decision == ESCALATE else "not_required",
        final_outcome="PENDING_REVIEW" if result.decision == ESCALATE else "AUTO_PROCEEDED",
    )
    return crud.add_evaluation(db, evaluation)


BLOCKING_AFTER_REVIEW = {INTENT_UNSUPPORTED, MISSING_CRITICAL_ENTITY, INVALID_ENTITY_VALUE}


def resolve_review(db: Session, evaluation_id: int, req: ReviewRequest) -> Evaluation:
    ev = crud.get_evaluation(db, evaluation_id)
    if ev is None:
        raise ServiceError(404, f"Evaluation {evaluation_id} was not found.")
    if ev.review_status != "pending":
        raise ServiceError(409, f"Evaluation {evaluation_id} is not awaiting review (status: {ev.review_status}).")
    domain = require_domain(ev.domain)
    intent = req.corrected_intent or ev.operation
    if domain.operation(intent) is None:
        raise ServiceError(422, f"'{intent}' is not an operation of {domain.name}.")
    for name in req.corrected_entities:
        if domain.entity(name) is None:
            raise ServiceError(422, f"Entity '{name}' does not belong to the {domain.name} domain.")

    original = {e["name"]: e.get("value") for e in ev.entities}
    final_values: dict[str, Optional[str]] = dict(original)
    for name, value in req.corrected_entities.items():
        final_values[name] = None if is_missing(value) else value.strip()
    changed = sorted(n for n in final_values if (final_values.get(n) or None) != (original.get(n) or None))

    checks: list[dict] = []
    if req.resolution == "approve":
        # Re-run the same policy on human-verified values (confidence 1.0).
        human = {n: EntityInput(v, 1.0) for n, v in final_values.items() if not is_missing(v)}
        result = evaluate(domain, intent, 1.0, human, ev.threshold)
        checks = result.to_dict()["checks"]
        blocking = [r for r in result.reasons if r.code in BLOCKING_AFTER_REVIEW]
        if blocking:
            raise ServiceError(422, "Cannot resume the workflow yet: " + " ".join(r.message for r in blocking))
        final_values = {k: v for k, v in result.normalized_entities.items() if v is not None}
        acknowledged = [r for r in result.reasons if r.code == SAFETY_RULE]
        outcome = "RESUMED_AFTER_REVIEW"
        if acknowledged and not req.notes:
            req.notes = "Safety rule acknowledged and approved by reviewer."
    else:
        outcome = "REJECTED_BY_REVIEWER"

    ev.review = Review(
        reviewer=req.reviewer,
        resolution=req.resolution,
        notes=req.notes,
        corrected_intent=intent,
        corrected_entities={k: v for k, v in final_values.items() if v is not None},
        changed_entities=changed,
        revalidation_checks=checks,
    )
    ev.review_status = "resolved"
    ev.final_outcome = outcome
    db.commit()
    db.refresh(ev)
    return ev


__all__ = ["ServiceError", "evaluate_request", "resolve_review", "require_domain", "PROCEED", "ESCALATE"]
