"""Shared test fixtures.

By default the tests use a temporary SQLite file so they run anywhere.
To run the same tests against PostgreSQL, set TEST_DATABASE_URL, e.g.
    $env:TEST_DATABASE_URL = "postgresql://postgres:YOURPASSWORD@localhost:5432/hitl_escalation_test"
The test database is emptied by the tests: never point it at real data.
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app import database
from app.config import get_settings
from app.database import Base


def _test_url(tmp_path_factory) -> str:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if url:
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url
    return f"sqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"


@pytest.fixture(scope="session")
def db_url(tmp_path_factory):
    url = _test_url(tmp_path_factory)
    database.configure(url)
    return url


@pytest.fixture
def client(db_url):
    from app import models  # noqa: F401
    from app.main import app

    Base.metadata.drop_all(bind=database.engine)
    Base.metadata.create_all(bind=database.engine)
    with TestClient(app) as c:
        yield c
    database.engine.dispose()


@pytest.fixture
def threshold():
    return get_settings().escalation_threshold
