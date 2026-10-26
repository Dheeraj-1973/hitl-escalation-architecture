"""Health, policy, domains and the demo interpreter."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import PROJECT_TITLE, __version__, crud
from ..config import get_settings
from ..database import dialect_name, get_db
from ..domains import get_registry
from ..interpreter import interpret
from ..schemas import InterpretRequest, InterpretResponse, PolicyOut, PolicyUpdate
from ..services import require_domain

router = APIRouter(prefix="/api", tags=["meta"])

INTERPRETER_DISCLAIMER = (
    "Values were extracted by a rule-based demo interpreter. Confidence scores are SIMULATED "
    "(a fixed default for every extracted value), not probabilities from a trained NLU model."
)


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    dialect = dialect_name()
    return {
        "status": "ok",
        "title": PROJECT_TITLE,
        "version": __version__,
        "database": dialect,
        "database_label": "PostgreSQL" if dialect == "postgresql" else "SQLite (fallback)" if dialect == "sqlite" else dialect,
    }


@router.get("/policy", response_model=PolicyOut)
def get_policy(db: Session = Depends(get_db)):
    s = get_settings()
    return PolicyOut(threshold=crud.get_threshold(db), default_threshold=s.escalation_threshold,
                     demo_default_confidence=s.demo_default_confidence)


@router.put("/policy", response_model=PolicyOut)
def update_policy(body: PolicyUpdate, db: Session = Depends(get_db)):
    s = get_settings()
    value = crud.set_threshold(db, round(body.threshold, 4))
    return PolicyOut(threshold=value, default_threshold=s.escalation_threshold,
                     demo_default_confidence=s.demo_default_confidence)


@router.get("/domains")
def list_domains():
    return [d.model_dump() for d in get_registry().domains]


@router.get("/domains/{domain_id}")
def get_domain(domain_id: str):
    return require_domain(domain_id).model_dump()


@router.post("/interpret", response_model=InterpretResponse)
def interpret_request(body: InterpretRequest):
    domain = require_domain(body.domain)
    result = interpret(domain, body.text, get_settings().demo_default_confidence)
    return InterpretResponse(
        domain=domain.id,
        text=body.text,
        intent=result.intent,
        intent_confidence=result.intent_confidence,
        entities=[
            {"name": e.name, "label": domain.entity(e.name).label, "value": e.value,
             "confidence": e.confidence, "matched_text": e.matched_text}
            for e in result.entities
        ],
        notes=result.notes,
        interpreter=result.interpreter,
        confidence_source=result.confidence_source,
        disclaimer=INTERPRETER_DISCLAIMER,
    )
