"""Format validation and normalisation of entity values.

Each validator returns (ok, normalised_value, message). A value that fails
validation is treated as malformed by the decision engine.
"""
from __future__ import annotations

import re
from datetime import date, time

from .domains import EntitySpec


def _validate_reference(spec: EntitySpec, value: str):
    v = value.strip().upper()
    if re.fullmatch(spec.pattern or ".*", v):
        return True, v, ""
    return False, v, f"'{value}' is not a valid {spec.label.lower()} ({spec.format_hint})."


def _validate_date(spec: EntitySpec, value: str):
    v = value.strip()
    try:
        return True, date.fromisoformat(v).isoformat(), ""
    except ValueError:
        return False, v, f"'{value}' is not a valid date ({spec.format_hint})."


def _validate_time(spec: EntitySpec, value: str):
    v = value.strip()
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", v)
    if not m:
        return False, v, f"'{value}' is not a valid time ({spec.format_hint})."
    return True, time(int(m.group(1)), int(m.group(2))).strftime("%H:%M"), ""


def _validate_integer(spec: EntitySpec, value: str):
    v = value.strip()
    if not re.fullmatch(r"\d+", v):
        return False, v, f"'{value}' is not a whole number ({spec.format_hint})."
    n = int(v)
    if spec.min is not None and n < spec.min:
        return False, str(n), f"{spec.label} must be at least {spec.min}."
    if spec.max is not None and n > spec.max:
        return False, str(n), f"{spec.label} must be at most {spec.max}."
    return True, str(n), ""


def _validate_enum(spec: EntitySpec, value: str):
    v = value.strip().lower()
    if v in spec.options:
        return True, v, ""
    if v in spec.aliases:
        return True, spec.aliases[v], ""
    return False, v, f"'{value}' is not a recognised {spec.label.lower()} (allowed: {', '.join(spec.options)})."


def _validate_text(spec: EntitySpec, value: str):
    v = " ".join(value.split())
    if len(v) < 2:
        return False, v, f"{spec.label} is too short to be meaningful."
    return True, v, ""


_VALIDATORS = {
    "reference": _validate_reference,
    "date": _validate_date,
    "time": _validate_time,
    "integer": _validate_integer,
    "enum": _validate_enum,
    "text": _validate_text,
}


def validate_value(spec: EntitySpec, value: str) -> tuple[bool, str, str]:
    return _VALIDATORS[spec.type](spec, value)


def is_missing(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")
