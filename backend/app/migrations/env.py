"""Окружение Alembic. Подключение берётся из GUIDE_DATABASE_URL или передаётся приложением."""
from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, text

from app.db import Base

config = context.config
target_metadata = Base.metadata


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True,
                      compare_type=True)
    with context.begin_transaction():
        if connection.dialect.name == "postgresql":
            # Несколько процессов при старте не будут применять миграции одновременно
            connection.execute(text("SELECT pg_advisory_xact_lock(726354)"))
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    from app.config import get_settings
    engine = create_engine(get_settings().database_url)
    with engine.connect() as conn:
        _run(conn)


if context.is_offline_mode():
    from app.config import get_settings
    context.configure(url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    run_migrations_online()
