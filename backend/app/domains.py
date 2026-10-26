"""Domain registry: loads and validates `data/domains.json`.

The registry is plain configuration. The decision engine never contains
domain-specific code; it only reads these definitions.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

DOMAINS_FILE = Path(__file__).resolve().parent / "data" / "domains.json"

EntityType = Literal["reference", "date", "time", "integer", "enum", "text"]


class EntitySpec(BaseModel):
    name: str
    label: str
    type: EntityType
    pattern: Optional[str] = None
    options: list[str] = Field(default_factory=list)
    aliases: dict[str, str] = Field(default_factory=dict)
    known_values: list[str] = Field(default_factory=list)
    min: Optional[int] = None
    max: Optional[int] = None
    format_hint: str = ""
    example: str = ""

    @model_validator(mode="after")
    def _check(self) -> "EntitySpec":
        if self.type == "reference":
            if not self.pattern:
                raise ValueError(f"reference entity '{self.name}' needs a pattern")
            re.compile(self.pattern)
        if self.type == "enum" and not self.options:
            raise ValueError(f"enum entity '{self.name}' needs options")
        for alias, target in self.aliases.items():
            if target not in self.options:
                raise ValueError(f"alias '{alias}' of '{self.name}' points to unknown option '{target}'")
        return self


class ConditionalRequirement(BaseModel):
    when_entity: str
    equals: str
    require: list[str]
    message: str = ""


class SafetyRule(BaseModel):
    type: Literal["max_value"]
    entity: str
    value: float
    message: str


class OperationSpec(BaseModel):
    id: str
    label: str
    description: str = ""
    critical_entities: list[str]
    optional_entities: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    conditional_required: list[ConditionalRequirement] = Field(default_factory=list)
    safety_rules: list[SafetyRule] = Field(default_factory=list)


class DomainSpec(BaseModel):
    id: str
    name: str
    tagline: str = ""
    icon: str = "box"
    color: str = "#2563eb"
    entities: list[EntitySpec]
    operations: list[OperationSpec]

    @model_validator(mode="after")
    def _check_references(self) -> "DomainSpec":
        names = {e.name for e in self.entities}
        for op in self.operations:
            used = set(op.critical_entities) | set(op.optional_entities)
            for rule in op.conditional_required:
                used |= {rule.when_entity, *rule.require}
            for rule in op.safety_rules:
                used.add(rule.entity)
            unknown = used - names
            if unknown:
                raise ValueError(f"{self.id}.{op.id} references unknown entities: {sorted(unknown)}")
        return self

    def entity(self, name: str) -> Optional[EntitySpec]:
        return next((e for e in self.entities if e.name == name), None)

    def operation(self, op_id: str) -> Optional[OperationSpec]:
        return next((o for o in self.operations if o.id == op_id), None)


class DomainRegistry(BaseModel):
    domains: list[DomainSpec]

    def get(self, domain_id: str) -> Optional[DomainSpec]:
        return next((d for d in self.domains if d.id == domain_id), None)

    @property
    def ids(self) -> list[str]:
        return [d.id for d in self.domains]


def load_registry(path: Path = DOMAINS_FILE) -> DomainRegistry:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return DomainRegistry(domains=raw["domains"])


@lru_cache
def get_registry() -> DomainRegistry:
    return load_registry()
