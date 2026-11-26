"""API админки: /admin-api/v1.

Все ответы без кеширования (общий заголовок Cache-Control: no-store). Любое изменение каталога
проходит полную проверку моделью, пишется в журнал (до/после) и сразу попадает в планировщик.
"""
from __future__ import annotations

import logging
import typing
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, update

from app.admin import passwords, secretbox, totp
from app.admin.auth import (Principal, SessionManager, app_settings, check_login_origin, cookie_name,
                            current_user, get_sessions, require_admin, require_network)
from app.catalog import MODELS, CatalogService, validate_entity
from app.config import get_settings
from app.db import AdminUser, AuditLog, CatalogEntity, Database, VisitorDay, aware, utcnow
from app.models import ZONE_TITLES, Hotel, MealType, PlaceBase, PlaceCategory, Interest, Restaurant
from app.media import PhotoError, save_photo
from app.security import limiter, mask_ip

log = logging.getLogger("guide.admin")

router = APIRouter(prefix="/admin-api/v1", dependencies=[Depends(require_network)])

EntityId = Annotated[str, Path(pattern=r"^[a-z0-9-]{2,64}$")]
Username = Annotated[str, Field(pattern=r"^[a-z0-9._-]{3,32}$")]
Kind = Literal["place", "hotel", "restaurant"]
CATALOG_ACTIONS = ("create", "update", "archive", "restore", "import", "photo_upload")
GENERIC_LOGIN_ERROR = ("Неверный логин, пароль или код. После нескольких ошибок вход временно блокируется: "
                       "подождите или обратитесь к администратору.")


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_catalog_service(request: Request) -> CatalogService:
    return request.app.state.catalog


def _ip(request: Request) -> str:
    return mask_ip(request.client.host if request.client else None)


def _audit(s, user: str, action: str, request: Request, entity_id: str | None = None,
           before: dict | None = None, after: dict | None = None) -> None:
    s.add(AuditLog(username=user, action=action, entity_id=entity_id, before=before, after=after,
                   ip_masked=_ip(request)))
    log.info("admin %s %s %s %s", user, action, entity_id or "-", _ip(request))


_RU_MESSAGES = {
    "missing": "обязательное поле",
    "extra_forbidden": "лишнее поле",
    "less_than_equal": "должно быть не больше {le}",
    "greater_than_equal": "должно быть не меньше {ge}",
    "greater_than": "должно быть больше {gt}",
    "less_than": "должно быть меньше {lt}",
    "string_too_long": "не длиннее {max_length} символов",
    "string_too_short": "не короче {min_length} символов",
    "string_pattern_mismatch": "недопустимые символы (нужны латиница в нижнем регистре, цифры и дефис)",
    "literal_error": "недопустимое значение",
    "enum": "недопустимое значение",
    "int_parsing": "нужно целое число",
    "int_from_float": "нужно целое число",
    "float_parsing": "нужно число",
    "bool_parsing": "нужно да или нет",
    "date_from_datetime_parsing": "нужна дата",
    "date_parsing": "нужна дата",
    "time_parsing": "нужно время ЧЧ:ММ",
    "url_parsing": "нужна ссылка http(s)://",
    "url_scheme": "нужна ссылка http(s)://",
    "list_type": "нужен список",
    "string_type": "нужен текст",
    "too_long": "слишком много элементов",
}


def _ru(e: dict) -> str:
    template = _RU_MESSAGES.get(str(e.get("type", "")))
    if template is None:
        msg = str(e.get("msg", ""))
        return msg.removeprefix("Value error, ")[:200]
    try:
        return template.format(**(e.get("ctx") or {}))
    except (KeyError, IndexError):
        return template


def _validation_error(exc: ValidationError) -> HTTPException:
    # Место и причина ошибки без самих значений
    errors = [{"loc": [str(x) for x in e.get("loc", [])], "msg": _ru(e)} for e in exc.errors()][:30]
    return HTTPException(422, {"message": "Запись не прошла проверку", "errors": errors})


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------- вход --

class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(pattern=r"^\d{6}$")


class MeOut(BaseModel):
    username: str
    role: str
    csrf_token: str
    idle_minutes: int


def _set_cookie(response: Response, token: str, settings) -> None:
    response.set_cookie(cookie_name(settings), token, max_age=settings.admin_session_hours * 3600, path="/",
                        secure=settings.is_prod, httponly=True, samesite="strict")


