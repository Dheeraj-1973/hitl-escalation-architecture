"""Light-weight research utilities.

These functions only summarise records that are already stored. They are a
foundation for later experiments, not experimental results.

Definitions (used only for records that carry author-defined ground truth,
i.e. the demo scenarios):
  * prediction correct     - predicted intent equals the true intent AND every
                             required critical entity's normalised value equals
                             the true value.
  * unsafe automation      - decision PROCEED while the prediction is NOT correct.
  * unnecessary escalation - decision ESCALATE while the prediction IS correct
                             and the escalation was not caused by a safety rule
                             (safety-rule escalations are intentional).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable, Optional

from .domains import get_registry
from .engine import ESCALATE, PROCEED, REASON_LABELS, SAFETY_RULE, EntityInput, evaluate
from .models import Evaluation
from .validators import is_missing, validate_value

DEFAULT_SWEEP = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]


def _norm(domain, name: str, value: Optional[str]) -> Optional[str]:
    if is_missing(value):
        return None
    spec = domain.entity(name)
    if spec is None:
        return str(value)
    _, norm, _ = validate_value(spec, str(value))
    return norm.lower() if isinstance(norm, str) else norm


def prediction_correct(ev: Evaluation) -> Optional[bool]:
    if not ev.ground_truth:
        return None
    domain = get_registry().get(ev.domain)
    gt = ev.ground_truth
    if ev.operation != gt.get("intent"):
        return False
    predicted = {e["name"]: e.get("value") for e in ev.entities}
    op = domain.operation(ev.operation)
    if op is None:
        return False
    required = {e["name"] for e in ev.entities if e.get("critical")} or set(op.critical_entities)
    for name in required:
        true_value = gt.get("entities", {}).get(name)
        if _norm(domain, name, predicted.get(name)) != _norm(domain, name, true_value):
            return False
    return True


def labels_for(ev: Evaluation, decision: Optional[str] = None, reason_codes: Optional[list[str]] = None) -> dict:
    decision = decision or ev.decision
    codes = reason_codes if reason_codes is not None else (ev.reason_codes or [])
    correct = prediction_correct(ev)
    if correct is None:
        return {"labeled": False, "prediction_correct": None, "unsafe_automation": None, "unnecessary_escalation": None}
    return {
        "labeled": True,
        "prediction_correct": correct,
        "unsafe_automation": decision == PROCEED and not correct,
        "unnecessary_escalation": decision == ESCALATE and correct and set(codes) != {SAFETY_RULE},
    }


def _rate(n: int, d: int) -> Optional[float]:
    return round(n / d, 4) if d else None


def summary(evals: list[Evaluation]) -> dict:
    total = len(evals)
    proceed = sum(1 for e in evals if e.decision == PROCEED)
    escalate = total - proceed
    by_domain: dict[str, Counter] = defaultdict(Counter)
    by_operation: dict[str, Counter] = defaultdict(Counter)
    reasons: Counter = Counter()
    outcomes: Counter = Counter()
    labeled = unsafe = unnecessary = 0
    agree = expected_n = 0
    for e in evals:
        by_domain[e.domain][e.decision] += 1
        by_domain[e.domain]["total"] += 1
        by_domain[e.domain]["pending"] += e.review_status == "pending"
        key = f"{e.domain}:{e.operation}"
        by_operation[key][e.decision] += 1
        by_operation[key]["total"] += 1
        for code in e.reason_codes or []:
            reasons[code] += 1
        outcomes[e.final_outcome] += 1
        lab = labels_for(e)
        if lab["labeled"]:
            labeled += 1
            unsafe += bool(lab["unsafe_automation"])
            unnecessary += bool(lab["unnecessary_escalation"])
        if e.expected_decision:
            expected_n += 1
            agree += e.expected_decision == e.decision

    registry = get_registry()
    return {
        "total": total,
        "proceed": proceed,
        "escalate": escalate,
        "automated_coverage": _rate(proceed, total),
        "escalation_rate": _rate(escalate, total),
        "pending_reviews": sum(1 for e in evals if e.review_status == "pending"),
        "resolved_reviews": sum(1 for e in evals if e.review_status == "resolved"),
        "final_outcomes": dict(outcomes),
        "by_domain": [
            {
                "domain": d.id, "name": d.name, "color": d.color,
                "total": by_domain[d.id]["total"], "proceed": by_domain[d.id][PROCEED],
                "escalate": by_domain[d.id][ESCALATE], "pending": by_domain[d.id]["pending"],
                "escalation_rate": _rate(by_domain[d.id][ESCALATE], by_domain[d.id]["total"]),
            }
            for d in registry.domains
        ],
        "by_operation": [
            {"key": k, "domain": k.split(":")[0], "operation": k.split(":")[1], "total": c["total"],
             "proceed": c[PROCEED], "escalate": c[ESCALATE]}
            for k, c in sorted(by_operation.items())
        ],
        "reasons": [{"code": c, "label": REASON_LABELS.get(c, c), "count": n} for c, n in reasons.most_common()],
        "labeled": {
            "records": labeled,
            "unsafe_automation": unsafe,
            "unsafe_automation_rate": _rate(unsafe, labeled),
            "unnecessary_escalation": unnecessary,
            "unnecessary_escalation_rate": _rate(unnecessary, labeled),
            "note": "Computed only over records with author-defined ground truth (demo scenarios).",
        },
        "scenario_agreement": {"records": expected_n, "matching_expected": agree},
    }


def threshold_sweep(evals: Iterable[Evaluation], thresholds: Optional[list[float]] = None) -> dict:
    """Replay stored predictions through the same policy at other thresholds."""
    thresholds = thresholds or DEFAULT_SWEEP
    evals = list(evals)
    registry = get_registry()
    points = []
    for t in thresholds:
        proceed = labeled = unsafe = unnecessary = 0
        for ev in evals:
            domain = registry.get(ev.domain)
            entities = {e["name"]: EntityInput(e.get("value"), e.get("confidence")) for e in ev.entities}
            res = evaluate(domain, ev.operation, ev.intent_confidence, entities, t)
            proceed += res.decision == PROCEED
            lab = labels_for(ev, res.decision, res.reason_codes)
            if lab["labeled"]:
                labeled += 1
                unsafe += bool(lab["unsafe_automation"])
                unnecessary += bool(lab["unnecessary_escalation"])
        n = len(evals)
        points.append({
            "threshold": round(t, 2),
            "records": n,
            "automated_coverage": _rate(proceed, n),
            "escalation_rate": _rate(n - proceed, n),
            "labeled_records": labeled,
            "unsafe_automation_rate": _rate(unsafe, labeled),
            "unnecessary_escalation_rate": _rate(unnecessary, labeled),
        })
    return {
        "points": points,
        "note": "Replays the stored (simulated) confidence values at each threshold. This describes the stored demo data only; it is not an experimental result.",
    }
