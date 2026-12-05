import io
import json

import httpx
import pytest
from PIL import Image
from pydantic import SecretStr

from app.config import get_settings
from app.importer.merge import MISSING_START_NOTE, merge_pages
from app.importer.pipeline import process_job
from app.importer.provider import (
    OpenAICompatibleProvider,
    ProviderError,
    parse_page_json,
    set_provider_override,
)
from app.importer.schema import PageResult


def _pdf(pages: int) -> bytes:
    imgs = [Image.new("RGB", (600, 800), (255, 255, 255 - i * 10)) for i in range(pages)]
    buf = io.BytesIO()
    imgs[0].save(buf, format="PDF", save_all=True, append_images=imgs[1:])
    return buf.getvalue()


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), (240, 240, 240)).save(buf, format="PNG")
    return buf.getvalue()


def R(title="", ings=(), steps=(), cont_prev=False, cont_next=False, **kw):  # noqa: N802
    return {
        "title": title,
        "ingredients": [{"name": n} for n in ings],
        "steps": [{"text": s} for s in steps],
        "continues_previous": cont_prev,
        "continues_on_next_page": cont_next,
        **kw,
    }


class FakeProvider:
    """Page 1: recipe A starts; page 2: A continues + recipe B; page 3: C and D; page 4 fails once."""

    def __init__(self):
        self.calls = []
        self.fail_page_4 = True

    def extract_page(self, image_jpeg, *, page_no, pages_total, previous, text_hint):
        self.calls.append((page_no, previous["title"] if previous else None))
        pages = {
            1: [R("Apfelkuchen", ["Mehl", "Zucker"], ["Teig kneten"], cont_next=True)],
            2: [
                R("", ["Äpfel"], ["Äpfel schneiden", "Backen"], cont_prev=True),
                R("Pfannkuchen", ["Milch", "Eier"], ["Verrühren", "Braten"]),
            ],
            3: [R("Suppe", ["Wasser"], ["Kochen"]), R("Salat", ["Gurke"], ["Schneiden"])],
            4: [R("Brot", ["Mehl", "Hefe"], ["Kneten", "Backen"])],
        }
        if page_no == 4 and self.fail_page_4:
            raise ProviderError("ai_timeout")
        return PageResult.model_validate({"recipes": pages[page_no]}).cleaned()


def test_merge_pages_unit():
    p1 = PageResult.model_validate({"recipes": [R("A", ["x"], ["s1"], cont_next=True)]})
    p2 = PageResult.model_validate({"recipes": [R("", ["x", "y"], ["s2"], cont_prev=True), R("B", ["z"], ["t"])]})
    p3 = PageResult.model_validate({"recipes": [R("", ["q"], ["u"], cont_prev=True)]})
    items = merge_pages([(1, p1), (2, p2), (3, None), (4, p3)])
    assert [i.recipe.title for i in items] == ["A", "B", ""]
    a = items[0]
    assert a.source_pages == [1, 2]
    assert [i.name for i in a.recipe.ingredients] == ["x", "y"]  # duplicate "x" removed
    assert [s.text for s in a.recipe.steps] == ["s1", "s2"]
    # after a failed page the continuation cannot be merged and is flagged
    assert MISSING_START_NOTE in items[2].recipe.uncertain


def test_bulk_import_multi_recipe_pdf(user_client):
    c, _ = user_client("anna@example.com")
    fake = FakeProvider()
    set_provider_override(fake)

    r = c.post("/api/imports", files=[("files", ("kochbuch.pdf", _pdf(4), "application/pdf"))])
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["pages_total"] == 4 and job["status"] == "queued"

    process_job(job["id"])
    job = c.get(f"/api/imports/{job['id']}").json()
    assert job["status"] == "done"
    assert job["pages_done"] == 4
    assert [p["status"] for p in job["pages"]] == ["done", "done", "done", "failed"]
    titles = [i["recipe"]["title"] for i in job["items"]]
    assert titles == ["Apfelkuchen", "Pfannkuchen", "Suppe", "Salat"]
    apfel = job["items"][0]
    assert apfel["source_pages"] == [1, 2]
    assert [i["name"] for i in apfel["recipe"]["ingredients"]] == ["Mehl", "Zucker", "Äpfel"]
    # previous-page context passed to the model
    assert fake.calls[1] == (2, "Apfelkuchen")

    # retry the failed page -> partial results are kept and the new recipe is added
    fake.fail_page_4 = False
    r = c.post(f"/api/imports/{job['id']}/pages/4/retry")
    assert r.status_code == 200
    process_job(job["id"])
    job = c.get(f"/api/imports/{job['id']}").json()
    assert [i["recipe"]["title"] for i in job["items"]] == ["Apfelkuchen", "Pfannkuchen", "Suppe", "Salat", "Brot"]
    assert [call[0] for call in fake.calls] == [1, 2, 3, 4, 4]  # done pages are not re-sent

    # discard one, bulk-save the rest with common tags
    salat = next(i for i in job["items"] if i["recipe"]["title"] == "Salat")
    c.post(f"/api/imports/{job['id']}/items/{salat['id']}/discard")
    to_save = [i for i in job["items"] if i["id"] != salat["id"]]
    payload = {
        "items": [
            {"item_id": i["id"], "recipe": {k: v for k, v in i["recipe"].items() if k != "uncertain"}} for i in to_save
        ],
        "extra_tags": ["Omas Kochbuch"],
        "visibility": "users",
    }
    r = c.post(f"/api/imports/{job['id']}/save", json=payload)
    assert r.status_code == 200, r.text
    assert len(r.json()["recipe_ids"]) == 4
    lst = c.get("/api/recipes", params={"tag": "omas kochbuch"}).json()
    assert lst["total"] == 4
    # cannot save twice
    assert c.post(f"/api/imports/{job['id']}/save", json=payload).status_code == 409
    # original uploads are deleted once everything is decided
    assert not (get_settings().upload_dir / job["id"]).exists()