@router.post("/login", response_model=MeOut, dependencies=[Depends(check_login_origin)])
@limiter.limit(lambda: get_settings().rate_limit_admin_login)
async def login(request: Request, response: Response, body: LoginIn, db: Database = Depends(get_db),
                sessions: SessionManager = Depends(get_sessions)) -> MeOut:
    settings = app_settings(request)
    now = utcnow()
    with db.session.begin() as s:
        user = s.execute(select(AdminUser).where(AdminUser.username == body.username.lower())).scalar_one_or_none()
        if user is None or not user.active:
            passwords.verify_password(passwords.dummy_hash(), body.password)  # одинаковое время ответа
            log.info("admin login failed (unknown) %s", _ip(request))
            raise HTTPException(401, GENERIC_LOGIN_ERROR)
        if user.locked_until and aware(user.locked_until) > now:
            passwords.verify_password(passwords.dummy_hash(), body.password)  # одинаковое время ответа
            log.info("admin login blocked (locked) %s %s", user.username, _ip(request))
            raise HTTPException(401, GENERIC_LOGIN_ERROR)
        password_ok = passwords.verify_password(user.password_hash, body.password)
        step = None
        if password_ok:
            try:
                secret = secretbox.decrypt(user.totp_secret, user.username, settings.admin_master_key)
            except Exception as exc:  # нет ключа или ключ не тот: вход закрыт, причина в журнале
                log.error("admin 2FA secret cannot be decrypted for %s: %s", user.username, type(exc).__name__)
                secret = None
            step = totp.verify(secret, body.code, user.totp_last_step) if secret else None
        if step is not None:
            # Атомарно «тратим» код: параллельный запрос с тем же кодом не пройдёт
            claimed = s.execute(update(AdminUser).where(AdminUser.id == user.id, AdminUser.totp_last_step < step)
                                .values(totp_last_step=step)).rowcount
            step = step if claimed == 1 else None
        failed = step is None
        if failed:
            _audit(s, user.username, "login_failed", request)
            # Счётчик ошибок сохраняется: исключение бросаем после фиксации транзакции
            user.failed_logins += 1
            if user.failed_logins >= settings.admin_lockout_attempts:
                user.locked_until = now + timedelta(minutes=settings.admin_lockout_minutes)
                user.failed_logins = 0
                _audit(s, user.username, "lockout", request)
            log.info("admin login failed %s %s", user.username, _ip(request))
        else:
            user_id, username, role = _login_ok(s, user, body.password, now, request)
    if failed:
        raise HTTPException(401, GENERIC_LOGIN_ERROR)
    token, csrf = sessions.create(user_id)
    _set_cookie(response, token, settings)
    return MeOut(username=username, role=role, csrf_token=csrf, idle_minutes=settings.admin_idle_minutes)


def _login_ok(s, user: AdminUser, password: str, now, request: Request) -> tuple[int, str, str]:
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)
    _audit(s, user.username, "login", request)
    return user.id, user.username, user.role


@router.get("/me", response_model=MeOut)
async def me(request: Request, user: Principal = Depends(current_user)) -> MeOut:
    return MeOut(username=user.username, role=user.role, csrf_token=user.csrf_token,
                 idle_minutes=app_settings(request).admin_idle_minutes)


@router.post("/logout", status_code=204)
async def logout(request: Request, user: Principal = Depends(current_user),
                 sessions: SessionManager = Depends(get_sessions), db: Database = Depends(get_db)) -> Response:
    sessions.revoke(user.session_hash)
    with db.session.begin() as s:
        _audit(s, user.username, "logout", request)
    resp = Response(status_code=204)
    settings = app_settings(request)
    resp.delete_cookie(cookie_name(settings), path="/", secure=settings.is_prod, httponly=True, samesite="strict")
    return resp


class PasswordIn(Strict):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


@router.post("/me/password", status_code=204)
@limiter.limit(lambda: get_settings().rate_limit_admin_login)
async def change_password(request: Request, body: PasswordIn, user: Principal = Depends(current_user),
                          db: Database = Depends(get_db), sessions: SessionManager = Depends(get_sessions)):
    try:
        passwords.check_strength(body.new_password, user.username)
    except passwords.WeakPassword as e:
        raise HTTPException(422, str(e)) from None
    with db.session.begin() as s:
        row = s.get(AdminUser, user.user_id)
        if row is None or not passwords.verify_password(row.password_hash, body.current_password):
            raise HTTPException(403, "Текущий пароль указан неверно")
        row.password_hash = passwords.hash_password(body.new_password)
        _audit(s, user.username, "password_change", request)
    sessions.revoke_user(user.user_id, keep_hash=user.session_hash)  # остальные устройства выходят
    return Response(status_code=204)


