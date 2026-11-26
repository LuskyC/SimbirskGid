"""Бюджетный движок: детерминированная сборка планов поездки.

Главные инварианты (проверяются тестами на тысячах случайных запросов):
  1. Смета = жильё + еда + билеты + транспорт + резерв <= бюджет.
  2. Все точки одного дня находятся на одном берегу Волги.
  3. Место посещается только в часы работы.
  4. Ни одно место не повторяется внутри плана.
  5. Любой entity_id существует в каталоге.

Языковая модель сюда не допускается: движок не зависит от LLM.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from typing import Iterable, Literal

from app.catalog import Catalog
from app.models import (
    BANK_BY_ZONE, ZONE_TITLES, Breakdown, BudgetDeficit, DayPlan, Hotel, HotelChoice, Place, PlanningResult,
    Restaurant, ScheduleItem, TripPlan, TripRequest, UnavailableStrategy, Zone,
)
from app.planner.geo import Leg, Router, StraightLineRouter, haversine_km

Bank = Literal["right", "left"]
StrategyKey = Literal["economy", "balanced", "comfort"]

DAY_START = 10 * 60
BREAKFAST_AT = 9 * 60
LUNCH_EARLIEST = 12 * 60 + 30
LUNCH_LATEST_END = 15 * 60 + 30
DINNER_AT = 18 * 60 + 30
LAST_PLACE_END = 19 * 60
MEAL_MIN = {"breakfast": 40, "lunch": 60, "dinner": 90}
MIN_RESERVE_PCT = 0.03
EVENING_LATEST_END = 22 * 60
EARLY_DINNER = 16 * 60 + 30      # раньше ужин перед спектаклем не ставим: это поздний обед, а не ужин
ARRIVAL_BUFFER_MIN = 60          # от поезда или самолёта до первого места: дорога, оставить вещи
DEPARTURE_BUFFER_MIN = 90        # от последнего пункта до отъезда: забрать вещи, доехать, запас
DAY_LIMIT = 23 * 60 + 30
LATEST_DINNER = 21 * 60 + 30     # позже ужин не планируем
EXPERIENCE_CATEGORIES = {"excursion", "theatre"}
AVOID_PENALTY = 6.0       # штраф месту, уже показанному в другом маршруте той же стратегии
MAX_OVERLAP = 0.6         # маршрут, совпадающий с предыдущими больше чем на 60%, не показываем
ROUTE_ORDER = {"aviation": 0, "museum": 1, "architecture": 2, "nature": 3, "monument": 4}
ROUTE_LABEL = {"museum": "Музеи", "architecture": "Архитектура", "nature": "Волга и парки",
               "aviation": "Авиация", "monument": "Памятники", "excursion": "С гидом", "theatre": "Театр"}
PLACES_PER_DAY = {"calm": 3, "active": 5}
CITY_CENTER = (54.3175, 48.4040)  # Новый Венец: старт однодневной поездки без ночёвки
FALLBACK_MEAL_RUB = 450          # оценка, если рядом нет заведения из каталога


@dataclass(frozen=True)
class Strategy:
    key: StrategyKey
    title: str
    hotel_categories: tuple[str, ...]
    hotel_order: Literal["best", "cheapest"]
    tier_options: tuple[tuple[int, ...], ...]  # варианты допустимых уровней кафе, от желаемого к экономному
    max_paid_per_day: int
    min_paid_per_day: int
    reserve_pct: float
    free_bonus: float = 0.0
    experience_bonus: float = 0.0  # насколько охотно план берёт экскурсии с гидом и спектакли
    max_per_person: int | None = None  # потолок цены места на человека (эконом не берёт дорогие экскурсии)


STRATEGIES: tuple[Strategy, ...] = (
    Strategy("economy", "Эконом", ("hostel", "apartments", "hotel_3"), "cheapest", ((1,),), 1, 0, 0.05, free_bonus=1.5,
             max_per_person=600),
    Strategy("balanced", "Сбалансированный", ("hotel_3", "apartments"), "best", ((2, 1), (1,)), 3, 1, 0.07,
             experience_bonus=1.5),
    Strategy("comfort", "Комфорт и гастрономия", ("hotel_4",), "best", ((3, 2), (2,)), 4, 1, 0.08,
             experience_bonus=3.0),
)


def rub(n: int) -> str:
    """1234567 -> '1 234 567 ₽' (неразрывные пробелы)."""
    return f"{n:,}".replace(",", "\u00a0") + "\u00a0₽"


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def ceil_to(minutes: int, step: int = 5) -> int:
    """Время начала округляем вверх: 10:01 -> 10:05. Остаток минут становится запасом на дорогу."""
    return -(-minutes // step) * step


def _mins(t: time) -> int:
    return t.hour * 60 + t.minute


def day_window(req: TripRequest, idx: int) -> tuple[int, int]:
    """Рамки дня: с какого времени можно ставить места и к какому всё должно закончиться."""
    begin, end = DAY_START, DAY_LIMIT
    if idx == 0 and req.arrival_time is not None:
        begin = max(DAY_START, ceil_to(_mins(req.arrival_time) + ARRIVAL_BUFFER_MIN, 15))
    if idx == req.days - 1 and req.departure_time is not None:
        end = _mins(req.departure_time) - DEPARTURE_BUFFER_MIN
    return begin, end


def as_time(minutes: int) -> time:
    minutes = min(minutes, 23 * 60 + 59)
    return time(minutes // 60, minutes % 60)


def pos(x) -> tuple[float, float]:
    return (x.lat, x.lon)


def tickets_cost(p: Place, req: TripRequest) -> int:
    if p.price_per == "group":
        # Экскурсия с гидом: цена за группу, большая компания берёт несколько групп
        return p.price.adult_rub * math.ceil(req.people / (p.group_max or 1))
    return p.price.adult_rub * req.adults + p.price.child_rub * req.children


def meal_cost(r: Restaurant, req: TripRequest) -> int:
    return r.avg_bill.adult_rub * req.people


@dataclass
class _DayResult:
    day: DayPlan
    food: int
    tickets: int
    used_demo: bool


@dataclass
class _Ctx:
    req: TripRequest
    cat: Catalog
    router: Router
    strategy: Strategy
    tiers: tuple[int, ...]
    paid_limit: int
    hotel: Hotel | None
    scores: dict[str, float] = field(default_factory=dict)
    used_restaurants: dict[str, int] = field(default_factory=dict)


def _score(p: Place, req: TripRequest, s: Strategy) -> float:
    match = len(set(p.interests) & set(req.interests))
    score = p.rating + 3.0 * match
    if p.price.adult_rub == 0:
        score += s.free_bonus
    if p.category in EXPERIENCE_CATEGORIES:
        score += s.experience_bonus
    return score


def _rooms(hotel: Hotel, req: TripRequest) -> int:
    return max(1, math.ceil(req.people / hotel.room_capacity))


def _hotel_cost(hotel: Hotel, req: TripRequest) -> int:
    return hotel.price_per_night.adult_rub * _rooms(hotel, req) * req.nights


def _hotel_candidates(cat: Catalog, req: TripRequest, s: Strategy) -> list[Hotel]:
    hotels = [h for h in cat.hotels if h.category in s.hotel_categories]
    if "accessible" in req.needs:
        hotels = [h for h in hotels if h.accessible] or hotels  # демо-каталог пока без пометок
    if s.hotel_order == "cheapest":
        hotels.sort(key=lambda h: (_hotel_cost(h, req), -h.rating))
    else:
        hotels.sort(key=lambda h: (-h.rating, _hotel_cost(h, req)))
    return hotels


# ---------------------------------------------------------------------------
# Сборка одного дня
# ---------------------------------------------------------------------------

def _find_restaurant(ctx: _Ctx, meal: str, at: int, near: tuple[float, float], bank: Bank,
                     d: date) -> Restaurant | None:
    dur = MEAL_MIN[meal]
    veg = "vegetarian" in ctx.req.needs
    cands = []
    for r in ctx.cat.restaurants:
        repeat = ctx.used_restaurants.get(r.id, 0)
        if meal not in r.meal_types or r.bank != bank:
            continue
        if veg and not r.vegetarian:
            continue
        if not r.is_open(d, as_time(at), as_time(at + dur)):
            continue
        km = haversine_km(near, pos(r))
        allowed = r.tier in ctx.tiers
        pref = ctx.tiers.index(r.tier) if allowed else 9
        cands.append(((not allowed, pref, km > 1.5, repeat, r.avg_bill.adult_rub if not allowed else 0, km, r.id), r))
    if not cands:
        return None
    cands.sort(key=lambda c: c[0])
    return cands[0][1]


def _build_day(ctx: _Ctx, idx: int, d: date, day_zone: Zone, used: set[str]) -> _DayResult:
    req, router = ctx.req, ctx.router
    hotel = ctx.hotel
    bank: Bank = BANK_BY_ZONE[day_zone]
    home = pos(hotel) if hotel else CITY_CENTER
    home_bank: Bank = hotel.bank if hotel else "right"
    cur, cur_bank = home, home_bank
    begin, day_end = day_window(req, idx)
    place_end = min(LAST_PLACE_END, day_end)
    # Турист выходит за полчаса до начала дня, чтобы первое место начиналось ровно в начало
    # (10:00 или «через час после приезда»), а не «в начало плюс дорога». В день приезда
    # begin не раньше приезда + 60 мин, так что на вокзал-гостиницу остаётся не меньше получаса.
    ready = begin - 30
    t = ready
    items: list[ScheduleItem] = []
    transport = food = tickets = 0
    demo = False

    if idx == 0 and req.arrival_time is not None:
        arr = _mins(req.arrival_time)
        note = (f"Дорога до гостиницы «{hotel.title}»: вещи можно оставить на ресепшене, заселение обычно с 14:00"
                if hotel else "Дорога в центр города")
        items.append(ScheduleItem(start=hhmm(arr), end=hhmm(min(ready, arr + ARRIVAL_BUFFER_MIN)),
                                  type="transfer", title="Приезд в Ульяновск", cost_rub=0, note=note))

    def go(target: tuple[float, float], target_bank: Bank) -> Leg:
        return router.leg(cur, target, preferred=req.transport, people=req.people,
                          crosses_volga=cur_bank != target_bank)

    def add_meal(meal: str, at: int, meal_bank: Bank) -> int:
        nonlocal cur, cur_bank, transport, food, demo
        # Завтрак — до начала маршрута, остальное — не раньше начала дня
        at = ceil_to(at if meal == "breakfast" else max(at, begin))
        dur = MEAL_MIN[meal]
        if at + dur > day_end:
            return t_now[0]  # не успеваем до отъезда: приём пищи пропускаем
        r = _find_restaurant(ctx, meal, at, cur, meal_bank, d)
        if r is None:
            cost = FALLBACK_MEAL_RUB * req.people
            items.append(ScheduleItem(start=hhmm(at), end=hhmm(at + dur), type="restaurant", entity_id=None,
                                      title="Перекус рядом (оценка)", meal=meal, cost_rub=cost,
                                      note="В каталоге нет подходящего заведения поблизости"))
            food += cost
            return at + dur
        leg = go(pos(r), r.bank)
        start = ceil_to(max(at, t_now[0] + leg.minutes))
        if start + dur > day_end or not r.is_open(d, as_time(start), as_time(start + dur)):
            return t_now[0]  # с дорогой не успеваем до закрытия или до отъезда
        cost = meal_cost(r, req)
        items.append(ScheduleItem(start=hhmm(start), end=hhmm(start + dur), type="restaurant", entity_id=r.id,
                                  title=r.title, meal=meal, cost_rub=cost, travel_min=leg.minutes,
                                  lat=r.lat, lon=r.lon, category="restaurant"))
        transport += leg.cost_rub
        food += cost
        demo = demo or r.unverified
        ctx.used_restaurants[r.id] = ctx.used_restaurants.get(r.id, 0) + 1
        cur, cur_bank = pos(r), r.bank
        return start + dur

    t_now = [t]

    # Завтрак, если ночевали в гостинице без завтрака
    if idx > 0 and hotel and not hotel.breakfast_included:
        t_now[0] = BREAKFAST_AT - 15
        t = add_meal("breakfast", BREAKFAST_AT, home_bank)
        t = max(t, ready)
    t_now[0] = t
    # К первому месту дня можно выйти раньше, если дорога дольше получаса: так оно начинается ровно
    # в начало дня. Нижняя граница — полчаса после приезда, конец завтрака или час до начала.
    if idx == 0 and req.arrival_time is not None:
        leave_from = _mins(req.arrival_time) + 30
    else:
        leave_from = t if items else begin - 60
    n_before = len(items)  # раньше выходить можно только к самому первому пункту цикла

    limit = PLACES_PER_DAY[req.pace]
    before_lunch = math.ceil(limit / 2)
    count = paid = excursions = 0
    # Обед не нужен, если приехали после обеда или уезжаем до него
    lunch = begin > LUNCH_LATEST_END - MEAL_MIN["lunch"] or day_end < LUNCH_EARLIEST + MEAL_MIN["lunch"]
    while count < limit:
        t_now[0] = t
        if not lunch and (t >= LUNCH_EARLIEST or (count >= before_lunch and t >= 11 * 60 + 30)):
            t = add_meal("lunch", max(t, LUNCH_EARLIEST - 30), bank)
            lunch = True
            continue
        best = None
        for p in ctx.cat.places:
            if p.id in used or p.bank != bank or p.slot != "day":
                continue
            if "accessible" in req.needs and not p.accessible:
                continue
            if p.category == "excursion" and excursions:
                continue  # одна экскурсия с гидом в день: дальше маршрут интереснее пройти самому
            is_paid = tickets_cost(p, req) > 0
            if is_paid and paid >= ctx.paid_limit:
                continue
            if not _affordable(ctx.strategy, p, req):
                continue
            leg = go(pos(p), p.bank)
            # Экскурсии с гидом начинаются в :00 или :30, остальное — с шагом 5 минут
            depart = min(t, leave_from) if len(items) == n_before else t
            arrive = ceil_to(max(begin, depart + leg.minutes), 30 if p.category == "excursion" else 5)
            end = arrive + p.duration_min
            if end > place_end or not p.is_open(d, as_time(arrive), as_time(end)):
                continue
            if not lunch and (end > LUNCH_LATEST_END or count >= before_lunch):
                continue
            score = ctx.scores[p.id] - leg.minutes / 12
            if p.zone != day_zone:
                score -= 5.0
            if len(items) == n_before and arrive > begin:
                score -= 3.0  # первое место лучше то, до которого успеваем к началу дня
            key = (score, -leg.minutes, p.id)
            if best is None or key > best[0]:
                best = (key, p, leg, arrive, end)
        if best is None:
            if not lunch and t >= 11 * 60 + 30:
                t_now[0] = t
                t = add_meal("lunch", max(t, LUNCH_EARLIEST - 30), bank)
                lunch = True
                continue
            if not lunch and count > 0:
                t = max(t, LUNCH_EARLIEST - 30)  # свободное время до обеда
                t_now[0] = t
                t = add_meal("lunch", t, bank)
                lunch = True
                continue
            break
        _, p, leg, arrive, end = best
        cost = tickets_cost(p, req)
        items.append(ScheduleItem(start=hhmm(arrive), end=hhmm(end), type="place", entity_id=p.id,
                                  title=p.title, cost_rub=cost, travel_min=leg.minutes,
                                  lat=p.lat, lon=p.lon, category=p.category))
        transport += leg.cost_rub
        tickets += cost
        demo = demo or p.unverified
        used.add(p.id)
        cur, cur_bank = pos(p), p.bank
        t = end
        count += 1
        paid += cost > 0
        excursions += p.category == "excursion"

    t_now[0] = t
    if not lunch and t < LUNCH_LATEST_END:
        t = add_meal("lunch", max(t, LUNCH_EARLIEST), bank)
    t_now[0] = t

    def add_evening(p: Place, start: int) -> bool:
        nonlocal cur, cur_bank, transport, tickets, demo, t
        leg = go(pos(p), p.bank)
        if t + leg.minutes > start:
            return False
        cost = tickets_cost(p, req)
        items.append(ScheduleItem(start=hhmm(start), end=hhmm(start + p.duration_min), type="place",
                                  entity_id=p.id, title=p.title, cost_rub=cost, travel_min=leg.minutes,
                                  lat=p.lat, lon=p.lon, category=p.category))
        transport += leg.cost_rub
        tickets += cost
        demo = demo or p.unverified
        used.add(p.id)
        cur, cur_bank = pos(p), p.bank
        t = start + p.duration_min
        return True

    def dinner_time() -> int | None:
        """Ужин около 18:30; если уезжаем раньше — пораньше, но не до 17:00."""
        at = max(t, DINNER_AT)
        if at + MEAL_MIN["dinner"] > day_end:
            at = max(t, (day_end - MEAL_MIN["dinner"]) // 5 * 5)
        return at if 17 * 60 <= at <= LATEST_DINNER and at + MEAL_MIN["dinner"] <= day_end else None

    evening = _pick_evening(ctx, d, bank, used, paid, t, min(EVENING_LATEST_END, day_end))
    if evening is not None:
        p, start = evening
        before = max(t, EARLY_DINNER)
        if start - before >= MEAL_MIN["dinner"] + 30:
            # Есть время спокойно поужинать до спектакля (и не в 15:00)
            t = add_meal("dinner", max(before, min(DINNER_AT, start - MEAL_MIN["dinner"] - 30)), bank)
            t_now[0] = t
            add_evening(p, start)
        else:
            if add_evening(p, start):
                t_now[0] = t
            if t <= LATEST_DINNER and t + MEAL_MIN["dinner"] <= day_end:
                t = add_meal("dinner", t, bank)
    elif (at := dinner_time()) is not None:
        t = add_meal("dinner", at, bank)

    # Возвращение в гостиницу
    if hotel:
        back = go(home, home_bank)
        transport += back.cost_rub

    if idx == req.days - 1 and req.departure_time is not None:
        dep = _mins(req.departure_time)
        last_end = max([_minutes(it.end) for it in items], default=0)
        items.append(ScheduleItem(start=hhmm(max(day_end, last_end, 0)), end=hhmm(dep), type="transfer",
                                  title="Отъезд", cost_rub=0,
                                  note="Заберите вещи и выезжайте к вокзалу или в аэропорт: запас 1,5 часа"))

    zone = _dominant_zone(ctx, items, bank, day_zone)
    theme = ZONE_TITLES[zone]
    if not any(it.type == "place" for it in items):
        theme = "Свободный день: прогулка по городу и любимые места"
    
    day = DayPlan(day_number=idx + 1, date=d, zone=zone, bank=bank, theme=theme, items=items,
                  transport_rub=transport)
    return _DayResult(day, food, tickets, demo)


def _affordable(s: Strategy, p: Place, req: TripRequest) -> bool:
    return s.max_per_person is None or tickets_cost(p, req) <= s.max_per_person * req.people


def _pick_evening(ctx: _Ctx, d: date, bank: Bank, used: set[str], paid: int, t: int,
                  end_limit: int = EVENING_LATEST_END) -> tuple[Place, int] | None:
    """Вечернее событие дня (спектакль): начало строго во время открытия, после дневной программы."""
    req = ctx.req
    best = None
    for p in ctx.cat.places:
        if p.slot != "evening" or p.id in used or p.bank != bank:
            continue
        if "accessible" in req.needs and not p.accessible:
            continue
        if tickets_cost(p, req) > 0 and paid >= ctx.paid_limit:
            continue
        if not _affordable(ctx.strategy, p, req):
            continue
        h = p.hours_on(d)
        if h is None or h.open is None:
            continue
        start = h.open.hour * 60 + h.open.minute
        if start < t or start + p.duration_min > end_limit:
            continue
        if not p.is_open(d, as_time(start), as_time(start + p.duration_min)):
            continue
        key = (ctx.scores[p.id], p.id)
        if best is None or key > best[0]:
            best = (key, p, start)
    return (best[1], best[2]) if best else None


def _dominant_zone(ctx: _Ctx, items: list[ScheduleItem], bank: Bank, default: Zone) -> Zone:
    counts: dict[Zone, int] = {}
    for it in items:
        e = ctx.cat.get(it.entity_id) if it.entity_id else None
        if e is not None and it.type == "place":
            counts[e.zone] = counts.get(e.zone, 0) + 1
    if counts:
        return max(counts.items(), key=lambda kv: (kv[1] + (0.5 if kv[0] == default else 0), kv[0].value))[0]
    return default


def _choose_zone(ctx: _Ctx, d: date, used: set[str]) -> Zone:
    """Зона дня: где в среднем самые интересные из ещё не посещённых мест.

    Среднее, а не сумма, чтобы маленькая зона с одним важным местом
    (музей авиации для любителя авиации) могла получить свой день.
    """
    limit = PLACES_PER_DAY[ctx.req.pace]
    home_zone = ctx.hotel.zone if ctx.hotel else Zone.CENTER
    best: tuple[float, str, Zone] | None = None
    for zone in Zone:
        scores = sorted(
            (ctx.scores[p.id] for p in ctx.cat.places
             if p.zone == zone and p.id not in used and p.slot == "day" and p.hours_on(d) is not None
             and _affordable(ctx.strategy, p, ctx.req)
             and ("accessible" not in ctx.req.needs or p.accessible)),
            reverse=True)[:limit]
        if not scores:
            continue
        mean = sum(scores) / len(scores)
        # Лучшее место зоны весит наравне со средним: одно «главное» место (музей авиации
        # для любителя самолётов) может дать зоне отдельный день
        potential = 0.5 * scores[0] + 0.5 * mean + 0.4 * len(scores) + (0.5 if zone == home_zone else 0.0)
        cand = (potential, zone.value, zone)
        if best is None or cand[:2] > best[:2]:
            best = cand
    return best[2] if best else home_zone


# ---------------------------------------------------------------------------
# Сборка плана целиком
# ---------------------------------------------------------------------------

@dataclass
class _Built:
    plan: TripPlan
    subtotal: int


def _build_plan(req: TripRequest, cat: Catalog, router: Router, s: Strategy, hotel: Hotel | None,
                tiers: tuple[int, ...], paid_limit: int, avoid: frozenset[str] = frozenset()) -> _Built:
    ctx = _Ctx(req, cat, router, s, tiers, paid_limit, hotel)
    ctx.scores = {p.id: _score(p, req, s) - (AVOID_PENALTY if p.id in avoid else 0.0) for p in cat.places}
    used: set[str] = set()
    days: list[DayPlan] = []
    food = tickets = transport = 0
    demo = bool(hotel and hotel.unverified)
    for i in range(req.days):
        d = req.date_from + timedelta(days=i)
        zone = _choose_zone(ctx, d, used)
        snapshot = (set(used), dict(ctx.used_restaurants))
        r = _build_day(ctx, i, d, zone, used)
        if not any(it.type == "place" for it in r.day.items):
            # Бесплатные места закончились: разрешаем до двух дополнительных платных
            used.clear(); used.update(snapshot[0])
            ctx.used_restaurants = dict(snapshot[1])
            base = ctx.paid_limit
            ctx.paid_limit = base + 2
            r = _build_day(ctx, i, d, zone, used)
            ctx.paid_limit = base
        days.append(r.day)
        food += r.food
        tickets += r.tickets
        transport += r.day.transport_rub
        demo = demo or r.used_demo

    accommodation = _hotel_cost(hotel, req) if hotel else 0
    subtotal = accommodation + food + tickets + transport
    budget = req.budget_rub
    reserve = max(0, min(math.ceil(budget * s.reserve_pct), budget - subtotal))
    breakdown = Breakdown(accommodation_rub=accommodation, food_rub=food, tickets_rub=tickets,
                          transport_rub=transport, reserve_rub=reserve)
    total = breakdown.total
    choice = None
    if hotel:
        choice = HotelChoice(hotel_id=hotel.id, title=hotel.title, nights=req.nights, rooms=_rooms(hotel, req),
                             cost_per_night_rub=hotel.price_per_night.adult_rub * _rooms(hotel, req),
                             cost_total_rub=accommodation, lat=hotel.lat, lon=hotel.lon,
                             category=hotel.category)
    plan = TripPlan(plan_id=s.key, strategy=s.key, title=s.title, summary="", hotel=choice, days=days,
                    budget_limit_rub=budget, breakdown=breakdown, total_rub=total,
                    remaining_rub=budget - total, has_demo_data=demo)
    return _Built(plan, subtotal)


def _fits(b: _Built, budget: int) -> bool:
    return b.subtotal + math.ceil(budget * MIN_RESERVE_PCT) <= budget


def _acceptable(b: _Built, req: TripRequest, cat: Catalog, router: Router) -> bool:
    """День без единой достопримечательности допустим, только если подходящие места исчерпаны
    или до них не успеть: окно дня короткое из-за приезда или отъезда, а дорога долгая."""
    s = next(x for x in STRATEGIES if x.key == b.plan.strategy)
    used = {it.entity_id for d in b.plan.days for it in d.items if it.entity_id}
    hotel = next((h for h in cat.hotels if b.plan.hotel and h.id == b.plan.hotel.hotel_id), None)
    home, home_bank = (pos(hotel), hotel.bank) if hotel else (CITY_CENTER, "right")
    for d in b.plan.days:
        if any(it.type == "place" for it in d.items):
            continue
        begin, end = day_window(req, d.day_number - 1)
        last = min(LAST_PLACE_END, end)
        if last - begin < 60:
            continue  # меньше часа между приездом и отъездом: пустой день — это нормально
        for p in cat.places:
            if (p.id in used or p.slot != "day" or p.bank != d.bank or not _affordable(s, p, req)
                    or ("accessible" in req.needs and not p.accessible)):
                continue
            leg = router.leg(home, pos(p), preferred=req.transport, people=req.people,
                             crosses_volga=home_bank != p.bank).minutes
            start = ceil_to(max(begin, begin - 20 + leg), 30 if p.category == "excursion" else 5)
            if start + p.duration_min <= last and p.is_open(d.date, as_time(start), as_time(start + p.duration_min)):
                return False
    return True


def _configs(req: TripRequest, cat: Catalog, s: Strategy) -> Iterable[tuple[Hotel | None, tuple[int, ...], int]]:
    hotels: list[Hotel | None] = _hotel_candidates(cat, req, s) if req.nights > 0 else [None]
    for hotel in hotels:
        for tiers in s.tier_options:
            for paid in range(s.max_paid_per_day, s.min_paid_per_day - 1, -1):
                yield hotel, tiers, paid


def _cheapest_cost(req: TripRequest, cat: Catalog, router: Router, s: Strategy) -> int | None:
    hotels = _hotel_candidates(cat, req, s) if req.nights > 0 else [None]
    if req.nights > 0 and not hotels:
        return None
    hotel = min(hotels, key=lambda h: _hotel_cost(h, req)) if req.nights > 0 else None
    b = _build_plan(req, cat, router, s, hotel, s.tier_options[-1], s.min_paid_per_day)
    return b.subtotal + math.ceil(req.budget_rub * MIN_RESERVE_PCT)


def _signature(p: TripPlan) -> tuple:
    return (p.hotel.hotel_id if p.hotel else None,
            tuple(it.entity_id for d in p.days for it in d.items))


def _place_ids(p: TripPlan) -> set[str]:
    return {it.entity_id for d in p.days for it in d.items if it.type == "place" and it.entity_id}


_QUOTED = re.compile(r"«([^»]+)»")


def _short(title: str, category: str | None, limit: int = 40) -> str:
    """«Экскурсия «Непарадный Симбирск»» -> «Непарадный Симбирск»; театр -> «Спектакль в театре»."""
    if category == "theatre":
        return "Спектакль в театре"
    m = _QUOTED.search(title)
    if m and category in ("excursion", "museum", "architecture"):
        title = m.group(1)
    title = re.sub(r"\s*\([^)]*\)$", "", title)  # «… (Ту-144)» -> без пояснения в скобках
    return title if len(title) <= limit else title[:limit - 1].rstrip(" ,.«") + "…"


def route_title(plan: TripPlan) -> str:
    """Чем маршрут запоминается: две главные точки, сначала экскурсии и спектакли, потом самые дорогие."""
    items = [it for d in plan.days for it in d.items if it.type == "place"]
    if not items:
        return "Прогулка по городу"
    key = sorted(items, key=lambda it: (it.category not in EXPERIENCE_CATEGORIES, -it.cost_rub,
                                        ROUTE_ORDER.get(it.category or "", 9)))
    names = []
    for it in key:
        n = _short(it.title, it.category)
        if n not in names:
            names.append(n)
        if len(names) == 2:
            break
    return " + ".join(names)


def _variants(req: TripRequest, cat: Catalog, router: Router, s: Strategy, first: _Built,
              hotel: Hotel | None, tiers: tuple[int, ...], paid: int, max_variants: int) -> list[TripPlan]:
    """Ещё 1–2 маршрута той же стратегии с тем же жильём, но с другими местами."""
    plans = [first.plan]
    shown = _place_ids(first.plan)
    sigs = {_signature(first.plan)}
    # Места по «редкому» интересу (музей авиации для любителя самолётов) остаются во всех маршрутах:
    # заменить их нечем, а без них маршрут теряет смысл
    rare = {i for i in req.interests if sum(i in p.interests for p in cat.places) <= 2}
    keep = {p.id for p in cat.places if rare & set(p.interests)}
    while len(plans) < max_variants:
        alt = None
        for paid_limit in range(paid, s.min_paid_per_day - 1, -1):
            b = _build_plan(req, cat, router, s, hotel, tiers, paid_limit, avoid=frozenset(shown - keep))
            if _fits(b, req.budget_rub) and _acceptable(b, req, cat, router):
                alt = b
                break
        if alt is None:
            break
        ids = _place_ids(alt.plan)
        fresh = ids - keep
        must = keep & _place_ids(first.plan)
        if (not fresh or len(fresh & shown) / len(fresh) > MAX_OVERLAP or _signature(alt.plan) in sigs
                or not must <= ids):
            break
        sigs.add(_signature(alt.plan))
        shown |= ids
        plans.append(alt.plan)
    return plans


def build_plans(req: TripRequest, cat: Catalog, router: Router | None = None,
                max_variants: int = 3) -> PlanningResult:
    router = router or StraightLineRouter()
    plans: list[TripPlan] = []
    unavailable: list[UnavailableStrategy] = []
    seen: set[tuple] = set()
    for s in STRATEGIES:
        found: _Built | None = None
        config = None
        for hotel, tiers, paid in _configs(req, cat, s):
            b = _build_plan(req, cat, router, s, hotel, tiers, paid)
            if _fits(b, req.budget_rub) and _acceptable(b, req, cat, router):
                found, config = b, (hotel, tiers, paid)
                break
        if found is None:
            need = _cheapest_cost(req, cat, router, s)
            if need is not None:
                unavailable.append(UnavailableStrategy(strategy=s.key, title=s.title,
                                                       extra_needed_rub=max(1, need - req.budget_rub)))
            continue
        sig = _signature(found.plan)
        if sig in seen:
            continue
        variants = _variants(req, cat, router, s, found, *config, max_variants=max_variants)
        n = 0  # номер маршрута считаем только по показанным вариантам: без пропусков «1, 3»
        for v in variants:
            if _signature(v) in seen:
                continue
            seen.add(_signature(v))
            n += 1
            plans.append(v.model_copy(update={
                "plan_id": s.key if n == 1 else f"{s.key}-{n}", "variant": n, "route_title": route_title(v)}))

    deficit = None
    if not plans:
        deficit = _deficit(req, cat, router)
    return PlanningResult(request=req, plans=plans, unavailable=unavailable, deficit=deficit)


def _deficit(req: TripRequest, cat: Catalog, router: Router) -> BudgetDeficit:
    economy = STRATEGIES[0]
    need = _cheapest_cost(req, cat, router, economy)
    if need is None:
        # Дело не в деньгах: в каталоге нет подходящего жилья (или мест) на эти даты
        what = "подходящего жилья" if req.nights > 0 and not cat.hotels else "подходящих мест и жилья"
        return BudgetDeficit(
            message=f"Сейчас не получается собрать поездку: в каталоге нет {what}. Бюджет здесь ни при чём.",
            min_budget_rub=0,
            suggestions=["Попробуйте поездку на один день без ночёвки.",
                         "Если вы владелец сайта: проверьте журнал запуска и каталог в админке."])
    suggestions = []
    if req.nights > 0:
        one_day = req.model_copy(update={"date_to": req.date_from})
        one_need = _cheapest_cost(one_day, cat, router, economy) or 0
        if one_need <= req.budget_rub:
            suggestions.append("Однодневный пеший маршрут без ночёвки укладывается в ваш бюджет.")
        else:
            suggestions.append(f"Однодневная поездка без ночёвки стоит от {rub(one_need)}.")
        suggestions.append("Сократите число ночей или увеличьте бюджет.")
    suggestions.append("Бесплатные места (Новый Венец, парки, набережные) доступны всегда.")
    nights = f"на {req.days} {_plural_days(req.days)}" if req.nights else "на один день"
    return BudgetDeficit(
        message=(f"Указанного бюджета недостаточно для поездки {nights}. "
                 f"Минимальная стоимость базовой поездки составляет {rub(need)}."),
        min_budget_rub=need, suggestions=suggestions)


# ---------------------------------------------------------------------------
# Замена точки
# ---------------------------------------------------------------------------

def _plural_days(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "день"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "дня"
    return "дней"


class SwapError(ValueError):
    pass


def _minutes(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _home(plan: TripPlan, cat: Catalog):
    hotel = cat.get(plan.hotel.hotel_id) if plan.hotel else None
    return (pos(hotel), hotel.bank) if hotel else (CITY_CENTER, "right"), hotel is not None


def _retime(items: list[ScheduleItem], day: DayPlan, plan: TripPlan, req: TripRequest, cat: Catalog,
            router: Router) -> tuple[list[ScheduleItem], int] | None:
    """Пересчитывает время и транспорт дня после замены. None, если день перестал помещаться."""
    (home, home_bank), has_hotel = _home(plan, cat)
    cur, cur_bank = home, home_bank
    _, day_end = day_window(req, day.day_number - 1)
    t: int | None = None
    out: list[ScheduleItem] = []
    transport = 0
    for it in items:
        e = cat.get(it.entity_id) if it.entity_id else None
        if e is None:
            start = max(_minutes(it.start), t or 0)
            dur = _minutes(it.end) - _minutes(it.start)
            out.append(it.model_copy(update={"start": hhmm(start), "end": hhmm(start + dur)}))
            t = start + dur
            continue
        leg = router.leg(cur, pos(e), preferred=req.transport, people=req.people,
                         crosses_volga=cur_bank != e.bank)
        planned = _minutes(it.start)
        step = 30 if it.type == "place" and getattr(e, "category", None) == "excursion" else 5
        start = ceil_to(planned if t is None else max(planned, t + leg.minutes), step)
        dur = e.duration_min if it.type == "place" else MEAL_MIN[it.meal]
        end = start + dur
        if end > min(22 * 60 + 30, day_end) or not e.is_open(day.date, as_time(start), as_time(end)):
            return None
        out.append(it.model_copy(update={"start": hhmm(start), "end": hhmm(end), "travel_min": leg.minutes}))
        transport += leg.cost_rub
        cur, cur_bank, t = pos(e), e.bank, end
    if has_hotel:
        transport += router.leg(cur, home, preferred=req.transport, people=req.people,
                                crosses_volga=cur_bank != home_bank).cost_rub
    return out, transport


def _subtotal(plan: TripPlan) -> int:
    return plan.total_rub - plan.breakdown.reserve_rub


def _candidates(plan: TripPlan, req: TripRequest, cat: Catalog, day: DayPlan, item: ScheduleItem):
    used = {it.entity_id for d in plan.days for it in d.items if it.entity_id}
    if item.type == "place":
        orig = cat.get(item.entity_id) if item.entity_id else None
        slot = orig.slot if isinstance(orig, Place) else "day"
        strategy = next(x for x in STRATEGIES if x.key == plan.strategy)
        for p in cat.places:
            if p.id in used or p.bank != day.bank or p.slot != slot:
                continue
            if not _affordable(strategy, p, req):
                continue
            if p.category == "excursion" and any(
                    it is not item and it.category == "excursion" for it in day.items):
                continue  # не больше одной экскурсии с гидом в день
            if "accessible" in req.needs and not p.accessible:
                continue
            rank = 0 if (orig is not None and p.category == orig.category) else 1
            yield (rank, -p.rating, p.id), p, tickets_cost(p, req)
    elif item.type == "restaurant" and item.meal:
        for r in cat.restaurants:
            if r.id in used or r.bank != day.bank or item.meal not in r.meal_types:
                continue
            if "vegetarian" in req.needs and not r.vegetarian:
                continue
            yield (0, -r.rating, r.id), r, meal_cost(r, req)
    else:
        raise SwapError("Эту точку нельзя заменить")


def _try_swap(plan, req, cat, day, item_index, entity, cost, router):
    item = day.items[item_index]
    items = list(day.items)
    category = "restaurant" if item.type == "restaurant" else entity.category
    items[item_index] = item.model_copy(update={"entity_id": entity.id, "title": entity.title, "cost_rub": cost,
                                                "lat": entity.lat, "lon": entity.lon, "category": category})
    retimed = _retime(items, day, plan, req, cat, router)
    if retimed is None:
        return None
    new_items, new_transport = retimed
    delta = (cost - item.cost_rub) + (new_transport - day.transport_rub)
    budget = plan.budget_limit_rub
    fits = _subtotal(plan) + delta + math.ceil(budget * MIN_RESERVE_PCT) <= budget
    return new_items, new_transport, delta, fits


def swap_alternatives(plan: TripPlan, req: TripRequest, cat: Catalog, day_number: int, item_index: int,
                      limit: int = 3, router: Router | None = None) -> list[dict]:
    router = router or StraightLineRouter()
    day, item = _locate(plan, day_number, item_index)
    res = []
    for _, e, cost in sorted(_candidates(plan, req, cat, day, item), key=lambda c: c[0]):
        tried = _try_swap(plan, req, cat, day, item_index, e, cost, router)
        if tried is None:
            continue
        _, _, delta, fits = tried
        res.append({"entity_id": e.id, "title": e.title, "cost_rub": cost, "delta_rub": delta, "fits": fits})
        if len(res) >= limit:
            break
    return res


def apply_swap(plan: TripPlan, req: TripRequest, cat: Catalog, day_number: int, item_index: int,
               new_entity_id: str, router: Router | None = None) -> TripPlan:
    router = router or StraightLineRouter()
    day, item = _locate(plan, day_number, item_index)
    match = next(((e, cost) for _, e, cost in _candidates(plan, req, cat, day, item) if e.id == new_entity_id),
                 None)
    if match is None:
        raise SwapError("Эта замена недоступна")
    tried = _try_swap(plan, req, cat, day, item_index, match[0], match[1], router)
    if tried is None:
        raise SwapError("Это место не помещается в расписание дня")
    new_items, new_transport, _, fits = tried
    if not fits:
        raise SwapError("Замена выводит смету за пределы бюджета")
    new_day = day.model_copy(update={"items": new_items, "transport_rub": new_transport})
    days = [new_day if d.day_number == day_number else d for d in plan.days]
    food = sum(i.cost_rub for d in days for i in d.items if i.type == "restaurant")
    tickets = sum(i.cost_rub for d in days for i in d.items if i.type == "place")
    transport = sum(d.transport_rub for d in days)
    acc = plan.breakdown.accommodation_rub
    budget = plan.budget_limit_rub
    subtotal = acc + food + tickets + transport
    pct = next(s.reserve_pct for s in STRATEGIES if s.key == plan.strategy)
    reserve = max(0, min(math.ceil(budget * pct), budget - subtotal))
    bd = Breakdown(accommodation_rub=acc, food_rub=food, tickets_rub=tickets, transport_rub=transport,
                   reserve_rub=reserve)
    return plan.model_copy(update={"days": days, "breakdown": bd, "total_rub": bd.total,
                                   "remaining_rub": budget - bd.total})


def _locate(plan: TripPlan, day_number: int, item_index: int):
    for d in plan.days:
        if d.day_number == day_number:
            if 0 <= item_index < len(d.items):
                return d, d.items[item_index]
            break
    raise SwapError("Точка не найдена")


# ---------------------------------------------------------------------------
# Другое жильё для готового плана
# ---------------------------------------------------------------------------

def _totals(plan: TripPlan, days: list[DayPlan], accommodation: int) -> tuple[Breakdown, int]:
    food = sum(i.cost_rub for d in days for i in d.items if i.type == "restaurant")
    tickets = sum(i.cost_rub for d in days for i in d.items if i.type == "place")
    transport = sum(d.transport_rub for d in days)
    budget = plan.budget_limit_rub
    subtotal = accommodation + food + tickets + transport
    pct = next(s.reserve_pct for s in STRATEGIES if s.key == plan.strategy)
    reserve = max(0, min(math.ceil(budget * pct), budget - subtotal))
    return Breakdown(accommodation_rub=accommodation, food_rub=food, tickets_rub=tickets,
                     transport_rub=transport, reserve_rub=reserve), subtotal


def _rehotel(plan: TripPlan, req: TripRequest, cat: Catalog, hotel: Hotel,
             router: Router) -> tuple[TripPlan, int] | None:
    """План с другим жильём: те же места, пересчитаны завтраки, время в пути и смета."""
    s = next(x for x in STRATEGIES if x.key == plan.strategy)
    ctx = _Ctx(req, cat, router, s, s.tier_options[0], 0, hotel)
    rooms = _rooms(hotel, req)
    accommodation = _hotel_cost(hotel, req)
    choice = HotelChoice(hotel_id=hotel.id, title=hotel.title, nights=req.nights, rooms=rooms,
                         cost_per_night_rub=hotel.price_per_night.adult_rub * rooms, cost_total_rub=accommodation,
                         lat=hotel.lat, lon=hotel.lon, category=hotel.category)
    tmp = plan.model_copy(update={"hotel": choice})
    days = []
    demo = hotel.unverified
    for d in plan.days:
        items = [it for it in d.items if it.meal != "breakfast"]
        _, day_end = day_window(req, d.day_number - 1)
        if d.day_number > 1 and not hotel.breakfast_included and BREAKFAST_AT + MEAL_MIN["breakfast"] <= day_end:
            r = _find_restaurant(ctx, "breakfast", BREAKFAST_AT, pos(hotel), hotel.bank, d.date)
            end = BREAKFAST_AT + MEAL_MIN["breakfast"]
            if r is not None:
                bf = ScheduleItem(start=hhmm(BREAKFAST_AT), end=hhmm(end), type="restaurant", entity_id=r.id,
                                  title=r.title, meal="breakfast", cost_rub=meal_cost(r, req), lat=r.lat, lon=r.lon,
                                  category="restaurant")
            else:
                bf = ScheduleItem(start=hhmm(BREAKFAST_AT), end=hhmm(end), type="restaurant", entity_id=None,
                                  title="Перекус рядом (оценка)", meal="breakfast",
                                  cost_rub=FALLBACK_MEAL_RUB * req.people,
                                  note="В каталоге нет подходящего заведения поблизости")
            items = [bf] + items
        retimed = _retime(items, d, tmp, req, cat, router)
        if retimed is None:
            return None
        new_items, transport = retimed
        days.append(d.model_copy(update={"items": new_items, "transport_rub": transport}))
        for it in new_items:
            e = cat.get(it.entity_id) if it.entity_id else None
            demo = demo or bool(e is not None and e.unverified)
    bd, subtotal = _totals(plan, days, accommodation)
    new = plan.model_copy(update={"hotel": choice, "days": days, "breakdown": bd, "total_rub": bd.total,
                                  "remaining_rub": plan.budget_limit_rub - bd.total, "has_demo_data": demo})
    return new, subtotal


def hotel_options(plan: TripPlan, req: TripRequest, cat: Catalog, limit: int = 12,
                  router: Router | None = None) -> list[dict]:
    if plan.hotel is None or req.nights == 0:
        return []
    router = router or StraightLineRouter()
    old_subtotal = plan.total_rub - plan.breakdown.reserve_rub
    budget = plan.budget_limit_rub
    out = []
    for h in cat.hotels:
        if h.id == plan.hotel.hotel_id:
            continue
        res = _rehotel(plan, req, cat, h, router)
        if res is None:
            continue
        new, subtotal = res
        out.append({"hotel_id": h.id, "title": h.title, "category": h.category, "zone": h.zone.value,
                    "rating": h.rating, "breakfast_included": h.breakfast_included,
                    "cost_total_rub": new.breakdown.accommodation_rub, "delta_rub": subtotal - old_subtotal,
                    "fits": subtotal + math.ceil(budget * MIN_RESERVE_PCT) <= budget,
                    "unverified": h.unverified})
    out.sort(key=lambda o: (not o["fits"], o["cost_total_rub"]))
    return out[:limit]


def apply_hotel(plan: TripPlan, req: TripRequest, cat: Catalog, hotel_id: str,
                router: Router | None = None) -> TripPlan:
    router = router or StraightLineRouter()
    if plan.hotel is None or req.nights == 0:
        raise SwapError("В этой поездке нет ночёвки")
    hotel = cat.get(hotel_id)
    if not isinstance(hotel, Hotel) or hotel not in cat.hotels:
        raise SwapError("Этот вариант жилья недоступен")
    res = _rehotel(plan, req, cat, hotel, router)
    if res is None:
        raise SwapError("С этим жильём маршрут не помещается в расписание")
    new, subtotal = res
    if subtotal + math.ceil(plan.budget_limit_rub * MIN_RESERVE_PCT) > plan.budget_limit_rub:
        raise SwapError("Это жильё выводит смету за пределы бюджета")
    return new
