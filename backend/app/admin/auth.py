"""Сессии сотрудников, проверка доступа, CSRF и белый список сетей.

Модель угроз и меры:
* перехват cookie через XSS: cookie HttpOnly, строгий CSP, в базе только SHA-256 токена;
* CSRF: SameSite=Strict, проверка Origin/Sec-Fetch-Site, отдельный CSRF-токен в заголовке;
* кража дампа базы: пароли в Argon2id, токены сессий в виде хеша;
* перебор паролей: лимит частоты по IP, блокировка учётной записи, второй фактор TOTP;
* доступ из интернета: админка отвечает только из разрешённых сетей (VPN/офис), иначе 404.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, select

from app.config import Settings
from app.db import AdminSession, AdminUser, Database, aware, utcnow

COOKIE_PROD = "__Host-gadm"  # префикс __Host-: только HTTPS, только этот домен, путь /
COOKIE_DEV = "gadm"
CSRF_HEADER = "x-csrf-token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def cookie_name(settings: Settings) -> str:
    return COOKIE_PROD if settings.is_prod else COOKIE_DEV


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------ доступ по сети --

def admin_available(settings: Settings) -> bool:
    """В продакшене админка включается только со списком разрешённых сетей и ключом шифрования 2FA."""
    if not settings.admin_enabled:
        return False
    if settings.is_prod:
        key = settings.admin_master_key or ""
        return bool(settings.admin_allowed_networks) and len(key) >= 32
    return True


def ip_allowed(settings: Settings, host: str | None) -> bool:
    if not admin_available(settings):
        return False
    if not settings.admin_allowed_networks:
        return True  # разработка: без списка разрешено всем (сервер слушает только localhost)
    try:
        ip = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    for net in settings.admin_allowed_networks:
        try:
            if ip in ipaddress.ip_network(net, strict=False):
                return True
        except ValueError:
            continue
    return False


def app_settings(request: Request) -> Settings:
    return request.app.state.settings


def require_network(request: Request) -> None:
    settings = app_settings(request)
    if not ip_allowed(settings, request.client.host if request.client else None):
        # 404, а не 403: снаружи не видно, что админка вообще существует
        raise HTTPException(404, "Не найдено")


# ------------------------------------------------------------------ сессии --

@dataclass(frozen=True)
class Principal:
    user_id: int
    username: str
    role: str
    csrf_token: str
    session_hash: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class SessionManager:
    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.idle = timedelta(minutes=settings.admin_idle_minutes)
        self.absolute = timedelta(hours=settings.admin_session_hours)

    def create(self, user_id: int) -> tuple[str, str]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        now = utcnow()
        with self.db.session.begin() as s:
            s.add(AdminSession(token_hash=token_hash(token), user_id=user_id, csrf_token=csrf, created_at=now,
                               last_seen_at=now, expires_at=now + self.absolute))
        return token, csrf

    def resolve(self, token: str | None) -> Principal | None:
        if not token or len(token) > 128:
            return None
        h = token_hash(token)
        now = utcnow()
        with self.db.session.begin() as s:
            sess = s.get(AdminSession, h)
            if sess is None:
                return None
            if aware(sess.expires_at) <= now or aware(sess.last_seen_at) + self.idle <= now:
                s.delete(sess)
                return None
            user = s.get(AdminUser, sess.user_id)
            if user is None or not user.active:
                s.delete(sess)
                return None
            if now - aware(sess.last_seen_at) > timedelta(seconds=30):  # не пишем в базу на каждый запрос
                sess.last_seen_at = now
            return Principal(user.id, user.username, user.role, sess.csrf_token, h)

    def revoke(self, session_hash: str) -> None:
        with self.db.session.begin() as s:
            s.execute(delete(AdminSession).where(AdminSession.token_hash == session_hash))

    def revoke_user(self, user_id: int, keep_hash: str | None = None) -> int:
        with self.db.session.begin() as s:
            q = delete(AdminSession).where(AdminSession.user_id == user_id)
            if keep_hash:
                q = q.where(AdminSession.token_hash != keep_hash)
            return s.execute(q).rowcount or 0

    def purge_expired(self) -> int:
        now = utcnow()
        with self.db.session.begin() as s:
            res = s.execute(delete(AdminSession).where(
                (AdminSession.expires_at < now) | (AdminSession.last_seen_at < now - self.idle)))
            return res.rowcount or 0

    def count_for(self, user_id: int) -> int:
        with self.db.session() as s:
            return len(s.execute(select(AdminSession.token_hash).where(AdminSession.user_id == user_id)).all())


def get_sessions(request: Request) -> SessionManager:
    return request.app.state.admin_sessions


def _same_origin(request: Request, settings: Settings) -> bool:
    """Запрос пришёл со страницы нашего же сайта (защита от CSRF помимо токена)."""
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return True  # браузеры всегда шлют Origin в небезопасных запросах; без него это не браузер
    if origin in settings.allowed_origins:
        return True
    return urlsplit(origin).netloc == request.headers.get("host", "")


def current_user(request: Request, sessions: SessionManager = Depends(get_sessions)) -> Principal:
    settings = app_settings(request)
    principal = sessions.resolve(request.cookies.get(cookie_name(settings)))
    if principal is None:
        raise HTTPException(401, "Требуется вход")
    if request.method in UNSAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not _same_origin(request, settings) or not hmac.compare_digest(sent, principal.csrf_token):
            raise HTTPException(403, "Запрос отклонён проверкой CSRF")
    return principal


def require_admin(user: Principal = Depends(current_user)) -> Principal:
    if not user.is_admin:
        raise HTTPException(403, "Недостаточно прав")
    return user


def check_login_origin(request: Request) -> None:
    if not _same_origin(request, app_settings(request)):
        raise HTTPException(403, "Запрос отклонён проверкой CSRF")
