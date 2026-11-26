"""Точка входа FastAPI."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.admin.auth import SessionManager, admin_available, require_network
from app.admin.routes import encrypt_plain_secrets, router as admin_router
from app.api.routes import router
from app.catalog import CatalogService
from app.config import Settings, get_settings
from app.db import Database
from app.llm.providers import Assistant, OpenAICompatibleProvider
from app.media import MAX_UPLOAD_BYTES
from app.media import public as media_router
from app.security import AccessLogMiddleware, BodySizeLimitMiddleware, SecurityHeadersMiddleware, limiter

log = logging.getLogger("guide")

DEFAULT_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _assistant(settings: Settings) -> Assistant:
    if settings.llm_base_url and settings.llm_api_key and settings.llm_model:
        provider = OpenAICompatibleProvider(settings.llm_base_url, settings.llm_api_key.get_secret_value(),
                                            settings.llm_model, settings.llm_timeout_s, settings.llm_extra_body,
                                            settings.llm_max_tokens)
        return Assistant(provider, plan_texts=settings.llm_plan_texts, daily_limit=settings.llm_daily_limit)
    return Assistant(None)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    db = Database(settings.database_url)
    if settings.db_migrate_on_start:
        db.migrate()  # схема всегда через миграции Alembic, одинаково в разработке и продакшене
    if admin_available(settings):
        encrypt_plain_secrets(db, settings.admin_master_key)  # ключи 2FA до включения шифрования
    catalog = CatalogService(db)
    catalog.seed_if_empty()  # первый запуск: каталог из JSON
    catalog.add_missing()  # обновление проекта: новые места добавляются, правки сотрудников сохраняются
    catalog.fill_photos()  # фото и ссылки из обновления получают только записи, где их нет
    if not catalog.reload().places:
        raise RuntimeError("Каталог пуст или повреждён: планировать нечего")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Сохранённые планы живут plan_ttl_days, затем удаляются (минимизация хранения данных)
        async def purge_loop():
            while True:
                try:
                    removed = app.state.store.purge_expired()
                    if removed:
                        log.info("Удалено просроченных планов: %d", removed)
                    app.state.admin_sessions.purge_expired()
                except Exception as exc:  # очистка не должна ронять сервис
                    log.error("Ошибка очистки планов: %s", type(exc).__name__)
                await asyncio.sleep(settings.purge_interval_hours * 3600)

        task = asyncio.create_task(purge_loop())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        lifespan=lifespan,
        title="Симбирск Гид",
        version="0.1.0",
        docs_url=None if settings.is_prod else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_prod else "/api/openapi.json",
    )
    from app.storage import PlanStore
    app.state.settings = settings
    app.state.db = db
    app.state.catalog = catalog
    app.state.store = PlanStore(db, settings.plan_ttl_days, max_plans=settings.max_saved_plans)
    app.state.plan_slots = asyncio.Semaphore(settings.plan_concurrency)
    app.state.admin_sessions = SessionManager(db, settings)
    app.state.assistant = _assistant(settings)
    app.state.limiter = limiter

    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_prod)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes,
                       prefix_limits={"/admin-api/v1/photos": MAX_UPLOAD_BYTES + 4096,
                                      "/admin-api/": settings.admin_max_body_bytes})
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limited(request: Request, exc: RateLimitExceeded):
        return JSONResponse({"detail": "Слишком много запросов, попробуйте чуть позже"}, status_code=429)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError):
        # Не возвращаем пользовательский ввод обратно (поле input), только место и причину
        errors = [{"loc": [str(x) for x in e.get("loc", [])][-2:], "msg": str(e.get("msg", ""))[:200]}
                  for e in exc.errors()][:10]
        return JSONResponse({"detail": "Проверьте параметры запроса", "errors": errors}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        # detail-словарь формируют только наши обработчики (ошибки проверки без значений полей)
        detail = exc.detail if isinstance(exc.detail, (str, dict)) else "Ошибка"
        return JSONResponse({"detail": detail}, status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.error("Unhandled error on %s: %s", request.url.path, type(exc).__name__)
        return JSONResponse({"detail": "Внутренняя ошибка сервиса"}, status_code=500)

    app.include_router(router)
    app.include_router(media_router)
    if admin_available(settings):
        app.include_router(admin_router)

    dist = Path(settings.frontend_dist) if settings.frontend_dist else DEFAULT_DIST
    if dist.is_dir():
        dist = dist.resolve()
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        admin_page = dist / "admin.html"
        if admin_available(settings) and admin_page.is_file():
            @app.api_route("/admin", methods=["GET", "HEAD"], include_in_schema=False)
            async def admin_spa(request: Request):
                require_network(request)  # вне разрешённых сетей страница не отдаётся (404)
                return FileResponse(admin_page, headers={"X-Robots-Tag": "noindex, nofollow"})

        @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        async def spa(path: str):
            if path.startswith(("api/", "admin-api/", "admin", "media/")):
                return JSONResponse({"detail": "Не найдено"}, status_code=404)
            # Файлы из корня сборки (favicon и т. п.), с защитой от выхода за пределы папки.
            # Нулевой байт и прочие недопустимые для ФС пути — просто «не найдено», без ошибки 500.
            if "\x00" in path:
                return JSONResponse({"detail": "Не найдено"}, status_code=404)
            try:
                candidate = (dist / path).resolve()
                found = bool(path) and candidate.is_file() and candidate.is_relative_to(dist)
            except (OSError, ValueError):
                return JSONResponse({"detail": "Не найдено"}, status_code=404)
            if found:
                if path.startswith("photos/"):  # фото мест меняются редко: кешируем на сутки
                    return FileResponse(candidate, headers={"Cache-Control": "public, max-age=86400"})
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)
app = create_app()
