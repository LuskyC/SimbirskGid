"""Каталог: модель в памяти, загрузка из базы данных и из JSON.

Источник правды в работающем сервисе: таблица catalog_entities (редактируется в админке).
JSON-файлы в data/ служат начальными данными: при первом запуске пустая база заполняется
из них. Каждая запись проверяется Pydantic: битая запись не попадает в план туриста.

Для планирования используются только активные записи. Архивные остаются доступны по id,
чтобы старые сохранённые планы продолжали открываться.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select

from app.models import Hotel, Place, Restaurant

log = logging.getLogger("guide.catalog")

DATA_DIR = Path(__file__).parent / "data"
MODELS = {"place": Place, "hotel": Hotel, "restaurant": Restaurant}
FILES = {"place": "places", "hotel": "hotels", "restaurant": "restaurants"}


@dataclass(frozen=True)
class Catalog:
    places: tuple[Place, ...]
    hotels: tuple[Hotel, ...]
    restaurants: tuple[Restaurant, ...]
    archived: tuple = ()
    _by_id: dict = field(default_factory=dict, compare=False, repr=False)

    def __post_init__(self) -> None:
        index: dict = {}
        for item in (*self.places, *self.hotels, *self.restaurants, *self.archived):
            if item.id in index:
                raise ValueError(f"Повторяющийся id в каталоге: {item.id}")
            index[item.id] = item
        object.__setattr__(self, "_by_id", index)

    def get(self, entity_id: str):
        return self._by_id.get(entity_id)

    def __contains__(self, entity_id: str) -> bool:
        return entity_id in self._by_id


def validate_entity(kind: str, data: dict):
    """Проверка записи моделью её вида. Бросает ValidationError или KeyError."""
    model = MODELS[kind]
    return model.model_validate({**data, "kind": kind})


def load_json_entities() -> list[tuple[str, dict]]:
    out = []
    for kind, name in FILES.items():
        raw = json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))
        for row in raw:
            out.append((kind, row))
    return out


def _build(rows: list[tuple[str, dict, bool]], errors: list[str] | None = None) -> Catalog:
    active = {"place": [], "hotel": [], "restaurant": []}
    archived = []
    for kind, data, is_active in rows:
        try:
            e = validate_entity(kind, data)
        except (ValidationError, KeyError) as exc:
            log.error("Пропущена некорректная запись каталога %s: %s", data.get("id"), type(exc).__name__)
            if errors is not None:
                errors.append(str(data.get("id")))
            continue
        (active[kind] if is_active else archived).append(e)
    return Catalog(places=tuple(active["place"]), hotels=tuple(active["hotel"]),
                   restaurants=tuple(active["restaurant"]), archived=tuple(archived))


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    """Каталог из JSON-файлов (начальные данные, тесты)."""
    return _build([(k, d, True) for k, d in load_json_entities()])


class CatalogService:
    """Каталог из базы с кешем в памяти.

    После правки в админке вызывается reload(). Если сервис запущен в нескольких процессах,
    остальные замечают изменение по «ревизии» таблицы (проверка не чаще раза в check_seconds).
    """

    def __init__(self, db, check_seconds: float = 5.0) -> None:
        self.db = db
        self.check_seconds = check_seconds
        self._lock = threading.Lock()
        self._catalog: Catalog | None = None
        self._revision: tuple | None = None
        self._checked_at = 0.0

    def _current_revision(self, s) -> tuple:
        from app.db import CatalogEntity
        row = s.execute(select(func.count(CatalogEntity.id), func.coalesce(func.sum(CatalogEntity.version), 0),
                               func.max(CatalogEntity.updated_at))).one()
        return tuple(str(x) for x in row)

    def seed_if_empty(self) -> int:
        from app.db import CatalogEntity
        with self.db.session.begin() as s:
            if s.execute(select(CatalogEntity.id).limit(1)).first() is not None:
                return 0
            rows = load_json_entities()
            for kind, raw in rows:
                # Начальные данные тоже проверяются и хранятся в нормализованном виде
                data = validate_entity(kind, raw).model_dump(mode="json", exclude={"kind"})
                s.add(CatalogEntity(id=data["id"], kind=kind, data=data, active=True, version=1, updated_by="seed"))
            log.info("Каталог заполнен начальными данными: %d записей", len(rows))
            return len(rows)

    def add_missing(self) -> int:
        """Добавляет записи из JSON, которых ещё нет в базе (новые места из обновления проекта).

        Существующие записи не трогает: их правят сотрудники в админке.
        """
        from app.db import AuditLog, CatalogEntity
        added = 0
        with self.db.session.begin() as s:
            have = set(s.execute(select(CatalogEntity.id)).scalars())
            for kind, raw in load_json_entities():
                if raw["id"] in have:
                    continue
                try:
                    data = validate_entity(kind, raw).model_dump(mode="json", exclude={"kind"})
                except (ValidationError, KeyError) as exc:
                    log.error("Пропущена запись из JSON %s: %s", raw.get("id"), type(exc).__name__)
                    continue
                s.add(CatalogEntity(id=data["id"], kind=kind, data=data, active=True, version=1, updated_by="import"))
                s.add(AuditLog(username="system", action="import", entity_id=data["id"], after=data))
                added += 1
        if added:
            log.info("Добавлено новых записей каталога из обновления: %d", added)
        return added

    FILLABLE = ("photos", "links", "sources")

    def fill_photos(self) -> int:
        """Добавляет из JSON фото, ссылки и источники записям, у которых этих полей ещё нет. Остальное не трогает:
        правки сотрудников сохраняются, а пустые поля получают данные из обновления проекта."""
        from app.db import AuditLog, CatalogEntity, utcnow
        filled = 0
        with self.db.session.begin() as s:
            rows = {r.id: r for r in s.execute(select(CatalogEntity)).scalars()}
            for kind, raw in load_json_entities():
                row = rows.get(raw["id"])
                if row is None or row.kind != kind:
                    continue
                patch = {f: raw[f] for f in self.FILLABLE if raw.get(f) and not row.data.get(f)}
                if not patch:
                    continue
                try:
                    data = validate_entity(kind, {**row.data, **patch}).model_dump(mode="json", exclude={"kind"})
                except (ValidationError, KeyError) as exc:
                    log.error("Данные из JSON не подошли для %s: %s", raw["id"], type(exc).__name__)
                    continue
                before = {f: row.data.get(f, []) for f in patch}
                row.data, row.version, row.updated_at = data, row.version + 1, utcnow()
                s.add(AuditLog(username="system", action="import", entity_id=row.id,
                               before=before, after={f: data[f] for f in patch}))
                filled += 1
        if filled:
            log.info("Добавлены фото и ссылки к записям каталога: %d", filled)
        return filled

    def reload(self) -> Catalog:
        from app.db import CatalogEntity
        with self.db.session() as s:
            revision = self._current_revision(s)
            rows = [(r.kind, r.data, r.active) for r in s.execute(select(CatalogEntity)).scalars()]
        errors: list[str] = []
        cat = _build(rows, errors)
        with self._lock:
            if errors and self._catalog is not None:
                # Записи из базы не проходят проверку. Чаще всего это значит, что базу уже обновила
                # новая версия сайта, а этот процесс ещё старый. Оставляем рабочий каталог,
                # чтобы туристы не получили планы без жилья и мест.
                log.critical("Каталог не обновлён: %d записей не прошли проверку (%s). Если запущено "
                             "несколько окон сайта, закройте все и запустите start-site.bat заново.",
                             len(errors), ", ".join(errors[:5]))
                self._revision, self._checked_at = revision, time.monotonic()
                return self._catalog
            self._catalog, self._revision, self._checked_at = cat, revision, time.monotonic()
        return cat

    def get(self) -> Catalog:
        cat = self._catalog
        if cat is None:
            return self.reload()
        if time.monotonic() - self._checked_at >= self.check_seconds:
            with self.db.session() as s:
                revision = self._current_revision(s)
            if revision != self._revision:
                return self.reload()
            self._checked_at = time.monotonic()
        return cat