def test_duplicate_detection(user_client):
    c, _ = user_client("anna@example.com")
    c.post("/api/recipes", json={"title": "Beispielrezept (Seite 1)", "ingredients": [], "steps": []})
    job = c.post("/api/imports", files=[("files", ("a.png", _png(), "image/png"))]).json()
    process_job(job["id"])  # mock provider
    job = c.get(f"/api/imports/{job['id']}").json()
    assert job["items"][0]["possible_duplicate_of"]


def test_merge_items_endpoint(user_client):
    c, _ = user_client("anna@example.com")
    job = c.post(
        "/api/imports", files=[("files", ("a.png", _png(), "image/png")), ("files", ("b.png", _png(), "image/png"))]
    ).json()
    process_job(job["id"])
    job = c.get(f"/api/imports/{job['id']}").json()
    a, b = job["items"]
    r = c.post(f"/api/imports/{job['id']}/merge", params={"first": a["id"], "second": b["id"]})
    merged = r.json()["items"]
    assert len(merged) == 1 and merged[0]["source_pages"] == [1, 2]


def test_import_access_is_private(user_client):
    c, _ = user_client("anna@example.com")
    other, _ = user_client("bob@example.com")
    job = c.post("/api/imports", files=[("files", ("a.png", _png(), "image/png"))]).json()
    assert other.get(f"/api/imports/{job['id']}").status_code == 404
    assert other.delete(f"/api/imports/{job['id']}").status_code == 404


def test_upload_rejects_fake_files(user_client):
    c, _ = user_client("anna@example.com")
    r = c.post("/api/imports", files=[("files", ("evil.pdf", b"#!/bin/sh\nrm -rf /", "application/pdf"))])
    assert r.status_code == 400 and r.json()["detail"] == "unsupported_file_type"
    r = c.post("/api/imports", files=[("files", ("x.pdf", b"%PDF-1.4 garbage", "application/pdf"))])
    assert r.status_code == 400


def test_daily_quota(user_client, monkeypatch):
    c, _ = user_client("anna@example.com")
    monkeypatch.setattr(get_settings(), "ai_daily_page_limit", 3)
    assert c.post("/api/imports", files=[("files", ("a.pdf", _pdf(2), "application/pdf"))]).status_code == 201
    r = c.post("/api/imports", files=[("files", ("b.pdf", _pdf(2), "application/pdf"))])
    assert r.status_code == 429 and r.json()["detail"] == "daily_limit_reached"


def test_max_pages(user_client, monkeypatch):
    c, _ = user_client("anna@example.com")
    monkeypatch.setattr(get_settings(), "import_max_pages", 3)
    r = c.post("/api/imports", files=[("files", ("a.pdf", _pdf(5), "application/pdf"))])
    assert r.status_code == 400 and r.json()["detail"] == "too_many_pages"


# ---------- Parsing / provider ----------
def test_parse_page_json_variants():
    assert parse_page_json('```json\n{"recipes": [{"title": "A", "steps": ["x"]}]}\n```').recipes[0].title == "A"
    assert parse_page_json('Sure! {"title": "B", "ingredients": ["Salz"]}').recipes[0].ingredients[0].name == "Salz"
    assert parse_page_json('[{"title": "C"}]').recipes[0].title == "C"
    assert parse_page_json('{"recipes": []}').recipes == []
    r = parse_page_json(
        '{"recipes":[{"title":"D","ingredients":[{"quantity":2.5,"unit":"g","name":"Hefe"}],"prep_time_minutes":"20 min"}]}'
    )
    assert r.recipes[0].ingredients[0].quantity == "2.5"
    assert r.recipes[0].prep_time_minutes == 20
    with pytest.raises(ValueError):
        parse_page_json("no json here")


def _provider(handler):
    s = get_settings().model_copy(update={"ai_api_key": SecretStr("sk-test"), "ai_model": "test/model"})
    return OpenAICompatibleProvider(s, client=httpx.Client(transport=httpx.MockTransport(handler)))


def _answer(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_provider_repairs_invalid_json():
    calls = []

    def handler(request: httpx.Request):
        body = json.loads(request.content)
        calls.append(body)
        assert request.headers["authorization"] == "Bearer sk-test"
        if len(calls) == 1:
            return _answer('{"recipes": [ {"title": "Kuchen", ')  # truncated
        return _answer('{"recipes": [{"title": "Kuchen", "steps": ["Backen"]}]}')

    result = _provider(handler).extract_page(b"jpeg", page_no=1, pages_total=1, previous=None, text_hint="")
    assert result.recipes[0].title == "Kuchen"
    assert len(calls) == 2
    assert calls[0]["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert calls[1]["messages"][-1]["role"] == "user"


def test_provider_falls_back_without_json_mode():
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if "response_format" in body:
            return httpx.Response(400, json={"error": "response_format not supported"})
        return _answer('{"recipes": []}')

    assert _provider(handler).extract_page(b"x", page_no=1, pages_total=1, previous=None, text_hint="").recipes == []
    assert "response_format" not in calls[-1]


def test_provider_errors_are_sanitised():
    p = _provider(lambda r: httpx.Response(401, json={"error": "bad key sk-test"}))
    with pytest.raises(ProviderError) as e:
        p.extract_page(b"x", page_no=1, pages_total=1, previous=None, text_hint="")
    assert str(e.value) == "ai_auth_failed"
