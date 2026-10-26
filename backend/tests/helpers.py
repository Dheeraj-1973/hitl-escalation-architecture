"""Valid example values for every entity, used to build test requests."""
from app.domains import get_registry

VALID = {
    "travel": {"booking_reference": "ABC123", "target_date": "2026-11-20", "passenger_name": "Priya Sharma"},
    "food": {"pizza_type": "margherita", "size": "large", "quantity": "2",
             "delivery_address": "14 MG Road, Vijayawada", "order_reference": "PZ4821"},
    "ecommerce": {"order_reference": "ORD123", "product_name": "running shoes", "quantity": "1", "requested_action": "place"},
    "appointments": {"appointment_reference": "APT123", "appointment_date": "2026-11-20",
                     "appointment_time": "10:00", "service_type": "dental checkup"},
}


def all_operations():
    return [(d.id, o.id) for d in get_registry().domains for o in d.operations]


def critical_payload(domain_id: str, op_id: str, conf: float = 0.95, intent_conf: float = 0.95, text: str = "test request"):
    domain = get_registry().get(domain_id)
    op = domain.operation(op_id)
    return {
        "domain": domain_id,
        "text": text,
        "intent": op_id,
        "intent_confidence": intent_conf,
        "entities": [{"name": n, "value": VALID[domain_id][n], "confidence": conf} for n in op.critical_entities],
    }
