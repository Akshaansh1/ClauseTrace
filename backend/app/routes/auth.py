import re
import secrets

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser, TokenCookie, end_session, failed_sign_ins, start_session
from app.config import settings
from app.db import SessionDep
from app.models import Document, User
from app.schemas import Credentials, NewAccount, SignUpRules, UserOut
from app.services.passwords import MAX_LENGTH, MIN_LENGTH, hash_password, password_matches

router = APIRouter(prefix="/auth")


@router.get("/signup")
def sign_up_rules() -> SignUpRules:
    return SignUpRules(invite_required=bool(settings.signup_code.get_secret_value()))


@router.post("/signup", status_code=201)
def sign_up(body: NewAccount, session: SessionDep, response: Response) -> UserOut:
    if not _invited(body.invite_code.get_secret_value()):
        raise HTTPException(403, "The invite code is wrong.")
    email = _clean_email(body.email)
    if email is None:
        raise HTTPException(422, "Enter a valid email address.")
    password = body.password.get_secret_value()
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise HTTPException(422, f"Use a password of {MIN_LENGTH} to {MAX_LENGTH} characters.")

    user = User(email=email, password_hash=hash_password(password))
    session.add(user)
    try:
        session.flush()
    except IntegrityError as error:  # the database allows each email only once
        raise HTTPException(409, "This email already has an account. Sign in instead.") from error
    if session.scalar(select(func.count(User.id))) == 1:
        # Contracts uploaded before accounts existed go to the first person who signs up.
        session.execute(
            update(Document).where(Document.owner_id.is_(None)).values(owner_id=user.id)
        )
    start_session(session, response, user)
    return UserOut.model_validate(user)


@router.post("/signin")
def sign_in(body: Credentials, session: SessionDep, response: Response) -> UserOut:
    email = _clean_email(body.email) or ""
    failed_sign_ins.check(email)
    user = session.scalar(select(User).where(User.email == email))
    password = body.password.get_secret_value()[: MAX_LENGTH + 1]
    if not password_matches(user.password_hash if user else None, password):
        failed_sign_ins.add(email)
        # Do not say which of the two is wrong: that would reveal who has an account.
        raise HTTPException(401, "The email or password is wrong.")
    failed_sign_ins.clear(email)
    start_session(session, response, user)
    return UserOut.model_validate(user)


@router.post("/signout", status_code=204)
def sign_out(session: SessionDep, response: Response, token: TokenCookie = None) -> None:
    end_session(session, response, token)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


def _invited(code: str) -> bool:
    expected = settings.signup_code.get_secret_value()
    # Compared in constant time, so the response time does not reveal how much of it was right.
    return not expected or secrets.compare_digest(
        code.strip().encode(errors="replace"), expected.encode()
    )


def _clean_email(text: str) -> str | None:
    """Return the email in lower case, or None if it cannot be one."""
    email = text.strip().lower()
    valid = re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) and email.isprintable()
    return email if valid and len(email) <= 254 else None
