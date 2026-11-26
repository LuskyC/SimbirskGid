"""Фото каталога: проверка адресов, загрузка через админку (очистка EXIF), выдача и перенос из JSON."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from app.models import Photo
from tests.test_admin import PASSWORD, _settings, login


def session_for(app, c, role="editor"):
    """Свой пользователь с уникальным логином: счётчик из test_admin здесь начинался бы заново."""
    import uuid

    from app.admin.routes import create_user
    name = f"ph{uuid.uuid4().hex[:10]}"
    _, secret = create_user(app.state.db, name, role, PASSWORD, app.state.settings.admin_master_key)
    r = login(c, name, secret)
    assert r.status_code == 200, r.text
    c.headers["X-CSRF-Token"] = r.json()["csrf_token"]


@pytest.fixture()
def app():
    from app.main import create_app
    from app.security import limiter
    limiter.reset()
    return create_app(_settings())


@pytest.fixture()
def c(app):
    with TestClient(app) as client:
        yield client


def _jpeg(w=2400, h=1600, exif=True) -> bytes:
    img = Image.new("RGB", (w, h), (12, 90, 160))
    buf = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SecretCamera"          # Make
        ex[0x8825] = {2: (54.0, 19.0, 0.0)}  # GPS
        img.save(buf, "JPEG", exif=ex)
    else:
        img.save(buf, "JPEG")
    return buf.getvalue()


@pytest.mark.parametrize("url", [
    "https://evil.example/x.jpg", "//evil.example/x.jpg", "/photos/../db.sqlite", "/photos/x.svg",
    "/media/abc.jpg", "javascript:alert(1)", "/photos/Venets.JPG",
])
def test_photo_url_only_local(url):
    with pytest.raises(ValidationError):
        Photo(url=url, author="A", license="CC BY 4.0")


def test_photo_source_must_be_https():
    with pytest.raises(ValidationError):
        Photo(url="/photos/venets.jpg", author="A", license="CC BY 4.0", source="javascript:alert(1)")
    assert Photo(url="/media/" + "a" * 32 + ".jpg", author="A", license="CC BY 4.0").url


def test_upload_requires_login(c):
    r = c.post("/admin-api/v1/photos", content=_jpeg(), headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 401


def test_upload_strips_metadata_and_resizes(app, c):
    session_for(app, c)
    r = c.post("/admin-api/v1/photos", content=_jpeg(), headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["url"].startswith("/media/") and out["width"] == 1600 and out["height"] == 1067
    got = c.get(out["url"])
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
    assert "immutable" in got.headers["cache-control"]
    img = Image.open(io.BytesIO(got.content))
    assert not img.getexif() and b"SecretCamera" not in got.content
    # Повторная загрузка того же файла не создаёт дубликат
    assert c.post("/admin-api/v1/photos", content=_jpeg(), headers={"Content-Type": "image/jpeg"}).json()["url"] == out["url"]
    audit = c.get("/admin-api/v1/audit").json()
    assert any(a["action"] == "photo_upload" for a in audit)


@pytest.mark.parametrize("body,ctype", [
    (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "image/svg+xml"),
    (b"<html>not an image</html>", "image/jpeg"),
    (b"GIF89a....", "image/gif"),
    (b"", "image/png"),
])
def test_upload_rejects_non_photos(app, c, body, ctype):
    session_for(app, c)
    r = c.post("/admin-api/v1/photos", content=body, headers={"Content-Type": ctype})
    assert r.status_code == 400
    assert "<" not in r.json()["detail"]


def test_upload_rejects_tiny_and_oversized(app, c):
    session_for(app, c)
    assert c.post("/admin-api/v1/photos", content=_jpeg(100, 80, exif=False),
                  headers={"Content-Type": "image/jpeg"}).status_code == 400
    big = b"\xff" * (9 * 1024 * 1024)
    assert c.post("/admin-api/v1/photos", content=big, headers={"Content-Type": "image/jpeg"}).status_code == 413


def test_media_unknown_and_bad_ids(c):
    assert c.get("/media/" + "0" * 32 + ".jpg").status_code == 404
    assert c.get("/media/abc.jpg").status_code in (404, 422)
    r = c.get("/media/%2e%2e%2f%2e%2e%2fetc%2fpasswd.jpg")
    assert r.status_code in (404, 422) and "root:" not in r.text


def test_fill_photos_only_for_records_without_photos(app):
    from app.db import CatalogEntity
    svc = app.state.catalog
    with app.state.db.session.begin() as s:
        row = s.get(CatalogEntity, "lenin-memorial")
        mine = {"url": "/media/" + "b" * 32 + ".jpg", "author": "Сотрудник", "license": "собственное фото"}
        row.data = {**row.data, "photos": [mine]}
        row2 = s.get(CatalogEntity, "aviation-museum")
        row2.data = {**row2.data, "photos": []}
    svc.fill_photos()
    with app.state.db.session() as s:
        assert s.get(CatalogEntity, "lenin-memorial").data["photos"] == [mine]   # правка сотрудника цела
        assert s.get(CatalogEntity, "aviation-museum").data["photos"]            # пустое заполнено из JSON
