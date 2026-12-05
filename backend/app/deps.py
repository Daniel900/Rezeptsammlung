"""Authentication dependencies and session handling."""

from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import client_ip
from app.config import get_settings
from app.db import get_db
from app.models import User, UserSession
from app.security.tokens import hash_token, new_token

SESSION_COOKIE = "rs_session"
_TOUCH_INTERVAL = timedelta(minutes=5)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def create_session(db: Session, user: User, request: Request, response: Response) -> None:
    """Create a fresh session (new random ID on every login prevents session fixation)."""
    settings = get_settings()
    token = new_token()
    now = datetime.now(UTC)
    db.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=settings.session_absolute_days),
            user_agent=(request.headers.get("user-agent") or "")[:300],
            ip=client_ip(request),
        )
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_absolute_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(SESSION_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")


def revoke_all_sessions(db: Session, user: User) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))


def _load_session(db: Session, request: Request) -> UserSession | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 100:
        return None
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if sess is None:
        return None
    settings = get_settings()
    now = datetime.now(UTC)
    idle_limit = _aware(sess.last_seen_at) + timedelta(days=settings.session_idle_days)
    if _aware(sess.expires_at) < now or idle_limit < now or not sess.user.is_active:
        db.delete(sess)
        db.commit()
        return None
    if now - _aware(sess.last_seen_at) > _TOUCH_INTERVAL:
        sess.last_seen_at = now
        db.commit()
    return sess


def get_current_session(request: Request, db: Session = Depends(get_db)) -> UserSession | None:
    return _load_session(db, request)


def get_optional_user(sess: UserSession | None = Depends(get_current_session)) -> User | None:
    return sess.user if sess else None


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not_authenticated")
    return user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden")
    return user
