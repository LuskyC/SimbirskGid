"""Инварианты бюджетного движка на тысячах случайных запросов (property-based)."""
from __future__ import annotations

import math
from datetime import date, time, timedelta

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from app.models import TripRequest
from app.planner.engine import (
    EVENING_LATEST_END, MEAL_MIN, MIN_RESERVE_PCT, SwapError, _minutes, apply_hotel, apply_swap, build_plans,
    day_window, hotel_options, swap_alternatives, tickets_cost,
)

INTERESTS = ["history", "architecture", "volga_nature", "aviation", "food", "kids"]

def _make(budget, start, nights, adults, children, interests, pace, transport, needs, arrival, departure):
    if nights == 0 and arrival and departure and \
            (departure.hour * 60 + departure.minute) - (arrival.hour * 60 + arrival.minute) < 240:
        departure = None
    return TripRequest(
        budget_rub=budget, date_from=start, date_to=start + timedelta(days=nights), adults=adults,
        children=children, interests=interests, pace=pace, transport=transport, needs=needs,
        arrival_time=arrival, departure_time=departure)


_clock = st.builds(lambda m: time(m // 60, m % 60), st.integers(min_value=5 * 4, max_value=23 * 4).map(lambda q: q * 15))

trip_requests = st.builds(
    _make,
    arrival=st.one_of(st.none(), _clock),
    departure=st.one_of(st.none(), _clock.filter(lambda t: t.hour >= 6)),
    budget=st.integers(min_value=500, max_value=250_000),
    start=st.dates(min_value=date(2026, 10, 1), max_value=date(2027, 9, 30)),
    nights=st.integers(min_value=0, max_value=4),
    adults=st.integers(min_value=1, max_value=5),
    children=st.integers(min_value=0, max_value=3),
    interests=st.lists(st.sampled_from(INTERESTS), unique=True, max_size=4),
    pace=st.sampled_from(["calm", "active"]),
    transport=st.sampled_from(["walk", "public", "taxi", "car"]),
    needs=st.lists(st.sampled_from(["accessible", "vegetarian"]), unique=True),
)


def check_plan(plan, req, cat):
    bd = plan.breakdown
    # 1. Смета не превышает бюджет, сумма статей сходится
    assert plan.total_rub == bd.total
    assert plan.total_rub <= req.budget_rub
    assert plan.remaining_rub == req.budget_rub - plan.total_rub >= 0
    # Статьи сметы совпадают с суммой по расписанию
    items = [it for d in plan.days for it in d.items]
    assert bd.food_rub == sum(it.cost_rub for it in items if it.type == "restaurant")
    assert bd.tickets_rub == sum(it.cost_rub for it in items if it.type == "place")
    assert bd.transport_rub == sum(d.transport_rub for d in plan.days)
    # Жильё
    if req.nights == 0:
        assert plan.hotel is None and bd.accommodation_rub == 0
    else:
        h = cat.get(plan.hotel.hotel_id)
        assert plan.hotel.nights == req.nights
        assert plan.hotel.rooms * h.room_capacity >= req.people
        assert bd.accommodation_rub == h.price_per_night.adult_rub * plan.hotel.rooms * req.nights
    assert len(plan.days) == req.days
    seen = set()
    for d in plan.days:
        assert d.date == req.date_from + timedelta(days=d.day_number - 1)
        begin, day_end = day_window(req, d.day_number - 1)
        prev_end = 0
        for it in d.items:
            start, end = _minutes(it.start), _minutes(it.end)
            # Время идёт вперёд и не пересекается
            assert start >= prev_end and end > start
            prev_end = end
            if it.type == "transfer":
                assert it.cost_rub == 0
                continue
            # Время на «круглой» сетке, всё внутри рамок дня (после приезда и до отъезда)
            assert start % 5 == 0, it.start
            if it.category == "excursion":
                assert start % 30 == 0, it.start
            if it.meal != "breakfast":
                assert start >= begin, (it.title, it.start, begin)
            assert end <= day_end, (it.title, it.end, day_end)
            if it.meal == "dinner":
                assert start >= 16 * 60 + 30, it.start  # ужин, а не поздний обед
            if it.entity_id is None:
                continue
            e = cat.get(it.entity_id)
            # 5. Любой ID существует в каталоге
            assert e is not None
            # 2. Все точки дня на одном берегу (завтрак у гостиницы не считается)
            if it.meal != "breakfast":
                assert e.bank == d.bank, (it.title, d.bank)
            # 3. Часы работы
            from app.planner.engine import as_time
            assert e.is_open(d.date, as_time(start), as_time(end)), (it.title, d.date, it.start)
            if it.type == "place":
                # 4. Места не повторяются
                assert it.entity_id not in seen
                seen.add(it.entity_id)
                if "accessible" in req.needs:
                    assert e.accessible
                assert it.cost_rub == tickets_cost(e, req)
                if plan.strategy == "economy":
                    assert it.cost_rub <= 600 * req.people  # эконом не берёт дорогие экскурсии
                assert end <= EVENING_LATEST_END
            else:
                assert end - start == MEAL_MIN[it.meal]
                if "vegetarian" in req.needs:
                    assert e.vegetarian
        # Не больше одной экскурсии с гидом в день
        assert sum(1 for it in d.items if it.category == "excursion") <= 1
    if req.arrival_time is not None:
        first = plan.days[0].items[0]
        assert first.type == "transfer" and first.title == "Приезд в Ульяновск"
    if req.departure_time is not None:
        last = plan.days[-1].items[-1]
        assert last.type == "transfer" and last.title == "Отъезд"
        assert last.end == f"{req.departure_time.hour:02d}:{req.departure_time.minute:02d}"
    # Минимальный резерв всегда есть
    assert bd.accommodation_rub + bd.food_rub + bd.tickets_rub + bd.transport_rub \
        + math.ceil(req.budget_rub * MIN_RESERVE_PCT) <= req.budget_rub


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(req=trip_requests)
def test_invariants(req, catalog):
    res = build_plans(req, catalog)
    ids = [p.plan_id for p in res.plans]
    assert len(ids) == len(set(ids))
    for s in ("economy", "balanced", "comfort"):
        variants = [p for p in res.plans if p.strategy == s]
        assert len(variants) <= 3
        assert [v.variant for v in variants] == list(range(1, len(variants) + 1))
        # Маршруты одной стратегии живут в одном жилье
        assert len({v.hotel.hotel_id if v.hotel else None for v in variants}) <= 1
    for plan in res.plans:
        check_plan(plan, req, catalog)
        assert plan.route_title
    for u in res.unavailable:
        assert u.extra_needed_rub >= 1
    if not res.plans:
        assert res.deficit is not None
        assert res.deficit.min_budget_rub > req.budget_rub
    else:
        assert res.deficit is None


@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(req=trip_requests, data=st.data())
def test_swap_keeps_invariants(req, catalog, data):
    res = build_plans(req, catalog)
    if not res.plans:
        return
    plan = data.draw(st.sampled_from(res.plans))
    day = data.draw(st.sampled_from(plan.days))
    if not day.items:
        return
    idx = data.draw(st.integers(min_value=0, max_value=len(day.items) - 1))
    try:
        alts = swap_alternatives(plan, req, catalog, day.day_number, idx)
    except SwapError:
        return
    for alt in alts:
        if alt["fits"]:
            new = apply_swap(plan, req, catalog, day.day_number, idx, alt["entity_id"])
            check_plan(new, req, catalog)
        else:
            try:
                apply_swap(plan, req, catalog, day.day_number, idx, alt["entity_id"])
            except SwapError:
                pass
            else:
                raise AssertionError("Замена сверх бюджета должна отклоняться")


def test_low_budget_gives_honest_deficit(catalog):
    req = TripRequest(budget_rub=2500, date_from=date(2026, 10, 16), date_to=date(2026, 10, 19))
    res = build_plans(req, catalog)
    assert res.plans == []
    assert res.deficit is not None
    assert "недостаточно" in res.deficit.message
    assert res.deficit.min_budget_rub > 2500


def test_aviation_lover_gets_aviation_museum(catalog):
    req = TripRequest(budget_rub=8000, date_from=date(2026, 10, 17), date_to=date(2026, 10, 17),
                      interests=["aviation"])
    res = build_plans(req, catalog)
    ids = {it.entity_id for p in res.plans for d in p.days for it in d.items}
    assert "aviation-museum" in ids


def test_monday_museums_closed(catalog):
    monday = date(2026, 10, 19)
    assert monday.weekday() == 0
    req = TripRequest(budget_rub=30000, date_from=monday, date_to=monday, interests=["history"])
    res = build_plans(req, catalog)
    for p in res.plans:
        for it in p.days[0].items:
            e = catalog.get(it.entity_id) if it.entity_id else None
            if e is not None and it.type == "place":
                assert e.hours_on(monday) is not None


def test_deterministic(catalog):
    req = TripRequest(budget_rub=25000, date_from=date(2026, 11, 6), date_to=date(2026, 11, 8), adults=2,
                      interests=["history", "volga_nature"])
    a = build_plans(req, catalog).model_dump()
    b = build_plans(req, catalog).model_dump()
    assert a == b



@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(req=trip_requests, data=st.data())
def test_hotel_change_keeps_invariants(req, catalog, data):
    res = build_plans(req, catalog, max_variants=1)
    plans = [p for p in res.plans if p.hotel]
    if not plans:
        return
    plan = data.draw(st.sampled_from(plans))
    options = hotel_options(plan, req, catalog)
    assert plan.hotel.hotel_id not in {o["hotel_id"] for o in options}
    places_before = [it.entity_id for d in plan.days for it in d.items if it.type == "place"]
    for o in options[:4]:
        if o["fits"]:
            new = apply_hotel(plan, req, catalog, o["hotel_id"])
            check_plan(new, req, catalog)
            assert new.hotel.hotel_id == o["hotel_id"]
            # Места те же, меняются только жильё, завтраки и дорога
            assert [it.entity_id for d in new.days for it in d.items if it.type == "place"] == places_before
            assert new.total_rub - new.breakdown.reserve_rub - (plan.total_rub - plan.breakdown.reserve_rub) \
                == o["delta_rub"]
        else:
            try:
                apply_hotel(plan, req, catalog, o["hotel_id"])
            except SwapError:
                pass
            else:
                raise AssertionError("Жильё сверх бюджета должно отклоняться")


def test_variants_differ_and_experiences_used(catalog):
    req = TripRequest(budget_rub=40000, date_from=date(2026, 10, 22), date_to=date(2026, 10, 24), adults=2,
                      interests=["architecture", "history"])
    res = build_plans(req, catalog)
    balanced = [p for p in res.plans if p.strategy == "balanced"]
    assert len(balanced) >= 2
    a, b = ({it.entity_id for d in p.days for it in d.items if it.type == "place"} for p in balanced[:2])
    assert len(a & b) / len(b) <= 0.6
    # Платные впечатления: в сбалансированном плане есть экскурсия с гидом или спектакль
    cats = {it.category for d in balanced[0].days for it in d.items}
    assert cats & {"excursion", "theatre"}
