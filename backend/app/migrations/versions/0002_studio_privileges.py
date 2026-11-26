"""Права панели Supabase Studio: секреты сотрудников не видны

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-14

Только для PostgreSQL. Если роль postgres существует и не владеет таблицами (так в нашем Supabase,
где приложение работает ролью guide_app), у неё отбираются права на сессии и на колонки
с хешем пароля и ключом 2FA. Остальные данные Studio видит только на чтение.
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # Текст запроса постоянный, без подстановок
    op.execute("""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'postgres')
     AND current_user <> 'postgres'
     AND (SELECT tableowner FROM pg_tables WHERE tablename = 'admin_users'
          AND schemaname = current_schema()) <> 'postgres' THEN
    EXECUTE 'REVOKE ALL ON admin_sessions FROM postgres';
    EXECUTE 'REVOKE ALL ON admin_users FROM postgres';
    EXECUTE 'GRANT SELECT (id, username, role, active, failed_logins, locked_until, created_at, last_login_at) ON admin_users TO postgres';
  END IF;
END $$;
""")


def downgrade() -> None:
    pass  # права не возвращаем: секреты сотрудников не должны быть видны панели
