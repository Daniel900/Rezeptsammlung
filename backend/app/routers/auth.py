from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import audit, client_ip
from app.config import get_settings
from app.db import get_db
from app.deps import (
    clear_session_cookie,
    create_session,
    get_current_session,
    get_current_user,
    revoke_all_sessions,
)
from app.models import AccountToken, LoginAttempt, User, UserSession
from app.schemas import (
    AcceptInviteIn,
    ChangePasswordIn,
    LoginIn,
    ResetPasswordIn,
    TokenInfoOut,
    UpdateProfileIn,
    UserOut,
)
from app.security.passwords import (
    PasswordPolicyError,
    check_policy,
    dummy_verify,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.security.tokens import hash_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _check_login_rate(db: Session, email: str, ip: str) -> None:
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(minutes=settings.login_window_minutes)
    base = (
        select(func.count())
        .select_from(LoginAttempt)
        .where(LoginAttempt.created_at >= since, LoginAttempt.success.is_(False))
    )
    account_failures = db.scalar(base.where(LoginAttempt.email == email)) or 0
    ip_failures = db.scalar(base.where(LoginAttempt.ip == ip)) or 0
    if account_failures >= settings.login_max_failures_per_account or ip_failures >= settings.login_max_failures_per_ip:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "too_many_attempts",
            headers={"Retry-After": str(settings.login_window_minutes * 60)},
        )


def _policy_or_400(password: str, email: str | None) -> None:
    try:
        check_policy(password, email=email)
    except PasswordPolicyError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None


@router.post("/login", response_model=UserOut)
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    email = data.email.lower()
    ip = client_ip(request)
    _check_login_rate(db, email, ip)

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        dummy_verify(data.password)  # equalise timing: no user enumeration
        ok = False
    else:
        ok = verify_password(user.password_hash, data.password) and user.is_active

    db.add(LoginAttempt(email=email, ip=ip, success=ok))
    if not ok:
        audit(db, "login_failed", request=request, user_id=user.id if user else None)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")

    assert user is not None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
    create_session(db, user, request, response)
    audit(db, "login", request=request, user_id=user.id)
    db.commit()
    return user


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    sess: UserSession | None = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> Response:
    if sess is not None:
        db.delete(db.merge(sess))
        db.commit()
    response.status_code = 204
    clear_session_cookie(response)
    return response


@router.post("/logout-all", status_code=204)
def logout_all(
    request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Response:
    revoke_all_sessions(db, user)
    audit(db, "logout_all", request=request, user_id=user.id)
    db.commit()
    response.status_code = 204
    clear_session_cookie(response)
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(data: UpdateProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    user = db.merge(user)
    if data.display_name is not None:
        user.display_name = data.display_name
    if data.locale is not None:
        user.locale = data.locale
    db.commit()
    return user


@router.post("/change-password", response_model=UserOut)
def change_password(
    data: ChangePasswordIn,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    user = db.merge(user)
    if not verify_password(user.password_hash, data.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "wrong_password")
    _policy_or_400(data.new_password, user.email)
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = datetime.now(UTC)
    revoke_all_sessions(db, user)  # log out everywhere else ...
    create_session(db, user, request, response)  # ... and keep this device logged in
    audit(db, "password_changed", request=request, user_id=user.id)
    db.commit()
    return user


def _load_token(db: Session, token: str, kind: str) -> AccountToken:
    rec = db.scalar(select(AccountToken).where(AccountToken.token_hash == hash_token(token)))
    if (
        rec is None
        or rec.kind != kind
        or rec.used_at is not None
        or rec.revoked_at is not None
        or _aware(rec.expires_at) < datetime.now(UTC)
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_or_expired_token")
    return rec


@router.get("/token-info", response_model=TokenInfoOut)
def token_info(token: str, kind: str, db: Session = Depends(get_db)) -> TokenInfoOut:
    if kind not in ("invite", "reset") or len(token) > 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_or_expired_token")
    rec = _load_token(db, token, kind)
    email = rec.email
    if kind == "reset" and rec.user_id:
        u = db.get(User, rec.user_id)
        email = u.email if u else None
    return TokenInfoOut(kind=rec.kind, email=email)


@router.post("/accept-invite", response_model=UserOut, status_code=201)
def accept_invite(data: AcceptInviteIn, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    rec = _load_token(db, data.token, "invite")
    email = (rec.email or (data.email or "")).lower()
    if not email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "email_required")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "email_taken")
    _policy_or_400(data.password, email)

    user = User(
        email=email,
        display_name=data.display_name,
        password_hash=hash_password(data.password),
        role=rec.role,
        locale=data.locale,
    )
    db.add(user)
    rec.used_at = datetime.now(UTC)
    db.flush()
    create_session(db, user, request, response)
    audit(db, "invite_accepted", request=request, user_id=user.id, target=str(rec.id))
    db.commit()
    return user


@router.post("/reset-password", response_model=UserOut)
def reset_password(data: ResetPasswordIn, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    rec = _load_token(db, data.token, "reset")
    user = db.get(User, rec.user_id) if rec.user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_or_expired_token")
    _policy_or_400(data.password, user.email)
    user.password_hash = hash_password(data.password)
    user.password_changed_at = datetime.now(UTC)
    rec.used_at = datetime.now(UTC)
    revoke_all_sessions(db, user)
    create_session(db, user, request, response)
    audit(db, "password_reset", request=request, user_id=user.id)
    db.commit()
    return user