# --------------------------------------------------------------- справочник --

def _choices(tp) -> list:
    return list(typing.get_args(tp))


@router.get("/meta")
async def meta(user: Principal = Depends(current_user)) -> dict:
    needs = _choices(typing.get_args(PlaceBase.model_fields["needs_check"].annotation)[0])
    return {
        "zones": [{"value": z.value, "title": t} for z, t in ZONE_TITLES.items()],
        "place_categories": _choices(PlaceCategory),
        "hotel_categories": _choices(Hotel.model_fields["category"].annotation),
        "interests": _choices(Interest),
        "meal_types": _choices(MealType),
        "tiers": _choices(Restaurant.model_fields["tier"].annotation),
        "needs_check": needs,
        "bounds": {"lat": [54.0, 54.6], "lon": [48.0, 48.9]},
    }


# ----------------------------------------------------------------- каталог --

class EntitySummary(BaseModel):
    id: str
    kind: str
    title: str
    zone: str
    active: bool
    demo: bool
    needs_check: list[str]
    price_rub: int | None
    rating: float | None
    version: int
    updated_at: datetime
    updated_by: str | None


class EntityOut(BaseModel):
    id: str
    kind: str
    active: bool
    version: int
    updated_at: datetime
    updated_by: str | None
    data: dict


class EntityCreate(Strict):
    kind: Kind
    data: dict[str, Any]


class EntityUpdate(Strict):
    data: dict[str, Any]
    version: int = Field(ge=1)


_PRICE_FIELD = {"place": "price", "hotel": "price_per_night", "restaurant": "avg_bill"}


def _summary(r: CatalogEntity) -> EntitySummary:
    d = r.data or {}
    price = d.get(_PRICE_FIELD.get(r.kind, ""), None)
    return EntitySummary(id=r.id, kind=r.kind, title=str(d.get("title", r.id)), zone=str(d.get("zone", "")),
                         active=r.active, demo=bool(d.get("demo", True)), needs_check=list(d.get("needs_check", [])),
                         price_rub=price.get("adult_rub") if isinstance(price, dict) else None,
                         rating=d.get("rating"), version=r.version, updated_at=aware(r.updated_at),
                         updated_by=r.updated_by)


def _out(r: CatalogEntity) -> EntityOut:
    return EntityOut(id=r.id, kind=r.kind, active=r.active, version=r.version, updated_at=aware(r.updated_at),
                     updated_by=r.updated_by, data=r.data)


def _normalize(kind: str, data: dict) -> dict:
    try:
        entity = validate_entity(kind, data)
    except ValidationError as exc:
        raise _validation_error(exc) from None
    return entity.model_dump(mode="json", exclude={"kind"})


@router.get("/entities", response_model=list[EntitySummary])
async def list_entities(user: Principal = Depends(current_user), db: Database = Depends(get_db),
                        kind: Kind | None = None,
                        zone: Annotated[str | None, Query(pattern=r"^[a-z]{2,20}$")] = None,
                        status: Literal["active", "archived", "all"] = "active",
                        unverified: bool = False,
                        q: Annotated[str | None, Query(max_length=100)] = None) -> list[EntitySummary]:
    with db.session() as s:
        stmt = select(CatalogEntity)
        if kind:
            stmt = stmt.where(CatalogEntity.kind == kind)
        if status != "all":
            stmt = stmt.where(CatalogEntity.active.is_(status == "active"))
        rows = [_summary(r) for r in s.execute(stmt).scalars()]
    if zone:
        rows = [r for r in rows if r.zone == zone]
    if unverified:
        rows = [r for r in rows if r.demo or r.needs_check]
    if q:
        needle = q.lower().strip()
        rows = [r for r in rows if needle in r.title.lower() or needle in r.id]
    return sorted(rows, key=lambda r: (r.kind, r.title.lower()))


@router.get("/entities/{entity_id}", response_model=EntityOut)
async def get_entity(entity_id: EntityId, user: Principal = Depends(current_user),
                     db: Database = Depends(get_db)) -> EntityOut:
    with db.session() as s:
        row = s.get(CatalogEntity, entity_id)
        if row is None:
            raise HTTPException(404, "Запись не найдена")
        return _out(row)


