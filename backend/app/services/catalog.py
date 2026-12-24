import re
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from .. import geo, safety
from ..errors import CommerceError
from ..models import Dish, Restaurant, User
from ..schemas import DishOut, MenuOut, RestaurantHit, RestaurantOut, SearchOut

CUISINES = ("Biryani", "Chinese", "Desserts", "Healthy", "North Indian", "Seafood", "South Indian", "Street Food")
# Groups shown to customers. The dataset's own cuisine on each restaurant is never changed.
CUISINE_GROUPS = {"Indian": ("North Indian", "South Indian", "Biryani", "Street Food")}
_CUISINE_ALIASES = {
    "indian": "Indian", "indian food": "Indian", "desi": "Indian", "desi food": "Indian",
    "dessert": "Desserts", "sweet": "Desserts", "sweets": "Desserts", "indo chinese": "Chinese",
    "indian chinese": "Chinese", "biriyani": "Biryani", "chaat": "Street Food", "salad": "Healthy",
    "south": "South Indian", "north": "North Indian", "punjabi": "North Indian",
}  # fmt: skip
_STOP = set(
    "a an and any are arrives at best can deliver delivered dish dishes eat find food for from get give good hungry i "
    "im in is it like me meal minutes my near no nice of on or order please restaurant restaurants rs rupees show some "
    "something that the to today tonight under want with within within you".split()
)


def normalize_cuisine(value: str) -> str | None:
    v = re.sub(r"[\s_\-]+", " ", value.strip().lower())
    for c in (*CUISINES, *CUISINE_GROUPS):
        if v in (c.lower(), c.lower().rstrip("s")):
            return c
    return _CUISINE_ALIASES.get(v)


@lru_cache(maxsize=4096)
def _tokens(text: str) -> frozenset[str]:
    words = re.findall(r"[a-z0-9]+", text.lower().replace("biriyani", "biryani").replace("biriani", "biryani"))
    return frozenset(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words)


def distance_to(user: User, r: Restaurant) -> float:
    return geo.distance_km(user.lat, user.lng, r.lat, r.lng)


def dish_out(d: Dish, travel: int, diet: str, allergens: set[str]) -> DishOut:
    found = safety.conflicts(d, diet, allergens)
    return DishOut(
        id=d.id, name=d.name, veg_type=d.veg_type, jain_friendly=d.jain_friendly, spice_level=d.spice_level,
        allergens=sorted(safety.dish_allergens(d)), price=d.price, prep_minutes=d.prep_minutes,
        eta_minutes=d.prep_minutes + travel, rating=d.rating, compatible=not found,
        conflicts=[c.message for c in found],
    )  # fmt: skip


def _restaurant_fields(r: Restaurant, km: float, eta: int) -> dict:
    text, flagged = safety.clean_description(r.description)
    return dict(
        id=r.id, name=r.name, city=r.city, cuisine=r.cuisine, rating=r.rating, is_open=r.is_open,
        open_hours=r.open_hours, price_band=r.price_band, distance_km=round(km, 1), eta_minutes=eta,
        description=text, description_filtered=flagged,
    )  # fmt: skip


_food_words: set[str] = set()


def _is_food(db: Session, words: frozenset[str]) -> bool:
    if not _food_words:
        for name in db.scalars(select(Dish.name).distinct()):
            _food_words.update(_tokens(name))
    return words <= _food_words


def _match(db: Session, dishes: list[Dish], query: str) -> tuple[list[Dish], str | None]:
    """Narrow dishes by free text, most specific reading first.

    Restaurant names are full of food words that say nothing about the menu ("Dosa Junction 7"
    sells desserts), so a query made only of food words never matches on a restaurant's name.
    """
    want = frozenset(t for t in _tokens(query) if t not in _STOP)
    if not want:
        return dishes, None

    def place(d: Dish) -> frozenset[str]:
        return _tokens(d.restaurant.name)

    readings = [lambda d: want <= _tokens(d.name), lambda d: want <= _tokens(d.restaurant.cuisine)]
    if not _is_food(db, want):
        readings.append(lambda d: want <= place(d))
        # "masala dosa from Desi Kitchen 74": the whole restaurant name plus dish words
        readings.append(lambda d: place(d) <= want and want - place(d) <= _tokens(d.name))
    readings.append(lambda d: want <= _tokens(f"{d.name} {d.restaurant.cuisine}"))
    for fits in readings:
        if hits := [d for d in dishes if fits(d)]:
            return hits, None
    return [], f"Nothing on Twiggy here matches “{query.strip()[:60]}”."


