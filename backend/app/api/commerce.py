"""Twiggy Commerce API (REST). Same service functions as the MCP tools."""

import asyncio
import secrets
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .. import geo, safety
from ..config import get_settings
from ..db import session_scope
from ..errors import CommerceError
from ..models import AuthToken, Cart, Restaurant, User
from ..schemas import CartOut, MenuOut, OrderOut, PreviewOut, SearchOut, UserOut
from ..services import accounts, carts, catalog, memory, orders
from .deps import COOKIE, DB, CurrentUser, rate_limit, raw_token

router = APIRouter(prefix="/api")


# --- Accounts ---------------------------------------------------------------------------


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=80)
    city: str

    _city = field_validator("city")(geo.normalize_city)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    diet: str | None = None
    allergens: list[str] | None = Field(None, max_length=20)
    default_budget: int | None = Field(None, ge=1, le=100_000)
    city: str | None = None
    address_line: str | None = Field(None, min_length=3, max_length=240)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    memory_enabled: bool | None = None

    @field_validator("diet")
    @classmethod
    def _diet(cls, v):
        return safety.normalize_diet(v) if v is not None else v

    @field_validator("allergens")
    @classmethod
    def _allergens(cls, v):
        return safety.normalize_allergens(v) if v is not None else v

    @field_validator("city")
    @classmethod
    def _city(cls, v):
        return geo.normalize_city(v) if v is not None else v


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE, token, max_age=s.session_days * 86400, httponly=True, samesite="lax", secure=s.cookie_secure, path="/"
    )


@router.post("/auth/signup", status_code=201, dependencies=[rate_limit("signup", 20, 60)])
def signup(body: SignupIn, db: DB, response: Response) -> UserOut:
    user = accounts.signup(db, body.email, body.password, body.name, body.city)
    _set_cookie(response, accounts.issue_token(db, user, "session"))
    return accounts.user_out(user)


@router.post("/auth/login", dependencies=[rate_limit("login", 10, 60)])
def login(body: LoginIn, db: DB, response: Response) -> UserOut:
    user = accounts.login(db, body.email, body.password)
    _set_cookie(response, accounts.issue_token(db, user, "session"))
    return accounts.user_out(user)


class DemoIn(BaseModel):
    city: str = "Bengaluru"

    _city = field_validator("city")(geo.normalize_city)


@router.post("/auth/demo", status_code=201, dependencies=[rate_limit("signup", 20, 60)])
def demo(body: DemoIn, db: DB, response: Response) -> UserOut:
    """A throwaway account, so someone can try Genie without giving an email."""
    user = accounts.create_eval_user(db, "nonveg", [], body.city, 500)
    user.name = "Guest"
    db.commit()
    _set_cookie(response, accounts.issue_token(db, user, "session"))
    return accounts.user_out(user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, db: DB, user: CurrentUser) -> Response:
    accounts.revoke_token(db, raw_token(request))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return accounts.user_out(user)


@router.patch("/me")
def update_me(body: ProfileIn, db: DB, user: CurrentUser) -> UserOut:
    changes = body.model_dump(exclude_unset=True)
    clearable = {"default_budget"}
    changes = {k: v for k, v in changes.items() if v is not None or k in clearable}
    return accounts.user_out(accounts.update_profile(db, user, changes))


class TokenIn(BaseModel):
    label: str = Field("MCP client", max_length=60)


@router.post("/tokens", status_code=201)
def create_token(body: TokenIn, db: DB, user: CurrentUser) -> dict:
    """A bearer token for an outside assistant. Shown once; only its hash is stored."""
    return {"token": accounts.issue_token(db, user, "mcp", body.label), "mcp_url": f"{get_settings().public_url}/mcp"}


@router.get("/tokens")
def list_tokens(db: DB, user: CurrentUser) -> list[dict]:
    rows = db.scalars(
        select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.kind == "mcp", AuthToken.revoked_at.is_(None))
    )
    return [{"id": t.id, "label": t.label, "created_at": t.created_at, "expires_at": t.expires_at} for t in rows]


