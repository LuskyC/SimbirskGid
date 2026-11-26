"""Служебные команды. Запуск из папки backend: python -m app.cli <команда>

  migrate                       применить миграции базы
  import-catalog [--update]     добавить из JSON новые записи; с --update обновить и те,
                                что ещё не правили вручную в админке
  create-user ЛОГИН --role R    создать сотрудника (пароль спросит без отображения), выдаст секрет 2FA
  reset-2fa ЛОГИН               выдать новый секрет 2FA (все сессии сотрудника закрываются)
  unlock ЛОГИН                  снять блокировку после неудачных попыток входа
  users                         список сотрудников
"""
from __future__ import annotations

import argparse
import getpass
import re
import sys

from sqlalchemy import delete, select

from app.admin import passwords, secretbox, totp
from app.admin.routes import create_user, encrypt_plain_secrets
from app.catalog import load_json_entities, validate_entity
from app.config import get_settings
from app.db import AdminSession, AdminUser, AuditLog, CatalogEntity, Database, utcnow

MACHINE_AUTHORS = {"seed", "import"}


def _db() -> Database:
    db = Database(get_settings().database_url)
    db.migrate()
    return db


def import_catalog(db: Database, update_existing: bool = False) -> tuple[int, int, int]:
    added = updated = skipped = 0
    with db.session.begin() as s:
        for kind, raw in load_json_entities():
            data = validate_entity(kind, raw).model_dump(mode="json", exclude={"kind"})
            row = s.get(CatalogEntity, data["id"])
            if row is None:
                s.add(CatalogEntity(id=data["id"], kind=kind, data=data, active=True, version=1,
                                    updated_at=utcnow(), updated_by="import"))
                s.add(AuditLog(username="cli", action="import", entity_id=data["id"], after=data))
                added += 1
            elif update_existing and row.updated_by in MACHINE_AUTHORS and row.data != data:
                # Правки сотрудников не затираем: обновляются только записи, которые никто не трогал
                s.add(AuditLog(username="cli", action="import", entity_id=row.id, before=row.data, after=data))
                row.data, row.version, row.updated_at, row.updated_by = data, row.version + 1, utcnow(), "import"
                updated += 1
            else:
                skipped += 1
    return added, updated, skipped


def _print_totp(username: str, secret: str) -> None:
    import segno
    uri = totp.provisioning_uri(secret, username)
    print("\nОтсканируйте QR-код в приложении-аутентификаторе (например, Яндекс Ключ):\n")
    segno.make(uri, error="m").terminal(compact=True)
    print("\nИли добавьте учётную запись вручную:")
    print(f"  секрет:  {secret}")
    print(f"  ссылка:  {totp.provisioning_uri(secret, username)}")
    print("Секрет показывается один раз. Не пересылайте его в мессенджерах и почте.\n")


def _ask_password(username: str) -> str:
    while True:
        pw = getpass.getpass("Пароль (не короче 12 символов): ")
        try:
            passwords.check_strength(pw, username)
        except passwords.WeakPassword as e:
            print(e)
            continue
        if getpass.getpass("Повторите пароль: ") != pw:
            print("Пароли не совпадают")
            continue
        return pw


def _user(s, username: str) -> AdminUser:
    u = s.execute(select(AdminUser).where(AdminUser.username == username)).scalar_one_or_none()
    if u is None:
        sys.exit(f"Пользователь {username} не найден")
    return u


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli", description="Служебные команды Симбирск Гид")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    imp = sub.add_parser("import-catalog")
    imp.add_argument("--update", action="store_true")
    cu = sub.add_parser("create-user")
    cu.add_argument("username")
    cu.add_argument("--role", choices=["editor", "admin"], required=True)
    for name in ("reset-2fa", "unlock"):
        sub.add_parser(name).add_argument("username")
    sub.add_parser("users")
    args = ap.parse_args(argv)

    db = _db()
    if get_settings().is_prod and not get_settings().admin_master_key:
        print("Внимание: GUIDE_ADMIN_SECRET_KEY не задан, ключи 2FA будут храниться без шифрования")
    encrypt_plain_secrets(db, get_settings().admin_master_key)
    if args.cmd == "migrate":
        print("Схема базы актуальна")
    elif args.cmd == "import-catalog":
        a, u, k = import_catalog(db, args.update)
        print(f"Добавлено: {a}, обновлено: {u}, без изменений: {k}")
    elif args.cmd == "create-user":
        username = args.username.lower()
        if not re.fullmatch(r"[a-z0-9._-]{3,32}", username):
            sys.exit("Логин: 3–32 символа, латиница, цифры, точка, дефис, подчёркивание")
        try:
            _, secret = create_user(db, username, args.role, _ask_password(username), get_settings().admin_master_key)
        except ValueError as e:
            sys.exit(str(e))
        with db.session.begin() as s:
            s.add(AuditLog(username="cli", action="user_create", after={"username": username, "role": args.role}))
        print(f"Создан пользователь {username} ({args.role})")
        _print_totp(username, secret)
    elif args.cmd == "reset-2fa":
        secret = totp.new_secret()
        with db.session.begin() as s:
            u = _user(s, args.username.lower())
            u.totp_secret = secretbox.encrypt(secret, u.username, get_settings().admin_master_key)
            u.totp_last_step = 0
            s.execute(delete(AdminSession).where(AdminSession.user_id == u.id))
            s.add(AuditLog(username="cli", action="user_reset_2fa", after={"username": u.username}))
        _print_totp(args.username.lower(), secret)
    elif args.cmd == "unlock":
        with db.session.begin() as s:
            u = _user(s, args.username.lower())
            u.locked_until, u.failed_logins = None, 0
            s.add(AuditLog(username="cli", action="user_unlock", after={"username": u.username}))
        print("Блокировка снята")
    elif args.cmd == "users":
        with db.session() as s:
            for u in s.execute(select(AdminUser).order_by(AdminUser.username)).scalars():
                print(f"{u.username:20} {u.role:7} {'активен' if u.active else 'отключён'}")


if __name__ == "__main__":
    main()
