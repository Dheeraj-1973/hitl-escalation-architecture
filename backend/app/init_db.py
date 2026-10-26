"""Create the database tables (and optionally load the demo scenarios).

Usage (from the `backend` folder, with the virtual environment active):
    python -m app.init_db              # create tables
    python -m app.init_db --seed       # create tables and evaluate all demo scenarios
    python -m app.init_db --reset      # delete all evaluation records first
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy.exc import OperationalError

from . import crud
from .config import get_settings
from .database import SessionLocal, dialect_name, init_db
from .scenarios import get_scenarios
from .services import evaluate_request


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", action="store_true", help="evaluate every demo scenario once")
    parser.add_argument("--reset", action="store_true", help="delete all existing evaluation records")
    args = parser.parse_args(argv)

    url = get_settings().effective_database_url
    safe_url = url.split("@")[-1] if "@" in url else url
    print(f"Database: {safe_url}")
    try:
        init_db()
    except OperationalError as exc:
        print("\nCould not connect to the database.")
        print("Check that PostgreSQL is running and that DATABASE_URL in backend/.env is correct.")
        print(f"Details: {exc.orig}")
        return 1
    print(f"Tables are ready ({dialect_name()}).")

    with SessionLocal() as db:
        threshold = crud.get_threshold(db)
        print(f"Active escalation threshold: {threshold:.2f}")
        if args.reset:
            print(f"Deleted {crud.delete_all_evaluations(db)} evaluation record(s).")
        if args.seed:
            match = 0
            scenarios = get_scenarios()
            for s in scenarios:
                ev = evaluate_request(db, s.to_request(), s.expected_decision, s.ground_truth.model_dump())
                match += ev.decision == s.expected_decision
                print(f"  {s.id:<8} {ev.decision:<9} (expected {s.expected_decision})  {s.title}")
            print(f"Seeded {len(scenarios)} scenarios; {match} matched the expected decision.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