@router.delete("/tokens/{token_id}", status_code=204)
def delete_token(token_id: str, db: DB, user: CurrentUser) -> None:
    row = db.get(AuthToken, token_id)
    if row is None or row.user_id != user.id:
        raise CommerceError("TOKEN_NOT_FOUND", "No such token.", 404)
    row.revoked_at = datetime.now(ZoneInfo("UTC"))
    db.commit()


class EvalTokenIn(BaseModel):
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str = "Bengaluru"
    budget: int | None = Field(None, ge=1)

    _diet = field_validator("diet")(safety.normalize_diet)
    _allergens = field_validator("allergens")(safety.normalize_allergens)
    _city = field_validator("city")(geo.normalize_city)


@router.post("/eval/token", dependencies=[rate_limit("eval", 240, 60)])
def eval_token(body: EvalTokenIn, db: DB) -> dict:
    """Create a fresh user with this profile and return a bearer token for /mcp."""
    if not get_settings().eval_tokens_enabled:
        raise CommerceError("DISABLED", "Evaluation tokens are turned off on this server.", 404)
    user = accounts.create_eval_user(db, body.diet, body.allergens, body.city, body.budget)
    return {"token": accounts.issue_token(db, user, "eval")}


# --- Catalogue --------------------------------------------------------------------------


def _browser(request: Request, db: Session, city: str | None) -> User:
    """Logged-in customer, or an anonymous visitor who can only browse."""
    user = accounts.user_for_token(db, raw_token(request))
    if user:
        return user
    try:
        c = geo.normalize_city(city) if city else "Bengaluru"
    except ValueError as e:
        raise CommerceError("UNKNOWN_CITY", str(e), 422) from None
    address, lat, lng = geo.default_location(c)
    return User(diet="nonveg", allergens=[], city=c, address_line=address, lat=lat, lng=lng, memory_enabled=False)


@router.get("/cities")
def cities(db: DB) -> dict:
    kitchens: dict[str, set[str]] = {}
    for city, kitchen in db.execute(select(Restaurant.city, Restaurant.cuisine).distinct()):
        kitchens.setdefault(city, set()).add(kitchen)
    return {
        "cities": [
            {"name": c, "localities": [{"name": n, "lat": p[0], "lng": p[1]} for n, p in places.items()]}
            for c, places in geo.LOCALITIES.items()
        ],
        "cuisines": catalog.CUISINES,
        "cuisine_groups": catalog.CUISINE_GROUPS,
        "cuisines_by_city": {c: sorted(k) for c, k in kitchens.items()},  # so the site offers only what a city has
        "tracked_allergens": sorted(safety.KNOWN),
    }


@router.get("/restaurants")
def restaurants(
    request: Request,
    db: DB,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg: bool | None = None,
    jain: bool | None = None,
    max_price: Annotated[int | None, Query(ge=0)] = None,
    min_price: Annotated[int | None, Query(ge=0)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=1)] = None,
    min_spice: Annotated[int | None, Query(ge=0, le=5)] = None,
    max_spice: Annotated[int | None, Query(ge=0, le=5)] = None,
    open_only: bool = True,
    max_distance_km: Annotated[float | None, Query(gt=0, le=50)] = None,
    sort_by: Literal["recommended", "rating", "eta", "price", "distance"] = "recommended",
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
) -> SearchOut:
    args = {k: v for k, v in locals().items() if k not in ("request", "db")}
    return catalog.search(db, _browser(request, db, city), **args)


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, request: Request, db: DB, city: str | None = None) -> MenuOut:
    return catalog.get_menu(db, _browser(request, db, city), restaurant_id)


