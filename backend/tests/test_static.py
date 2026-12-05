"""Serving of the built single-page app."""

import pytest

from app.config import get_settings
from app.main import create_app
from tests.conftest import Client


@pytest.fixture
def spa_client(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>SPA</title>")
    (tmp_path / "assets" / "app.js").write_text("console.log('app')")
    (tmp_path.parent / "secret.txt").write_text("top secret")
    monkeypatch.setattr(get_settings(), "static_dir", tmp_path)
    with Client(create_app(start_worker=False)) as c:
        yield c


def test_asset_served_with_cache_header(spa_client):
    r = spa_client.get("/assets/app.js")
    assert r.status_code == 200
    assert r.text == "console.log('app')"
    assert "immutable" in r.headers["cache-control"]


def test_unknown_routes_get_index(spa_client):
    r = spa_client.get("/recipes/123")
    assert r.status_code == 200 and "<title>SPA</title>" in r.text
    assert r.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "path", ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/..%2fsecret.txt"]
)
def test_path_traversal_returns_index(spa_client, path):
    r = spa_client.get(path)
    assert "top secret" not in r.text


def test_share_page_not_indexed(spa_client):
    r = spa_client.get("/s/sometoken")
    assert r.headers["x-robots-tag"].startswith("noindex")
