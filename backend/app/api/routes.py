"""HTTP API v1."""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.catalog import Catalog
from app.config import get_settings
from app.llm.parser import ParsedTrip
from app.llm.providers import Assistant
from app.models import Hotel, Link, Photo, Place, PlanningResult, Restaurant, TripRequest
from app.planner.engine import (SwapError, apply_hotel, apply_swap, build_plans, hotel_options,
                                swap_alternatives)
from app.security import limiter
from app.storage import PlanStore, count_activity

router = APIRouter(prefix="/api/v1")

Token = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{16,64}$")]
EntityId = Annotated[str, Path(pattern=r"^[a-z0-9-]{2,64}$")]
PLAN_ID = r"^(economy|balanced|comfort)(-[23])?$"


def get_store(request: Request) -> PlanStore:
    return request.app.state.store


def get_catalog(request: Request) -> Catalog:
    """Актуальный каталог из базы (кеш в памяти, обновляется после правок в админке)."""
    return request.app.state.catalog.get()


def get_assistant(request: Request) -> Assistant:
    return request.app.state.assistant


class ParseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1000)


class PlansOut(BaseModel):
    token: str
    result: PlanningResult


class SwapIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str = Field(pattern=PLAN_ID)
    day_number: int = Field(ge=1, le=14)
    item_index: int = Field(ge=0, le=30)
    entity_id: str = Field(pattern=r"^[a-z0-9-]{2,64}$")


class HotelOption(BaseModel):
    hotel_id: str
    title: str
    category: str
    zone: str
    rating: float
    breakfast_included: bool
    cost_total_rub: int
    delta_rub: int
    fits: bool
    unverified: bool


class HotelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str = Field(pattern=PLAN_ID)
    hotel_id: str = Field(pattern=r"^[a-z0-9-]{2,64}$")


class Alternative(BaseModel):
    entity_id: str
    title: str
    cost_rub: int
    delta_rub: int
    fits: bool


@router.post("/visit", status_code=204)
@limiter.limit(lambda: get_settings().rate_limit_default)
def visit(request: Request) -> Response:
    if request.headers.get("X-Guide-Visit") != "1":
        raise HTTPException(400, "Некорректный запрос")
    with request.app.state.db.session.begin() as session:
        count_activity(session, visits=1)
    return Response(status_code=204)


@router.get("/health")
async def health(assistant: Assistant = Depends(get_assistant)) -> dict:
    return {"status": "ok", "ai_mode": assistant.mode}


@router.post("/parse", response_model=ParsedTrip)
@limiter.limit(lambda: get_settings().rate_limit_ai)
async def parse(request: Request, body: ParseIn, assistant: Assistant = Depends(get_assistant)) -> ParsedTrip:
    return await assistant.parse_trip(body.text, date.today())


@router.post("/plans", response_model=PlansOut)
@limiter.limit(lambda: get_settings().rate_limit_plan_create)
async def create_plans(request: Request, body: TripRequest, store: PlanStore = Depends(get_store),
                       assistant: Assistant = Depends(get_assistant),
                       cat: Catalog = Depends(get_catalog)) -> PlansOut:
    # Новые планы — только на ближайшие два года и не в прошлом (вчера допускаем из-за часовых поясов).
    # Проверка здесь, а не в модели: сохранённые планы должны открываться и после даты поездки.
    today = date.today()
    if body.date_from < today - timedelta(days=1) or body.date_from > today + timedelta(days=730):
        raise HTTPException(422, "Даты поездки должны быть не раньше сегодняшнего дня и не позже чем через два года")
    # Расчёт занимает до секунды процессора: считаем в отдельном потоке, чтобы сайт отвечал остальным,
    # и не больше нескольких расчётов сразу (защита от перегрузки пачкой тяжёлых запросов)
    slots: asyncio.Semaphore = request.app.state.plan_slots
    try:
        await asyncio.wait_for(slots.acquire(), timeout=5)
    except TimeoutError:
        raise HTTPException(503, "Сервис сейчас занят расчётами, попробуйте через несколько секунд") from None
    try:
        result = await run_in_threadpool(build_plans, body, cat)
    finally:
        slots.release()
    # Тексты для всех вариантов запрашиваются параллельно: ожидание не умножается на число планов
    decorated = list(await asyncio.gather(*(assistant.decorate(p, cat) for p in result.plans)))
    result = result.model_copy(update={"plans": decorated})
    token = store.save(result)
    return PlansOut(token=token, result=result)


@router.get("/plans/{token}", response_model=PlanningResult)
@limiter.limit(lambda: get_settings().rate_limit_default)
async def get_plans(request: Request, token: Token, store: PlanStore = Depends(get_store)) -> PlanningResult:
    result = store.get(token)
    if result is None:
        raise HTTPException(404, "План не найден или срок хранения истёк")
    return result


@router.delete("/plans/{token}", status_code=204)
@limiter.limit(lambda: get_settings().rate_limit_plans)
async def delete_plans(request: Request, token: Token, store: PlanStore = Depends(get_store)) -> Response:
    """Удаление плана владельцем ссылки до истечения срока хранения."""
    if not store.delete(token):
        raise HTTPException(404, "План не найден")
    return Response(status_code=204)


def _find_plan(result: PlanningResult, plan_id: str):
    for p in result.plans:
        if p.plan_id == plan_id:
            return p
    raise HTTPException(404, "Вариант плана не найден")


