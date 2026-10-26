"""The escalation decision engine.

One reusable, domain-agnostic policy. Given a domain definition, a predicted
intent with its confidence, and predicted entities with their confidences,
it returns PROCEED or ESCALATE plus every check it performed.

Policy (baseline):
  1. The predicted intent must be an operation of the selected domain.
  2. Intent confidence must be >= threshold.
  3. Every critical entity of the operation (including conditional ones)
     must be present.
  4. Every present critical entity must have a well-formed value.
  5. Every present critical entity must have confidence >= threshold.
  6. Every configured safety rule must pass.
Any failed check -> ESCALATE. All checks pass -> PROCEED.

The comparison is ">= threshold", so a confidence exactly equal to the
threshold proceeds. A predicted value and the confidence in that value are
separate inputs and are never mixed.

This module has no web or database imports so it can be unit-tested and
re-used in offline experiments (see app/research.py).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from .domains import DomainSpec
from .validators import is_missing, validate_value

PROCEED = "PROCEED"
ESCALATE = "ESCALATE"

# Reason codes (stable identifiers, useful for analysis and charts)
INTENT_UNSUPPORTED = "INTENT_UNSUPPORTED"
INTENT_LOW_CONFIDENCE = "INTENT_LOW_CONFIDENCE"
MISSING_CRITICAL_ENTITY = "MISSING_CRITICAL_ENTITY"
INVALID_ENTITY_VALUE = "INVALID_ENTITY_VALUE"
LOW_ENTITY_CONFIDENCE = "LOW_ENTITY_CONFIDENCE"
SAFETY_RULE = "SAFETY_RULE"

REASON_LABELS = {
    INTENT_UNSUPPORTED: "Unsupported intent",
    INTENT_LOW_CONFIDENCE: "Low intent confidence",
    MISSING_CRITICAL_ENTITY: "Missing critical information",
    INVALID_ENTITY_VALUE: "Malformed value",
    LOW_ENTITY_CONFIDENCE: "Low entity confidence",
    SAFETY_RULE: "Safety rule",
}


@dataclass
class EntityInput:
    value: Optional[str]
    confidence: Optional[float]


@dataclass
class Check:
    code: str
    label: str
    passed: bool
    detail: str
    entity: Optional[str] = None


@dataclass
class Reason:
    code: str
    message: str
    entity: Optional[str] = None


@dataclass
class EntityResult:
    name: str
    label: str
    value: Optional[str]
    normalized_value: Optional[str]
    confidence: Optional[float]
    critical: bool
    status: str  # ok | missing | invalid | low_confidence | not_required


@dataclass
class DecisionResult:
    decision: str
    threshold: float
    intent: str
    intent_confidence: float
    required_entities: list[str]
    entities: list[EntityResult]
    checks: list[Check]
    reasons: list[Reason]
    explanation: str
    normalized_entities: dict[str, Optional[str]] = field(default_factory=dict)

    @property
    def reason_codes(self) -> list[str]:
        # unique, in order of first appearance
        return list(dict.fromkeys(r.code for r in self.reasons))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["reason_codes"] = self.reason_codes
        return d


def _fmt(x: Optional[float]) -> str:
    return "none" if x is None else f"{x:.2f}"


def required_entities_for(op, entities: dict[str, EntityInput]) -> list[str]:
    """Critical entities plus any conditional requirements that are triggered."""
    required = list(op.critical_entities)
    for rule in op.conditional_required:
        trigger = entities.get(rule.when_entity)
        if trigger and not is_missing(trigger.value) and str(trigger.value).strip().lower() == rule.equals.lower():
            for name in rule.require:
                if name not in required:
                    required.append(name)
    return required


def evaluate(
    domain: DomainSpec,
    intent: str,
    intent_confidence: float,
    entities: dict[str, EntityInput],
    threshold: float,
) -> DecisionResult:
    checks: list[Check] = []
    reasons: list[Reason] = []
    entity_results: list[EntityResult] = []
    normalized: dict[str, Optional[str]] = {}

    op = domain.operation(intent)

    # 1. Supported intent
    if op is None:
        msg = f"'{intent}' is not a supported operation in {domain.name}."
        checks.append(Check(INTENT_UNSUPPORTED, "Intent is supported", False, msg))
        reasons.append(Reason(INTENT_UNSUPPORTED, msg))
        return DecisionResult(
            decision=ESCALATE, threshold=threshold, intent=intent, intent_confidence=intent_confidence,
            required_entities=[], entities=[], checks=checks, reasons=reasons,
            explanation=f"Escalated for human review: {msg}",
        )
    checks.append(Check(INTENT_UNSUPPORTED, "Intent is supported", True, f"'{op.label}' is a {domain.name} operation."))

    # 2. Intent confidence
    ok = intent_confidence >= threshold
    detail = f"Intent confidence {_fmt(intent_confidence)} {'≥' if ok else '<'} threshold {threshold:.2f}."
    checks.append(Check(INTENT_LOW_CONFIDENCE, "Intent confidence meets threshold", ok, detail))
    if not ok:
        reasons.append(Reason(INTENT_LOW_CONFIDENCE, f"The system is not confident enough that the request is '{op.label}' ({detail})"))

    # 3-5. Critical entities
    required = required_entities_for(op, entities)
    for name in required:
        spec = domain.entity(name)
        inp = entities.get(name) or EntityInput(None, None)
        if is_missing(inp.value):
            msg = f"{spec.label} is required for '{op.label}' but was not provided."
            for rule in op.conditional_required:
                if name in rule.require and name not in op.critical_entities and rule.message:
                    msg = rule.message
            checks.append(Check(MISSING_CRITICAL_ENTITY, f"{spec.label} is present", False, msg, name))
            reasons.append(Reason(MISSING_CRITICAL_ENTITY, msg, name))
            entity_results.append(EntityResult(name, spec.label, None, None, inp.confidence, True, "missing"))
            normalized[name] = None
            continue
        checks.append(Check(MISSING_CRITICAL_ENTITY, f"{spec.label} is present", True, f"Value: {inp.value}", name))

        valid, norm, vmsg = validate_value(spec, str(inp.value))
        normalized[name] = norm
        if not valid:
            checks.append(Check(INVALID_ENTITY_VALUE, f"{spec.label} is well-formed", False, vmsg, name))
            reasons.append(Reason(INVALID_ENTITY_VALUE, vmsg, name))
            entity_results.append(EntityResult(name, spec.label, str(inp.value), norm, inp.confidence, True, "invalid"))
            continue
        checks.append(Check(INVALID_ENTITY_VALUE, f"{spec.label} is well-formed", True, f"Normalised value: {norm}", name))

        conf = inp.confidence
        conf_ok = conf is not None and conf >= threshold
        if conf is None:
            cdetail = f"No confidence score was supplied for {spec.label.lower()}."
        else:
            cdetail = f"{spec.label} confidence {_fmt(conf)} {'≥' if conf_ok else '<'} threshold {threshold:.2f}."
        checks.append(Check(LOW_ENTITY_CONFIDENCE, f"{spec.label} confidence meets threshold", conf_ok, cdetail, name))
        if not conf_ok:
            reasons.append(Reason(
                LOW_ENTITY_CONFIDENCE,
                f"Predicted {spec.label.lower()} '{norm}' is uncertain: {cdetail}",
                name,
            ))
        entity_results.append(EntityResult(name, spec.label, str(inp.value), norm, conf, True, "ok" if conf_ok else "low_confidence"))

    # Non-critical entities: validated for display only, never escalate.
    for name, inp in entities.items():
        if name in required:
            continue
        spec = domain.entity(name)
        if spec is None or is_missing(inp.value):
            continue
        valid, norm, _ = validate_value(spec, str(inp.value))
        normalized[name] = norm
        entity_results.append(EntityResult(name, spec.label, str(inp.value), norm, inp.confidence, False,
                                           "not_required" if valid else "invalid"))

    # 6. Safety rules (evaluated on well-formed values only)
    for rule in op.safety_rules:
        spec = domain.entity(rule.entity)
        raw = normalized.get(rule.entity)
        if raw is None:
            continue
        try:
            num = float(raw)
        except ValueError:
            continue
        ok = num <= rule.value
        detail = f"{spec.label} {raw} {'≤' if ok else '>'} limit {rule.value:g}."
        checks.append(Check(SAFETY_RULE, f"Safety: {spec.label} within limit", ok, detail if ok else rule.message, rule.entity))
        if not ok:
            reasons.append(Reason(SAFETY_RULE, f"{rule.message} ({detail})", rule.entity))

    decision = PROCEED if not reasons else ESCALATE
    if decision == PROCEED:
        explanation = (
            f"All {len(checks)} checks passed for '{op.label}': the intent and every critical entity "
            f"meet the {threshold:.2f} confidence threshold and no safety rule was triggered. "
            "The demo workflow may proceed automatically."
        )
    else:
        n = len(reasons)
        explanation = f"Escalated for human review because {n} check{'s' if n != 1 else ''} failed: " + " ".join(
            r.message for r in reasons
        )

    return DecisionResult(
        decision=decision, threshold=threshold, intent=intent, intent_confidence=intent_confidence,
        required_entities=required, entities=entity_results, checks=checks, reasons=reasons,
        explanation=explanation, normalized_entities=normalized,
    )
