"""Одноразовые коды двухфакторного входа по RFC 6238 (TOTP: HMAC-SHA1, 6 цифр, шаг 30 секунд).

Своя реализация на стандартной библиотеке, без внешних пакетов: меньше зависимостей с
непроверенным происхождением. Совместима с приложениями-аутентификаторами (Яндекс Ключ и др.).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6
WINDOW = 1  # допускаем расхождение часов на один шаг в каждую сторону


def new_secret() -> str:
    """160 бит случайности (рекомендация RFC 4226), base32 без '='."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    s = secret.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP)


def verify(secret: str, code: str, last_step: int, now: float | None = None) -> int | None:
    """Номер шага, на котором код совпал, или None.

    Шаги не новее last_step отвергаются: один и тот же код нельзя использовать дважды.
    """
    if not (isinstance(code, str) and len(code) == DIGITS and code.isdigit()):
        return None
    base = current_step(now)
    matched = None
    for step in range(base - WINDOW, base + WINDOW + 1):
        # Проверяем все шаги окна без раннего выхода: время ответа не зависит от совпадения
        if hmac.compare_digest(code_at(secret, step), code) and step > last_step:
            matched = step
    return matched


def provisioning_uri(secret: str, username: str, issuer: str = "Симбирск Гид") -> str:
    label = quote(f"{issuer}:{username}")
    return (f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP}")