@router.get("/suggestions")
def suggestions(request: Request, db: DB, city: str | None = None) -> dict:
    """Dishes that suit the time of day in India, plus the customer's usuals."""
    user = _browser(request, db, city)
    label, words = memory.meal_at(datetime.now(ZoneInfo("Asia/Kolkata")).hour)
    picks, dishes_seen, places_seen = [], set(), set()
    for w in words:
        for hit in catalog.search(db, user, query=w, limit=6, dishes_per_restaurant=1).restaurants:
            dish = hit.dishes[0]
            name = dish.name.split(" (")[0]
            if name not in dishes_seen and hit.id not in places_seen:
                dishes_seen.add(name)
                places_seen.add(hit.id)
                picks.append({"dish": dish, "restaurant_id": hit.id, "restaurant_name": hit.name})
                break
    return {"meal": label, "dishes": picks[:4], "usuals": memory.usuals(db, user) if user.id else []}


# --- Cart and orders --------------------------------------------------------------------


class CartItemIn(BaseModel):
    dish_id: str
    quantity: int = Field(1, ge=0, le=carts.MAX_QTY)
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False
    exclude_allergens: list[str] | None = None


@router.get("/cart")
def get_cart(db: DB, user: CurrentUser) -> CartOut:
    return carts.view(db, user)


@router.post("/cart/items")
def post_cart(body: CartItemIn, db: DB, user: CurrentUser) -> CartOut:
    return carts.add_item(db, user, **body.model_dump())


@router.delete("/cart")
def delete_cart(db: DB, user: CurrentUser) -> CartOut:
    return carts.clear(db, user)


class PlaceIn(BaseModel):
    confirmation_id: str
    high_value_approved: bool = False
    budget_approved: bool = False


@router.post("/orders/preview")
def preview(db: DB, user: CurrentUser) -> PreviewOut:
    return orders.preview(db, user)


@router.post("/orders", status_code=201)
def place(body: PlaceIn, db: DB, user: CurrentUser) -> OrderOut:
    return orders.place(db, user, body.confirmation_id, body.high_value_approved, body.budget_approved)


@router.get("/orders")
def order_history(db: DB, user: CurrentUser) -> list[OrderOut]:
    return orders.history(db, user)


@router.get("/orders/{order_id}")
def get_order(order_id: str, db: DB, user: CurrentUser) -> OrderOut:
    return orders.track(db, user, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, db: DB, user: CurrentUser) -> OrderOut:
    return orders.cancel(db, user, order_id)


@router.get("/orders/{order_id}/stream")
async def stream_order(order_id: str, request: Request, user: CurrentUser) -> StreamingResponse:
    """Server-sent events: one `order` event now and one at every status change."""

    def snapshot() -> OrderOut:
        with session_scope() as db:
            return orders.track(db, db.get(User, user.id), order_id)

    first = await run_in_threadpool(snapshot)

    async def events():
        current, idle = first, 0
        yield f"event: order\ndata: {current.model_dump_json()}\n\n"
        while current.status not in ("DELIVERED", "CANCELLED") and not await request.is_disconnected():
            await asyncio.sleep(1)
            latest = await run_in_threadpool(snapshot)
            if latest.status != current.status:
                current, idle = latest, 0
                yield f"event: order\ndata: {current.model_dump_json()}\n\n"
            elif (idle := idle + 1) % 15 == 0:
                yield ": keep-alive\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


# --- Memory -----------------------------------------------------------------------------


@router.get("/memory")
def get_memory(db: DB, user: CurrentUser) -> dict:
    return {"enabled": user.memory_enabled, "since": user.memory_since, "usuals": memory.usuals(db, user, 10)}


@router.delete("/memory")
def delete_memory(db: DB, user: CurrentUser) -> dict:
    memory.forget(db, user)
    return get_memory(db, user)


# --- Group orders -----------------------------------------------------------------------
# The host owns the cart, the preview and the payment decision. A guest holds only the link: they can see the menu and
# the items, and add to them. Each guest can state their own diet and allergies: their dishes are then checked against
# those, and the host's dishes against the host's profile. A guest who states nothing gets the host's rules.


