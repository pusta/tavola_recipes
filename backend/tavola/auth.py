from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tavola.db import get_session, utcnow
from tavola.models import User, UserSession
from tavola.schemas import (
    Credentials,
    NewSession,
    NewUser,
    PasswordChange,
    SessionOut,
    SetupStatus,
    UserIn,
    UserOut,
)
from tavola.security import (
    AttemptLimiter,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)

COOKIE_NAME = "tavola_session"
# A session ends after this long without use.
SESSION_IDLE_LIMIT = timedelta(days=30)
# How stale "last used" may get before it is written again; avoids a write on every request.
_LAST_USED_PRECISION = timedelta(hours=1)

DbSession = Annotated[Session, Depends(get_session)]


def _presented_token(request: Request) -> str | None:
    scheme, _, credentials = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and credentials:
        return credentials.strip()
    return request.cookies.get(COOKIE_NAME)


def current_session(request: Request, db: DbSession) -> UserSession:
    token = _presented_token(request)
    session = (
        db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
        if token
        else None
    )
    now = utcnow()
    if session is not None and session.last_used_at < now - SESSION_IDLE_LIMIT:
        db.delete(session)
        db.commit()
        session = None
    if session is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Sign in to continue", {"WWW-Authenticate": "Bearer"}
        )
    if session.last_used_at < now - _LAST_USED_PRECISION:
        session.last_used_at = now
        db.commit()
    return session


CurrentSession = Annotated[UserSession, Depends(current_session)]


def current_user(session: CurrentSession) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an admin can do this")
    return user


Admin = Annotated[User, Depends(require_admin)]


def _start_session(db: Session, user: User, request: Request, response: Response) -> NewSession:
    token = new_token()
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token)))
    db.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(SESSION_IDLE_LIMIT.total_seconds()),
        httponly=True,  # page scripts can't read it
        samesite="lax",  # other sites can't make signed-in changes
        secure=request.url.scheme == "https",  # plain http stays usable on a home network
    )
    return NewSession(token=token, user=UserOut.model_validate(user))


def _new_user(data: UserIn, *, is_admin: bool) -> User:
    return User(
        username=data.username,
        display_name=data.display_name or data.username,
        password_hash=hash_password(data.password),
        is_admin=is_admin,
    )


public = APIRouter()
private = APIRouter()


@public.get("/setup", response_model=SetupStatus, tags=["accounts"])
def setup_status(db: DbSession) -> SetupStatus:
    return SetupStatus(required=db.scalar(select(func.count()).select_from(User)) == 0)


@public.post(
    "/setup", response_model=NewSession, status_code=status.HTTP_201_CREATED, tags=["accounts"]
)
def set_up(data: UserIn, db: DbSession, request: Request, response: Response) -> NewSession:
    """Create the first account, which becomes the admin. Works only while there are no accounts."""
    user = _new_user(data, is_admin=True)
    db.add(user)
    db.flush()
    # Counted after the insert, which holds the database's write lock, so two simultaneous
    # requests can't both become the first account.
    if db.scalar(select(func.count()).select_from(User)) != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Tavola is already set up")
    return _start_session(db, user, request, response)


@public.post(
    "/session", response_model=NewSession, status_code=status.HTTP_201_CREATED, tags=["accounts"]
)
def sign_in(data: Credentials, db: DbSession, request: Request, response: Response) -> NewSession:
    limiter: AttemptLimiter = request.app.state.sign_in_limiter
    if wait := limiter.retry_after(data.username):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many attempts. Try again later.",
            {"Retry-After": str(wait)},
        )
    user = db.scalar(select(User).where(User.username == data.username))
    if not verify_password(data.password, user.password_hash if user else None):
        limiter.record_failure(data.username)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    limiter.reset(data.username)
    return _start_session(db, user, request, response)


@private.get("/session", response_model=SessionOut, tags=["accounts"])
def who_am_i(user: CurrentUser) -> SessionOut:
    return SessionOut(user=UserOut.model_validate(user))


@private.delete("/session", status_code=status.HTTP_204_NO_CONTENT, tags=["accounts"])
def sign_out(session: CurrentSession, db: DbSession, response: Response) -> None:
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE_NAME)


@private.get("/users", response_model=list[UserOut], tags=["accounts"])
def list_users(db: DbSession) -> list[User]:
    return list(db.scalars(select(User).order_by(User.display_name, User.username)))


@private.post(
    "/users", response_model=UserOut, status_code=status.HTTP_201_CREATED, tags=["accounts"]
)
def add_user(data: NewUser, db: DbSession, _admin: Admin) -> User:
    user = _new_user(data, is_admin=data.is_admin)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken") from None
    return user


def _load_user(db: Session, user_id: UUID) -> User:
    user = db.get(User, str(user_id))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    return user


@private.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["accounts"])
def remove_user(user_id: UUID, db: DbSession, admin: Admin) -> None:
    user = _load_user(db, user_id)
    if user.id == admin.id:
        # Also guarantees the household always keeps at least one admin.
        raise HTTPException(status.HTTP_409_CONFLICT, "You can't remove your own account")
    db.delete(user)
    db.commit()


@private.put("/users/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT, tags=["accounts"])
def change_password(
    user_id: UUID, data: PasswordChange, db: DbSession, session: CurrentSession
) -> None:
    """Change your own password, or as an admin reset someone else's.

    Signs the account out everywhere else.
    """
    me = session.user
    if str(user_id) == me.id:
        if not verify_password(data.current_password or "", me.password_hash):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your current password is wrong")
        user = me
    elif me.is_admin:
        user = _load_user(db, user_id)
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an admin can do this")
    user.password_hash = hash_password(data.new_password)
    db.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != session.id)
    )
    db.commit()
