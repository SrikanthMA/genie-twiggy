"""What Genie remembers, derived from past orders only. The customer can see, pause or reset it."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import safety
from ..db import utcnow
from ..models import Dish, Order, User

MEALS = (
    # start hour, label, dish-name words that suit it
    (5, "breakfast", ("idli", "dosa", "vada", "upma", "paratha")),
    (11, "lunch", ("thali", "biryani", "rice", "khichdi", "bowl")),
    (16, "evening snack", ("chaat", "puri", "pav", "dabeli", "vada", "roll")),
    (19, "dinner", ("biryani", "paneer", "dal", "curry", "chicken", "noodles")),
    (23, "late-night bite", ("rasmalai", "jamun", "brownie", "custard", "roll")),
)


def meal_at(hour: int) -> tuple[str, tuple[str, ...]]:
    label, words = MEALS[-1][1:]
    for start, name, w in MEALS:
        if hour >= start:
            label, words = name, w
    return label, words


def usuals(db: Session, user: User, limit: int = 3) -> list[dict]:
    """Most repeated baskets, newest first on ties. Dishes that no longer fit the profile are dropped."""
    if not user.memory_enabled:
        return []
    q = select(Order).where(Order.user_id == user.id, Order.status != "CANCELLED")
    if user.memory_since:
        q = q.where(Order.placed_at > user.memory_since)
    baskets: Counter = Counter()
    latest: dict = {}
    for o in db.scalars(q.order_by(Order.placed_at.desc()).limit(50)):
        key = (o.restaurant_id, tuple(sorted((i.dish_id, i.quantity) for i in o.items)))
        baskets[key] += 1
        latest.setdefault(key, o)
    out = []
    for key, times in sorted(baskets.items(), key=lambda kv: (-kv[1], -latest[kv[0]].placed_at.timestamp())):
        o = latest[key]
        items = [
            {"dish_id": i.dish_id, "name": i.name, "quantity": i.quantity}
            for i in o.items
            if not safety.conflicts(db.get(Dish, i.dish_id), user.diet, user.allergens)
        ]
        if items:
            out.append(
                {"restaurant_id": o.restaurant_id, "restaurant_name": o.restaurant.name, "items": items, "times": times}
            )
    return out[:limit]


def forget(db: Session, user: User) -> None:
    user.memory_since = utcnow()
    db.commit()
