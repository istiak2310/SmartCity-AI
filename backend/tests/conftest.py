import os
from pathlib import Path
from secrets import token_urlsafe

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_session
from app.main import app


@pytest.fixture(scope="session")
def test_engine():
    value = os.getenv("SMARTCITY_TEST_DATABASE_URL")
    if not value:
        pytest.fail("Set SMARTCITY_TEST_DATABASE_URL to a dedicated PostgreSQL test database.")
    url = make_url(value)
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_test"):
        pytest.fail("The test URL must point to a PostgreSQL database whose name ends in _test.")

    with pytest.MonkeyPatch.context() as env:
        env.setenv("DATABASE_URL", value)
        env.setenv("JWT_SECRET", token_urlsafe(32))
        get_settings.cache_clear()
        engine = create_engine(url)
        try:
            config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            command.upgrade(config, "head")
            command.check(config)
            yield engine
        finally:
            engine.dispose()
            get_settings.cache_clear()


@pytest.fixture
def db_connection(test_engine):
    with test_engine.connect() as connection, connection.begin() as transaction:
        yield connection
        transaction.rollback()


@pytest.fixture
def client(db_connection):
    def test_session():
        with Session(db_connection, join_transaction_mode="create_savepoint") as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    try:
        with TestClient(app, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)
