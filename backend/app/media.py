"""Фото каталога, загруженные через админку.

Загрузка: только сотрудник (вход, CSRF), тело запроса = сам файл JPEG, PNG или WebP до 8 МБ.
Файл открывается Pillow с ограничением на размер (защита от «бомб» из сжатых картинок),
пересохраняется в JPEG не шире 1600 px: так удаляются EXIF и координаты съёмки,
а внутри файла не остаётся ничего, кроме картинки.
"""
from __future__ import annotations

import hashlib
import io

from fastapi import APIRouter, HTTPException, Path, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError

from app.db import Database, PhotoFile

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600
MAX_PIXELS = 40_000_000
ALLOWED_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class PhotoError(ValueError):
    pass


def process_upload(raw: bytes, content_type: str) -> tuple[bytes, int, int]:
    fmt = ALLOWED_TYPES.get(content_type.split(";")[0].strip().lower())
    if fmt is None:
        raise PhotoError("Подходят только JPEG, PNG и WebP")
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise PhotoError("Файл пустой или больше 8 МБ")
    try:
        with Image.open(io.BytesIO(raw), formats=[fmt]) as probe:
            probe.verify()
        img = Image.open(io.BytesIO(raw), formats=[fmt])
        if img.width * img.height > MAX_PIXELS or min(img.size) < 200:
            raise PhotoError("Нужно фото от 200 до 40 млн пикселей")
        img.load()
    except PhotoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as e:
        raise PhotoError("Файл не похож на фото или повреждён") from e
    img = ImageOps.exif_transpose(img).convert("RGB")   # учитываем поворот, затем выбрасываем EXIF
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=82, optimize=True, progressive=True)
    return out.getvalue(), img.width, img.height


def save_photo(db: Database, raw: bytes, content_type: str, username: str) -> tuple[str, int, int]:
    data, w, h = process_upload(raw, content_type)
    pid = hashlib.sha256(data).hexdigest()[:32]
    with db.session.begin() as s:
        if s.get(PhotoFile, pid) is None:
            s.add(PhotoFile(id=pid, data=data, width=w, height=h, created_by=username))
    return pid, w, h


public = APIRouter()


@public.get("/media/{photo_id}.jpg", include_in_schema=False)
async def media(request: Request, photo_id: str = Path(pattern=r"^[0-9a-f]{32}$")) -> Response:
    db: Database = request.app.state.db
    with db.session() as s:
        row = s.get(PhotoFile, photo_id)
        if row is None:
            raise HTTPException(404, "Фото не найдено")
        data = row.data
    # Адрес = хеш содержимого, поэтому файл можно кешировать навсегда
    return Response(data, media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=31536000, immutable",
                             "X-Content-Type-Options": "nosniff"})
