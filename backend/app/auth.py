"""Who is making this request? Sign-in sessions, and the check that every private route uses.

After sign-in the browser holds a random token in a cookie. The database holds only a hash of that
token, so a stolen database cannot be used to sign in.
"""

import hashlib
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionDep
from app.models import User, UserSession

COOKIE = "clausetrace_session"
SESSION_LIFETIME = timedelta(days=7)

MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 15 * 60


def start_session(session: Session, response: Response, user: User) -> None:
    """Remember the user, and give the browser its cookie."""
    now = datetime.now(UTC)
    session.execute(delete(UserSession).where(UserSession.expires_at < now))  # tidy up old ones
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(token_hash=_hash(token), user_id=user.id, expires_at=now + SESSION_LIFETIME)
    )
    session.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,  # scripts on the page cannot read it
        samesite="strict",  # other websites cannot make the browser send it
        secure=settings.cookie_secure,
    )


def end_session(session: Session, response: Response, token: str | None) -> None:
    session.execute(delete(UserSession).where(UserSession.token_hash == _hash(token or "")))
    session.commit()
    response.delete_cookie(COOKIE)


TokenCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def current_user(session: SessionDep, token: TokenCookie = None) -> User:
    user = session.scalar(
        select(User)
        .join(UserSession)
        .where(
            UserSession.token_hash == _hash(token or ""),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def refuse_other_websites(request: Request) -> None:
    """Browsers say which site a request comes from. Only our own pages may change anything."""
    origin = request.headers.get("sec-fetch-site", "none")  # absent outside browsers
    if request.method not in ("GET", "HEAD") and origin not in ("same-origin", "none"):
        raise HTTPException(403, "This request came from another website.")


class FailedSignIns:
    """Slow down password guessing: a few wrong passwords for one email, then a pause.

    Kept in memory, which is enough for the single API process that version 1 runs.
    """

    def __init__(self) -> None:
        self._times: dict[str, list[float]] = {}

    def check(self, email: str) -> None:
        if len(self._recent(email)) >= MAX_FAILURES:
            raise HTTPException(429, "Too many wrong passwords. Try again in 15 minutes.")

    def add(self, email: str) -> None:
        for other in list(self._times):  # forget old entries, so the list cannot grow forever
            if not self._recent(other):
                self._times.pop(other, None)
        self._times[email] = [*self._recent(email), time.monotonic()]

    def clear(self, email: str) -> None:
        self._times.pop(email, None)

    def _recent(self, email: str) -> list[float]:
        start = time.monotonic() - FAILURE_WINDOW_SECONDS
        return [moment for moment in self._times.get(email, []) if moment > start]


failed_sign_ins = FailedSignIns()


def _hash(token: str) -> str:
    # The token is long and random, so unlike a password it needs no salt or slow hash.
    return hashlib.sha256(token.encode()).hexdigest()
