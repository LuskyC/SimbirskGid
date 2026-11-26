"""Хранение сохранённых планов.

В таблице нет персональных данных: только случайный токен, параметры поездки
(бюджет, даты, интересы) и сами планы. Токен 128 бит, перебор бесполезен.
"""
from __future__ import annotations

import json
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select, text

from app.db import Database, SavedPlan, aware, utcnow
from app.models import PlanningResult

TOKEN_BYTES = 16  # 128 бит


def count_activity(session, *, visits=0, calculations=0):
    day = (utcnow() + timedelta(hours=4)).date()  # Ульяновск
    session.execute(text("""
        INSERT INTO visitor_days (day, visits, calculations) VALUES (:day, :visits, :calculations)
        ON CONFLICT (day) DO UPDATE SET visits = visitor_days.visits + excluded.visits,
            calculations = visitor_days.calculations + excluded.calculations
    """), {"day": day, "visits": visits, "calculations": calculations})


class PlanStore:
    def __init__(self, db: Database | str, ttl_days: int, max_plans: int = 50_000) -> None:
        self.db = db if isinstance(db, Database) else Database(db, create_tables=True)
        self._session = self.db.session
        self.ttl = timedelta(days=ttl_days)
        self.max_plans = max_plans
        self._saves = 0

    def save(self, result: PlanningResult) -> str:
        token = secrets.token_urlsafe(TOKEN_BYTES)
        now = utcnow()
        with self._session.begin() as s:
            count_activity(s, calculations=1)
            s.add(SavedPlan(token=token, payload=result.model_dump_json(), created_at=now,
                            expires_at=now + self.ttl))
        self._saves += 1
        if self._saves % 200 == 0:
            self.trim()
        return token

    def trim(self) -> int:
        """Держит число планов в пределах потолка: сверх него удаляются самые старые (защита диска)."""
        with self._session.begin() as s:
            total = s.execute(select(func.count()).select_from(SavedPlan)).scalar_one()
            extra = total - self.max_plans
            if extra <= 0:
                return 0
            old = s.execute(select(SavedPlan.token).order_by(SavedPlan.created_at).limit(extra)).scalars().all()
            s.execute(delete(SavedPlan).where(SavedPlan.token.in_(old)))
            return len(old)

    def get(self, token: str) -> PlanningResult | None:
        with self._session() as s:
            row = s.get(SavedPlan, token)
            if row is None or aware(row.expires_at) < utcnow():
                return None
            return PlanningResult.model_validate(json.loads(row.payload))

    def update(self, token: str, result: PlanningResult) -> None:
        with self._session.begin() as s:
            row = s.get(SavedPlan, token)
            if row is None:
                raise KeyError(token)
            row.payload = result.model_dump_json()

    def delete(self, token: str) -> bool:
        with self._session.begin() as s:
            res = s.execute(delete(SavedPlan).where(SavedPlan.token == token))
            return bool(res.rowcount)

    def purge_expired(self) -> int:
        with self._session.begin() as s:
            res = s.execute(delete(SavedPlan).where(SavedPlan.expires_at < utcnow()))
            return res.rowcount or 0
