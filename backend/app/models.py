"""Database tables."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Evaluation(Base):
    """One request evaluated by the decision engine."""

    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    domain: Mapped[str] = mapped_column(String(40), index=True)
    operation: Mapped[str] = mapped_column(String(60), index=True)  # the predicted intent
    request_text: Mapped[str] = mapped_column(Text)

    intent_confidence: Mapped[float] = mapped_column(Float)
    # list of {name, label, value, normalized_value, confidence, critical, status}
    entities: Mapped[list] = mapped_column(JSON, default=list)
    confidence_source: Mapped[str] = mapped_column(String(20))  # simulated | scenario | user-provided

    threshold: Mapped[float] = mapped_column(Float)
    decision: Mapped[str] = mapped_column(String(10), index=True)  # PROCEED | ESCALATE
    reason_codes: Mapped[list] = mapped_column(JSON, default=list)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    checks: Mapped[list] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text)

    # Optional labels for research (only demo scenarios carry them)
    scenario_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    expected_decision: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    ground_truth: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Human review lifecycle: not_required | pending | resolved
    review_status: Mapped[str] = mapped_column(String(20), index=True)
    # Final workflow outcome: AUTO_PROCEEDED | PENDING_REVIEW | RESUMED_AFTER_REVIEW | REJECTED_BY_REVIEWER
    final_outcome: Mapped[str] = mapped_column(String(30))

    review: Mapped[Optional["Review"]] = relationship(back_populates="evaluation", uselist=False, cascade="all, delete-orphan")


class Review(Base):
    """The human reviewer's resolution of an escalated evaluation."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("evaluations.id", ondelete="CASCADE"), unique=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewer: Mapped[str] = mapped_column(String(80))
    resolution: Mapped[str] = mapped_column(String(20))  # approve | reject
    notes: Mapped[str] = mapped_column(Text, default="")
    corrected_intent: Mapped[str] = mapped_column(String(60))
    # {entity_name: value} as confirmed/corrected by the reviewer
    corrected_entities: Mapped[dict] = mapped_column(JSON, default=dict)
    # entity names whose value the reviewer changed
    changed_entities: Mapped[list] = mapped_column(JSON, default=list)
    # result of re-running the policy with human-verified values
    revalidation_checks: Mapped[list] = mapped_column(JSON, default=list)

    evaluation: Mapped[Evaluation] = relationship(back_populates="review")


class PolicySetting(Base):
    """Single-row table holding the active escalation threshold."""

    __tablename__ = "policy_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    threshold: Mapped[float] = mapped_column(Float)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
