"""Админка: вход с 2FA, блокировка, сессии, CSRF, роли, доступ по сети, правки каталога и журнал."""
from __future__ import annotations

import base64
import itertools
import time
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.admin import passwords, totp
from app.config import Settings, get_settings
from app.db import AdminSession, AdminUser, aware, utcnow

PASSWORD = "Volga-Venets-2026!"
KEY = "k" * 16 + "0123456789abcdef0123"
_names = itertools.count()
_D1 = date.today() + timedelta(days=7 + (5 - date.today().weekday()) % 7)  # суббота через неделю-две
TRIP = {"budget_rub": 20000, "date_from": _D1.isoformat(), "date_to": (_D1 + timedelta(days=1)).isoformat(), "adults": 2,
        "interests": ["history"]}


def _settings(**kw) -> Settings:
    return Settings(database_url=get_settings().database_url, **kw)


def make_user(app, role="editor"):
    from app.admin.routes import create_user
    name = f"user{next(_names)}-{role}"
    _, secret = create_user(app.state.db, name, role, PASSWORD, app.state.settings.admin_master_key)
    return name, secret


def login(c: TestClient, name: str, secret: str, step_offset: int = 0, password: str = PASSWORD):
    code = totp.code_at(secret, totp.current_step() + step_offset)
    return c.post("/admin-api/v1/login", json={"username": name, "password": password, "code": code})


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


def session_for(app, c, role="editor"):
    name, secret = make_user(app, role)
    r = login(c, name, secret)
    assert r.status_code == 200, r.text
    c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return name, secret


# --------------------------------------------------------------- TOTP ------

