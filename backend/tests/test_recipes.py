import io

from PIL import Image

from tests.conftest import SAMPLE_RECIPE


def _create(c, **overrides):
    r = c.post("/api/recipes", json={**SAMPLE_RECIPE, **overrides})
    assert r.status_code == 201, r.text
    return r.json()


def test_crud(user_client):
    c, _ = user_client("anna@example.com")
    rec = _create(c)
    assert rec["tags"] == ["kuchen", "backen"]
    assert [i["name"] for i in rec["ingredients"]] == ["Mehl", "Äpfel"]
    assert rec["can_edit"] and rec["can_manage"]

    upd = {**SAMPLE_RECIPE, "title": "Apfelkuchen vom Blech", "steps": [{"text": "Nur ein Schritt"}]}
    r = c.put(f"/api/recipes/{rec['id']}", json=upd)
    assert r.json()["title"] == "Apfelkuchen vom Blech"
    assert len(r.json()["steps"]) == 1

    lst = c.get("/api/recipes", params={"q": "blech"}).json()
    assert lst["total"] == 1
    assert c.get("/api/recipes", params={"tag": "kuchen"}).json()["total"] == 1
    assert c.get("/api/recipes", params={"tag": "suppe"}).json()["total"] == 0
    assert c.get("/api/recipes/tags").json() == ["backen", "kuchen"]

    assert c.delete(f"/api/recipes/{rec['id']}").status_code == 204
    assert c.get(f"/api/recipes/{rec['id']}").status_code == 404


def test_search_like_wildcards_escaped(user_client):
    c, _ = user_client("anna@example.com")
    _create(c, title="Kuchen")
    assert c.get("/api/recipes", params={"q": "%"}).json()["total"] == 0


def test_validation(user_client):
    c, _ = user_client("anna@example.com")
    assert c.post("/api/recipes", json={**SAMPLE_RECIPE, "title": ""}).status_code == 422
    assert c.post("/api/recipes", json={**SAMPLE_RECIPE, "title": "x" * 500}).status_code == 422
    assert c.post("/api/recipes", json={**SAMPLE_RECIPE, "visibility": "public"}).status_code == 422


def test_html_is_stored_as_plain_text(user_client):
    c, _ = user_client("anna@example.com")
    payload = "<img src=x onerror=alert(1)>"
    rec = _create(c, title=payload)
    # stored verbatim; the frontend renders it as text (never as HTML)
    assert c.get(f"/api/recipes/{rec['id']}").json()["title"] == payload
    assert c.get(f"/api/recipes/{rec['id']}").headers["content-type"].startswith("application/json")


def _jpeg_bytes(with_exif: bool = False) -> bytes:
    img = Image.new("RGB", (3000, 2000), (200, 100, 50))
    buf = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "SecretCameraMaker"
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


def test_photo_upload_reencoded(user_client):
    c, _ = user_client("anna@example.com")
    rec = _create(c)
    r = c.put(f"/api/recipes/{rec['id']}/photo", files={"file": ("x.jpg", _jpeg_bytes(True), "image/jpeg")})
    assert r.status_code == 200 and r.json()["has_photo"]
    data = c.get(f"/api/recipes/{rec['id']}/photo").content
    img = Image.open(io.BytesIO(data))
    assert max(img.size) <= 1600
    assert b"SecretCameraMaker" not in data


def test_photo_rejects_non_images(user_client):
    c, _ = user_client("anna@example.com")
    rec = _create(c)
    r = c.put(
        f"/api/recipes/{rec['id']}/photo",
        files={"file": ("x.jpg", b"<html><script>alert(1)</script></html>", "image/jpeg")},
    )
    assert r.status_code == 400
