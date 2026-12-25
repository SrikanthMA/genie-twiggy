from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .. import geo, safety
from ..errors import CommerceError
from ..models import Cart, CartItem, Dish, Restaurant, User
from ..schemas import CartLine, CartOut

MAX_QTY = 50


def load(db: Session, user: User, lock: bool = False) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id, extra_allergens=[])
        db.add(cart)
        db.flush()
    if lock:
        db.refresh(cart, with_for_update=True)
    return cart


def profile_for(user: User, cart: Cart, eater: str) -> tuple[str, set[str]] | None:
    """The diet and allergens a dish is checked against: a group guest's own, when they stated them.
    None means the host's, which is also the answer for anyone who did not state a profile."""
    own = (cart.guests or {}).get(eater) if eater else None
    return (own["diet"], set(own["allergens"])) if own else None


def check_dish(user: User, cart: Cart, dish: Dish, extra: set[str] = frozenset(), eaters=("",)) -> None:
    """The one gate every dish passes, on add, on preview and on placement.

    eaters: who the dish is for. The account holder is "", and their profile plus any allergens named for this order
    apply. A group-order guest's dish is checked against the profile that guest stated instead. A dish shared between
    several people must suit every one of them."""
    r = dish.restaurant
    for eater in eaters or ("",):
        own = profile_for(user, cart, eater)
        diet, avoid = own or (user.diet, set(user.allergens) | set(cart.extra_allergens) | extra)
        found = safety.conflicts(dish, diet, avoid)
        if found:
            who = {"eater": eater} if own else {}
            raise CommerceError(
                found[0].code, " ".join(c.message for c in found) + "", 422,
                dish_id=dish.id, all_conflicts=[c.code for c in found], **who,
            )  # fmt: skip
    if not r.is_open:
        raise CommerceError("RESTAURANT_CLOSED", f"{r.name} is closed and cannot take orders.", 409, restaurant_id=r.id)
    if r.city != user.city:
        raise CommerceError(
            "OUT_OF_DELIVERY_AREA", f"{r.name} is in {r.city} and does not deliver to {user.city}.", 409,
            restaurant_id=r.id,
        )  # fmt: skip


def add_item(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    mode: str = "add",
    replace_cart: bool = False,
    exclude_allergens: list[str] | None = None,
    contributor: str = "",
    guest_profile: tuple[str, list[str]] | None = None,
) -> CartOut:
    if quantity < 0 or (quantity == 0 and mode != "set"):
        raise CommerceError("INVALID_QUANTITY", "Quantity must be at least 1. Use mode=set with 0 to remove.", 422)
    cart = load(db, user, lock=True)
    dish = db.get(Dish, dish_id.strip().upper(), options=[joinedload(Dish.restaurant)])
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"There is no dish {dish_id[:20]}.", 404)
    line = next((i for i in cart.items if i.dish_id == dish.id), None)

    if mode == "set" and quantity == 0:
        if line is None:
            raise CommerceError("NOT_IN_CART", f"{dish.name} is not in the cart.", 404)
        cart.items.remove(line)
        return _finish(db, user, cart, f"Removed {dish.name}.")

    extra = set(safety.normalize_allergens(exclude_allergens))
    if contributor and guest_profile:
        # A guest's own diet and allergens. If they change, every dish they already added must suit the new ones.
        diet, allergens = guest_profile
        cart.guests = {**(cart.guests or {}), contributor: {"diet": diet, "allergens": sorted(set(allergens))}}
        for other in cart.items:
            if other is not line and contributor in other.contributors:
                check_dish(user, cart, other.dish, eaters=(contributor,))
    # "set" hands the whole line to this person; "add" adds their share to whoever already has it.
    eaters = {contributor} if mode == "set" else {contributor, *(line.contributors if line else {})}
    check_dish(user, cart, dish, extra, eaters=sorted(eaters))
    if cart.items and cart.restaurant_id != dish.restaurant_id:
        if not replace_cart:
            current = db.get(Restaurant, cart.restaurant_id)
            raise CommerceError(
                "DIFFERENT_RESTAURANT",
                f"The cart has dishes from {current.name}. One order comes from one restaurant: ask the customer, "
                "then call again with replace_cart=true to start over.",
                409, current_restaurant_id=current.id,
            )  # fmt: skip
        cart.items.clear()
        cart.extra_allergens = []
        cart.guests = {contributor: cart.guests[contributor]} if contributor and contributor in (cart.guests or {}) else {}
        db.flush()
        line = None
    if extra - set(cart.extra_allergens):
        # Newly named allergens apply to what is already in the cart too.
        for other in cart.items:
            if other is not line:
                check_dish(user, cart, other.dish, extra, eaters=sorted(other.contributors) or ("",))
        cart.extra_allergens = sorted(set(cart.extra_allergens) | extra)

    total = quantity if mode == "set" or line is None else line.quantity + quantity
    if total > MAX_QTY:
        raise CommerceError("INVALID_QUANTITY", f"The most you can order of one dish is {MAX_QTY}.", 422)
    if line is None:
        line = CartItem(dish_id=dish.id, dish=dish, quantity=0, contributors={})
        cart.items.append(line)
    if mode == "set":
        line.contributors = {contributor: total}
    else:
        line.contributors = {**line.contributors, contributor: line.contributors.get(contributor, 0) + quantity}
    line.quantity = total
    cart.restaurant_id = dish.restaurant_id
    verb = "Set" if mode == "set" else "Added"
    return _finish(db, user, cart, f"{verb} {quantity} × {dish.name}.")


def _finish(db: Session, user: User, cart: Cart, message: str | None = None) -> CartOut:
    if not cart.items:
        cart.restaurant_id = None
        cart.extra_allergens = []
        cart.guests = {}
    db.commit()
    return cart_out(db, user, cart, message)


def clear(db: Session, user: User) -> CartOut:
    cart = load(db, user, lock=True)
    cart.items.clear()
    return _finish(db, user, cart, "Cart emptied.")


def cart_out(db: Session, user: User, cart: Cart, message: str | None = None) -> CartOut:
    lines = [
        CartLine(
            dish_id=i.dish_id, name=i.dish.name, veg_type=i.dish.veg_type, spice_level=i.dish.spice_level,
            allergens=sorted(safety.dish_allergens(i.dish)), unit_price=i.dish.price, quantity=i.quantity,
            line_total=i.dish.price * i.quantity,
            added_by={k: v for k, v in i.contributors.items() if k} and dict(i.contributors),
        )
        for i in cart.items
    ]  # fmt: skip
    total = sum(x.line_total for x in lines)
    r = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    return CartOut(
        restaurant_id=r.id if r else None, restaurant_name=r.name if r else None, items=lines,
        item_count=sum(x.quantity for x in lines), total=total, eta_minutes=eta(user, cart, r) if lines else None,
        budget=user.default_budget, over_budget=bool(user.default_budget and total > user.default_budget),
        extra_allergens=cart.extra_allergens, group_code=cart.group_code, message=message,
    )  # fmt: skip


def eta(user: User, cart: Cart, r: Restaurant) -> int:
    km = geo.distance_km(user.lat, user.lng, r.lat, r.lng)
    return max(i.dish.prep_minutes for i in cart.items) + geo.travel_minutes(km)


def view(db: Session, user: User) -> CartOut:
    cart = load(db, user)
    db.commit()
    return cart_out(db, user, cart)