class GuestItemIn(BaseModel):
    guest_name: str = Field(min_length=1, max_length=40)
    dish_id: str
    quantity: int = Field(1, ge=1, le=10)
    diet: str | None = Field(None, description="The guest's own diet. With allergens, makes this dish checked for them")
    allergens: list[str] | None = Field(None, max_length=20)
    _diet = field_validator("diet")(lambda v: safety.normalize_diet(v) if v else None)

    @field_validator("guest_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v or not all(ch.isalnum() or ch in " .'-" for ch in v):
            raise ValueError("Use letters, digits and spaces in your name.")
        return v


@router.post("/group")
def open_group(db: DB, user: CurrentUser) -> dict:
    cart = carts.load(db, user, lock=True)
    if not cart.items:
        raise CommerceError("CART_EMPTY", "Add one dish first, so friends know which restaurant to pick from.", 409)
    cart.group_code = cart.group_code or secrets.token_urlsafe(12)
    db.commit()
    return {"code": cart.group_code}


@router.delete("/group", status_code=204)
def close_group(db: DB, user: CurrentUser) -> None:
    carts.load(db, user, lock=True).group_code = None
    db.commit()


def _group(db: Session, code: str) -> tuple[User, Cart]:
    cart = db.scalar(select(Cart).where(Cart.group_code == code))
    if cart is None or cart.restaurant_id is None:
        raise CommerceError("GROUP_CLOSED", "This group order has closed. Ask the host for a new link.", 404)
    return db.get(User, cart.user_id), cart


def _group_view(db: Session, code: str, diet: str | None = None, allergens: list[str] | None = None) -> dict:
    host, cart = _group(db, code)
    out = carts.cart_out(db, host, cart)
    m = catalog.get_menu(db, host, cart.restaurant_id)
    avoid = set(safety.normalize_allergens(allergens))

    def fits(d) -> dict:
        # Checked against the guest's own diet and allergies when they gave them. Without them the host's rules
        # apply, and the guest sees only "not available here", nothing about the host's health.
        if diet:
            clash = safety.conflicts(d, diet, avoid)
            return {"fits": not clash, "why": " ".join(c.message for c in clash)}
        return {"fits": d.compatible, "why": "" if d.compatible else "Not available in this group order."}

    # Nothing about the host beyond a first name: no address, diet, allergens or budget.
    return {
        "host": host.name.split(" ")[0],
        "restaurant": m.restaurant.model_dump(include={"id", "name", "cuisine", "rating", "city"}),
        "items": [i.model_dump(include={"dish_id", "name", "quantity", "unit_price", "added_by"}) for i in out.items],
        "total": out.total,
        "dishes": [{**d.model_dump(exclude={"compatible", "conflicts", "eta_minutes"}), **fits(d)} for d in m.dishes],
    }


@router.get("/group/{code}")
def view_group(
    code: str, db: DB, diet: str | None = None, allergens: Annotated[list[str] | None, Query()] = None
) -> dict:
    return _group_view(db, code, safety.normalize_diet(diet) if diet else None, allergens)


@router.post("/group/{code}/items", dependencies=[rate_limit("group", 60, 60)])
def add_to_group(code: str, body: GuestItemIn, db: DB) -> dict:
    host, cart = _group(db, code)
    own = (body.diet, safety.normalize_allergens(body.allergens)) if body.diet else None
    try:
        carts.add_item(db, host, body.dish_id, body.quantity, contributor=body.guest_name, guest_profile=own)
    except CommerceError as e:
        db.rollback()
        if e.code in ("ALLERGEN_CONFLICT", "ALLERGEN_UNVERIFIED", "DIET_CONFLICT"):
            if e.details.get("eater") == body.guest_name:
                raise  # the guest's own diet or allergy: tell them exactly why
            # Anyone else's (the host's, when the guest gave no profile): no detail, so guests can't probe it.
            raise CommerceError("NOT_ALLOWED_HERE", "That dish can't go in this group order.", 422) from None
        raise
    return _group_view(db, code, *(own or (None, None)))
