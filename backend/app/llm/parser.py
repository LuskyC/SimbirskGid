"""Разбор свободного текста запроса без нейросети.

Работает всегда, даже когда внешняя модель не подключена или недоступна.
Если подключён LLM-провайдер, его результат имеет приоритет, а этот разбор
служит запасным вариантом и источником недостающих полей.
"""
from __future__ import annotations

import re
from datetime import date, time, timedelta

from pydantic import BaseModel, Field, field_validator

from app.models import Interest

MONTHS = {
    "январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6, "июл": 7,
    "август": 8, "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12,
}
_MONTH_RX = r"(январ\w*|феврал\w*|март\w*|апрел\w*|ма[йя]\w*|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)"

INTEREST_WORDS: dict[Interest, tuple[str, ...]] = {
    "history": ("истор", "ленин", "гончаров", "карамзин", "музе", "симбирск"),
    "architecture": ("архитектур", "модерн", "здани", "усадьб"),
    "volga_nature": ("волг", "природ", "парк", "прогул", "набережн", "вид", "закат"),
    "aviation": ("авиац", "самол", "ту-144", "ту 144", "авиа"),
    "food": ("еда", "гастроном", "кухн", "поесть", "ресторан", "вкусн"),
    "kids": ("дети", "детей", "детьми", "детск", "ребён", "ребен", " сын", "дочь", "дочк"),
}

_PART_OF_DAY = {"утром": time(9, 0), "с утра": time(9, 0), "днем": time(13, 0), "к обеду": time(13, 0),
                "после обеда": time(15, 0), "вечером": time(18, 0)}
_WHEN = r"(?:(?:в|к|около|до)\s*(\d{1,2})(?:[:.](\d{2}))?(?!\d)|(утром|с утра|днем|к обеду|после обеда|вечером))"
_ARRIVE_RX = re.compile(r"(?:приезжа\w*|приед\w*|прибыва\w*|прибуд\w*|прилета\w*|прилет\w*|приезд\w*)"
                        r"[^.,;!?\d]{0,20}?" + _WHEN)
_LEAVE_RX = re.compile(r"(?:уезжа\w*|уед\w*|отъезд\w*|выезжа\w*|обратн\w*|улета\w*|вылет\w*)"
                       r"[^.,;!?\d]{0,25}?" + _WHEN)


def _clock(m: re.Match) -> time | None:
    if m.group(3):
        return _PART_OF_DAY[m.group(3)]
    h, mins = int(m.group(1)), int(m.group(2) or 0)
    if not (5 <= h <= 23 and 0 <= mins <= 59):
        return None
    return time(h, mins)


WORD_PEOPLE = {"вдвоём": 2, "вдвоем": 2, "втроём": 3, "втроем": 3, "вчетвером": 4, "впятером": 5}


class ParsedTrip(BaseModel):
    budget_rub: int | None = Field(default=None, ge=500, le=1_000_000)
    date_from: date | None = None
    date_to: date | None = None
    adults: int | None = Field(default=None, ge=1, le=10)
    children: int | None = Field(default=None, ge=0, le=10)
    interests: list[Interest] = []
    pace: str | None = None
    transport: str | None = None
    needs: list[str] = []
    arrival_time: time | None = None     # когда турист будет в городе
    departure_time: time | None = None   # когда уезжает в последний день
    clarifying_question: str | None = Field(default=None, max_length=200)

    @field_validator("arrival_time", "departure_time", mode="before")
    @classmethod
    def _sane_time(cls, v):
        # Ночное или нераспознанное время не подставляем в форму: турист выберет сам
        if v in (None, ""):
            return None
        try:
            t = v if isinstance(v, time) else time.fromisoformat(str(v)[:5])
        except ValueError:
            return None
        return t if time(5, 0) <= t <= time(23, 30) else None


def _month(word: str) -> int | None:
    word = word.lower()
    for stem, m in MONTHS.items():
        if word.startswith(stem):
            return m
    return None


def _mkdate(day: int, month: int, today: date) -> date | None:
    try:
        d = date(today.year, month, day)
    except ValueError:
        return None
    if d < today:
        try:
            d = date(today.year + 1, month, day)
        except ValueError:
            return None
    return d


def _next_weekday(today: date, weekday: int) -> date:
    delta = (weekday - today.weekday()) % 7
    return today + timedelta(days=delta or 7)


