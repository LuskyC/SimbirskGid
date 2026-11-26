"""Оценка расстояний, времени и стоимости переездов.

Это базовая реализация без внешних сервисов: расстояние по прямой
с коэффициентом извилистости. Интерфейс ``Router`` позволяет позже подставить
собственный OSRM/Valhalla, не меняя движок.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Protocol

Mode = Literal["walk", "public", "taxi", "car"]

DETOUR = 1.3            # улицы не идут по прямой
WALK_KMH = 4.5
PUBLIC_KMH = 18.0
PUBLIC_WAIT_MIN = 10
CAR_KMH = 28.0
CAR_OVERHEAD_MIN = 5
BRIDGE_EXTRA_MIN = 30   # пробки на Императорском/Президентском мосту
WALK_MAX_KM = 1.5       # короче этого всегда идём пешком


@dataclass(frozen=True)
class Tariffs:
    """Демо-тарифы, задаются в настройках. Реальные значения нужно проверить."""
    public_ride_rub: int = 35
    taxi_base_rub: int = 150
    taxi_per_km_rub: int = 25
    car_per_km_rub: int = 10


@dataclass(frozen=True)
class Leg:
    km: float
    minutes: int
    mode: Mode
    cost_rub: int
    crosses_volga: bool


class Router(Protocol):
    def leg(self, a: tuple[float, float], b: tuple[float, float], *, preferred: Mode,
            people: int, crosses_volga: bool) -> Leg: ...


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


class StraightLineRouter:
    def __init__(self, tariffs: Tariffs | None = None) -> None:
        self.t = tariffs or Tariffs()

    def leg(self, a, b, *, preferred: Mode, people: int, crosses_volga: bool) -> Leg:
        km = round(haversine_km(a, b) * DETOUR, 2)
        if km <= WALK_MAX_KM and not crosses_volga:
            return Leg(km, max(1, round(km / WALK_KMH * 60)), "walk", 0, False)
        mode: Mode = "public" if preferred == "walk" else preferred
        extra = BRIDGE_EXTRA_MIN if crosses_volga else 0
        if mode == "public":
            minutes = round(km / PUBLIC_KMH * 60) + PUBLIC_WAIT_MIN + extra
            cost = self.t.public_ride_rub * people
        elif mode == "taxi":
            cars = math.ceil(people / 4)
            minutes = round(km / CAR_KMH * 60) + CAR_OVERHEAD_MIN + extra
            cost = cars * (self.t.taxi_base_rub + math.ceil(km * self.t.taxi_per_km_rub))
        else:  # car
            minutes = round(km / CAR_KMH * 60) + CAR_OVERHEAD_MIN + extra
            cost = math.ceil(km * self.t.car_per_km_rub)
        return Leg(km, minutes, mode, cost, crosses_volga)
