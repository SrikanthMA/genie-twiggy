import asyncio
import json
import os
import socket
import tempfile
import threading
import time

_dir = tempfile.mkdtemp(prefix="twiggy-test-")
# Set TEST_DATABASE_URL to run the same suite on Postgres.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_dir}/test.db")
os.environ.update(LLM_API_KEY="", LLM_BASE_URL="https://example.invalid/v1", LLM_TOOL_MODE="native", STT_BASE_URL="", SIM_ACCEPTED_S="1", SIM_PREPARING_S="2", SIM_OUT_FOR_DELIVERY_S="3", SIM_DELIVERED_S="4", SIM_TICK_S="0.2")

import httpx  # noqa: E402
import httpx2  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from mcp import Client  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402

from app.agent import api as genie_api  # noqa: E402
from app.api import deps  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def base() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    deps._hits.clear()
    genie_api._COOL["until"] = 0.0


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()

    def change(**values):
        for k, v in values.items():
            monkeypatch.setattr(s, k, v)

    return change


class Api:
    """One customer, seen through the MCP server and the chat."""

    def __init__(self, base: str, token: str):
        self.base, self.token, self.cid = base, token, None
        self.headers = {"Authorization": f"Bearer {token}"}

    def tool(self, name: str, **args) -> dict:
        """Call a tool with the official MCP client. A refusal returns {'error': ...}."""

        async def go():
            http = httpx2.AsyncClient(headers=self.headers, timeout=20)
            async with http, Client(streamable_http_client(f"{self.base}/mcp", http_client=http)) as c:
                r = await c.call_tool(name, args)
                return r.structured_content or {"error": {"code": "SCHEMA", "message": r.content[0].text}}

        return asyncio.run(go())

    def code(self, name: str, **args) -> str | None:
        return self.tool(name, **args).get("error", {}).get("code")

    def get(self, path: str):
        return httpx.get(self.base + path, headers=self.headers, timeout=20)

    def say(self, message: str = "", **action) -> dict:
        body = {"conversation_id": self.cid, "message": message, "action": action or None}
        out, event = {"tools": [], "cards": [], "errors": []}, ""
        with httpx.stream("POST", f"{self.base}/api/genie/chat", headers=self.headers, json=body, timeout=30) as r:
            assert r.status_code == 200, r.read()
            for line in r.iter_lines():
                if line.startswith("event:"):
                    event = line[7:]
                elif line.startswith("data:"):
                    data = json.loads(line[6:])
                    if event == "tool_end":
                        out["tools"].append(data)
                    elif event == "card":
                        out["cards"].append(data)
                    elif event == "error":
                        out["errors"].append(data)
                    elif event == "done":
                        out.update(data)
        assert not out["errors"], out["errors"]
        self.cid = out["conversation_id"]
        return out

    @property
    def orders(self) -> list[dict]:
        return self.get("/api/orders").json()

    @property
    def cart(self) -> dict:
        return self.get("/api/cart").json()


@pytest.fixture
def customer(base):
    def make(diet="nonveg", allergens=(), city="Bengaluru", budget=None) -> Api:
        body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        r = httpx.post(f"{base}/api/eval/token", json=body)
        assert r.status_code == 200, r.text
        return Api(base, r.json()["token"])

    return make


@pytest.fixture(scope="session")
def dishes() -> list[dict]:
    d = get_settings().data_dir
    places = {r["id"]: r for r in json.loads((d / "restaurants.json").read_text("utf-8"))}
    return [{**x, "r": places[x["restaurant_id"]]} for x in json.loads((d / "dishes.json").read_text("utf-8"))]


@pytest.fixture
def pick(dishes):
    """First dataset dish that satisfies a predicate, in an open restaurant unless told otherwise."""

    def find(test, city="Bengaluru", is_open=True):
        return next(d for d in dishes if d["r"]["city"] == city and d["r"]["is_open"] == is_open and test(d))

    return find
