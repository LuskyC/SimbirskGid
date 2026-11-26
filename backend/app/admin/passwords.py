"""Пароли сотрудников: Argon2id (победитель Password Hashing Competition, RFC 9106)."""
from __future__ import annotations

from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_ph = PasswordHasher()  # параметры по умолчанию соответствуют профилю RFC 9106 с низким расходом памяти

MIN_LENGTH = 12
MAX_LENGTH = 256


class WeakPassword(ValueError):
    pass


def check_strength(password: str, username: str = "") -> None:
    if len(password) < MIN_LENGTH:
        raise WeakPassword(f"Пароль должен быть не короче {MIN_LENGTH} символов")
    if len(password) > MAX_LENGTH:
        raise WeakPassword("Слишком длинный пароль")
    if username and username.lower() in password.lower():
        raise WeakPassword("Пароль не должен содержать логин")
    if len(set(password)) < 6:
        raise WeakPassword("Пароль слишком однообразный")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _ph.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _ph.check_needs_rehash(stored_hash)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """Хеш для проверки несуществующего логина: время ответа одинаковое, логины не перебрать."""
    return _ph.hash("dummy-password-for-timing")
