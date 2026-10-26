"""Unit tests for the decision engine (no database, no HTTP)."""
import pytest

from app.domains import get_registry
from app.engine import (
    ESCALATE, INTENT_LOW_CONFIDENCE, INTENT_UNSUPPORTED, INVALID_ENTITY_VALUE, LOW_ENTITY_CONFIDENCE,
    MISSING_CRITICAL_ENTITY, PROCEED, SAFETY_RULE, EntityInput, evaluate,
)
from tests.helpers import VALID, all_operations

T = 0.80


def run(domain_id, op_id, intent_conf=0.95, overrides=None, conf=0.95, threshold=T):
    domain = get_registry().get(domain_id)
    op = domain.operation(op_id)
    ents = {n: EntityInput(VALID[domain_id][n], conf) for n in op.critical_entities}
    for name, val in (overrides or {}).items():
        ents[name] = val
    return evaluate(domain, op_id, intent_conf, ents, threshold)


def test_four_domains_twelve_operations():
    reg = get_registry()
    assert reg.ids == ["travel", "food", "ecommerce", "appointments"]
    assert len(all_operations()) == 12


@pytest.mark.parametrize("domain_id,op_id", all_operations())
def test_every_operation_proceeds_when_all_checks_pass(domain_id, op_id):
    r = run(domain_id, op_id)
    assert r.decision == PROCEED, r.explanation
    assert r.reasons == []
    assert all(c.passed for c in r.checks)


@pytest.mark.parametrize("domain_id,op_id", all_operations())
def test_every_operation_escalates_when_a_critical_entity_is_missing(domain_id, op_id):
    op = get_registry().get(domain_id).operation(op_id)
    first = op.critical_entities[0]
    r = run(domain_id, op_id, overrides={first: EntityInput(None, None)})
    assert r.decision == ESCALATE
    assert MISSING_CRITICAL_ENTITY in r.reason_codes


@pytest.mark.parametrize("domain_id,op_id", all_operations())
def test_every_operation_escalates_on_low_entity_confidence(domain_id, op_id):
    op = get_registry().get(domain_id).operation(op_id)
    last = op.critical_entities[-1]
    r = run(domain_id, op_id, overrides={last: EntityInput(VALID[domain_id][last], 0.5)})
    assert r.decision == ESCALATE
    assert r.reason_codes == [LOW_ENTITY_CONFIDENCE]


@pytest.mark.parametrize("conf,expected", [(0.81, PROCEED), (0.80, PROCEED), (0.79, ESCALATE)])
def test_intent_confidence_above_at_below_threshold(conf, expected):
    r = run("travel", "change_booking", intent_conf=conf)
    assert r.decision == expected
    if expected == ESCALATE:
        assert r.reason_codes == [INTENT_LOW_CONFIDENCE]


@pytest.mark.parametrize("conf,expected", [(0.81, PROCEED), (0.80, PROCEED), (0.7999, ESCALATE), (0.0, ESCALATE)])
def test_entity_confidence_above_at_below_threshold(conf, expected):
    r = run("appointments", "reschedule_appointment",
            overrides={"appointment_time": EntityInput("10:00", conf)})
    assert r.decision == expected


def test_value_and_confidence_are_separate():
    # The predicted value is valid, but the confidence in it is low: escalate.
    r = run("travel", "change_booking", overrides={"target_date": EntityInput("2026-09-20", 0.71)})
    assert r.decision == ESCALATE
    date = next(e for e in r.entities if e.name == "target_date")
    assert date.value == "2026-09-20" and date.confidence == 0.71 and date.status == "low_confidence"


def test_present_value_without_confidence_escalates():
    r = run("food", "cancel_order", overrides={"order_reference": EntityInput("PZ4821", None)})
    assert r.decision == ESCALATE
    assert r.reason_codes == [LOW_ENTITY_CONFIDENCE]


def test_empty_string_counts_as_missing():
    r = run("food", "cancel_order", overrides={"order_reference": EntityInput("   ", 0.99)})
    assert r.reason_codes == [MISSING_CRITICAL_ENTITY]


@pytest.mark.parametrize("domain_id,op_id,entity,bad", [
    ("travel", "change_booking", "booking_reference", "AB12"),
    ("travel", "change_booking", "target_date", "2026-02-30"),
    ("food", "place_order", "size", "huge"),
    ("food", "place_order", "quantity", "two"),
    ("food", "place_order", "quantity", "0"),
    ("ecommerce", "cancel_order", "order_reference", "123"),
    ("appointments", "book_appointment", "appointment_time", "25:00"),
    ("appointments", "book_appointment", "service_type", "massage"),
])
def test_malformed_values_escalate_even_with_high_confidence(domain_id, op_id, entity, bad):
    r = run(domain_id, op_id, overrides={entity: EntityInput(bad, 0.99)})
    assert r.decision == ESCALATE
    assert INVALID_ENTITY_VALUE in r.reason_codes


def test_values_are_normalised():
    r = run("travel", "cancel_ticket", overrides={"booking_reference": EntityInput("abc123", 0.95)})
    assert r.decision == PROCEED
    assert r.normalized_entities["booking_reference"] == "ABC123"
    r = run("appointments", "book_appointment", overrides={"service_type": EntityInput("Dentist", 0.9)})
    assert r.normalized_entities["service_type"] == "dental checkup"


def test_unsupported_intent_escalates():
    domain = get_registry().get("travel")
    r = evaluate(domain, "order_pizza", 0.99, {}, T)
    assert r.decision == ESCALATE and r.reason_codes == [INTENT_UNSUPPORTED]


def test_safety_rule_escalates_bulk_order():
    r = run("food", "place_order", overrides={"quantity": EntityInput("25", 0.95)})
    assert r.decision == ESCALATE and r.reason_codes == [SAFETY_RULE]
    r = run("food", "place_order", overrides={"quantity": EntityInput("10", 0.95)})
    assert r.decision == PROCEED


def test_conditional_requirement_for_modify():
    domain = get_registry().get("ecommerce")
    base = {"requested_action": EntityInput("modify", 0.95), "product_name": EntityInput("backpack", 0.95),
            "quantity": EntityInput("2", 0.95)}
    r = evaluate(domain, "place_or_modify_order", 0.95, base, T)
    assert r.decision == ESCALATE and r.reason_codes == [MISSING_CRITICAL_ENTITY]
    assert "order_reference" in r.required_entities
    r = evaluate(domain, "place_or_modify_order", 0.95, {**base, "order_reference": EntityInput("ORD777", 0.9)}, T)
    assert r.decision == PROCEED
    base["requested_action"] = EntityInput("place", 0.95)
    assert evaluate(domain, "place_or_modify_order", 0.95, base, T).decision == PROCEED


def test_optional_entities_never_escalate():
    r = run("food", "modify_order", overrides={"size": EntityInput("huge", 0.1)})
    assert r.decision == PROCEED
    assert next(e for e in r.entities if e.name == "size").status == "invalid"


def test_multiple_failures_are_all_reported():
    r = run("travel", "change_booking", intent_conf=0.5,
            overrides={"booking_reference": EntityInput(None, None), "target_date": EntityInput("2026-11-20", 0.6)})
    assert r.reason_codes == [INTENT_LOW_CONFIDENCE, MISSING_CRITICAL_ENTITY, LOW_ENTITY_CONFIDENCE]


def test_threshold_is_configurable():
    r = run("travel", "change_booking", conf=0.85, threshold=0.9)
    assert r.decision == ESCALATE
    r = run("travel", "change_booking", intent_conf=0.6, conf=0.6, threshold=0.5)
    assert r.decision == PROCEED
