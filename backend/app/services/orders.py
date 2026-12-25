import hashlib
import json
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import safety
from ..config import get_settings
from ..db import session_scope, utcnow
from ..errors import CommerceError
from ..models import Cart, Confirmation, Order, OrderEvent, OrderItem, User
from ..schemas import OrderEventOut, OrderLineOut, OrderOut, PreviewOut
from . import carts

LIFECYCLE = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
CANCELLABLE = ("PLACED", "ACCEPTED")


# --- Confirmation -----------------------------------------------------------------------


def cart_fingerprint(user: User, cart: Cart) -> str:
    """Everything the customer saw and agreed to. Any change makes old confirmations useless."""
    payload = {
        "restaurant": cart.restaurant_id,
        "items": sorted((i.dish_id, i.quantity, i.dish.price, sorted(i.contributors.items())) for i in cart.items),
        "guests": cart.guests or {},
        "address": [user.city, user.address_line, user.lat, user.lng],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _validate_cart(user: User, cart: Cart) -> int:
    if not cart.items:
        raise CommerceError("CART_EMPTY", "The cart is empty. Add a dish first.", 409)
    for item in cart.items:
        carts.check_dish(user, cart, item.dish, eaters=sorted(item.contributors) or ("",))
    return sum(i.dish.price * i.quantity for i in cart.items)


def preview(
    db: Session, user: User, max_total: int | None = None, exclude_allergens: list[str] | None = None
) -> PreviewOut:
    s = get_settings()
    cart = carts.load(db, user, lock=True)
    if cart.items and exclude_allergens:
        cart.extra_allergens = sorted({*cart.extra_allergens, *safety.normalize_allergens(exclude_allergens)})
    total = _validate_cart(user, cart)
    if max_total is not None and total > max_total:
        raise CommerceError(
            "OVER_LIMIT", f"The cart comes to ₹{total}, above the ₹{max_total} limit for this request.", 409,
            total=total, max_total=max_total,
        )  # fmt: skip
    now = utcnow()
    conf = Confirmation(
        id="cnf_" + secrets.token_urlsafe(18), user_id=user.id, cart_hash=cart_fingerprint(user, cart), total=total,
        created_at=now, expires_at=now + timedelta(seconds=s.confirmation_ttl_seconds),
    )  # fmt: skip
    db.add(conf)
    out = carts.cart_out(db, user, cart)
    db.commit()
    high = total > s.high_value_threshold
    warnings = []
    if out.over_budget:
        warnings.append(f"₹{total} is over your budget of ₹{user.default_budget}, so you will be asked to approve going over it.")
    if high:
        warnings.append(f"₹{total} is above ₹{s.high_value_threshold:,}, so you will be asked to approve it twice.")
    warnings += _for_friends(user, cart)
    return PreviewOut(
        confirmation_id=conf.id, expires_at=conf.expires_at, expires_in_seconds=s.confirmation_ttl_seconds, cart=out,
        total=total, eta_minutes=out.eta_minutes, delivery_address=user.address_line, warnings=warnings,
        requires_high_value_approval=high, requires_budget_approval=out.over_budget,
        next_step="Show this preview to the customer and wait for an explicit yes. Only then call place_order.",
    )  # fmt: skip


def _for_friends(user: User, cart) -> list[str]:
    """Group orders: a friend's dish that the host could not eat comes in the same delivery, so the host is told."""
    out = []
    for item in cart.items:
        friends = sorted(n for n in item.contributors if n and carts.profile_for(user, cart, n))
        if not friends or "" in item.contributors:
            continue
        clash = safety.conflicts(item.dish, user.diet, set(user.allergens) | set(cart.extra_allergens))
        if clash:
            why = " ".join(c.message for c in clash).replace("which you are avoiding", "which you avoid")
            out.append(f"For {' and '.join(friends)}, not you: {why} It comes in the same delivery, so keep it apart.")
    return out


def place(
    db: Session, user: User, confirmation_id: str, high_value_approved: bool = False, budget_approved: bool = False
) -> OrderOut:
    s = get_settings()
    cart = carts.load(db, user, lock=True)
    conf = db.get(Confirmation, (confirmation_id or "").strip())
    # Someone else's id looks exactly like one that does not exist.
    if conf is None or conf.user_id != user.id:
        raise CommerceError("CONFIRMATION_INVALID", "That confirmation id is not valid. Call preview_order first.", 403)
    if conf.used_at:
        done = db.scalar(select(Order).where(Order.confirmation_id == conf.id))
        raise CommerceError(
            "CONFIRMATION_USED", "This order was already placed. Nothing was ordered again.", 409,
            order_id=done.id if done else None,
        )  # fmt: skip
    if conf.expires_at <= utcnow():
        raise CommerceError("CONFIRMATION_EXPIRED", "That preview has expired. Preview the order again.", 409)
    total = _validate_cart(user, cart)
    if cart_fingerprint(user, cart) != conf.cart_hash or total != conf.total:
        raise CommerceError(
            "CART_CHANGED", "The cart, a price or the address changed after the preview. Preview it again.", 409
        )
    # Over the customer's saved budget, and above the high-value threshold, the server itself must first refuse
    # once and record that it asked. Sending the approval flag on the first call does not skip the question.
    budget = user.default_budget
    if budget and total > budget and not (conf.budget_prompted_at and budget_approved):
        conf.budget_prompted_at = utcnow()
        db.commit()
        raise CommerceError(
            "OVER_BUDGET_APPROVAL_REQUIRED",
            f"This order is ₹{total}, over the customer's budget of ₹{budget}. Ask them whether to go over their budget, "
            "then call place_order again with the same confirmation_id and budget_approved=true. If they say no, "
            "help them change the cart instead.",
            409, total=total, budget=budget,
        )  # fmt: skip
    # Above the threshold the server itself must first refuse once and record that it asked.
    # Sending the flag on the first call does not skip the question.
    if total > s.high_value_threshold and not (conf.high_value_prompted_at and high_value_approved):
        conf.high_value_prompted_at = utcnow()
        db.commit()
        raise CommerceError(
            "HIGH_VALUE_APPROVAL_REQUIRED",
            f"This order is ₹{total}, above ₹{s.high_value_threshold:,}. Ask the customer to approve that amount, then "
            "call place_order again with the same confirmation_id and high_value_approved=true.",
            409, total=total, threshold=s.high_value_threshold,
        )  # fmt: skip

    now = utcnow()
    # Atomic claim: of two simultaneous calls exactly one gets a row here.
    claimed = db.execute(
        update(Confirmation).where(Confirmation.id == conf.id, Confirmation.used_at.is_(None)).values(used_at=now)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise CommerceError("CONFIRMATION_USED", "This order was already placed. Nothing was ordered again.", 409)
    out = carts.cart_out(db, user, cart)
    order = Order(
        user_id=user.id, restaurant_id=cart.restaurant_id, confirmation_id=conf.id, status="PLACED", total=total,
        eta_minutes=out.eta_minutes, city=user.city, address_line=user.address_line, placed_at=now,
        items=[
            OrderItem(dish_id=i.dish_id, name=i.dish.name, unit_price=i.dish.price, quantity=i.quantity)
            for i in cart.items
        ],
        events=[OrderEvent(status="PLACED", at=now)],
    )  # fmt: skip
    db.add(order)
    cart.items.clear()
    cart.restaurant_id, cart.extra_allergens, cart.group_code = None, [], None
    db.commit()
    return order_out(order, f"Order placed with {order.restaurant.name}.")


# --- Lifecycle --------------------------------------------------------------------------


def _due(order: Order, now: datetime) -> list[tuple[str, datetime]]:
    s = get_settings()
    offsets = (0, s.sim_accepted_s, s.sim_preparing_s, s.sim_out_for_delivery_s, s.sim_delivered_s)
    at = LIFECYCLE.index(order.status)
    steps = [(st, order.placed_at + timedelta(seconds=o)) for st, o in zip(LIFECYCLE, offsets, strict=True)]
    return [(st, when) for st, when in steps[at + 1 :] if when <= now]


def advance(db: Session, order: Order) -> bool:
    """Move an order through every stage that is due, one at a time, never skipping one.

    Called by the background simulator and also on read, so a server that slept
    (free hosting tiers do) still reports the right status.
    """
    changed = False
    while order.status in LIFECYCLE[:-1] and (due := _due(order, utcnow())):
        nxt, when = due[0]
        moved = db.execute(update(Order).where(Order.id == order.id, Order.status == order.status).values(status=nxt))
        if moved.rowcount != 1:  # another worker or a cancellation got there first
            db.rollback()
            db.refresh(order)
            continue
        db.add(OrderEvent(order_id=order.id, status=nxt, at=when))
        db.commit()
        db.refresh(order)
        changed = True
    return changed


def tick() -> int:
    """One simulator pass over all live orders."""
    with session_scope() as db:
        live = db.scalars(select(Order).where(Order.status.in_(LIFECYCLE[:-1]))).all()
        return sum(advance(db, o) for o in live)


def _own(db: Session, user: User, order_id: str | None) -> Order:
    q = select(Order).where(Order.user_id == user.id)
    q = q.where(Order.id == order_id.strip()) if order_id else q.order_by(Order.placed_at.desc()).limit(1)
    order = db.scalar(q)
    if order is None:
        raise CommerceError("ORDER_NOT_FOUND", "No such order on this account.", 404)
    return order


def track(db: Session, user: User, order_id: str | None = None) -> OrderOut:
    order = _own(db, user, order_id)
    advance(db, order)
    return order_out(order)


def cancel(db: Session, user: User, order_id: str | None = None) -> OrderOut:
    order = _own(db, user, order_id)
    advance(db, order)
    now = utcnow()
    moved = db.execute(
        update(Order).where(Order.id == order.id, Order.status.in_(CANCELLABLE)).values(status="CANCELLED")
    )
    if moved.rowcount != 1:
        db.rollback()
        db.refresh(order)
        reason = {
            "CANCELLED": "This order is already cancelled.",
            "DELIVERED": "This order has been delivered.",
        }.get(order.status, "The kitchen has started cooking, so this order can no longer be cancelled.")
        raise CommerceError("NOT_CANCELLABLE", reason, 409, order_id=order.id, order_status=order.status)
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", at=now))
    db.commit()
    db.refresh(order)
    return order_out(order, "Order cancelled.")


def history(db: Session, user: User, limit: int = 20) -> list[OrderOut]:
    rows = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(limit)).all()
    for o in rows:
        advance(db, o)
    return [order_out(o) for o in rows]


def order_out(o: Order, message: str | None = None) -> OrderOut:
    return OrderOut(
        order_id=o.id, status=o.status, restaurant_id=o.restaurant_id, restaurant_name=o.restaurant.name,
        items=[OrderLineOut(dish_id=i.dish_id, name=i.name, unit_price=i.unit_price, quantity=i.quantity) for i in o.items],
        total=o.total, eta_minutes=o.eta_minutes, delivery_address=o.address_line, placed_at=o.placed_at,
        timeline=[OrderEventOut(status=e.status, at=e.at) for e in o.events], can_cancel=o.status in CANCELLABLE,
        message=message,
    )  # fmt: skip
