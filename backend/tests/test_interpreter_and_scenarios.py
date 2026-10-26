"""Tests for the rule-based demo interpreter and the documented scenarios."""
from collections import defaultdict
from datetime import date

import pytest

from app.domains import get_registry
from app.engine import EntityInput, evaluate
from app.interpreter import interpret
from app.scenarios import get_scenarios

TODAY = date(2026, 10, 9)


def values(domain_id, text):
    r = interpret(get_registry().get(domain_id), text, 0.9, today=TODAY)
    return r.intent, {e.name: e.value for e in r.entities if e.value is not None}, r


@pytest.mark.parametrize("domain_id,text,intent,expected", [
    ("travel", "Change booking ABC123 to November 20.", "change_booking",
     {"booking_reference": "ABC123", "target_date": "2026-11-20"}),
    ("travel", "Cancel ticket XYZ789 please", "cancel_ticket", {"booking_reference": "XYZ789"}),
    ("travel", "Change the passenger name on booking XYZ789 to Priya Sharma.", "change_passenger_details",
     {"booking_reference": "XYZ789", "passenger_name": "Priya Sharma"}),
    ("food", "Order two large Margherita pizzas to my saved address.", "place_order",
     {"pizza_type": "margherita", "size": "large", "quantity": "2", "delivery_address": "saved address on file"}),
    ("food", "Order 25 medium Pepperoni pizzas to 14 MG Road, Vijayawada.", "place_order",
     {"pizza_type": "pepperoni", "size": "medium", "quantity": "25", "delivery_address": "14 MG Road, Vijayawada"}),
    ("food", "Cancel order PZ4821.", "cancel_order", {"order_reference": "PZ4821"}),
    ("ecommerce", "Return one pair of running shoes from order ORD123.", "request_return",
     {"order_reference": "ORD123", "product_name": "running shoes", "quantity": "1"}),
    ("ecommerce", "Buy two wireless headphones.", "place_or_modify_order",
     {"requested_action": "place", "product_name": "wireless headphones", "quantity": "2"}),
    ("appointments", "Reschedule appointment APT123 to November 20 at 10 AM.", "reschedule_appointment",
     {"appointment_reference": "APT123", "appointment_date": "2026-11-20", "appointment_time": "10:00"}),
    ("appointments", "Book a dental checkup on November 3 at 9:30 AM.", "book_appointment",
     {"service_type": "dental checkup", "appointment_date": "2026-11-03", "appointment_time": "09:30"}),
])
def test_interpreter_extracts_values(domain_id, text, intent, expected):
    got_intent, got, _ = values(domain_id, text)
    assert got_intent == intent
    for k, v in expected.items():
        assert got.get(k) == v, (k, got)


def test_interpreter_uses_one_fixed_simulated_confidence():
    _, _, r = values("travel", "Cancel ticket ABC123, I think that is the reference, maybe.")
    assert r.confidence_source == "simulated"
    assert {e.confidence for e in r.entities if e.value} == {0.9}
    assert all(e.confidence is None for e in r.entities if e.value is None)


def test_interpreter_leaves_unknowns_empty():
    intent, got, _ = values("appointments", "Cancel my appointment; I cannot remember the reference.")
    assert intent == "cancel_appointment"
    assert "appointment_reference" not in got
    intent, got, r = values("travel", "Hello there")
    assert intent is None and r.intent_confidence is None and got == {}


def test_past_dates_roll_to_next_year():
    _, got, _ = values("travel", "Change booking ABC123 to March 3")
    assert got["target_date"] == "2027-03-03"


@pytest.mark.parametrize("scenario", get_scenarios(), ids=lambda s: s.id)
def test_scenario_produces_documented_decision(scenario):
    domain = get_registry().get(scenario.domain)
    ents = {n: EntityInput(e.value, e.confidence) for n, e in scenario.entities.items()}
    r = evaluate(domain, scenario.intent, scenario.intent_confidence, ents, 0.80)
    assert r.decision == scenario.expected_decision, r.explanation


def test_each_domain_has_required_scenario_kinds():
    kinds = defaultdict(set)
    for s in get_scenarios():
        kinds[s.domain].add(s.category)
        if s.expected_decision == "PROCEED":
            kinds[s.domain].add("has_proceed")
        if s.review_hint:
            kinds[s.domain].add("has_review_hint")
    for d in get_registry().ids:
        assert {"has_proceed", "missing", "review_resolvable", "has_review_hint"} <= kinds[d], d
        assert kinds[d] & {"low_confidence", "review_resolvable"}, d
