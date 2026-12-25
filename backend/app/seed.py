"""Load the Twiggy dataset. Idempotent: run it as often as you like.

    python -m app.seed
"""

import json

from sqlalchemy import func, inspect, select, text

from .config import get_settings
from .db import Base, engine, session_scope
from .models import Dish, Restaurant

# Columns added after the first release. create_all makes new tables but never changes existing ones,
# so a database from an earlier version gets these added here.
_ADDED = {"confirmations": {"budget_prompted_at": "TIMESTAMP"}, "carts": {"guests": "JSON"}}


def _upgrade() -> None:
    have = inspect(engine)
    with engine.begin() as conn:
        for table, columns in _ADDED.items():
            present = {c["name"] for c in have.get_columns(table)}
            for name, kind in columns.items():
                if name not in present:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {kind}"))


def seed(force: bool = False) -> tuple[int, int]:
    Base.metadata.create_all(engine)
    _upgrade()
    data = get_settings().data_dir
    with session_scope() as db:
        have = db.scalar(select(func.count()).select_from(Dish)) or 0
        restaurants = json.loads((data / "restaurants.json").read_text("utf-8"))
        dishes = json.loads((data / "dishes.json").read_text("utf-8"))
        if have != len(dishes) or force:
            for row in restaurants:
                db.merge(Restaurant(**row))
            db.flush()
            for row in dishes:
                db.merge(Dish(**row))
            db.commit()
        return len(restaurants), len(dishes)


if __name__ == "__main__":
    r, d = seed(force=True)
    print(f"Seeded {r} restaurants and {d} dishes into {engine.url.render_as_string(hide_password=True)}")
