"""Rule-based DEMO interpreter.

IMPORTANT - what this is and is not:
  * It is a transparent, deterministic, rule-based extractor (keywords and
    regular expressions) used to pre-fill the evaluation form.
  * It is NOT a trained NLU model and does NOT compute probabilities.
  * Every value it finds is given the same SIMULATED confidence
    (settings.demo_default_confidence, 0.90 by default). Values it cannot
    find are left empty. It never lowers confidence because of hedging
    words such as "maybe" or "I think"; uncertainty is demonstrated by
    editing the simulated scores or by loading a documented scenario.

A real NLU component (e.g. a fine-tuned classifier + tagger) can replace this
module later: it only needs to return the same InterpretResult shape.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from .domains import DomainSpec, EntitySpec

INTERPRETER_NAME = "Rule-based demo interpreter v1 (keywords + regular expressions)"

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))


@dataclass
class ExtractedEntity:
    name: str
    value: Optional[str]
    confidence: Optional[float]
    matched_text: Optional[str] = None


@dataclass
class InterpretResult:
    intent: Optional[str]
    intent_confidence: Optional[float]
    entities: list[ExtractedEntity]
    notes: list[str] = field(default_factory=list)
    interpreter: str = INTERPRETER_NAME
    confidence_source: str = "simulated"


# --------------------------------------------------------------------------- intent

def detect_intent(domain: DomainSpec, text: str) -> tuple[Optional[str], list[str]]:
    """Pick the operation whose matched keywords cover the most characters."""
    t = text.lower()
    best, best_score, hits = None, 0, []
    for op in domain.operations:
        matched = [k for k in op.keywords if re.search(r"\b" + re.escape(k) + r"\b", t)]
        score = sum(len(k) for k in matched)
        if score > best_score:
            best, best_score, hits = op.id, score, matched
    return best, hits


# --------------------------------------------------------------------------- entity extractors

def _infer_year(month: int, day: int, today: date) -> Optional[date]:
    for year in (today.year, today.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if d >= today:
            return d
    return None


def extract_date(text: str, today: date) -> tuple[Optional[str], Optional[str]]:
    t = text.lower()
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat(), m.group(0)
        except ValueError:
            return None, None
    patterns = [
        rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b",           # November 20(, 2026)
        rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})\.?(?:,?\s+(\d{{4}}))?\b",  # 20th of November
    ]
    for i, p in enumerate(patterns):
        m = re.search(p, t)
        if not m:
            continue
        if i == 0:
            month, day, year = MONTHS[m.group(1)], int(m.group(2)), m.group(3)
        else:
            day, month, year = int(m.group(1)), MONTHS[m.group(2)], m.group(3)
        try:
            d = date(int(year), month, day) if year else _infer_year(month, day, today)
        except ValueError:
            d = None
        if d:
            return d.isoformat(), m.group(0)
    return None, None


def extract_time(text: str) -> tuple[Optional[str], Optional[str]]:
    t = text.lower()
    m = re.search(r"\b(\d{1,2})(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)", t)
    if m:
        h, mins = int(m.group(1)), int(m.group(2) or 0)
        if 1 <= h <= 12:
            pm = m.group(3).startswith("p")
            h = (h % 12) + (12 if pm else 0)
            return f"{h:02d}:{mins:02d}", m.group(0)
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}", m.group(0)
    if re.search(r"\bnoon\b", t):
        return "12:00", "noon"
    return None, None


def extract_reference(spec: EntitySpec, text: str) -> tuple[Optional[str], Optional[str]]:
    for token in re.findall(r"[A-Za-z0-9]+", text):
        if re.fullmatch(spec.pattern, token.upper()):
            return token.upper(), token
    return None, None


def extract_quantity(text: str) -> tuple[Optional[str], Optional[str]]:
    t = text.lower()
    tokens = re.findall(r"[a-z0-9:]+", t)
    for i, tok in enumerate(tokens):
        if tok.isdigit():
            n = int(tok)
        elif tok in NUMBER_WORDS:
            n = NUMBER_WORDS[tok]
        else:
            continue
        prev = tokens[i - 1] if i > 0 else ""
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        # skip numbers that are part of dates, times or addresses
        if prev in MONTHS or nxt in MONTHS or prev in {"at", "on", "the", "of"}:
            continue
        if nxt in {"am", "pm", "a", "p", "th", "st", "nd", "rd", "of"} or ":" in tok:
            continue
        if re.search(r"\b" + re.escape(tok) + r"(st|nd|rd|th)\b", t):
            continue
        if nxt in {"road", "street", "st", "lane", "nagar", "avenue", "main", "cross"}:
            continue
        return str(n), tok
    return None, None


def extract_enum(spec: EntitySpec, text: str) -> tuple[Optional[str], Optional[str]]:
    t = text.lower()
    candidates = [(o, o) for o in spec.options] + list(spec.aliases.items())
    for phrase, canonical in sorted(candidates, key=lambda c: len(c[0]), reverse=True):
        if re.search(r"\b" + re.escape(phrase) + r"s?\b", t):
            return canonical, phrase
    return None, None


def extract_text(spec: EntitySpec, text: str) -> tuple[Optional[str], Optional[str]]:
    t = text.lower()
    if spec.known_values:
        for v in sorted(spec.known_values, key=len, reverse=True):
            # match the full name, or its last word (e.g. "jacket" -> "blue jacket" only if unique)
            if re.search(r"\b" + re.escape(v) + r"s?\b", t):
                return v, v
        for v in spec.known_values:
            head = v.split()[-1]
            if re.search(r"\b" + re.escape(head) + r"s?\b", t):
                return v, head
        return None, None
    if spec.name == "passenger_name":
        m = re.search(r"(?:name\s+(?:to|as)|passenger)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})", text)
        if m:
            return m.group(1), m.group(0)
        # "... on booking XYZ789 to Priya Sharma" (two or three capitalised words after "to")
        m = re.search(r"\b(?:to|as)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\s*[.!?]?\s*$", text)
        if m:
            return m.group(1), m.group(0)
        return None, None
    if spec.name == "delivery_address":
        if re.search(r"\bsaved address\b|\baddress on file\b|\bmy usual address\b", t):
            return "saved address on file", "saved address"
        m = re.search(r"\b(?:to|at|address is)\s+(\d+[\w\s,/-]{4,80}?)(?:[.!?]|$)", text)
        if m:
            return m.group(1).strip(" ,"), m.group(0)
        return None, None
    return None, None


# --------------------------------------------------------------------------- main entry point

def interpret(domain: DomainSpec, text: str, default_confidence: float, today: Optional[date] = None) -> InterpretResult:
    today = today or date.today()
    notes: list[str] = []
    intent, hits = detect_intent(domain, text)
    if intent:
        intent_conf = default_confidence
        notes.append(f"Intent '{intent}' matched keyword(s): {', '.join(hits)}.")
    else:
        intent_conf = None
        notes.append("No operation keyword matched; choose the operation manually and set a simulated intent confidence.")

    entities: list[ExtractedEntity] = []
    for spec in domain.entities:
        if spec.type == "reference":
            value, matched = extract_reference(spec, text)
        elif spec.type == "date":
            value, matched = extract_date(text, today)
        elif spec.type == "time":
            value, matched = extract_time(text)
        elif spec.type == "integer":
            value, matched = extract_quantity(text)
        elif spec.type == "enum":
            value, matched = extract_enum(spec, text)
        else:
            value, matched = extract_text(spec, text)
        entities.append(ExtractedEntity(
            name=spec.name, value=value,
            confidence=default_confidence if value is not None else None,
            matched_text=matched,
        ))
    found = [e.name for e in entities if e.value is not None]
    notes.append(
        f"Extracted {len(found)} value(s). Each extracted value received the simulated default confidence "
        f"{default_confidence:.2f}; edit the scores to explore other outcomes."
    )
    return InterpretResult(intent=intent, intent_confidence=intent_conf, entities=entities, notes=notes)
