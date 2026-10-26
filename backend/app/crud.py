"""Database access: create, read and query evaluations and policy settings."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .config import get_settings
from .models import Evaluation, PolicySetting


# ----------------------------------------------------------------- policy

def get_threshold(db: Session) -> float:
    row = db.get(PolicySetting, 1)
    if row is None:
        row = PolicySetting(id=1, threshold=get_settings().escalation_threshold)
        db.add(row)
        db.commit()
    return row.threshold


def set_threshold(db: Session, value: float) -> float:
    row = db.get(PolicySetting, 1)
    if row is None:
        row = PolicySetting(id=1, threshold=value)
        db.add(row)
    else:
        row.threshold = value
    db.commit()
    return row.threshold


# ----------------------------------------------------------------- evaluations

def add_evaluation(db: Session, evaluation: Evaluation) -> Evaluation:
    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)
    return evaluation


def get_evaluation(db: Session, evaluation_id: int) -> Optional[Evaluation]:
    stmt = select(Evaluation).options(selectinload(Evaluation.review)).where(Evaluation.id == evaluation_id)
    return db.scalars(stmt).first()


def query_evaluations(
    db: Session,
    domain: Optional[str] = None,
    decision: Optional[str] = None,
    review_status: Optional[str] = None,
    search: Optional[str] = None,
    limit: Optional[int] = 50,
    offset: int = 0,
    oldest_first: bool = False,
) -> tuple[int, list[Evaluation]]:
    stmt = select(Evaluation).options(selectinload(Evaluation.review))
    if domain:
        stmt = stmt.where(Evaluation.domain == domain)
    if decision:
        stmt = stmt.where(Evaluation.decision == decision)
    if review_status:
        stmt = stmt.where(Evaluation.review_status == review_status)
    if search:
        like = f"%{search.lower()}%"
        stmt = stmt.where(or_(func.lower(Evaluation.request_text).like(like), func.lower(Evaluation.operation).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    order = Evaluation.id.asc() if oldest_first else Evaluation.id.desc()
    stmt = stmt.order_by(order).offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    return total, list(db.scalars(stmt).all())


def delete_all_evaluations(db: Session) -> int:
    rows = list(db.scalars(select(Evaluation)).all())
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)
