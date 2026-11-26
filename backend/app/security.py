"""Сетевые меры защиты: заголовки, ограничение размера запроса, лимиты частоты."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import secrets
import time

from slowapi import Limiter
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# Яндекс Карты JS API v3: домены из официальной инструкции по CSP
# (yandex.ru/maps-api/docs/js-api/common/connection/csp.html).
# 'unsafe-eval' требуется векторному движку карты для разбора тайлов.
_YMAPS = "https://api-maps.yandex.ru https://*.api-maps.yandex.ru"
CSP = "; ".join([
    "default-src 'self'",
    f"script-src 'self' {_YMAPS} https://yastatic.net 'unsafe-eval'",
    f"style-src 'self' {_YMAPS} https://yastatic.net",
    f"img-src 'self' data: {_YMAPS} https://*.maps.yandex.net https://yastatic.net",
    f"connect-src 'self' {_YMAPS} https://*.maps.yandex.net",
    f"worker-src 'self' data: blob: {_YMAPS} https://yastatic.net",
    "font-src 'self'",
    "frame-src https://yandex.ru/map-widget/",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "form-action 'self'",
])

SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(self), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cache-Control": "no-store",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, hsts: bool) -> None:
        super().__init__(app)
        self.hsts = hsts

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if self.hsts:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        if "server" in response.headers:
            del response.headers["server"]
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_bytes: int, prefix_limits: dict[str, int] | None = None) -> None:
        super().__init__(app)
        self.default_max = max_bytes
        self.prefix_limits = prefix_limits or {}

    async def dispatch(self, request: Request, call_next) -> Response:
        limit = next((v for k, v in self.prefix_limits.items() if request.url.path.startswith(k)),
                     self.default_max)
        length = request.headers.get("content-length")
        if length is not None:
            try:
                too_big = int(length) > limit
            except ValueError:
                return JSONResponse({"detail": "Некорректный запрос"}, status_code=400)
            if too_big:
                return JSONResponse({"detail": "Слишком большой запрос"}, status_code=413)
        elif request.method in ("POST", "PUT", "PATCH"):
            body = await request.body()
            if len(body) > limit:
                return JSONResponse({"detail": "Слишком большой запрос"}, status_code=413)
        return await call_next(request)


def mask_ip(host: str | None) -> str:
    """IP с обрезанной хостовой частью (/24 для IPv4, /64 для IPv6): меньше персональных данных."""
    try:
        ip = ipaddress.ip_address(host or "")
    except ValueError:
        return "unknown"
    prefix = 24 if ip.version == 4 else 64
    return str(ipaddress.ip_network(f"{ip}/{prefix}", strict=False).network_address)


_SALT = secrets.token_bytes(16)  # новый при каждом запуске: ключи лимитов нельзя связать с IP


def client_key(request: Request) -> str:
    """Ключ лимита частоты: HMAC от IP, сам адрес в памяти лимитера не хранится."""
    host = request.client.host if request.client else "unknown"
    # IPv6: у одного абонента целая сеть /64, поэтому лимит считается на сеть, а не на адрес
    # (иначе лимиты обходятся перебором адресов внутри своей сети)
    try:
        ip = ipaddress.ip_address(host)
        if ip.version == 6:
            host = str(ipaddress.ip_network(f"{ip}/64", strict=False).network_address)
    except ValueError:
        pass
    return hmac.new(_SALT, host.encode(), hashlib.sha256).hexdigest()[:24]


class AccessLogMiddleware(BaseHTTPMiddleware):
    """Журнал запросов без персональных данных: маскированный IP, путь без query-строки, статус, время.

    Стандартный access-лог uvicorn пишет полный IP, поэтому его отключаем (--no-access-log).
    """

    def __init__(self, app) -> None:
        super().__init__(app)
        self.log = logging.getLogger("guide.access")

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            ms = round((time.perf_counter() - start) * 1000)
            ip = mask_ip(request.client.host if request.client else None)
            path = request.url.path[:200]
            if path.startswith("/api/v1/plans/"):
                path = "/api/v1/plans/<token>" + ("/" + path.rsplit("/", 1)[-1] if path.count("/") > 4 else "")
            self.log.info("%s %s %s %dms %s", request.method, path, status, ms, ip)


limiter = Limiter(key_func=client_key, default_limits=[], headers_enabled=False)
