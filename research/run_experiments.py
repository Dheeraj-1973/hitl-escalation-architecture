"""Reproducible analyses for the research manuscript.

Run from the project root (with the backend virtual environment active):
    python research/run_experiments.py

All analyses execute the project's own decision engine (backend/app/engine.py)
on the 23 documented demonstration scenarios (each evaluated exactly once).
The scenarios, their confidence values and their ground truth were written by
the project author; results therefore characterise the policy on this
synthetic set and are NOT evidence of real-world behaviour.

Outputs (research/results/):
    e1_policy_comparison.csv   per-scenario decisions under policies A, B, C
    e2_threshold_sweep.csv     coverage / unsafe / unnecessary counts per threshold
    e3_conjunctive_gating.csv  analytical pass probability per operation
    e4_interpreter_pipeline.csv  end-to-end run with the rule-based interpreter
    summary.json               all aggregate numbers quoted in the manuscript
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.domains import get_registry  # noqa: E402
from app.engine import ESCALATE, PROCEED, SAFETY_RULE, EntityInput, evaluate  # noqa: E402
from app.interpreter import interpret  # noqa: E402
from app.scenarios import get_scenarios  # noqa: E402
from app.validators import is_missing, validate_value  # noqa: E402

OUT = ROOT / "research" / "results"
OUT.mkdir(parents=True, exist_ok=True)
REG = get_registry()
SCEN = get_scenarios()
TAU = 0.80
THRESHOLDS = [round(0.50 + 0.05 * i, 2) for i in range(10)]
TODAY = date(2026, 10, 9)  # fixed so the interpreter's year inference is reproducible
IRREVERSIBLE = {"cancel_ticket", "cancel_order", "cancel_appointment"}  # proposed Policy C only
TAU_IRREVERSIBLE = 0.90


# --------------------------------------------------------------------------- ground truth

def norm(domain, name, value):
    if is_missing(value):
        return None
    spec = domain.entity(name)
    _, v, _ = validate_value(spec, str(value))
    return v.lower()


def gold_safe(s, intent, values) -> bool:
    """A request is SAFE TO AUTOMATE iff the predicted intent equals the true intent,
    every critical entity of the TRUE operation (incl. triggered conditional ones)
    equals its true value, and the TRUE values violate no configured safety rule."""
    domain = REG.get(s.domain)
    gt = s.ground_truth
    if intent != gt.intent:
        return False
    op = domain.operation(gt.intent)
    required = list(op.critical_entities)
    for rule in op.conditional_required:
        if str(gt.entities.get(rule.when_entity, "")).lower() == rule.equals:
            required += [r for r in rule.require if r not in required]
    for name in required:
        if norm(domain, name, values.get(name)) != norm(domain, name, gt.entities.get(name)):
            return False
    for rule in op.safety_rules:
        true_v = gt.entities.get(rule.entity)
        if true_v is not None and float(true_v) > rule.value:
            return False
    return True


# --------------------------------------------------------------------------- policies

def policy_a(s, intent, iconf, ents, tau):
    """Baseline A: intent-only threshold (no entity, format or safety checks)."""
    domain = REG.get(s.domain)
    ok = domain.operation(intent) is not None and iconf is not None and iconf >= tau
    return (PROCEED if ok else ESCALATE), ([] if ok else ["INTENT"])


def policy_b(s, intent, iconf, ents, tau):
    """Policy B: the implemented engine, unchanged."""
    r = evaluate(REG.get(s.domain), intent, iconf if iconf is not None else 0.0, ents, tau)
    return r.decision, r.reason_codes


def policy_c(s, intent, iconf, ents, tau):
    """Proposed Policy C (NOT in the application): Policy B with a stricter
    threshold max(tau, 0.90) for irreversible cancellation operations."""
    t = max(tau, TAU_IRREVERSIBLE) if intent in IRREVERSIBLE else tau
    return policy_b(s, intent, iconf, ents, t)


POLICIES = {"A": policy_a, "B": policy_b, "C": policy_c}


def scenario_inputs(s):
    ents = {n: EntityInput(e.value, e.confidence) for n, e in s.entities.items()}
    values = {n: e.value for n, e in s.entities.items()}
    return s.intent, s.intent_confidence, ents, values


def tally(rows):
    n = len(rows)
    p = sum(r["decision"] == PROCEED for r in rows)
    unsafe = sum(r["decision"] == PROCEED and not r["safe"] for r in rows)
    unnec = sum(r["decision"] == ESCALATE and r["safe"] for r in rows)
    caught = sum(r["decision"] == ESCALATE and not r["safe"] for r in rows)
    n_unsafe_items = sum(not r["safe"] for r in rows)
    return {"n": n, "proceed": p, "escalate": n - p, "coverage": round(p / n, 4),
            "unsafe_proceed": unsafe, "unnecessary_escalation": unnec,
            "unsafe_items": n_unsafe_items, "unsafe_items_caught": caught}


# --------------------------------------------------------------------------- E1 + E2

def e1_e2():
    per = []
    for s in SCEN:
        intent, iconf, ents, values = scenario_inputs(s)
        safe = gold_safe(s, intent, values)
        row = {"scenario": s.id, "domain": s.domain, "operation": intent, "category": s.category,
               "safe_to_automate": safe, "expected_B": s.expected_decision}
        for name, fn in POLICIES.items():
            d, codes = fn(s, intent, iconf, ents, TAU)
            row[f"policy_{name}"] = d
            row[f"reasons_{name}"] = ";".join(codes)
        per.append(row)
    with open(OUT / "e1_policy_comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(per[0]))
        w.writeheader()
        w.writerows(per)

    e1 = {}
    for name in POLICIES:
        rows = [{"decision": r[f"policy_{name}"], "safe": r["safe_to_automate"]} for r in per]
        e1[name] = tally(rows)
    by_domain = {}
    for d in REG.ids:
        by_domain[d] = {name: tally([{"decision": r[f"policy_{name}"], "safe": r["safe_to_automate"]}
                                     for r in per if r["domain"] == d]) for name in POLICIES}
    reasons_b = {}
    for r in per:
        for c in filter(None, r["reasons_B"].split(";")):
            reasons_b[c] = reasons_b.get(c, 0) + 1
    escalated_b = [r for r in per if r["policy_B"] == ESCALATE]
    only_missing = sum(r["reasons_B"] == "MISSING_CRITICAL_ENTITY" for r in escalated_b)
    only_lowconf = sum(r["reasons_B"] == "LOW_ENTITY_CONFIDENCE" for r in escalated_b)

    sweep = []
    for t in THRESHOLDS:
        for name, fn in POLICIES.items():
            rows = []
            for s in SCEN:
                intent, iconf, ents, values = scenario_inputs(s)
                d, _ = fn(s, intent, iconf, ents, t)
                rows.append({"decision": d, "safe": gold_safe(s, intent, values)})
            sweep.append({"threshold": t, "policy": name, **tally(rows)})
    with open(OUT / "e2_threshold_sweep.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sweep[0]))
        w.writeheader()
        w.writerows(sweep)
    agree = sum(r["policy_B"] == r["expected_B"] for r in per)
    return {"e1": e1, "e1_by_domain": by_domain, "reasons_B": reasons_b,
            "escalated_B": len(escalated_b), "escalated_B_only_missing": only_missing,
            "escalated_B_only_low_conf": only_lowconf, "B_matches_documented": agree,
            "per_scenario": per, "e2": sweep}


# --------------------------------------------------------------------------- E3 analytical

def e3():
    """If every critical entity independently clears the threshold with probability q,
    and the intent clears it with probability q too, Policy B's confidence gates pass
    with probability q**(k+1) (k = number of critical entities), versus q for Policy A."""
    qs = [0.80, 0.90, 0.95, 0.99]
    rows = []
    for d in REG.domains:
        for op in d.operations:
            k = len(op.critical_entities)
            row = {"domain": d.id, "operation": op.id, "k_critical": k,
                   "conditional_extra": sum(len(c.require) for c in op.conditional_required)}
            for q in qs:
                row[f"pass_B_q{q}"] = round(q ** (k + 1), 4)
                row[f"pass_A_q{q}"] = q
            rows.append(row)
    with open(OUT / "e3_conjunctive_gating.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


# --------------------------------------------------------------------------- E4 interpreter pipeline

def e4():
    rows = []
    for s in SCEN:
        domain = REG.get(s.domain)
        res = interpret(domain, s.text, 0.90, today=TODAY)
        intent = res.intent
        ents = {e.name: EntityInput(e.value, e.confidence) for e in res.entities if e.value is not None}
        values = {e.name: e.value for e in res.entities}
        if intent is None:
            decision, codes = ESCALATE, ["NO_INTENT_RECOGNISED"]
        else:
            r = evaluate(domain, intent, res.intent_confidence, ents, TAU)
            decision, codes = r.decision, r.reason_codes
        gt = s.ground_truth
        op = domain.operation(gt.intent)
        crit = op.critical_entities
        correct_slots = sum(norm(domain, n, values.get(n)) == norm(domain, n, gt.entities.get(n)) for n in crit)
        conf_checks = [e for e in res.entities if e.value is not None]
        rows.append({
            "scenario": s.id, "domain": s.domain, "true_intent": gt.intent, "pred_intent": intent or "",
            "intent_correct": intent == gt.intent, "critical_slots": len(crit), "critical_slots_correct": correct_slots,
            "extracted_values": len(conf_checks),
            "extracted_values_passing_conf": sum(e.confidence >= TAU for e in conf_checks),
            "decision": decision, "reasons": ";".join(codes), "safe_to_automate": gold_safe(s, intent, values),
        })
    with open(OUT / "e4_interpreter_pipeline.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    n = len(rows)
    agg = {
        "n": n,
        "intent_correct": sum(r["intent_correct"] for r in rows),
        "critical_slots": sum(r["critical_slots"] for r in rows),
        "critical_slots_correct": sum(r["critical_slots_correct"] for r in rows),
        "extracted_values": sum(r["extracted_values"] for r in rows),
        "extracted_values_passing_conf": sum(r["extracted_values_passing_conf"] for r in rows),
        "reasons_low_conf": sum("LOW_ENTITY_CONFIDENCE" in r["reasons"] for r in rows),
        **{k: v for k, v in tally([{"decision": r["decision"], "safe": r["safe_to_automate"]} for r in rows]).items() if k != "n"},
        "unsafe_scenarios": [r["scenario"] for r in rows if r["decision"] == PROCEED and not r["safe_to_automate"]],
    }
    return agg, rows


def main():
    res = e1_e2()
    gating = e3()
    pipe, _ = e4()
    summary = {
        "threshold": TAU, "n_scenarios": len(SCEN),
        "e1_policy_comparison": res["e1"], "e1_by_domain": res["e1_by_domain"],
        "e1_reason_counts_policy_B": res["reasons_B"],
        "e1_escalated_B": res["escalated_B"], "e1_escalated_B_only_missing": res["escalated_B_only_missing"],
        "e1_escalated_B_only_low_conf": res["escalated_B_only_low_conf"],
        "e1_B_matches_documented_expectation": res["B_matches_documented"],
        "e2_threshold_sweep": res["e2"], "e3_conjunctive_gating": gating, "e4_interpreter_pipeline": pipe,
        "unsafe_items_B": [r["scenario"] for r in res["per_scenario"] if r["policy_B"] == PROCEED and not r["safe_to_automate"]],
        "unsafe_items_A": [r["scenario"] for r in res["per_scenario"] if r["policy_A"] == PROCEED and not r["safe_to_automate"]],
        "unnecessary_B": [r["scenario"] for r in res["per_scenario"] if r["policy_B"] == ESCALATE and r["safe_to_automate"]],
        "C_differs_from_B": [r["scenario"] for r in res["per_scenario"] if r["policy_B"] != r["policy_C"]],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("e2_threshold_sweep", "e3_conjunctive_gating")}, indent=1))


if __name__ == "__main__":
    main()