def test_totp_rfc6238_vectors():
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(secret, 59 // 30) == "287082"
    assert totp.code_at(secret, 1111111109 // 30) == "081804"
    assert totp.code_at(secret, 2000000000 // 30) == "279037"


def test_totp_window_and_replay():
    s = totp.new_secret()
    now = 1_800_000_000.0
    step = totp.current_step(now)
    assert totp.verify(s, totp.code_at(s, step), 0, now) == step
    assert totp.verify(s, totp.code_at(s, step - 1), 0, now) == step - 1  # часы отстают на шаг
    assert totp.verify(s, totp.code_at(s, step + 2), 0, now) is None
    assert totp.verify(s, totp.code_at(s, step), step, now) is None   # повтор того же кода
    assert totp.verify(s, "12345", 0, now) is None and totp.verify(s, "abcdef", 0, now) is None


def test_password_rules_and_argon2id():
    for weak in ("short", "aaaaaaaaaaaaaaaa", "ivanov-password-1"):
        with pytest.raises(passwords.WeakPassword):
            passwords.check_strength(weak, "ivanov")
    h = passwords.hash_password(PASSWORD)
    assert h.startswith("$argon2id$") and PASSWORD not in h
    assert passwords.verify_password(h, PASSWORD) and not passwords.verify_password(h, PASSWORD + "x")


# -------------------------------------------------------------- вход -------

def test_login_sets_strict_cookie_and_hashes_token(app, c):
    name, secret = make_user(app)
    r = login(c, name, secret)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie
    token = c.cookies.get("gadm")
    assert token and len(token) >= 40
    with app.state.db.session() as s:
        stored = [row.token_hash for row in s.query(AdminSession).all()]
    assert token not in stored and any(len(h) == 64 for h in stored)  # в базе только SHA-256
    me = c.get("/admin-api/v1/me").json()
    assert me["username"] == name and me["csrf_token"] == r.json()["csrf_token"]


def test_login_errors_are_generic(app, c):
    name, secret = make_user(app)
    wrong_pw = login(c, name, secret, password="Wrong-password-123")
    wrong_code = c.post("/admin-api/v1/login", json={"username": name, "password": PASSWORD, "code": "000000"})
    unknown = login(c, "nobody", secret)
    assert wrong_pw.status_code == wrong_code.status_code == unknown.status_code == 401
    assert wrong_pw.json() == wrong_code.json() == unknown.json()
    assert "gadm" not in c.cookies


def test_totp_code_cannot_be_reused(app, c):
    name, secret = make_user(app)
    assert login(c, name, secret).status_code == 200
    assert login(c, name, secret).status_code == 401  # тот же код второй раз


def test_lockout_after_failed_attempts(app, c):
    name, secret = make_user(app)
    for _ in range(5):
        assert login(c, name, secret, password="Wrong-password-123").status_code == 401
    assert login(c, name, secret).status_code == 401  # даже верные данные: учётная запись заблокирована
    admin_c = TestClient(app)
    session_for(app, admin_c, "admin")
    uid = next(u["id"] for u in admin_c.get("/admin-api/v1/users").json() if u["username"] == name)
    assert next(u for u in admin_c.get("/admin-api/v1/users").json() if u["id"] == uid)["locked"]
    assert admin_c.post(f"/admin-api/v1/users/{uid}/unlock").status_code == 200
    assert login(c, name, secret, step_offset=1).status_code == 200


def test_session_idle_and_absolute_timeouts(app, c):
    session_for(app, c)
    assert c.get("/admin-api/v1/me").status_code == 200
    with app.state.db.session.begin() as s:
        for row in s.query(AdminSession).all():
            row.last_seen_at = utcnow() - timedelta(minutes=31)
    assert c.get("/admin-api/v1/me").status_code == 401
    session_for(app, c)
    with app.state.db.session.begin() as s:
        for row in s.query(AdminSession).all():
            row.expires_at = utcnow() - timedelta(seconds=1)
    assert c.get("/admin-api/v1/me").status_code == 401


def test_logout_revokes_session(app, c):
    session_for(app, c)
    token = c.cookies.get("gadm")
    assert c.post("/admin-api/v1/logout").status_code == 204
    c.cookies.set("gadm", token)  # украденная cookie после выхода бесполезна
    assert c.get("/admin-api/v1/me").status_code == 401


def test_password_change_logs_out_other_devices(app, c):
    name, secret = session_for(app, c)
    other = TestClient(app)
    assert login(other, name, secret, step_offset=1).status_code == 200
    new_pw = "Another-Strong-Pass-77"
    r = c.post("/admin-api/v1/me/password", json={"current_password": PASSWORD, "new_password": new_pw})
    assert r.status_code == 204
    assert c.get("/admin-api/v1/me").status_code == 200
    assert other.get("/admin-api/v1/me").status_code == 401


# --------------------------------------------------------------- CSRF ------

def test_csrf_required_for_changes(app, c):
    session_for(app, c)
    csrf = c.headers.pop("X-CSRF-Token")
    ent = c.get("/admin-api/v1/entities/novy-venets").json()
    body = {"data": ent["data"], "version": ent["version"]}
    assert c.put("/admin-api/v1/entities/novy-venets", json=body).status_code == 403
    assert c.put("/admin-api/v1/entities/novy-venets", json=body,
                 headers={"X-CSRF-Token": "x" * 43}).status_code == 403
    assert c.put("/admin-api/v1/entities/novy-venets", json=body,
                 headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"}).status_code == 403
    assert c.put("/admin-api/v1/entities/novy-venets", json=body,
                 headers={"X-CSRF-Token": csrf, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.put("/admin-api/v1/entities/novy-venets", json=body, headers={"X-CSRF-Token": csrf}).status_code == 200


def test_login_rejects_cross_site(app, c):
    name, secret = make_user(app)
    code = totp.code_at(secret, totp.current_step())
    r = c.post("/admin-api/v1/login", json={"username": name, "password": PASSWORD, "code": code},
               headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


# ------------------------------------------------------- роли и сеть -------

def test_editor_cannot_manage_users_or_archive(app, c):
    session_for(app, c, "editor")
    assert c.get("/admin-api/v1/users").status_code == 403
    ent = c.get("/admin-api/v1/entities/novy-venets").json()
    r = c.post("/admin-api/v1/entities/novy-venets/active", json={"active": False, "version": ent["version"]})
    assert r.status_code == 403
    assert c.get("/admin-api/v1/entities").status_code == 200


def test_unauthenticated_gets_401(c):
    for path in ("/admin-api/v1/me", "/admin-api/v1/entities", "/admin-api/v1/audit", "/admin-api/v1/users"):
        assert c.get(path).status_code == 401


def test_ip_allowlist():
    from app.main import create_app
    app = create_app(_settings(admin_allowed_networks=["10.8.0.0/24"]))
    outside = TestClient(app, client=("203.0.113.5", 5000))
    inside = TestClient(app, client=("10.8.0.7", 5000))
    assert outside.get("/admin-api/v1/me").status_code == 404  # снаружи админки «не существует»
    assert outside.post("/admin-api/v1/login", json={}).status_code == 404
    assert inside.get("/admin-api/v1/me").status_code == 401


def test_admin_disabled_in_prod_without_networks():
    from app.main import create_app
    app = create_app(_settings(env="prod"))
    c = TestClient(app, base_url="https://testserver", client=("127.0.0.1", 5000))
    assert c.get("/admin-api/v1/me").status_code == 404
    assert c.get("/admin").status_code == 404
    assert c.get("/admin.html").status_code == 404


def test_prod_cookie_is_host_prefixed_and_secure():
    from app.main import create_app
    app = create_app(_settings(env="prod", admin_allowed_networks=["127.0.0.1/32"], admin_secret_key=KEY))
    c = TestClient(app, base_url="https://testserver", client=("127.0.0.1", 5000))
    name, secret = make_user(app)
    r = login(c, name, secret)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-gadm=") and "Secure" in cookie and "Domain" not in cookie
    assert c.get("/admin-api/v1/me").status_code == 200


def test_cannot_remove_last_admin_or_self(app, c):
    session_for(app, c, "admin")
    me = next(u for u in c.get("/admin-api/v1/users").json() if u["username"] == c.get("/admin-api/v1/me").json()["username"])
    assert c.patch(f"/admin-api/v1/users/{me['id']}", json={"active": False}).status_code == 409
    assert c.patch(f"/admin-api/v1/users/{me['id']}", json={"role": "editor"}).status_code == 409


def test_new_user_gets_totp_once(app, c):
    session_for(app, c, "admin")
    r = c.post("/admin-api/v1/users", json={"username": f"newbie{next(_names)}", "role": "editor",
                                            "password": PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert body["otpauth_uri"].startswith("otpauth://totp/") and len(body["totp_secret"]) == 32
    listed = c.get("/admin-api/v1/users").json()
    assert all("totp" not in str(u) and "password" not in str(u) for u in listed)
    weak = c.post("/admin-api/v1/users", json={"username": "weakling", "role": "editor", "password": "123"})
    assert weak.status_code == 422


def test_role_change_takes_effect_immediately(app, c):
    session_for(app, c, "admin")
    name, secret = make_user(app, "admin")
    other = TestClient(app)
    assert login(other, name, secret).status_code == 200
    uid = next(u["id"] for u in c.get("/admin-api/v1/users").json() if u["username"] == name)
    assert c.patch(f"/admin-api/v1/users/{uid}", json={"role": "editor"}).status_code == 200
    assert other.get("/admin-api/v1/me").status_code == 401  # сессии пользователя закрыты


# ------------------------------------------------------------ каталог ------

def _place(**over):
    base = {
        "id": "test-museum", "title": "Тестовый музей", "zone": "center", "category": "museum",
        "interests": ["history"], "address": "ул. Тестовая, 1", "lat": 54.31, "lon": 48.40,
        "hours": [{"weekday": d, "open": "10:00", "close": "18:00"} for d in range(7)],
        "price": {"adult_rub": 100, "verified": True, "checked_at": "2026-10-14"},
        "duration_min": 60, "description": "Описание", "demo": False,
    }
    return {**base, **over}


def test_invalid_entity_rejected_without_echo(app, c):
    session_for(app, c)
    secret_value = "<script>alert(1)</script>"
    r = c.post("/admin-api/v1/entities", json={"kind": "place", "data": _place(lat=99, zone=secret_value)})
    assert r.status_code == 422
    assert secret_value not in r.text
    locs = [e["loc"] for e in r.json()["detail"]["errors"]]
    assert ["lat"] in locs and ["zone"] in locs


def test_entity_lifecycle_reaches_planner_and_audit(app, c):
    session_for(app, c, "admin")
    pid = f"test-museum-{next(_names)}"
    r = c.post("/admin-api/v1/entities", json={"kind": "place", "data": _place(id=pid)})
    assert r.status_code == 201, r.text
    ent = r.json()
    assert c.post("/admin-api/v1/entities", json={"kind": "place", "data": _place(id=pid)}).status_code == 409
    # Сразу виден в публичном API
    assert c.get(f"/api/v1/places/{pid}").json()["title"] == "Тестовый музей"

    # Правка с устаревшей версией отклоняется
    new = {**ent["data"], "title": "Переименованный музей"}
    r = c.put(f"/admin-api/v1/entities/{pid}", json={"data": new, "version": ent["version"]})
    assert r.status_code == 200 and r.json()["version"] == ent["version"] + 1
    stale = c.put(f"/admin-api/v1/entities/{pid}", json={"data": {**new, "title": "Ещё"}, "version": ent["version"]})
    assert stale.status_code == 409
    assert c.put(f"/admin-api/v1/entities/{pid}", json={"data": {**new, "id": "other-id"}, "version": 2}).status_code == 422
    assert c.get(f"/api/v1/places/{pid}").json()["title"] == "Переименованный музей"

    # Архив: в новые планы не попадает, но по id доступен (старые ссылки работают)
    cur = c.get(f"/admin-api/v1/entities/{pid}").json()
    assert c.post(f"/admin-api/v1/entities/{pid}/active", json={"active": False, "version": cur["version"]}).status_code == 200
    assert pid not in {p.id for p in app.state.catalog.get().places}
    assert c.get(f"/api/v1/places/{pid}").status_code == 200
    archived = c.get("/admin-api/v1/entities", params={"status": "archived"}).json()
    assert pid in {e["id"] for e in archived}

    log = c.get("/admin-api/v1/audit", params={"entity_id": pid}).json()
    assert [x["action"] for x in log] == ["archive", "update", "create"]
    upd = c.get(f"/admin-api/v1/audit/{log[1]['id']}").json()
    assert upd["changed"] == ["title"] and upd["before"]["title"] == "Тестовый музей"
    assert upd["ip_masked"] in ("unknown", "testclient") or upd["ip_masked"].endswith(".0")


def test_archived_place_never_planned(app, c):
    session_for(app, c, "admin")
    plans = c.post("/api/v1/plans", json=TRIP).json()["result"]["plans"]
    used = {it["entity_id"] for p in plans for d in p["days"] for it in d["items"] if it["type"] == "place"}
    victim = sorted(used)[0]
    cur = c.get(f"/admin-api/v1/entities/{victim}").json()
    c.post(f"/admin-api/v1/entities/{victim}/active", json={"active": False, "version": cur["version"]})
    try:
        plans = c.post("/api/v1/plans", json=TRIP).json()["result"]["plans"]
        used2 = {it["entity_id"] for p in plans for d in p["days"] for it in d["items"]}
        assert victim not in used2
    finally:
        cur = c.get(f"/admin-api/v1/entities/{victim}").json()
        c.post(f"/admin-api/v1/entities/{victim}/active", json={"active": True, "version": cur["version"]})


def test_editor_audit_hides_logins(app, c):
    session_for(app, c, "editor")
    actions = {x["action"] for x in c.get("/admin-api/v1/audit", params={"limit": 200}).json()}
    assert "login" not in actions and "user_create" not in actions


def test_filtered_login_history_is_admin_only(app, c):
    name, secret = make_user(app)
    assert login(c, name, secret, password="incorrect").status_code == 401
    session_for(app, c, "admin")
    filters = {"username": name, "action": "login_failed"}
    url = "/admin-api/v1/audit"
    entries = c.get(url, params=filters).json()
    assert [(r["username"], r["action"]) for r in entries] == [(name, "login_failed")]
    detail_url = f"{url}/{entries[0]['id']}"
    details = c.get(detail_url).json()
    assert details["before"] is None and details["after"] is None
    session_for(app, c, "editor")
    assert c.get(url, params=filters).json() == []
    assert c.get(detail_url).status_code == 404


def test_visitor_totals_and_permissions(app, c):
    url = "/admin-api/v1/visitors"
    assert c.get(url).status_code == 401
    session_for(app, c, "editor")
    assert c.get(url).status_code == 403
    session_for(app, c, "admin")
    before = c.get(url).json()
    assert c.post("/api/v1/visit", headers={"X-Guide-Visit": "1"}).status_code == 204
    assert c.post("/api/v1/plans", json=TRIP).status_code == 200
    after = c.get(url).json()
    for key in ("visits", "calculations"):
        assert sum(r[key] for r in after) == sum(r[key] for r in before) + 1


def test_filters_and_meta(app, c):
    session_for(app, c)
    hotels = c.get("/admin-api/v1/entities", params={"kind": "hotel"}).json()
    assert hotels and all(h["kind"] == "hotel" for h in hotels)
    unverified = c.get("/admin-api/v1/entities", params={"unverified": True}).json()
    assert all(e["demo"] or e["needs_check"] for e in unverified)
    found = c.get("/admin-api/v1/entities", params={"q": "венец"}).json()
    assert any(e["id"] == "novy-venets" for e in found)
    meta = c.get("/admin-api/v1/meta").json()
    assert {"center", "zasviyazhye", "zavolzhye"} == {z["value"] for z in meta["zones"]}
    assert "координаты" in meta["needs_check"]


def test_admin_body_limit_is_separate(app, c):
    session_for(app, c)
    big = _place(description="я" * 3000)  # ~6 КБ: больше нельзя только в публичном API
    r = c.post("/admin-api/v1/entities", json={"kind": "place", "data": {**big, "id": f"big-{next(_names)}"}})
    assert r.status_code == 201
    huge = "x" * 300_000
    assert c.post("/admin-api/v1/entities", content=huge,
                  headers={"Content-Type": "application/json"}).status_code == 413


# ------------------------------------------------------------- миграции ---

def test_migrations_match_models(app):
    from alembic.migration import MigrationContext
    from alembic.autogenerate import compare_metadata

    from app.db import Base
    with app.state.db.engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_import_keeps_manual_edits(app, c):
    from app.cli import import_catalog
    session_for(app, c)
    target = c.get("/admin-api/v1/entities/novy-venets").json()
    edited = {**target["data"], "tip": "Правка сотрудника"}
    r = c.put("/admin-api/v1/entities/novy-venets", json={"data": edited, "version": target["version"]})
    assert r.status_code == 200
    import_catalog(app.state.db, update_existing=True)
    assert c.get("/admin-api/v1/entities/novy-venets").json()["data"]["tip"] == "Правка сотрудника"


def test_admin_page_served_only_inside_network(tmp_path):
    from app.main import create_app
    (tmp_path / "index.html").write_text("<html>public</html>")
    (tmp_path / "admin.html").write_text("<html>admin</html>")
    app = create_app(_settings(frontend_dist=str(tmp_path), admin_allowed_networks=["10.8.0.0/24"]))
    inside = TestClient(app, client=("10.8.0.7", 5000))
    outside = TestClient(app, client=("203.0.113.5", 5000))
    r = inside.get("/admin")
    assert r.status_code == 200 and "admin" in r.text and r.headers["x-robots-tag"].startswith("noindex")
    assert outside.get("/admin").status_code == 404
    assert inside.get("/admin.html").status_code == 404  # прямой путь к файлу закрыт
    assert outside.get("/").text == "<html>public</html>"


# -------------------------------------------- шифрование ключей 2FA, QR -----

def test_secretbox_roundtrip_and_binding():
    from app.admin import secretbox
    enc = secretbox.encrypt("JBSWY3DPEHPK3PXP", "anna", KEY)
    assert enc.startswith("v1:") and "JBSWY3DPEHPK3PXP" not in enc
    assert enc != secretbox.encrypt("JBSWY3DPEHPK3PXP", "anna", KEY)  # случайный nonce
    assert secretbox.decrypt(enc, "anna", KEY) == "JBSWY3DPEHPK3PXP"
    with pytest.raises(Exception):
        secretbox.decrypt(enc, "oleg", KEY)          # чужому сотруднику не подставить
    with pytest.raises(Exception):
        secretbox.decrypt(enc, "anna", KEY[::-1])    # другой ключ
    with pytest.raises(secretbox.SecretKeyError):
        secretbox.decrypt(enc, "anna", None)
    with pytest.raises(secretbox.SecretKeyError):
        secretbox.encrypt("x", "anna", "short")


def test_secrets_encrypted_at_rest_and_login_works():
    from app.main import create_app
    app = create_app(_settings(admin_secret_key=KEY))
    c = TestClient(app)
    name, secret = make_user(app)
    with app.state.db.session() as s:
        stored = s.query(AdminUser).filter_by(username=name).one().totp_secret
    assert stored.startswith("v1:") and secret not in stored
    assert login(c, name, secret).status_code == 200


def test_plain_secrets_get_encrypted_on_start():
    from app.main import create_app
    plain_app = create_app(_settings())
    name, secret = make_user(plain_app)  # без ключа: секрет хранится открыто
    with plain_app.state.db.session() as s:
        assert s.query(AdminUser).filter_by(username=name).one().totp_secret == secret
    app = create_app(_settings(admin_secret_key=KEY))  # перезапуск уже с ключом
    with app.state.db.session() as s:
        assert s.query(AdminUser).filter_by(username=name).one().totp_secret.startswith("v1:")
    assert login(TestClient(app), name, secret).status_code == 200


def test_wrong_key_blocks_login():
    from app.main import create_app
    app = create_app(_settings(admin_secret_key=KEY))
    name, secret = make_user(app)
    other = create_app(_settings(admin_secret_key=KEY[::-1]))
    assert login(TestClient(other), name, secret).status_code == 401


def test_prod_admin_requires_secret_key():
    from app.admin.auth import admin_available
    assert not admin_available(_settings(env="prod", admin_allowed_networks=["10.0.0.0/8"]))
    assert admin_available(_settings(env="prod", admin_allowed_networks=["10.0.0.0/8"], admin_secret_key=KEY))


def test_new_user_gets_qr(app, c):
    session_for(app, c, "admin")
    r = c.post("/admin-api/v1/users", json={"username": f"qr{next(_names)}", "role": "editor", "password": PASSWORD})
    qr = r.json()["qr_svg"]
    assert qr.startswith("data:image/svg+xml") and "<script" not in qr
