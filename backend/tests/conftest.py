"""Shared test setup: a separate database, a fake LLM and a small contract PDF."""

import json
import os
import tempfile

import psycopg
import pymupdf
import pytest
from psycopg import sql
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://clausetrace:clausetrace@localhost:5432/clausetrace_test",
)
# The tests empty every table, so refuse to touch a database that is not meant for tests.
assert make_url(TEST_DATABASE_URL).database.endswith("_test"), "use a database named *_test"
# These must be set before anything from `app` is imported.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="clausetrace-test-")
os.environ["GEMINI_API_KEY"] = ""
os.environ["MISTRAL_API_KEY"] = ""
os.environ["SIGNUP_CODE"] = ""

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.fields import FIELDS  # noqa: E402
from app.services.llm import get_llm  # noqa: E402

PAGE_1 = """SERVICES AGREEMENT
This Agreement is made on March 5, 2020 by and between Acme Widgets, Inc. and Bolt Supply LLC.
It shall take effect on April 1, 2020."""
PAGE_2 = """GOVERNING LAW. This Agreement shall be governed by the laws of the State of
New York.
LIABILITY. The total liability of either party shall not exceed $1,000,000."""

GOOD_ANSWERS = {
    "parties": {
        "found": True,
        "value": ["Acme Widgets, Inc.", "Bolt Supply LLC"],
        "quote": "by and between Acme Widgets, Inc. and Bolt Supply LLC",
        "chunk_id": 0,
    },
    "agreement_date": {
        "found": True,
        "value": "2020-03-05",
        "quote": "This Agreement is made on March 5, 2020",
        "chunk_id": 0,
    },
    "effective_date": {
        "found": True,
        "value": "2020-04-01",
        "quote": "It shall take effect on April 1, 2020.",
        "chunk_id": 0,
    },
    "governing_law": {
        "found": True,
        "value": "New York",
        "quote": "governed by the laws of the State of New York",
        "chunk_id": 1,
    },
    "liability_cap": {
        "found": True,
        "value": "The total liability of either party shall not exceed $1,000,000.",
        "quote": "The total liability of either party shall not exceed $1,000,000.",
        "chunk_id": 1,
    },
}


ANNA = {"email": "anna@example.com", "password": "correct horse battery"}
BEN = {"email": "ben@example.com", "password": "another long password"}


class FakeLLM:
    """Returns prepared answers. An answer is a dict, raw text, or an exception to raise."""

    model = "fake-model"

    def __init__(self, **changes):
        self.answers = GOOD_ANSWERS | changes
        self.calls: list[str] = []

    def complete(self, system: str, user: str) -> str:
        field = next(field.name for field in FIELDS if field.question in user)
        self.calls.append(field)
        answer = self.answers[field]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)


def post_raw(client, url: str, body: dict):
    """Send JSON that may hold broken characters, which `json=` refuses to send."""
    headers = {"Content-Type": "application/json"}
    return client.post(url, content=json.dumps(body), headers=headers)


def make_pdf(*pages: str) -> bytes:
    with pymupdf.open() as pdf:
        for page in pages:
            pdf.new_page().insert_text((40, 60), page, fontsize=9)
        return pdf.tobytes()


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr("app.services.extractor.time.sleep", lambda seconds: None)


@pytest.fixture(scope="session")
def database():
    """Create the test database if needed, and build its tables with the real migrations."""
    url = make_url(TEST_DATABASE_URL)
    server = url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(server.render_as_string(hide_password=False), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [url.database])
        if not exists.fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(url.database)))
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def client(database):
    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE users, user_sessions, documents, chunks, extractions, reviews")
        )
    signed_in = TestClient(app)
    assert signed_in.post("/auth/signup", json=ANNA).status_code == 201
    yield signed_in
    app.dependency_overrides.clear()


@pytest.fixture
def use_llm():
    """Make the API use the given fake LLM."""

    def use(llm):
        app.dependency_overrides[get_llm] = lambda: llm
        return llm

    return use


@pytest.fixture
def contract_pdf() -> bytes:
    return make_pdf(PAGE_1, PAGE_2)