@router.get("/plans/{token}/alternatives", response_model=list[Alternative])
@limiter.limit(lambda: get_settings().rate_limit_default)
async def alternatives(request: Request, token: Token,
                       plan_id: Annotated[str, Query(pattern=PLAN_ID)],
                       day_number: Annotated[int, Query(ge=1, le=14)],
                       item_index: Annotated[int, Query(ge=0, le=30)],
                       store: PlanStore = Depends(get_store), cat: Catalog = Depends(get_catalog)):
    result = store.get(token)
    if result is None:
        raise HTTPException(404, "План не найден")
    plan = _find_plan(result, plan_id)
    try:
        return swap_alternatives(plan, result.request, cat, day_number, item_index)
    except SwapError as e:
        raise HTTPException(400, str(e)) from None


@router.post("/plans/{token}/swap", response_model=PlanningResult)
@limiter.limit(lambda: get_settings().rate_limit_plans)
async def swap(request: Request, token: Token, body: SwapIn, store: PlanStore = Depends(get_store),
               cat: Catalog = Depends(get_catalog)) -> PlanningResult:
    result = store.get(token)
    if result is None:
        raise HTTPException(404, "План не найден")
    plan = _find_plan(result, body.plan_id)
    try:
        new_plan = apply_swap(plan, result.request, cat, body.day_number, body.item_index, body.entity_id)
    except SwapError as e:
        raise HTTPException(409, str(e)) from None
    entity = cat.get(body.entity_id)
    if entity is not None and entity.tip:
        days = []
        for d in new_plan.days:
            items = [it.model_copy(update={"note": entity.tip}) if it.entity_id == entity.id else it
                     for it in d.items]
            days.append(d.model_copy(update={"items": items}))
        new_plan = new_plan.model_copy(update={"days": days})
    plans = [new_plan if p.plan_id == plan.plan_id else p for p in result.plans]
    result = result.model_copy(update={"plans": plans})
    store.update(token, result)
    return result


class PlaceCard(BaseModel):
    """Карточка места для главной страницы: только то, что нужно витрине."""
    id: str
    title: str
    category: str
    interests: list[str]
    price_rub: int
    price_per: str
    group_max: int | None
    duration_min: int
    rating: float
    slot: str
    short: str
    photo: Photo | None


class EntityExtra(BaseModel):
    """Что нужно плану о любой записи: фото, ссылки для оформления, адрес (для Яндекс Карт)."""
    kind: str
    title: str
    address: str
    demo: bool
    photo: Photo | None
    links: list[Link]


class CatalogSummary(BaseModel):
    places: list[PlaceCard]
    entities: dict[str, EntityExtra]


def _links(e) -> list[Link]:
    links = list(e.links)
    url = getattr(e, "affiliate_url", None)
    if url and not any(x.kind == "book" for x in links):
        links.insert(0, Link(kind="book", title="Бронирование", url=url))
    return links


def _short(text: str, limit: int = 140) -> str:
    first = text.split(". ")[0].rstrip(".")
    return (first if len(first) <= limit else first[: limit - 1].rsplit(" ", 1)[0] + "…") + ("" if first.endswith("…") else ".")


@router.get("/catalog/summary", response_model=CatalogSummary)
@limiter.limit(lambda: get_settings().rate_limit_default)
async def catalog_summary(request: Request, response: Response, cat: Catalog = Depends(get_catalog)):
    response.headers["Cache-Control"] = "public, max-age=300"
    places = [PlaceCard(id=p.id, title=p.title, category=p.category, interests=list(p.interests),
                        price_rub=p.price.adult_rub, price_per=p.price_per, group_max=p.group_max,
                        duration_min=p.duration_min, rating=p.rating, slot=p.slot, short=_short(p.description),
                        photo=p.photos[0] if p.photos else None)
              for p in cat.places]
    entities = {e.id: EntityExtra(kind=e.kind, title=e.title, address=e.address, demo=e.demo,
                                  photo=e.photos[0] if e.photos else None, links=_links(e))
                for e in (*cat.places, *cat.hotels, *cat.restaurants)}
    return CatalogSummary(places=places, entities=entities)


@router.get("/places/{entity_id}", response_model=Place | Hotel | Restaurant)
@limiter.limit(lambda: get_settings().rate_limit_default)
async def place(request: Request, entity_id: EntityId, cat: Catalog = Depends(get_catalog)):
    e = cat.get(entity_id)
    if e is None:
        raise HTTPException(404, "Место не найдено")
    return e


@router.get("/plans/{token}/hotels", response_model=list[HotelOption])
@limiter.limit(lambda: get_settings().rate_limit_default)
async def hotels(request: Request, token: Token, plan_id: Annotated[str, Query(pattern=PLAN_ID)],
                 store: PlanStore = Depends(get_store), cat: Catalog = Depends(get_catalog)):
    """Другие варианты жилья для плана: стоимость, разница со сметой и помещается ли в бюджет."""
    result = store.get(token)
    if result is None:
        raise HTTPException(404, "План не найден")
    return hotel_options(_find_plan(result, plan_id), result.request, cat)


@router.post("/plans/{token}/hotel", response_model=PlanningResult)
@limiter.limit(lambda: get_settings().rate_limit_plans)
async def change_hotel(request: Request, token: Token, body: HotelIn, store: PlanStore = Depends(get_store),
                       cat: Catalog = Depends(get_catalog)) -> PlanningResult:
    result = store.get(token)
    if result is None:
        raise HTTPException(404, "План не найден")
    plan = _find_plan(result, body.plan_id)
    try:
        new_plan = apply_hotel(plan, result.request, cat, body.hotel_id)
    except SwapError as e:
        raise HTTPException(409, str(e)) from None
    plans = [new_plan if p.plan_id == plan.plan_id else p for p in result.plans]
    result = result.model_copy(update={"plans": plans})
    store.update(token, result)
    return result
