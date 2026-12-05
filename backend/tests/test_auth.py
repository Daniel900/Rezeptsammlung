import re

from app.security.passwords import (
    PasswordPolicyError,
    check_policy,
    hash_password,
    needs_rehash,
    verify_password,
)
from tests.conftest import PASSWORD, Client, create_user, login


def test_password_hashing_argon2id():
    h = hash_password("Ein-langes-Passwort")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "Ein-langes-Passwort")
    assert not verify_password(h, "falsch")
    assert not needs_rehash(h)
    assert hash_password("Ein-langes-Passwort") != h  # salted


def test_password_policy():
    for bad in ("kurz", "password123", "aaaaaaaaaaaa", "qwertzuiop"):
        try:
            check_policy(bad)
            raise AssertionError(bad)
        except PasswordPolicyError:
            pass
    check_policy("Kartoffel-Salat-2026")


def test_login_logout_flow(client):
    create_user("anna@example.com")
    assert client.get("/api/auth/me").status_code == 401
    r = login(client, "anna@example.com")
    assert r.status_code == 200
    assert r.json()["email"] == "anna@example.com"
    assert "password_hash" not in r.json()
    set_cookie = r.headers["set-cookie"]
    assert "HttpOnly" in set_cookie and "SameSite=lax" in set_cookie
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_session_token_not_stored_in_plaintext(client):
    create_user("anna@example.com")
    login(client, "anna@example.com")
    token = client.cookies.get("rs_session")
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import UserSession

    with SessionLocal() as db:
        hashes = list(db.scalars(select(UserSession.token_hash)))
    assert token not in hashes and len(hashes) == 1


def test_wrong_password_and_unknown_user_same_answer(client):
    create_user("anna@example.com")
    r1 = login(client, "anna@example.com", "falsches-passwort")
    r2 = login(client, "niemand@example.com", "falsches-passwort")
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()


def test_login_rate_limit(client):
    create_user("anna@example.com")
    for _ in range(5):
        assert login(client, "anna@example.com", "falsch-falsch").status_code == 401
    # even the correct password is refused while locked
    assert login(client, "anna@example.com").status_code == 429


def test_csrf_required(app):
    create_user("anna@example.com")
    from fastapi.testclient import TestClient

    raw = TestClient(app)
    raw.get("/api/health")
    r = raw.post("/api/auth/login", json={"email": "anna@example.com", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["detail"] == "csrf_failed"
    r = raw.post(
        "/api/auth/login",
        json={"email": "anna@example.com", "password": PASSWORD},
        headers={"X-CSRF-Token": "wrong"},
    )
    assert r.status_code == 403


def test_foreign_origin_rejected(client):
    create_user("anna@example.com")
    r = client.post(
        "/api/auth/login",
        json={"email": "anna@example.com", "password": PASSWORD},
        headers={"Origin": "https://evil.example"},
    )
    assert r.status_code == 403 and r.json()["detail"] == "origin_not_allowed"


def test_form_content_type_rejected(client):
    r = client.post("/api/auth/login", data={"email": "x@example.com", "password": "y"})
    assert r.status_code == 415


def test_security_headers(client):
    r = client.get("/api/health")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["x-frame-options"] == "DENY"


def test_body_size_limit(client):
    r = client.post(
        "/api/auth/login", content=b"{" + b" " * 2_000_000 + b"}", headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 413


def _invite(admin_client, email=None):
    r = admin_client.post("/api/admin/invites", json={"email": email} if email else {})
    assert r.status_code == 201, r.text
    url = r.json()["url"]
    return re.search(r"#(.+)$", url).group(1)


def test_invite_flow(user_client, make_client):
    admin, _ = user_client("admin@example.com", role="admin")
    token = _invite(admin, "neu@example.com")

    c = make_client()
    info = c.get("/api/auth/token-info", params={"token": token, "kind": "invite"})
    assert info.json()["email"] == "neu@example.com"
    r = c.post(
        "/api/auth/accept-invite",
        json={"token": token, "display_name": "Neu", "password": "Gutes-Passwort-2026"},
    )
    assert r.status_code == 201, r.text
    assert c.get("/api/auth/me").json()["email"] == "neu@example.com"

    # token is single use
    c2 = make_client()
    r = c2.post(
        "/api/auth/accept-invite",
        json={"token": token, "display_name": "X", "password": "Gutes-Passwort-2026"},
    )
    assert r.status_code == 400


def test_invite_weak_password_rejected(user_client, make_client):
    admin, _ = user_client("admin@example.com", role="admin")
    token = _invite(admin, "neu@example.com")
    c = make_client()
    r = c.post("/api/auth/accept-invite", json={"token": token, "display_name": "Neu", "password": "123456"})
    assert r.status_code == 400 and r.json()["detail"] == "password_too_short"


def test_admin_endpoints_forbidden_for_users(user_client):
    c, _ = user_client("anna@example.com")
    assert c.get("/api/admin/users").status_code == 403
    assert c.post("/api/admin/invites", json={}).status_code == 403


def test_change_password_revokes_other_sessions(user_client, make_client):
    c1, _ = user_client("anna@example.com")
    c2 = make_client()
    login(c2, "anna@example.com")
    r = c1.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "Neues-Passwort-2026"},
    )
    assert r.status_code == 200
    assert c1.get("/api/auth/me").status_code == 200  # current device stays logged in
    assert c2.get("/api/auth/me").status_code == 401  # other device logged out


def test_reset_link_flow(user_client, make_client):
    admin, _ = user_client("admin@example.com", role="admin")
    _, anna = user_client("anna@example.com")
    r = admin.post(f"/api/admin/users/{anna.id}/reset-link")
    token = r.json()["url"].split("#")[1]
    c = make_client()
    r = c.post("/api/auth/reset-password", json={"token": token, "password": "Brandneues-Passwort-1"})
    assert r.status_code == 200
    c3: Client = make_client()
    assert login(c3, "anna@example.com", "Brandneues-Passwort-1").status_code == 200


def test_deactivated_user_cannot_login(user_client, make_client):
    admin, _ = user_client("admin@example.com", role="admin")
    anna_client, anna = user_client("anna@example.com")
    admin.patch(f"/api/admin/users/{anna.id}", json={"is_active": False})
    assert anna_client.get("/api/auth/me").status_code == 401
    assert login(make_client(), "anna@example.com").status_code == 401