@router.post("/entities", response_model=EntityOut, status_code=201)
async def create_entity(request: Request, body: EntityCreate, user: Principal = Depends(current_user),
                        db: Database = Depends(get_db),
                        catalog: CatalogService = Depends(get_catalog_service)) -> EntityOut:
    data = _normalize(body.kind, body.data)
    with db.session.begin() as s:
        if s.get(CatalogEntity, data["id"]) is not None:
            raise HTTPException(409, "Запись с таким id уже есть")
        row = CatalogEntity(id=data["id"], kind=body.kind, data=data, active=True, version=1,
                            updated_at=utcnow(), updated_by=user.username)
        s.add(row)
        _audit(s, user.username, "create", request, data["id"], None, data)
        out = _out(row)
    catalog.reload()
    return out


@router.put("/entities/{entity_id}", response_model=EntityOut)
async def update_entity(request: Request, entity_id: EntityId, body: EntityUpdate,
                        user: Principal = Depends(current_user), db: Database = Depends(get_db),
                        catalog: CatalogService = Depends(get_catalog_service)) -> EntityOut:
    with db.session.begin() as s:
        row = s.get(CatalogEntity, entity_id)
        if row is None:
            raise HTTPException(404, "Запись не найдена")
        if body.data.get("id", entity_id) != entity_id:
            raise HTTPException(422, "id записи менять нельзя: создайте новую и отправьте старую в архив")
        data = _normalize(row.kind, {**body.data, "id": entity_id})
        if row.version != body.version:
            raise HTTPException(409, "Запись уже изменил другой сотрудник. Обновите страницу и повторите правку.")
        if data == row.data:
            return _out(row)
        before = row.data
        res = s.execute(update(CatalogEntity).where(CatalogEntity.id == entity_id,
                                                    CatalogEntity.version == body.version)
                        .values(data=data, version=body.version + 1, updated_at=utcnow(),
                                updated_by=user.username))
        if res.rowcount != 1:
            raise HTTPException(409, "Запись уже изменил другой сотрудник. Обновите страницу и повторите правку.")
        _audit(s, user.username, "update", request, entity_id, before, data)
        s.flush()
        s.refresh(row)
        out = _out(row)
    catalog.reload()
    return out


class ActiveIn(Strict):
    active: bool
    version: int = Field(ge=1)


@router.post("/entities/{entity_id}/active", response_model=EntityOut)
async def set_active(request: Request, entity_id: EntityId, body: ActiveIn,
                     user: Principal = Depends(require_admin), db: Database = Depends(get_db),
                     catalog: CatalogService = Depends(get_catalog_service)) -> EntityOut:
    """Архивирование вместо удаления: старые планы по ссылкам продолжают открываться."""
    with db.session.begin() as s:
        row = s.get(CatalogEntity, entity_id)
        if row is None:
            raise HTTPException(404, "Запись не найдена")
        if row.version != body.version:
            raise HTTPException(409, "Запись уже изменил другой сотрудник. Обновите страницу.")
        if row.active != body.active:
            row.active = body.active
            row.version += 1
            row.updated_at = utcnow()
            row.updated_by = user.username
            _audit(s, user.username, "restore" if body.active else "archive", request, entity_id)
        s.flush()
        out = _out(row)
    catalog.reload()
    return out


# ------------------------------------------------------------------ журнал --

class AuditItem(BaseModel):
    id: int
    at: datetime
    username: str
    action: str
    entity_id: str | None
    changed: list[str]
    ip_masked: str | None


class AuditDetail(AuditItem):
    before: dict | None
    after: dict | None


def _changed(before: dict | None, after: dict | None) -> list[str]:
    b, a = before or {}, after or {}
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def _audit_item(r: AuditLog, cls=AuditItem):
    extra = {"before": r.before, "after": r.after} if cls is AuditDetail else {}
    return cls(id=r.id, at=aware(r.at), username=r.username, action=r.action, entity_id=r.entity_id,
               changed=_changed(r.before, r.after), ip_masked=r.ip_masked, **extra)


class PhotoOut(BaseModel):
    url: str
    width: int
    height: int


@router.post("/photos", response_model=PhotoOut, status_code=201)
@limiter.limit("60/hour")
async def upload_photo(request: Request, user: Principal = Depends(current_user),
                       db: Database = Depends(get_db)) -> PhotoOut:
    """Тело запроса = файл фото (Content-Type: image/jpeg, image/png или image/webp)."""
    raw = await request.body()
    try:
        pid, w, h = await run_in_threadpool(save_photo, db, raw, request.headers.get("content-type", ""),
                                            user.username)
    except PhotoError as e:
        raise HTTPException(400, str(e)) from None
    url = f"/media/{pid}.jpg"
    with db.session.begin() as s:
        _audit(s, user.username, "photo_upload", request, after={"url": url, "width": w, "height": h})
    return PhotoOut(url=url, width=w, height=h)


