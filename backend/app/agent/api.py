"""Genie chat endpoint. Streams server-sent events:

    tool_start, tool_end   readable tool trace
    delta                  reply text as it is written
    card                   options, preview, high_value or order
    cart                   the live cart after any change
    done                   conversation id, final text, engine used, token usage
"""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

import httpx2
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from ..api.deps import DB, CurrentUser, rate_limit, raw_token
from ..config import get_settings
from ..db import session_scope
from ..errors import CommerceError
from ..models import Conversation, Dish, Message, User
from ..services import memory
from . import builtin, language, llm
from .session import Turn

log = logging.getLogger("genie")
router = APIRouter(prefix="/api/genie")


class ActionIn(BaseModel):
    type: Literal["choose", "confirm", "preview"]
    dish_id: str | None = None
    quantity: int | None = Field(None, ge=1, le=50)
    confirmation_id: str | None = None


class ChatIn(BaseModel):
    conversation_id: str | None = None
    message: str = Field("", max_length=1000)
    action: ActionIn | None = None

    @model_validator(mode="after")
    def _something(self):
        if not self.message.strip() and not self.action:
            raise ValueError("Say something first.")
        return self


@asynccontextmanager
async def mcp_client(app, token: str):
    """A real MCP client talking to our own /mcp endpoint with this customer's token.

    The requests go through the full HTTP stack (auth, transport, schemas) in-process, so
    Genie has exactly the powers any outside MCP client has.
    """
    http = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), headers={"Authorization": f"Bearer {token}"}, timeout=30
    )
    async with http, Client(streamable_http_client("http://genie.internal/mcp", http_client=http)) as client:
        yield client


def _profile(user_id: str) -> dict:
    with session_scope() as db:
        u = db.get(User, user_id)
        if not language._VOCAB:
            language.load_vocabulary(list(db.scalars(select(Dish.name).distinct())))
        return {
            "name": u.name, "diet": u.diet, "allergens": u.allergens, "default_budget": u.default_budget, "city": u.city, "address": u.address_line,
            "usuals": memory.usuals(db, u), "local_time": datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%A %H:%M"),
        }  # fmt: skip


def _load(user_id: str, conversation_id: str | None) -> tuple[str, dict, list[dict]]:
    with session_scope() as db:
        conv = db.get(Conversation, conversation_id) if conversation_id else None
        if conversation_id and (conv is None or conv.user_id != user_id):
            raise CommerceError("CONVERSATION_NOT_FOUND", "That conversation is not on this account.", 404)
        if conv is None:
            conv = Conversation(user_id=user_id, state={})
            db.add(conv)
            db.commit()
        rows = db.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id.desc()).limit(16)).all()
        return conv.id, conv.state, [{"role": m.role, "content": m.content} for m in reversed(rows)]


def _save(conversation_id: str, said: str, turn: Turn, reply: str) -> None:
    with session_scope() as db:
        db.get(Conversation, conversation_id).state = turn.s
        db.add(Message(conversation_id=conversation_id, role="user", content=said))
        db.add(Message(conversation_id=conversation_id, role="assistant", content=reply, trace=turn.trace, cards=turn.cards))
        db.commit()


_LABEL = {"choose": "I'll take this one", "confirm": "Yes, place the order", "preview": "Review my order"}


# After the provider says it is rate-limited, Genie skips it for a while and answers at once with the built-in
# engine, instead of making every customer wait through retries that will fail. One process, so a module value.
_COOL = {"until": 0.0}
COOL_MINUTE_S, COOL_DAY_S = 60, 900


async def _drive(turn: Turn, history: list[dict], usage: llm.Usage) -> tuple[str, str]:
    """Pick the driver. Returns (reply, engine)."""
    s = get_settings()
    # Buttons, and a yes or no to a question code asked, need no model.
    by_code = bool(turn.action) or (turn.s["awaiting"] and turn.yes)
    if by_code or not s.llm_on or time.monotonic() < _COOL["until"]:
        return await builtin.respond(turn), "built-in"
    if builtin.needs_question(turn):
        # Ask or act is decided in code: with nothing to narrow the menu, Genie asks one question, whichever model.
        return await builtin.respond(turn), "built-in"
    try:
        return await llm.respond(turn, history, usage), s.llm_model
    except llm.LLMUnavailable as e:
        if e.limited:
            _COOL["until"] = time.monotonic() + (COOL_DAY_S if e.limited == "day" else COOL_MINUTE_S)
        (log.info if e.gave_up else log.warning)("LLM unavailable, using the built-in engine: %s", e)
        await turn.emit("reset", {})  # drop any half-written text
        turn.cards.clear()
        return await builtin.respond(turn), "built-in"


@router.post("/chat", dependencies=[rate_limit("chat", 60, 60)])
async def chat(body: ChatIn, request: Request, user: CurrentUser) -> StreamingResponse:
    token = raw_token(request)
    action = body.action.model_dump(exclude_none=True) if body.action else None
    said = body.message.strip() or _LABEL[body.action.type]
    conversation_id, state, history = await asyncio.to_thread(_load, user.id, body.conversation_id)
    profile = await asyncio.to_thread(_profile, user.id)
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(event: str, data: dict) -> None:
        await queue.put((event, data))

    async def work() -> None:
        usage = llm.Usage()
        try:
            async with mcp_client(request.app, token) as client:
                turn = Turn(client, profile, state, body.message.strip(), emit, action)
                reply, engine = await _drive(turn, history, usage)
            await asyncio.to_thread(_save, conversation_id, said, turn, reply)
            if engine == "built-in":
                await emit("delta", {"text": reply})
            await emit(
                "done",
                {
                    "conversation_id": conversation_id, "text": reply, "engine": engine, "language": turn.s["lang"],
                    "awaiting": turn.s["awaiting"], "tool_calls": len(turn.trace),
                    "usage": {"prompt": usage.prompt, "completion": usage.completion, "calls": usage.calls, "cost_usd": usage.cost_usd()},
                },
            )  # fmt: skip
        except Exception:
            log.exception("chat turn failed")
            await emit("error", {"message": "Something broke on our side and nothing was ordered in this step. Try again."})
        finally:
            await queue.put(None)

    async def events():
        task = asyncio.create_task(work())
        yield f"event: start\ndata: {json.dumps({'conversation_id': conversation_id})}\n\n"
        while (item := await queue.get()) is not None:
            yield f"event: {item[0]}\ndata: {json.dumps(item[1], ensure_ascii=False, default=str)}\n\n"
        await task

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.get("/conversations/latest")
def latest(db: DB, user: CurrentUser) -> dict:
    conv = db.scalar(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.created_at.desc()).limit(1))
    if conv is None:
        return {"conversation_id": None, "messages": []}
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)).all()
    return {
        "conversation_id": conv.id,
        "messages": [{"role": m.role, "content": m.content, "trace": m.trace, "cards": m.cards} for m in rows[-60:]],
    }