def parse_trip_text(text: str, today: date | None = None) -> ParsedTrip:
    today = today or date.today()
    t = " " + text.lower().replace("ё", "е") + " "
    # Сайт присылает переписку целиком: «… Вопрос помощника: «…» Ответ: …». Текст вопроса
    # не разбираем (в нём нет данных туриста), но помним, о чём спрашивали.
    asked = " ".join(re.findall(r"вопрос помощника:\s*«([^»]*)»", t))
    t = re.sub(r"вопрос помощника:\s*«[^»]*»", " ", t)
    answers = [a.strip(" .,!") for a in re.split(r"\bответ:", t)[1:]]
    out: dict = {}

    # --- даты
    m = re.search(r"с\s+(\d{1,2})(?:\s+" + _MONTH_RX + r")?\s+по\s+(\d{1,2})\s+" + _MONTH_RX, t)
    m2 = re.search(r"(\d{1,2})\s*[-–—]\s*(\d{1,2})\s+" + _MONTH_RX, t)
    m3 = re.search(r"(\d{1,2})\.(\d{1,2})(?:\.\d{2,4})?\s*[-–—]\s*(\d{1,2})\.(\d{1,2})", t)
    if m:
        mon_to = _month(m.group(4))
        mon_from = _month(m.group(2)) if m.group(2) else mon_to
        if mon_from and mon_to:
            out["date_from"] = _mkdate(int(m.group(1)), mon_from, today)
            out["date_to"] = _mkdate(int(m.group(3)), mon_to, today)
    elif m2:
        mon = _month(m2.group(3))
        if mon:
            out["date_from"] = _mkdate(int(m2.group(1)), mon, today)
            out["date_to"] = _mkdate(int(m2.group(2)), mon, today)
    elif m3:
        out["date_from"] = _mkdate(int(m3.group(1)), int(m3.group(2)), today) if 1 <= int(m3.group(2)) <= 12 else None
        out["date_to"] = _mkdate(int(m3.group(3)), int(m3.group(4)), today) if 1 <= int(m3.group(4)) <= 12 else None
    if out.get("date_from") and out.get("date_to") and out["date_to"] < out["date_from"]:
        out.pop("date_from"), out.pop("date_to")

    # --- длительность, если дат нет
    if "date_from" not in out or not out.get("date_from"):
        days = None
        if md := re.search(r"(\d{1,2})\s*(?:дн|дня|дней|день)", t):
            days = int(md.group(1))
        elif mn := re.search(r"(\d{1,2})\s*ноч", t):
            days = int(mn.group(1)) + 1
        elif "на выходн" in t or "выходные" in t:
            days = 2
        elif re.search(r"на (один )?день|однодневн", t):
            days = 1
        elif "сколько дней" in asked:
            # Ответ на вопрос о длительности одним числом: «3»
            for a in answers:
                if md := re.fullmatch(r"\D{0,6}?(\d{1,2})\D{0,6}", a):
                    days = int(md.group(1))
        if days and 1 <= days <= 14:
            start = _next_weekday(today, 5) if "выходн" in t else today + timedelta(days=1)
            out["date_from"] = start
            out["date_to"] = start + timedelta(days=days - 1)

    # --- время приезда и отъезда
    for key, rx in (("arrival_time", _ARRIVE_RX), ("departure_time", _LEAVE_RX)):
        if m := rx.search(t):
            out[key] = _clock(m)
    out = {k: v for k, v in out.items() if v is not None}

    # --- бюджет
    budget = None
    if mb := re.search(r"(\d+(?:[.,]\d+)?)\s*(?:тыс|тысяч|т\.р|к\b|k\b)", t):
        budget = int(float(mb.group(1).replace(",", ".")) * 1000)
    elif mb := re.search(r"(\d[\d\s]{2,8}\d)\s*(?:₽|руб|р\b|р\.)", t):
        budget = int(re.sub(r"\s", "", mb.group(1)))
    elif mb := re.search(r"бюджет\D{0,15}(\d[\d\s]{2,8}\d)", t):
        budget = int(re.sub(r"\s", "", mb.group(1)))
    if budget is None and "бюджет" in asked:
        # Ответ на вопрос о бюджете одним числом: «15000», «15 000»
        for a in answers:
            if mb := re.fullmatch(r"\D{0,12}?(\d[\d\s]{2,8}\d)\D{0,12}", a):
                budget = int(re.sub(r"\s", "", mb.group(1)))
    if budget and 500 <= budget <= 1_000_000:
        out["budget_rub"] = budget

    # --- состав
    adults = None
    for w, n in WORD_PEOPLE.items():
        if w in t:
            adults = n
    if re.search(r"с (женой|мужем|девушкой|парнем|подругой|другом)", t):
        adults = max(adults or 0, 2)
    if mp := re.search(r"(\d{1,2})\s*(?:человек|чел\b|взросл)", t):
        adults = int(mp.group(1))
    if adults is None and re.search(r"\b(один|одна|сам|соло)\b", t):
        adults = 1
    children = None
    if mc := re.search(r"(\d{1,2})\s*(?:дет|ребен|ребят)", t):
        children = int(mc.group(1))
    elif re.search(r"ребенк|с сыном|с дочк|с дочерью", t):
        children = 1
    elif "с детьми" in t:
        children = 2
    if adults is not None and children and re.search(r"(\d{1,2})\s*человек", t):
        adults = max(1, adults - children)  # «4 человека, из них двое детей»
    if adults:
        out["adults"] = min(adults, 10)
    if children is not None:
        out["children"] = min(children, 10)

    # --- интересы, темп, транспорт, потребности
    interests = [k for k, words in INTEREST_WORDS.items() if any(w in t for w in words)]
    out["interests"] = interests
    if re.search(r"насыщен|максимум|побольше|успеть вс", t):
        out["pace"] = "active"
    elif re.search(r"спокойн|неспеш|не спеша|расслаб", t):
        out["pace"] = "calm"
    if re.search(r"на машин|на авто|своей машин|на своей", t):
        out["transport"] = "car"
    elif "такси" in t:
        out["transport"] = "taxi"
    elif "пешком" in t:
        out["transport"] = "walk"
    needs = []
    if re.search(r"коляск|инвалид|доступн|маломобил", t):
        needs.append("accessible")
    if re.search(r"вегетариан|веган|без мяса", t):
        needs.append("vegetarian")
    if re.search(r"с собак|с животн|с кот|с питомц", t):
        needs.append("pets")
    out["needs"] = needs

    questions = []
    if "budget_rub" not in out:
        questions.append("какой у вас бюджет на поездку")
    if not out.get("date_from"):
        questions.append("на какие даты или на сколько дней вы едете")
    if questions:
        out["clarifying_question"] = ("Подскажите, " + " и ".join(questions) + "?")[:200]
    return ParsedTrip(**{k: v for k, v in out.items() if v is not None})
