"""Каталог: устойчивость к записям, которые не проходят проверку, и понятное сообщение без жилья."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

from app.catalog import CatalogService, get_catalog
from app.db import CatalogEntity, Database
from app.models import TripRequest
from app.planner.engine import build_plans


def test_reload_keeps_working_catalog_when_rows_fail_validation():
    svc = CatalogService(Database("sqlite://", create_tables=True))
    svc.seed_if_empty()
    before = svc.reload()
    with svc.db.session.begin() as s:
        for row in s.query(CatalogEntity).filter(CatalogEntity.kind == "hotel"):
            # Так видит базу старый процесс сайта после обновления: незнакомое поле
            row.data = {**row.data, "field_from_newer_version": [1]}
            row.version += 1
    after = svc.reload()
    assert len(after.hotels) == len(before.hotels) > 0


def test_deficit_without_hotels_does_not_blame_budget():
    cat = replace(get_catalog(), hotels=())
    req = TripRequest(budget_rub=45000, date_from=date(2026, 10, 21), date_to=date(2026, 10, 23), adults=2,
                      children=1, interests=["kids"])
    r = build_plans(req, cat)
    assert not r.plans and r.deficit is not None
    assert "жилья" in r.deficit.message and "Бюджет здесь ни при чём" in r.deficit.message
    assert "45" not in r.deficit.message
