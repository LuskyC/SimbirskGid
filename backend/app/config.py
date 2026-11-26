"""Настройки из переменных окружения. Секреты никогда не хранятся в коде."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GUIDE_", env_file=".env", extra="ignore")

    env: str = Field(default="dev", pattern="^(dev|test|prod)$")
    database_url: str = "sqlite:///./guide.db"  # продакшен: postgresql+psycopg://...
    db_migrate_on_start: bool = True  # применять миграции Alembic при запуске
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    plan_ttl_days: int = Field(default=30, ge=1, le=365)
    max_body_bytes: int = 32_768
    frontend_dist: str | None = None  # путь к собранному фронтенду (по умолчанию ../frontend/dist)
    purge_interval_hours: float = Field(default=6, gt=0, le=168)

    # Лимиты частоты (slowapi). Для чата отдельный, более строгий лимит.
    rate_limit_default: str = "60/minute"
    rate_limit_plans: str = "20/minute"
    # Создание планов: дополнительно суточный предел, чтобы один адрес не заполнил базу
    rate_limit_plan_create: str = "20/minute;400/day"
    # Сколько планов одновременно считает сервер; остальные ждут до 5 секунд и получают «попробуйте позже»
    plan_concurrency: int = Field(default=4, ge=1, le=64)
    # Потолок числа сохранённых планов: сверх него удаляются самые старые (защита диска)
    max_saved_plans: int = Field(default=50_000, ge=100)
    rate_limit_ai: str = "20/hour"

    # Подключение ИИ (необязательно). Без этих переменных работает шаблонный режим.
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    llm_timeout_s: float = Field(default=15, ge=2, le=60)
    llm_max_tokens: int = Field(default=800, ge=100, le=8000)  # рассуждающим моделям нужно больше (≈3000)
    # Дополнительные поля запроса, например {"thinking": {"type": "disabled"}} для отключения рассуждений
    llm_extra_body: dict = {}
    # Тексты планов от ИИ (заголовок, описание, советы). Выключено: план строится мгновенно на шаблонах,
    # а ожидание ответа внешнего ИИ (10+ секунд) не задерживает посетителя
    llm_plan_texts: bool = False
    # Суточный потолок обращений к платному ИИ на весь сайт (0 = без потолка). Сверх него запросы
    # разбирают встроенные правила: счёт за ИИ не вырастет, даже если лимиты по адресам обойдут
    llm_daily_limit: int = Field(default=2000, ge=0)

    # Админка (редактирование каталога). В продакшене включается только при заданном списке сетей.
    admin_enabled: bool = True
    admin_allowed_networks: list[str] = []  # например ["10.8.0.0/24"] (VPN) или ["203.0.113.7/32"]
    admin_idle_minutes: int = Field(default=30, ge=5, le=240)
    admin_session_hours: int = Field(default=8, ge=1, le=24)
    admin_max_body_bytes: int = 262_144
    admin_lockout_attempts: int = Field(default=5, ge=3, le=20)
    admin_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    rate_limit_admin_login: str = "10/minute"
    # Ключ шифрования ключей 2FA в базе (не короче 32 символов). В продакшене обязателен для админки.
    admin_secret_key: SecretStr | None = None

    @property
    def admin_master_key(self) -> str | None:
        return self.admin_secret_key.get_secret_value() if self.admin_secret_key else None

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
