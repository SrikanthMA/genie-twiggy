import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import geo, safety
from ..config import get_settings
from ..db import utcnow
from ..errors import CommerceError
from ..models import AuthToken, User
from ..schemas import UserOut

_ph = PasswordHasher()
# Verified against when the email is unknown, so timing does not reveal which emails exist.
_DUMMY = _ph.hash("not-a-real-password")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User, kind: str, label: str = "") -> str:
    s = get_settings()
    life = {
        "session": timedelta(days=s.session_days),
        "mcp": timedelta(days=s.mcp_token_days),
        "eval": timedelta(hours=s.eval_token_hours),
    }[kind]
    raw = f"twg_{kind}_{secrets.token_urlsafe(32)}"
    db.add(AuthToken(user_id=user.id, token_hash=_digest(raw), kind=kind, label=label, expires_at=utcnow() + life))
    db.commit()
    return raw


def user_for_token(db: Session, raw: str | None) -> User | None:
    if not raw or not raw.startswith("twg_"):
        return None
    row = db.scalar(select(AuthToken).where(AuthToken.token_hash == _digest(raw)))
    if row is None or row.revoked_at or row.expires_at <= utcnow():
        return None
    return db.get(User, row.user_id)


def revoke_token(db: Session, raw: str) -> None:
    db.execute(update(AuthToken).where(AuthToken.token_hash == _digest(raw)).values(revoked_at=utcnow()))
    db.commit()


def signup(db: Session, email: str, password: str, name: str, city: str) -> User:
    address, lat, lng = geo.default_location(city)
    user = User(
        email=email.strip().lower(), name=name.strip(), password_hash=_ph.hash(password),
        city=city, address_line=address, lat=lat, lng=lng, allergens=[],
    )  # fmt: skip
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise CommerceError("EMAIL_TAKEN", "An account with this email already exists. Log in instead.", 409) from None
    return user


def login(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    try:
        _ph.verify(user.password_hash if user and user.password_hash else _DUMMY, password)
        ok = user is not None
    except (VerificationError, InvalidHashError):
        ok = False
    if not ok:
        raise CommerceError("BAD_CREDENTIALS", "That email and password don't match.", 401)
    return user


def create_eval_user(db: Session, diet: str, allergens: list[str], city: str, budget: int | None) -> User:
    address, lat, lng = geo.default_location(city)
    user = User(
        name="Eval user", diet=diet, allergens=allergens, default_budget=budget, city=city,
        address_line=address, lat=lat, lng=lng, is_eval=True,
    )  # fmt: skip
    db.add(user)
    db.commit()
    return user


def update_profile(db: Session, user: User, changes: dict) -> User:
    if changes.get("city") and changes["city"] != user.city and changes.get("lat") is None:
        user.address_line, user.lat, user.lng = geo.default_location(changes["city"])
    for key, value in changes.items():
        setattr(user, key, value)
    if geo.nearest_city(user.lat, user.lng)[0] != user.city:
        db.rollback()
        raise CommerceError("ADDRESS_OUTSIDE_CITY", f"That location is not in {changes.get('city') or user.city}.", 422)
    db.commit()
    return user


def user_out(user: User) -> UserOut:
    return UserOut(
        **{k: getattr(user, k) for k in UserOut.model_fields if k != "untracked_allergens"},
        untracked_allergens=sorted(set(user.allergens) - safety.KNOWN),
    )