def search(
    db: Session,
    user: User,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg: bool | None = None,
    jain: bool | None = None,
    max_price: int | None = None,
    min_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    open_only: bool = True,
    max_distance_km: float | None = None,
    sort_by: str = "recommended",
    limit: int = 10,
    dishes_per_restaurant: int = 3,
) -> SearchOut:
    try:
        where = geo.normalize_city(city) if city else user.city
    except ValueError as e:
        raise CommerceError("UNKNOWN_CITY", str(e), cities=list(geo.CITIES)) from None
    kitchen = None
    if cuisine:
        kitchen = normalize_cuisine(cuisine)
        if kitchen is None:
            known = f"Cuisines on Twiggy: {', '.join(CUISINES)}, or Indian for all four Indian kitchens."
            raise CommerceError("UNKNOWN_CUISINE", known, cuisines=CUISINES)
    allergens = set(user.allergens) | set(safety.normalize_allergens(exclude_allergens))

    q = select(Dish).join(Restaurant).options(joinedload(Dish.restaurant)).where(Restaurant.city == where)
    if kitchen:
        q = q.where(Restaurant.cuisine.in_(CUISINE_GROUPS.get(kitchen, (kitchen,))))
    if min_rating is not None:
        q = q.where(Restaurant.rating >= min_rating)
    if open_only:
        q = q.where(Restaurant.is_open)
    if veg is not None:
        q = q.where(Dish.veg_type == "veg") if veg else q.where(Dish.veg_type != "veg")
    if jain:
        q = q.where(Dish.jain_friendly, Dish.veg_type == "veg")
    if max_price is not None:
        q = q.where(Dish.price <= max_price)
    if min_price is not None:
        q = q.where(Dish.price >= min_price)
    if min_spice is not None:
        q = q.where(Dish.spice_level >= min_spice)
    if max_spice is not None:
        q = q.where(Dish.spice_level <= max_spice)

    pool, note = _match(db, list(db.scalars(q)), query or "")

    travel: dict[str, tuple[float, int]] = {}
    grouped: dict[str, list[DishOut]] = {}
    owners: dict[str, Restaurant] = {}
    excluded, reasons = 0, []
    for d in pool:
        r = d.restaurant
        if r.id not in travel:
            km = distance_to(user, r)
            travel[r.id] = (km, geo.travel_minutes(km))
        out = dish_out(d, travel[r.id][1], user.diet, allergens)
        if max_eta_minutes is not None and out.eta_minutes > max_eta_minutes:
            continue
        if max_distance_km is not None and travel[r.id][0] > max_distance_km:
            continue
        if not out.compatible:
            excluded += 1
            reasons += [c for c in out.conflicts if c not in reasons][: max(0, 4 - len(reasons))]
            continue
        owners[r.id] = r
        grouped.setdefault(r.id, []).append(out)

    hits: list[RestaurantHit] = []
    for rid, dishes in grouped.items():
        dishes.sort(key=lambda d: (-d.rating, d.price, d.id))
        if sort_by == "price":
            dishes.sort(key=lambda d: (d.price, -d.rating))
        elif sort_by == "distance":
            dishes.sort(key=lambda d: (-d.rating, d.price))
        elif sort_by == "eta":
            dishes.sort(key=lambda d: (d.eta_minutes, -d.rating))
        hits.append(
            RestaurantHit(
                **_restaurant_fields(owners[rid], travel[rid][0], min(d.eta_minutes for d in dishes)),
                price_from=min(d.price for d in dishes),
                matching_dish_count=len(dishes),
                dishes=dishes[:dishes_per_restaurant],
            )
        )
    order = {
        "rating": lambda h: (-h.rating, h.eta_minutes),
        "eta": lambda h: (h.eta_minutes, -h.rating),
        "price": lambda h: (h.price_from, -h.rating),
        "distance": lambda h: (h.distance_km, -h.rating),
        # Rating, less a tenth of a star per five minutes of waiting.
        "recommended": lambda h: (-(h.rating + h.dishes[0].rating) / 2 + h.eta_minutes / 50, h.id),
    }
    hits.sort(key=order.get(sort_by, order["recommended"]))
    if not hits and excluded:
        note = "Dishes matched, but all of them conflict with this customer's diet or allergens. Offer an alternative."
    elif not hits and note is None:
        note = "No open restaurant matches these filters. Try a higher price, a longer time or another cuisine."
    applied = {
        "city": where, "diet": user.diet, "avoiding": sorted(allergens), "query": query, "cuisine": kitchen,
        "max_price": max_price, "max_eta_minutes": max_eta_minutes, "min_rating": min_rating,
        "min_spice": min_spice, "max_spice": max_spice, "open_only": open_only, "max_distance_km": max_distance_km,
        "sort_by": sort_by,
    }  # fmt: skip
    return SearchOut(
        city=where, count=len(hits), restaurants=hits[:limit], excluded_for_safety=excluded, excluded_reasons=reasons,
        applied={k: v for k, v in applied.items() if v is not None}, note=note,
    )  # fmt: skip


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    only_compatible: bool = False,
    max_price: int | None = None,
    exclude_allergens: list[str] | None = None,
) -> MenuOut:
    r = db.get(Restaurant, restaurant_id.strip().upper(), options=[selectinload(Restaurant.dishes)])
    if r is None:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"There is no restaurant {restaurant_id[:20]}.", 404)
    km = distance_to(user, r)
    travel = geo.travel_minutes(km)
    allergens = set(user.allergens) | set(safety.normalize_allergens(exclude_allergens))
    dishes = [dish_out(d, travel, user.diet, allergens) for d in r.dishes]
    fastest = min(d.eta_minutes for d in dishes)
    if only_compatible:
        dishes = [d for d in dishes if d.compatible]
    if max_price is not None:
        dishes = [d for d in dishes if d.price <= max_price]
    notes = []
    if not r.is_open:
        notes.append(f"{r.name} is closed and cannot take orders.")
    if r.city != user.city:
        notes.append(f"{r.name} is in {r.city}; it does not deliver to {user.city}.")
    return MenuOut(
        restaurant=RestaurantOut(**_restaurant_fields(r, km, fastest)), dishes=dishes, note=" ".join(notes) or None
    )
