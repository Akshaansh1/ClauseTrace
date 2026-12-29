import logging
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ANNA, BEN, FakeLLM, post_raw
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, update

from app import auth
from app.config import settings
from app.db import SessionLocal
from app.logs import JsonFormatter
from app.main import app
from app.models import Document, User, UserSession
from app.services.passwords import hash_password, password_matches


@pytest.fixture(autouse=True)
def forget_failed_sign_ins(monkeypatch):
    monkeypatch.setattr("app.routes.auth.failed_sign_ins", auth.FailedSignIns())


@pytest.fixture
def visitor(client):
    """A second browser that is not signed in."""
    return TestClient(app)


def test_password_is_salted_and_hashed():
    first, second = hash_password("correct horse battery"), hash_password("correct horse battery")
    assert first.startswith("$argon2id$")
    assert first != second  # a new salt every time
    assert "correct" not in first
    assert password_matches(first, "correct horse battery")
    assert password_matches(second, "correct horse battery")
    assert not password_matches(first, "Correct horse battery")
    assert not password_matches(None, "no account has this password")


def test_database_holds_neither_the_password_nor_the_session_token(client):
    token = client.cookies[auth.COOKIE]
    with SessionLocal() as session:
        user, saved = (
            session.scalars(select(User)).one(),
            session.scalars(select(UserSession)).one(),
        )
    assert user.password_hash.startswith("$argon2id$")
    assert ANNA["password"] not in user.password_hash
    assert token != saved.token_hash


def test_sign_up_sign_out_and_sign_in(client):
    assert client.get("/auth/me").json()["email"] == ANNA["email"]
    old_token = client.cookies[auth.COOKIE]
    assert client.post("/auth/signout").status_code == 204
    assert client.get("/auth/me").status_code == 401
    client.cookies.set(auth.COOKIE, old_token)  # a copied cookie is useless after sign-out
    assert client.get("/auth/me").status_code == 401
    client.cookies.clear()
    response = client.post("/auth/signin", json=ANNA | {"email": " Anna@Example.com "})
    assert response.status_code == 200
    assert client.get("/auth/me").status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_wrong_email_and_wrong_password_look_the_same(visitor):
    wrong_password = visitor.post("/auth/signin", json=ANNA | {"password": "wrong password"})
    unknown = visitor.post("/auth/signin", json=BEN)
    assert wrong_password.status_code == unknown.status_code == 401
    assert wrong_password.json() == unknown.json()


def test_guessing_is_stopped_after_five_wrong_passwords(visitor):
    for _ in range(5):
        guess = visitor.post("/auth/signin", json=ANNA | {"password": "wrong password"})
        assert guess.status_code == 401
    assert visitor.post("/auth/signin", json=ANNA).status_code == 429


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"email": ANNA["email"].upper()}, 409),
        ({"email": "not-an-email"}, 422),
        ({"email": "be\x00n@example.com"}, 422),
        ({"password": "too short"}, 422),
        ({"password": "x" * 129}, 422),
    ],
)
def test_bad_sign_ups_are_refused(visitor, changes, status):
    response = post_raw(visitor, "/auth/signup", BEN | changes)
    assert response.status_code == status
    assert visitor.get("/auth/me").status_code == 401


def test_a_password_may_contain_any_character(visitor):
    odd = BEN | {"password": "broken \ud800 and nul \x00 ✓"}
    assert post_raw(visitor, "/auth/signup", odd).status_code == 201
    assert post_raw(visitor, "/auth/signin", odd).status_code == 200
    assert visitor.post("/auth/signin", json=BEN).status_code == 401


def test_expired_session_is_refused(client):
    with SessionLocal.begin() as session:
        past = datetime.now(UTC) - timedelta(seconds=1)
        session.execute(update(UserSession).values(expires_at=past))
    assert client.get("/auth/me").status_code == 401


def test_people_cannot_reach_each_others_contracts(client, visitor, use_llm, contract_pdf):
    use_llm(FakeLLM())
    file = {"file": ("contract.pdf", contract_pdf)}
    document_id = client.post("/documents", files=file).json()["id"]
    client.post(f"/documents/{document_id}/extract")
    extraction_id = client.get(f"/documents/{document_id}").json()["extractions"][0]["id"]

    def statuses():
        return [
            visitor.get(f"/documents/{document_id}").status_code,
            visitor.post(f"/documents/{document_id}/extract").status_code,
            visitor.post(
                f"/extractions/{extraction_id}/review", json={"action": "approve"}
            ).status_code,
        ]

    assert statuses() == [401, 401, 401]
    assert visitor.get("/documents").status_code == 401
    assert visitor.post("/documents", files=file).status_code == 401

    visitor.post("/auth/signup", json=BEN)
    assert statuses() == [404, 404, 404]
    assert visitor.get("/documents").json() == []
    assert client.get(f"/documents/{document_id}").json()["reviewed_count"] == 0


def test_only_the_first_account_gets_contracts_without_an_owner(client, visitor):
    with SessionLocal.begin() as session:
        session.add(Document(original_name="old.pdf", page_count=1))
    visitor.post("/auth/signup", json=BEN)
    assert visitor.get("/documents").json() == client.get("/documents").json() == []
    with SessionLocal.begin() as session:
        for user_session in session.scalars(select(UserSession)):
            session.delete(user_session)
        session.flush()
        for user in session.scalars(select(User)):
            session.delete(user)
    first = visitor.post("/auth/signup", json=BEN)
    assert first.status_code == 201
    assert [item["original_name"] for item in visitor.get("/documents").json()] == ["old.pdf"]


def test_requests_from_other_websites_are_refused(client):
    headers = {"Sec-Fetch-Site": "cross-site"}
    assert client.post("/auth/signout", headers=headers).status_code == 403
    assert client.get("/auth/me").status_code == 200
    headers = {"Sec-Fetch-Site": "same-origin"}
    assert client.post("/auth/signout", headers=headers).status_code == 204


def test_emails_and_passwords_are_not_logged(visitor):
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(JsonFormatter().format(record))
    logging.getLogger().addHandler(handler)
    try:
        visitor.post("/auth/signup", json=BEN)
        visitor.post("/auth/signup", json=BEN)  # the database refuses the second one
        visitor.post("/auth/signin", json=BEN | {"password": "a wrong password"})
    finally:
        logging.getLogger().removeHandler(handler)
    text = "".join(lines)
    assert "/auth/signin" in text
    assert BEN["email"] not in text and "password" not in text


def test_sign_up_needs_the_invite_code_when_one_is_set(visitor, monkeypatch):
    assert visitor.get("/auth/signup").json() == {"invite_required": False}
    monkeypatch.setattr(settings, "signup_code", SecretStr("open sesame"))
    assert visitor.get("/auth/signup").json() == {"invite_required": True}
    for wrong in ({}, {"invite_code": ""}, {"invite_code": "guess"}, {"invite_code": "\ud800"}):
        assert post_raw(visitor, "/auth/signup", BEN | wrong).status_code == 403
    assert visitor.post("/auth/signin", json=BEN).status_code == 401  # no account was made
    invited = BEN | {"invite_code": " open sesame "}
    assert visitor.post("/auth/signup", json=invited).status_code == 201
    visitor.cookies.clear()
    assert visitor.post("/auth/signin", json=BEN).status_code == 200  # only needed once
