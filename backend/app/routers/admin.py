import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.db import get_db
from app.deps import get_admin_user
from app.models import AccountToken, User, UserSession
from app.schemas import AdminUserOut, AdminUserUpdate, InviteIn, InviteOut, ResetLinkOut
from app.security.tokens import hash_token, new_token

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _invite_out(rec: AccountToken, url: str | None = None) -> InviteOut:
    return InviteOut(
        id=rec.id,
        email=rec.email,
        role=rec.role,
        created_at=rec.created_at,
        expires_at=rec.expires_at,
        used_at=rec.used_at,
        revoked_at=rec.revoked_at,
        url=url,
    )


@router.get("/invites", response_model=list[InviteOut])
def list_invites(_: User = Depends(get_admin_user), db: Session = Depends(get_db)) -> list[InviteOut]:
    recs = db.scalars(
        select(AccountToken).where(AccountToken.kind == "invite").order_by(AccountToken.created_at.desc()).limit(200)
    )
    return [_invite_out(r) for r in recs]


@router.post("/invites", response_model=InviteOut, status_code=201)
def create_invite(
    data: InviteIn, request: Request, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)
) -> InviteOut:
    settings = get_settings()
    email = data.email.lower() if data.email else None
    if email and db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "email_taken")
    token = new_token()
    rec = AccountToken(
        kind="invite",
        token_hash=hash_token(token),
        email=email,
        role=data.role,
        created_by=admin.id,
        expires_at=datetime.now(UTC) + timedelta(days=settings.invite_valid_days),
    )
    db.add(rec)
    db.flush()
    audit(db, "invite_created", request=request, user_id=admin.id, target=str(rec.id), role=data.role)
    db.commit()
    url = f"{settings.public_base_url.rstrip('/')}/invite#{token}"
    return _invite_out(rec, url)


@router.delete("/invites/{invite_id}", status_code=204)
def revoke_invite(
    invite_id: uuid.UUID, request: Request, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)
) -> None:
    rec = db.get(AccountToken, invite_id)
    if rec is None or rec.kind != "invite":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    rec.revoked_at = datetime.now(UTC)
    audit(db, "invite_revoked", request=request, user_id=admin.id, target=str(rec.id))
    db.commit()


@router.get("/users", response_model=list[AdminUserOut])
def list_users(_: User = Depends(get_admin_user), db: Session = Depends(get_db)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at)))


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: uuid.UUID,
    data: AdminUserUpdate,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    if user.id == admin.id and (data.is_active is False or data.role == "user"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "cannot_demote_self")
    if data.role == "user" and user.role == "admin":
        admins = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active)) or 0
        if admins <= 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "last_admin")
    if data.is_active is not None:
        user.is_active = data.is_active
        if not data.is_active:
            db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    if data.role is not None:
        user.role = data.role
    audit(
        db, "user_updated", request=request, user_id=admin.id, target=str(user.id), **data.model_dump(exclude_none=True)
    )
    db.commit()
    return user


@router.post("/users/{user_id}/reset-link", response_model=ResetLinkOut, status_code=201)
def create_reset_link(
    user_id: uuid.UUID, request: Request, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)
) -> ResetLinkOut:
    settings = get_settings()
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    # invalidate previous reset links of this user
    for old in db.scalars(
        select(AccountToken).where(
            AccountToken.kind == "reset", AccountToken.user_id == user.id, AccountToken.used_at.is_(None)
        )
    ):
        old.revoked_at = datetime.now(UTC)
    token = new_token()
    expires = datetime.now(UTC) + timedelta(hours=settings.reset_valid_hours)
    db.add(
        AccountToken(
            kind="reset", token_hash=hash_token(token), user_id=user.id, created_by=admin.id, expires_at=expires
        )
    )
    audit(db, "reset_link_created", request=request, user_id=admin.id, target=str(user.id))
    db.commit()
    return ResetLinkOut(url=f"{settings.public_base_url.rstrip('/')}/reset-password#{token}", expires_at=expires)