@router.get("/visitors")
def visitors(user: Principal = Depends(require_admin), db: Database = Depends(get_db)) -> list[dict]:
    today = (utcnow() + timedelta(hours=4)).date()
    with db.session() as session:
        rows = session.scalars(select(VisitorDay).where(VisitorDay.day.between(today - timedelta(days=29), today))
                               .order_by(VisitorDay.day.desc()))
        return [{"day": r.day, "visits": r.visits, "calculations": r.calculations} for r in rows]


@router.get("/audit", response_model=list[AuditItem])
async def audit(user: Principal = Depends(current_user), db: Database = Depends(get_db),
                entity_id: Annotated[str | None, Query(pattern=r"^[a-z0-9-]{2,64}$")] = None,
                username: Annotated[str | None, Query(pattern=r"^[a-z0-9._-]{1,32}$")] = None,
                action: Annotated[str | None, Query(pattern=r"^[a-z_]{1,32}$")] = None,
                limit: Annotated[int, Query(ge=1, le=200)] = 50,
                offset: Annotated[int, Query(ge=0, le=100_000)] = 0) -> list[AuditItem]:
    # Редактор видит только журнал правок каталога, администратор ещё и входы, пользователей
    with db.session() as s:
        stmt = select(AuditLog).order_by(AuditLog.id.desc())
        if entity_id:
            stmt = stmt.where(AuditLog.entity_id == entity_id)
        if username:
            stmt = stmt.where(AuditLog.username == username)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        if not user.is_admin:
            stmt = stmt.where(AuditLog.action.in_(CATALOG_ACTIONS))
        rows = s.execute(stmt.offset(offset).limit(limit)).scalars().all()
        return [_audit_item(r) for r in rows]


@router.get("/audit/{item_id}", response_model=AuditDetail)
async def audit_detail(item_id: Annotated[int, Path(ge=1)], user: Principal = Depends(current_user),
                       db: Database = Depends(get_db)) -> AuditDetail:
    with db.session() as s:
        r = s.get(AuditLog, item_id)
        if r is None or (not user.is_admin and r.action not in CATALOG_ACTIONS):
            raise HTTPException(404, "Запись журнала не найдена")
        return _audit_item(r, AuditDetail)


# ------------------------------------------------------------ пользователи --

class UserOut(BaseModel):
    id: int
    username: str
    role: str
    active: bool
    locked: bool
    created_at: datetime
    last_login_at: datetime | None


class UserCreate(Strict):
    username: Username
    role: Literal["editor", "admin"]
    password: str = Field(min_length=1, max_length=256)


class UserPatch(Strict):
    role: Literal["editor", "admin"] | None = None
    active: bool | None = None


class TotpOut(BaseModel):
    user: UserOut
    totp_secret: str
    otpauth_uri: str
    qr_svg: str  # data:image/svg+xml — QR-код для приложения-аутентификатора


def totp_out(user: UserOut, secret: str) -> TotpOut:
    import segno
    uri = totp.provisioning_uri(secret, user.username)
    qr = segno.make(uri, error="m").svg_data_uri(scale=5, border=2)
    return TotpOut(user=user, totp_secret=secret, otpauth_uri=uri, qr_svg=qr)


def _user_out(u: AdminUser) -> UserOut:
    locked = bool(u.locked_until and aware(u.locked_until) > utcnow())
    return UserOut(id=u.id, username=u.username, role=u.role, active=u.active, locked=locked,
                   created_at=aware(u.created_at), last_login_at=aware(u.last_login_at) if u.last_login_at else None)


def create_user(db: Database, username: str, role: str, password: str,
                master_key: str | None = None) -> tuple[AdminUser, str]:
    """Общая логика для API и командной строки. Возвращает пользователя и секрет 2FA (открытый)."""
    passwords.check_strength(password, username)
    secret = totp.new_secret()
    stored = secretbox.encrypt(secret, username, master_key)
    with db.session.begin() as s:
        if s.execute(select(AdminUser.id).where(AdminUser.username == username)).first():
            raise ValueError("Пользователь с таким логином уже есть")
        u = AdminUser(username=username, role=role, password_hash=passwords.hash_password(password),
                      totp_secret=stored, totp_last_step=0, active=True, failed_logins=0)
        s.add(u)
        s.flush()
        s.expunge(u)
    return u, secret


