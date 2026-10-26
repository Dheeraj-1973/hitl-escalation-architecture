"""Reproducible demonstration scenarios (loaded from data/scenarios.json)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, model_validator

from .domains import get_registry
from .schemas import EntityPredictionIn, EvaluateRequest

SCENARIOS_FILE = Path(__file__).resolve().parent / "data" / "scenarios.json"


class ScenarioEntity(BaseModel):
    value: Optional[str] = None
    confidence: Optional[float] = None


class GroundTruth(BaseModel):
    intent: str
    entities: dict[str, str]


class Scenario(BaseModel):
    id: str
    domain: str
    category: str
    title: str
    text: str
    intent: str
    intent_confidence: float
    entities: dict[str, ScenarioEntity]
    expected_decision: Literal["PROCEED", "ESCALATE"]
    rationale: str
    ground_truth: GroundTruth
    review_hint: Optional[str] = None

    @model_validator(mode="after")
    def _check(self) -> "Scenario":
        domain = get_registry().get(self.domain)
        if domain is None:
            raise ValueError(f"scenario {self.id}: unknown domain {self.domain}")
        for name in list(self.entities) + list(self.ground_truth.entities):
            if domain.entity(name) is None:
                raise ValueError(f"scenario {self.id}: unknown entity {name}")
        return self

    def to_request(self) -> EvaluateRequest:
        return EvaluateRequest(
            domain=self.domain,
            text=self.text,
            intent=self.intent,
            intent_confidence=self.intent_confidence,
            entities=[EntityPredictionIn(name=n, value=e.value, confidence=e.confidence) for n, e in self.entities.items()],
            confidence_source="scenario",
            scenario_id=self.id,
        )


def load_scenarios(path: Path = SCENARIOS_FILE) -> list[Scenario]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Scenario(**s) for s in raw["scenarios"]]


@lru_cache
def get_scenarios() -> list[Scenario]:
    return load_scenarios()


def get_scenario(scenario_id: str) -> Optional[Scenario]:
    return next((s for s in get_scenarios() if s.id == scenario_id), None)
