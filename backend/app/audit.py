import logging
import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditEvent

log = logging.getLogger("app.audit")


def client_ip(request: Request | None) -> str:
    if request is None or request.client is None:
        return ""
    return request.client.host[:64]


def audit(
    db: Session,
    action: str,
    *,
    request: Request | None = None,
    user_id: uuid.UUID | None = None,
    target: str | None = None,
    **details: object,
) -> None:
    """Record a security relevant event. Never pass secrets (passwords, tokens) as details."""
    db.add(AuditEvent(action=action, user_id=user_id, target=target, ip=client_ip(request), details=details))
    log.info("audit action=%s user=%s target=%s", action, user_id, target)
