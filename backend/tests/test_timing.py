"""Время в маршруте: приезд и отъезд, «круглое» время, ужин перед спектаклем, разбор времени из текста."""
from __future__ import annotations

from datetime import date, time

import pytest

from app.catalog import get_catalog
from app.llm.parser import parse_trip_text
from app.models import TripRequest
from app.planner.engine import _minutes, build_plans

SAT, SUN = date(2026, 10, 31), date(2026, 11, 1)


def plans(**kw):
    req = TripRequest(budget_rub=kw.pop("budget_rub", 30000), date_from=kw.pop("date_from", SAT),
                      date_to=kw.pop("date_to", SUN), adults=2, **kw)
    res = build_plans(req, get_catalog())
    assert res.plans, res.deficit
    return res.plans


def test_afternoon_arrival_starts_after_arrival_and_skips_lunch():
    for p in plans(arrival_time=time(15, 0)):
        first, *rest = p.days[0].items
        assert (first.type, first.start, first.end) == ("transfer", "15:00", "15:30")
        # Маршрут через час после приезда; если до всех мест дольше получаса — на 5–10 минут позже
        assert 16 * 60 <= _minutes(rest[0].start) <= 16 * 60 + 10
        assert all(_minutes(it.start) >= 16 * 60 for it in rest)
        assert not any(it.meal == "lunch" for it in rest)


def test_first_place_starts_exactly_when_the_form_promises():
    # 14:20 + 1 час = 15:20, округляем до четверти часа: на сайте написано «маршрут с 15:30»
    for p in plans(arrival_time=time(14, 20)):
        first_real = next(it for it in p.days[0].items if it.type != "transfer")
        assert 15 * 60 + 30 <= _minutes(first_real.start) <= 15 * 60 + 40


def test_departure_cuts_last_day():
    for p in plans(departure_time=time(14, 0)):
        *rest, last = p.days[-1].items
        assert (last.type, last.end) == ("transfer", "14:00")
        assert all(_minutes(it.end) <= 12 * 60 + 30 for it in rest)
        assert not any(it.meal == "dinner" for it in rest)


def test_without_times_day_starts_at_ten_and_times_are_round():
    for p in plans():
        first_place = next(it for it in p.days[0].items if it.type != "transfer")
        assert first_place.start == "10:00"
        for d in p.days:
            assert not any(it.type == "transfer" for it in d.items)
            assert all(_minutes(it.start) % 5 == 0 for it in d.items)


def test_one_day_trip_needs_four_hours():
    with pytest.raises(ValueError):
        TripRequest(budget_rub=5000, date_from=SAT, date_to=SAT, arrival_time=time(10, 0),
                    departure_time=time(13, 0))


def test_dinner_before_theatre_is_not_lunch():
    found = False
    for p in plans(budget_rub=60000, interests=["history"]):
        for d in p.days:
            show = next((it for it in d.items if it.category == "theatre"), None)
            dinner = next((it for it in d.items if it.meal == "dinner"), None)
            if show and dinner:
                found = True
                assert _minutes(dinner.start) >= 16 * 60 + 30
    assert found


@pytest.mark.parametrize("text,arr,dep", [
    ("Приезжаем в 14:00, уезжаем в 18.30, вдвоём на выходные, 20 тысяч", time(14, 0), time(18, 30)),
    ("Приедем утром, обратный поезд в 21:40, 2 дня, 15000 р", time(9, 0), time(21, 40)),
    ("Прилетаем вечером, вылет обратно в 16, 3 дня", time(18, 0), time(16, 0)),
    ("Мы вдвоём на выходные, есть 20 тысяч", None, None),
    ("Приедем к 3 часам ночи", None, None),
])
def test_rules_parse_times(text, arr, dep):
    p = parse_trip_text(text, date(2026, 10, 28))
    assert (p.arrival_time, p.departure_time) == (arr, dep)