@router.get("/users", response_model=list[UserOut])
async def users(user: Principal = Depends(require_admin), db: Database = Depends(get_db)) -> list[UserOut]:
    with db.session() as s:
        return [_user_out(u) for u in s.execute(select(AdminUser).order_by(AdminUser.username)).scalars()]


@router.post("/users", response_model=TotpOut, status_code=201)
async def add_user(request: Request, body: UserCreate, user: Principal = Depends(require_admin),
                   db: Database = Depends(get_db)) -> TotpOut:
    try:
        u, secret = create_user(db, body.username, body.role, body.password, app_settings(request).admin_master_key)
    except passwords.WeakPassword as e:
        raise HTTPException(422, str(e)) from None
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    with db.session.begin() as s:
        _audit(s, user.username, "user_create", request, after={"username": u.username, "role": u.role})
    return totp_out(_user_out(u), secret)


def _active_admins(s) -> int:
    return len(s.execute(select(AdminUser.id).where(AdminUser.role == "admin", AdminUser.active.is_(True))).all())


@router.patch("/users/{user_id}", response_model=UserOut)
async def patch_user(request: Request, user_id: Annotated[int, Path(ge=1)], body: UserPatch,
                     user: Principal = Depends(require_admin), db: Database = Depends(get_db),
                     sessions: SessionManager = Depends(get_sessions)) -> UserOut:
    with db.session.begin() as s:
        u = s.get(AdminUser, user_id)
        if u is None:
            raise HTTPException(404, "Пользователь не найден")
        if u.id == user.user_id and (body.active is False or body.role == "editor"):
            raise HTTPException(409, "Нельзя отключить себя или снять с себя роль администратора")
        before = {"role": u.role, "active": u.active}
        if body.role is not None:
            u.role = body.role
        if body.active is not None:
            u.active = body.active
        s.flush()
        if _active_admins(s) == 0:
            raise HTTPException(409, "Должен остаться хотя бы один активный администратор")
        _audit(s, user.username, "user_update", request, before={"username": u.username, **before},
               after={"username": u.username, "role": u.role, "active": u.active})
        out = _user_out(u)
    if body.active is False or body.role is not None:
        sessions.revoke_user(user_id)  # права меняются сразу, а не после истечения сессии
    return out


@router.post("/users/{user_id}/reset-2fa", response_model=TotpOut)
async def reset_2fa(request: Request, user_id: Annotated[int, Path(ge=1)], user: Principal = Depends(require_admin),
                    db: Database = Depends(get_db), sessions: SessionManager = Depends(get_sessions)) -> TotpOut:
    secret = totp.new_secret()
    with db.session.begin() as s:
        u = s.get(AdminUser, user_id)
        if u is None:
            raise HTTPException(404, "Пользователь не найден")
        u.totp_secret = secretbox.encrypt(secret, u.username, app_settings(request).admin_master_key)
        u.totp_last_step = 0
        _audit(s, user.username, "user_reset_2fa", request, after={"username": u.username})
        out = _user_out(u)
    sessions.revoke_user(user_id)
    return totp_out(out, secret)


@router.post("/users/{user_id}/unlock", response_model=UserOut)
async def unlock(request: Request, user_id: Annotated[int, Path(ge=1)], user: Principal = Depends(require_admin),
                 db: Database = Depends(get_db)) -> UserOut:
    with db.session.begin() as s:
        u = s.get(AdminUser, user_id)
        if u is None:
            raise HTTPException(404, "Пользователь не найден")
        u.locked_until, u.failed_logins = None, 0
        _audit(s, user.username, "user_unlock", request, after={"username": u.username})
        return _user_out(u)


def encrypt_plain_secrets(db: Database, master_key: str | None) -> int:
    """Шифрует ключи 2FA, сохранённые до включения шифрования. Повторный вызов ничего не меняет."""
    if not master_key:
        return 0
    n = 0
    with db.session.begin() as s:
        for u in s.execute(select(AdminUser)).scalars():
            if not secretbox.is_encrypted(u.totp_secret):
                u.totp_secret = secretbox.encrypt(u.totp_secret, u.username, master_key)
                n += 1
    if n:
        log.info("Зашифровано ключей 2FA: %d", n)
    return n
