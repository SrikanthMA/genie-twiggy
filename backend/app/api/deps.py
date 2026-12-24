import time
from collections import defaultdict, deque
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import CommerceError
from ..models import User
from ..services import accounts

COOKIE = "twiggy_session"
DB = Annotated[Session, Depends(get_db)]


def origin_ok(request: Request, require: bool = False) -> bool:
    """CSRF check for cookie-authenticated calls: the page must be ours."""
    origin = request.headers.get("origin")
    if not origin:
        return not require
    s = get_settings()
    allowed = {s.public_url.rstrip("/"), *(o.strip() for o in s.cors_origins.split(",") if o.strip())}
    return origin in allowed or urlsplit(origin).netloc == request.headers.get("host")


def raw_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header[:7].lower() == "bearer ":
        return header[7:].strip()
    if request.method in ("GET", "HEAD") or origin_ok(request, require=True):
        return request.cookies.get(COOKIE)
    return None


def current_user(request: Request, db: DB) -> User:
    user = accounts.user_for_token(db, raw_token(request))
    if user is None:
        raise CommerceError("UNAUTHENTICATED", "Log in to continue.", 401)
    return user


CurrentUser = Annotated[User, Depends(current_user)]

_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def rate_limit(name: str, times: int, per_seconds: int):
    """Small in-process limiter. Behind several replicas, put the real one in the proxy."""

    def dep(request: Request) -> None:
        key = (name, request.client.host if request.client else "?")
        now, q = time.monotonic(), _hits[key]
        while q and q[0] < now - per_seconds:
            q.popleft()
        if len(q) >= times:
            raise CommerceError("RATE_LIMITED", "Too many attempts. Wait a minute and try again.", 429)
        q.append(now)

    return Depends(dep)
