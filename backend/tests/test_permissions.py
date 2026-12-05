"""Every role x visibility combination for recipe access."""

from datetime import UTC, datetime, timedelta

import pytest

from app.db import SessionLocal
from app.models import ShareLink
from tests.conftest import SAMPLE_RECIPE


@pytest.fixture
def setup(user_client, make_client):
    owner, _ = user_client("owner@example.com")
    viewer, viewer_u = user_client("viewer@example.com")
    editor, editor_u = user_client("editor@example.com")
    other, _ = user_client("other@example.com")
    anon = make_client()
    rec = owner.post("/api/recipes", json=SAMPLE_RECIPE).json()
    rid = rec["id"]
    assert owner.post(f"/api/recipes/{rid}/sharing/users", json={"email": "viewer@example.com"}).status_code == 200
    assert (
        owner.post(
            f"/api/recipes/{rid}/sharing/users", json={"email": "editor@example.com", "permission": "edit"}
        ).status_code
        == 200
    )
    return {"owner": owner, "viewer": viewer, "editor": editor, "other": other, "anon": anon, "rid": rid}


def _can_read(c, rid):
    return c.get(f"/api/recipes/{rid}").status_code == 200


def _can_edit(c, rid):
    return c.put(f"/api/recipes/{rid}", json={**SAMPLE_RECIPE, "title": "Geändert"}).status_code == 200


def _can_manage(c, rid):
    return c.get(f"/api/recipes/{rid}/sharing").status_code == 200


@pytest.mark.parametrize(
    "visibility,expected",
    [
        (
            "private",
            {
                "owner": (True, True, True),
                "viewer": (True, False, False),
                "editor": (True, True, False),
                "other": (False, False, False),
                "anon": (False, False, False),
            },
        ),
        (
            "users",
            {
                "owner": (True, True, True),
                "viewer": (True, False, False),
                "editor": (True, True, False),
                "other": (True, False, False),
                "anon": (False, False, False),
            },
        ),
    ],
)
def test_matrix(setup, visibility, expected):
    rid = setup["rid"]
    assert (
        setup["owner"].put(f"/api/recipes/{rid}/sharing/visibility", json={"visibility": visibility}).status_code == 200
    )
    for who, (read, edit, manage) in expected.items():
        c = setup[who]
        assert _can_read(c, rid) is read, (who, "read")
        assert _can_edit(c, rid) is edit, (who, "edit")
        assert _can_manage(c, rid) is manage, (who, "manage")


def test_only_owner_can_delete(setup):
    rid = setup["rid"]
    assert setup["editor"].delete(f"/api/recipes/{rid}").status_code == 403
    assert setup["other"].delete(f"/api/recipes/{rid}").status_code == 404
    assert setup["owner"].delete(f"/api/recipes/{rid}").status_code == 204


def test_editor_cannot_change_visibility(setup):
    rid = setup["rid"]
    setup["editor"].put(f"/api/recipes/{rid}", json={**SAMPLE_RECIPE, "visibility": "users"})
    assert setup["owner"].get(f"/api/recipes/{rid}").json()["visibility"] == "private"


def test_list_scopes(setup):
    owner, viewer, other = setup["owner"], setup["viewer"], setup["other"]
    assert owner.get("/api/recipes", params={"scope": "mine"}).json()["total"] == 1
    assert viewer.get("/api/recipes", params={"scope": "shared"}).json()["total"] == 1
    assert viewer.get("/api/recipes", params={"scope": "mine"}).json()["total"] == 0
    assert other.get("/api/recipes").json()["total"] == 0
    owner.put(f"/api/recipes/{setup['rid']}/sharing/visibility", json={"visibility": "users"})
    assert other.get("/api/recipes", params={"scope": "users"}).json()["total"] == 1


def test_unshare(setup):
    rid = setup["rid"]
    sharing = setup["owner"].get(f"/api/recipes/{rid}/sharing").json()
    viewer_id = next(s["user"]["id"] for s in sharing["shares"] if s["user"]["email"] == "viewer@example.com")
    setup["owner"].delete(f"/api/recipes/{rid}/sharing/users/{viewer_id}")
    assert not _can_read(setup["viewer"], rid)


def test_share_link_lifecycle(setup):
    owner, anon, rid = setup["owner"], setup["anon"], setup["rid"]
    r = owner.post(f"/api/recipes/{rid}/sharing/links", json={})
    assert r.status_code == 201
    link = r.json()
    token = link["url"].rsplit("/", 1)[1]
    assert len(token) >= 43

    pub = anon.get(f"/api/public/{token}")
    assert pub.status_code == 200
    body = pub.json()
    assert body["title"] == SAMPLE_RECIPE["title"]
    assert "owner" not in body and "email" not in str(body)
    assert pub.headers["x-robots-tag"].startswith("noindex")

    # URL is only revealed once
    assert all(lk["url"] is None for lk in owner.get(f"/api/recipes/{rid}/sharing").json()["links"])

    assert owner.delete(f"/api/recipes/{rid}/sharing/links/{link['id']}").status_code == 204
    assert anon.get(f"/api/public/{token}").status_code == 404


def test_share_link_expiry(setup):
    owner, anon, rid = setup["owner"], setup["anon"], setup["rid"]
    link = owner.post(f"/api/recipes/{rid}/sharing/links", json={"expires_in_days": 1}).json()
    token = link["url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/public/{token}").status_code == 200
    with SessionLocal() as db:
        db.get(ShareLink, link["id"]).expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert anon.get(f"/api/public/{token}").status_code == 404


def test_invalid_tokens(setup):
    anon = setup["anon"]
    assert anon.get("/api/public/short").status_code == 404
    assert anon.get("/api/public/" + "a" * 43).status_code == 404


def test_share_links_managed_by_owner_only(setup):
    rid = setup["rid"]
    assert setup["editor"].post(f"/api/recipes/{rid}/sharing/links", json={}).status_code == 403
    assert setup["other"].post(f"/api/recipes/{rid}/sharing/links", json={}).status_code == 404
