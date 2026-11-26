"""Доменные модели Симбирск Гид.

Все цены хранятся в целых рублях. Каждая цена знает дату и источник проверки,
а флаг ``verified`` отличает проверенные данные от демо-значений.
"""
from __future__ import annotations

from datetime import date, time
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class Zone(str, Enum):
    CENTER = "center"            # Венец и исторический центр, правый берег
    ZASVIYAZHYE = "zasviyazhye"  # Засвияжье и Баратаевка, правый берег
    ZAVOLZHYE = "zavolzhye"      # Новый город и Заволжье, левый берег


BANK_BY_ZONE: dict[Zone, Literal["right", "left"]] = {
    Zone.CENTER: "right",
    Zone.ZASVIYAZHYE: "right",
    Zone.ZAVOLZHYE: "left",
}

ZONE_TITLES: dict[Zone, str] = {
    Zone.CENTER: "Венец и исторический центр",
    Zone.ZASVIYAZHYE: "Засвияжье и Баратаевка",
    Zone.ZAVOLZHYE: "Заволжье и Новый город",
}

Interest = Literal["history", "architecture", "volga_nature", "aviation", "food", "kids"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OpeningHours(Strict):
    weekday: int = Field(ge=0, le=6)  # 0 = понедельник
    open: time | None = None          # None = выходной
    close: time | None = None

    @model_validator(mode="after")
    def _check(self) -> "OpeningHours":
        if (self.open is None) != (self.close is None):
            raise ValueError("время открытия и закрытия задаются вместе")
        if self.open and self.close and self.open >= self.close:
            raise ValueError("открытие должно быть раньше закрытия")
        return self


class Price(Strict):
    adult_rub: int = Field(ge=0, le=100_000)
    reduced_rub: int | None = Field(default=None, ge=0, le=100_000)
    checked_at: date | None = None
    source_url: HttpUrl | None = None
    verified: bool = False

    @property
    def child_rub(self) -> int:
        return self.reduced_rub if self.reduced_rub is not None else self.adult_rub


# Фото хранятся только у нас: в сборке сайта (/photos/…) или загруженные через админку (/media/…).
# Чужие адреса не принимаем: картинка с чужого сервера раскрыла бы ему посетителей сайта.
PHOTO_URL = r"^/(photos/[a-z0-9_-]{1,80}\.(jpg|jpeg|webp|png)|media/[0-9a-f]{32}\.jpg)$"


class Photo(Strict):
    url: str = Field(pattern=PHOTO_URL, max_length=120)
    author: str = Field(min_length=1, max_length=200)
    license: str = Field(min_length=1, max_length=100)   # «CC BY-SA 4.0», «собственное фото»
    source: str | None = Field(default=None, max_length=500, pattern=r"^https://")  # страница фото


HTTPS_URL = r"""^https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s<>"'`]*)?$"""
LinkKind = Literal["book", "tickets", "site", "menu"]


class Link(Strict):
    """Внешняя ссылка: бронирование, билеты, сайт, меню. Только https, открывается у посетителя по клику."""
    kind: LinkKind
    title: str = Field(min_length=1, max_length=60)   # «Спутник8», «Островок», «Сайт музея»
    url: str = Field(pattern=HTTPS_URL, max_length=500)


class Review(Strict):
    rating: int = Field(ge=1, le=5)
    text: str = Field(max_length=2000)
    created_at: date
    source: Literal["own", "partner_api", "demo"]


class PlaceBase(Strict):
    id: str = Field(pattern=r"^[a-z0-9-]{2,64}$")
    title: str = Field(max_length=200)
    zone: Zone
    address: str = Field(max_length=300)
    lat: float = Field(ge=54.0, le=54.6)
    lon: float = Field(ge=48.0, le=48.9)
    hours: list[OpeningHours]
    accessible: bool = False
    description: str = Field(max_length=4000)
    tip: str | None = Field(default=None, max_length=500)
    photos: list[Photo] = Field(default_factory=list, max_length=8)
    links: list[Link] = Field(default_factory=list, max_length=6)
    reviews: list[Review] = []
    rating: float = Field(default=4.5, ge=0, le=5)
    demo: bool = True  # True = вымышленная запись-заглушка
    # Что ещё не проверено вручную: "координаты", "часы", "цена", "существование"
    needs_check: list[Literal["координаты", "часы", "цена", "существование", "адрес"]] = []
    sources: list[str] = []  # откуда взяты данные (URL)

    @property
    def unverified(self) -> bool:
        return self.demo or bool(self.needs_check)

    @property
    def bank(self) -> Literal["right", "left"]:
        return BANK_BY_ZONE[self.zone]

    def hours_on(self, d: date) -> OpeningHours | None:
        wd = d.weekday()
        for h in self.hours:
            if h.weekday == wd:
                return h if h.open else None
        return None

    def is_open(self, d: date, start: time, end: time) -> bool:
        h = self.hours_on(d)
        return bool(h and h.open and h.close and h.open <= start and end <= h.close)


PlaceCategory = Literal["museum", "architecture", "nature", "aviation", "monument", "excursion", "theatre"]


class Place(PlaceBase):
    kind: Literal["place"] = "place"
    category: PlaceCategory
    interests: list[Interest]
    price: Price
    duration_min: int = Field(gt=0, le=600)
    # Цена за человека (музей) или за группу целиком (экскурсия с гидом до group_max человек)
    price_per: Literal["person", "group"] = "person"
    group_max: int | None = Field(default=None, ge=1, le=50)
    # day: в течение дня; evening: вечернее событие (спектакль) с фиксированным началом = время открытия
    slot: Literal["day", "evening"] = "day"
    # Месяцы работы (1–12). Пусто = круглый год. Для сезонных мест: прогулки по Волге, катки
    months: list[int] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def _check_price_mode(self) -> "Place":
        if self.price_per == "group" and not self.group_max:
            raise ValueError("для цены за группу укажите group_max")
        if any(m < 1 or m > 12 for m in self.months):
            raise ValueError("месяцы задаются числами от 1 до 12")
        return self

    def hours_on(self, d: date) -> OpeningHours | None:
        if self.months and d.month not in self.months:
            return None
        return super().hours_on(d)

    def is_open(self, d: date, start: time, end: time) -> bool:
        if self.months and d.month not in self.months:
            return False
        return super().is_open(d, start, end)


class Hotel(PlaceBase):
    kind: Literal["hotel"] = "hotel"
    category: Literal["hostel", "apartments", "hotel_3", "hotel_4"]
    price_per_night: Price  # цена за номер в сутки
    room_capacity: int = Field(ge=1, le=6)
    breakfast_included: bool = False
    affiliate_url: str | None = Field(default=None, pattern=HTTPS_URL, max_length=500)


MealType = Literal["breakfast", "lunch", "dinner"]


class Restaurant(PlaceBase):
    kind: Literal["restaurant"] = "restaurant"
    cuisine: str = Field(max_length=100)
    tier: Literal[1, 2, 3]  # 1 = столовая/кофейня, 2 = кафе, 3 = ресторан
    avg_bill: Price         # средний чек на человека
    meal_types: list[MealType]
    vegetarian: bool = False


# --------------------------------------------------------------------------
# Запрос пользователя
# --------------------------------------------------------------------------

def _mins(t: time) -> int:
    return t.hour * 60 + t.minute


class TripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_rub: int = Field(ge=500, le=1_000_000)
    date_from: date
    date_to: date
    adults: int = Field(default=1, ge=1, le=10)
    children: int = Field(default=0, ge=0, le=10)
    budget_includes_travel: bool = False
    interests: list[Interest] = Field(default_factory=list, max_length=6)
    pace: Literal["calm", "active"] = "calm"
    transport: Literal["walk", "public", "taxi", "car"] = "public"
    needs: list[Literal["accessible", "vegetarian", "pets"]] = Field(default_factory=list, max_length=3)
    # Когда турист будет в городе. Пусто: приезд к 9:00, отъезд вечером (как в планах до появления полей)
    arrival_time: time | None = None
    departure_time: time | None = None

    @model_validator(mode="after")
    def _dates(self) -> "TripRequest":
        if self.date_to < self.date_from:
            raise ValueError("Дата отъезда раньше даты приезда")
        if (self.date_to - self.date_from).days > 13:
            raise ValueError("Поездка длиннее 14 дней пока не поддерживается")
        if self.arrival_time and not time(5, 0) <= self.arrival_time <= time(23, 0):
            raise ValueError("Время приезда должно быть с 5:00 до 23:00")
        if self.departure_time and not time(6, 0) <= self.departure_time <= time(23, 59):
            raise ValueError("Время отъезда должно быть с 6:00 до 23:59")
        if (self.nights == 0 and self.arrival_time and self.departure_time
                and _mins(self.departure_time) - _mins(self.arrival_time) < 240):
            raise ValueError("В поездке на один день отъезд должен быть хотя бы через 4 часа после приезда")
        return self

    @property
    def nights(self) -> int:
        return (self.date_to - self.date_from).days

    @property
    def days(self) -> int:
        return self.nights + 1

    @property
    def people(self) -> int:
        return self.adults + self.children


# --------------------------------------------------------------------------
# Результат планирования
# --------------------------------------------------------------------------

class ScheduleItem(BaseModel):
    start: str           # "10:00"
    end: str             # "11:30"
    type: Literal["place", "restaurant", "transfer"]
    entity_id: str | None = None
    title: str
    meal: MealType | None = None
    cost_rub: int = Field(ge=0)
    travel_min: int = 0  # время пути до этой точки
    note: str | None = None
    lat: float | None = None
    lon: float | None = None
    category: str | None = None  # категория места или "restaurant"


class DayPlan(BaseModel):
    day_number: int
    date: date
    zone: Zone
    bank: Literal["right", "left"]
    theme: str
    items: list[ScheduleItem]
    transport_rub: int = Field(ge=0)


class Breakdown(BaseModel):
    accommodation_rub: int = Field(ge=0)
    food_rub: int = Field(ge=0)
    tickets_rub: int = Field(ge=0)
    transport_rub: int = Field(ge=0)
    reserve_rub: int = Field(ge=0)

    @property
    def total(self) -> int:
        return (self.accommodation_rub + self.food_rub + self.tickets_rub
                + self.transport_rub + self.reserve_rub)


class HotelChoice(BaseModel):
    hotel_id: str
    title: str
    nights: int
    rooms: int
    cost_per_night_rub: int
    cost_total_rub: int
    lat: float
    lon: float
    category: str


class TripPlan(BaseModel):
    plan_id: str
    strategy: Literal["economy", "balanced", "comfort"]
    title: str
    summary: str
    variant: int = 1           # номер маршрута внутри стратегии (1–3)
    route_title: str = ""      # чем маршрут отличается: «Музеи и Волга», «С гидом и театр»
    hotel: HotelChoice | None
    days: list[DayPlan]
    budget_limit_rub: int
    breakdown: Breakdown
    total_rub: int
    remaining_rub: int
    has_demo_data: bool


class UnavailableStrategy(BaseModel):
    strategy: Literal["economy", "balanced", "comfort"]
    title: str
    extra_needed_rub: int


class PlanningResult(BaseModel):
    request: TripRequest
    plans: list[TripPlan]
    unavailable: list[UnavailableStrategy] = []
    deficit: "BudgetDeficit | None" = None


class BudgetDeficit(BaseModel):
    message: str
    min_budget_rub: int
    suggestions: list[str]


PlanningResult.model_rebuild()
