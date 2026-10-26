"""Request and response schemas (Pydantic)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

Confidence = Field(default=None, ge=0.0, le=1.0)
ConfidenceSource = Literal["simulated", "scenario", "user-provided"]


def _clean_text(v: str) -> str:
    v = (v or "").strip()
    if not v:
        raise ValueError("The request text must not be empty.")
    return v


# ----------------------------------------------------------------- interpret

class InterpretRequest(BaseModel):
    domain: str
    text: str = Field(max_length=2000)

    _clean = field_validator("text")(_clean_text)


class ExtractedEntityOut(BaseModel):
    name: str
    label: str
    value: Optional[str]
    confidence: Optional[float]
    matched_text: Optional[str]


class InterpretResponse(BaseModel):
    domain: str
    text: str
    intent: Optional[str]
    intent_confidence: Optional[float]
    entities: list[ExtractedEntityOut]
    notes: list[str]
    interpreter: str
    confidence_source: str
    disclaimer: str


# ----------------------------------------------------------------- evaluate

class EntityPredictionIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    value: Optional[Union[str, int, float]] = None
    confidence: Optional[float] = Confidence

    @field_validator("value")
    @classmethod
    def _to_str(cls, v):
        if v is None:
            return None
        return str(v)


class EvaluateRequest(BaseModel):
    domain: str
    text: str = Field(max_length=2000)
    intent: str = Field(min_length=1, max_length=60, description="Predicted operation id")
    intent_confidence: float = Field(ge=0.0, le=1.0)
    entities: list[EntityPredictionIn] = Field(default_factory=list)
    confidence_source: ConfidenceSource = "user-provided"
    scenario_id: Optional[str] = None

    _clean = field_validator("text")(_clean_text)


class CheckOut(BaseModel):
    code: str
    label: str
    passed: bool
    detail: str
    entity: Optional[str] = None


class ReasonOut(BaseModel):
    code: str
    message: str
    entity: Optional[str] = None


class EntityResultOut(BaseModel):
    name: str
    label: str
    value: Optional[str]
    normalized_value: Optional[str]
    confidence: Optional[float]
    critical: bool
    status: str


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reviewed_at: datetime
    reviewer: str
    resolution: str
    notes: str
    corrected_intent: str
    corrected_entities: dict[str, Any]
    changed_entities: list[str]
    revalidation_checks: list[dict[str, Any]]


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    domain: str
    operation: str
    request_text: str
    intent_confidence: float
    entities: list[EntityResultOut]
    confidence_source: str
    threshold: float
    decision: str
    reason_codes: list[str]
    reasons: list[ReasonOut]
    checks: list[CheckOut]
    explanation: str
    scenario_id: Optional[str]
    expected_decision: Optional[str]
    ground_truth: Optional[dict[str, Any]]
    review_status: str
    final_outcome: str
    review: Optional[ReviewOut] = None


class EvaluationPage(BaseModel):
    total: int
    items: list[EvaluationOut]


# ----------------------------------------------------------------- review

class ReviewRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    resolution: Literal["approve", "reject"]
    notes: str = Field(default="", max_length=2000)
    corrected_intent: Optional[str] = None
    corrected_entities: dict[str, Optional[Union[str, int, float]]] = Field(default_factory=dict)

    @field_validator("reviewer")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Reviewer name must not be empty.")
        return v

    @field_validator("corrected_entities")
    @classmethod
    def _stringify(cls, v: dict) -> dict:
        return {k: (None if x is None else str(x)) for k, x in v.items()}


# ----------------------------------------------------------------- policy

class PolicyOut(BaseModel):
    threshold: float
    default_threshold: float
    comparison: str = ">= threshold proceeds"
    demo_default_confidence: float


class PolicyUpdate(BaseModel):
    threshold: float = Field(ge=0.0, le=1.0)
