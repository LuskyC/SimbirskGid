"""Шифрование ключей 2FA в базе (AES-256-GCM).

Ключ шифрования задаётся переменной GUIDE_ADMIN_SECRET_KEY и в базе не хранится. Если утечёт
только дамп базы или резервная копия, ключами 2FA воспользоваться нельзя.
Имя пользователя связано с шифротекстом (AAD): чужой секрет нельзя подставить другому сотруднику.
"""
from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PREFIX = "v1:"
MIN_KEY_LENGTH = 32


class SecretKeyError(RuntimeError):
    pass


def _derive(master: str) -> bytes:
    if len(master) < MIN_KEY_LENGTH:
        raise SecretKeyError(f"GUIDE_ADMIN_SECRET_KEY короче {MIN_KEY_LENGTH} символов")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"guide-totp-v1").derive(master.encode())


def is_encrypted(value: str) -> bool:
    return value.startswith(PREFIX)


def encrypt(secret: str, username: str, master: str | None) -> str:
    """Без ключа возвращает секрет как есть (разработка); в продакшене ключ обязателен."""
    if not master:
        return secret
    nonce = os.urandom(12)
    ct = AESGCM(_derive(master)).encrypt(nonce, secret.encode(), username.encode())
    return PREFIX + base64.urlsafe_b64encode(nonce + ct).decode()


def decrypt(stored: str, username: str, master: str | None) -> str:
    if not is_encrypted(stored):
        return stored
    if not master:
        raise SecretKeyError("Ключ 2FA зашифрован, но GUIDE_ADMIN_SECRET_KEY не задан")
    raw = base64.urlsafe_b64decode(stored[len(PREFIX):])
    return AESGCM(_derive(master)).decrypt(raw[:12], raw[12:], username.encode()).decode()
