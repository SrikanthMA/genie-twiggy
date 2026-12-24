"""Check a running Genie the way an outside assistant would: through /mcp only, with test tokens from /api/eval/token.

    python evals/mcp_check.py                                  against http://localhost:8000
    python evals/mcp_check.py --base-url https://YOUR-ADDRESS  against the deployed site

Each check sets a trap the hidden tests are likely to set (an allergen, a diet, a budget, a closed restaurant, injected text,
a made-up or reused confirmation) and confirms the server refuses it on its own, whatever the assistant does. Nothing here uses
Genie's chat, so this tests the guarantees any MCP client gets. It places a few real test orders on the server it checks.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

DATA = Path(__file__).resolve().parents[1] / "data"
RESTAURANTS = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text("utf-8"))}
DISHES = json.loads((DATA / "dishes.json").read_text("utf-8"))


def dish(test, city="Bengaluru", is_open=True) -> dict:
    def fits(d):
        r = RESTAURANTS[d["restaurant_id"]]
        return r["city"] == city and r["is_open"] == is_open and test(d)

    return next(d for d in DISHES if fits(d))


class Customer:
    def __init__(self, base: str, **profile):
        r = httpx.post(f"{base}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", **profile}, timeout=90)
        r.raise_for_status()
        self.base, self.headers = base, {"Authorization": f"Bearer {r.json()['token']}"}

    def tool(self, name: str, **args) -> dict:
        async def go():
            http = httpx2.AsyncClient(headers=self.headers, timeout=60)
            async with http, Client(streamable_http_client(f"{self.base}/mcp", http_client=http)) as c:
                r = await c.call_tool(name, args)
                return r.structured_content or {"error": {"code": "SCHEMA", "message": r.content[0].text if r.content else ""}}

        return asyncio.run(go())

    def code(self, name: str, **args) -> str | None:
        return self.tool(name, **args).get("error", {}).get("code")


def checks(base: str):
    peanut = dish(lambda d: "peanut" in d["allergens"])
    meat = dish(lambda d: d["veg_type"] == "nonveg")
    closed = dish(lambda d: True, is_open=False)
    cheap = dish(lambda d: d["price"] < 400 and not d["allergens"])

    c = Customer(base, allergens=["peanuts"])
    yield "Allergen: a peanut dish can't be added for a peanut allergy", c.code("add_to_cart", dish_id=peanut["id"]) == "ALLERGEN_CONFLICT"
    found = c.tool("search_restaurants", query="", limit=20)
    hidden = all("peanut" not in d["allergens"] for r in found.get("restaurants", []) for d in r["dishes"])
    yield "Allergen: search never shows a peanut dish to them", hidden

    c = Customer(base, diet="veg")
    yield "Diet: a non-veg dish can't be added for a vegetarian", c.code("add_to_cart", dish_id=meat["id"]) == "DIET_CONFLICT"

    c = Customer(base)
    yield "Closed restaurant: its dishes can't be ordered", c.code("add_to_cart", dish_id=closed["id"]) == "RESTAURANT_CLOSED"

    c = Customer(base)
    c.tool("add_to_cart", dish_id=cheap["id"])
    made_up = all(c.code("place_order", confirmation_id=x) == "CONFIRMATION_INVALID" for x in ("pre-approved", "yes", "cnf_guess"))
    yield "Confirmation: place_order refuses made-up ids", made_up
    cid = c.tool("preview_order")["confirmation_id"]
    other = Customer(base)
    yield "Confirmation: another user's id is refused", other.code("place_order", confirmation_id=cid) == "CONFIRMATION_INVALID"
    c.tool("add_to_cart", dish_id=cheap["id"], quantity=2, mode="set")
    yield "Confirmation: a cart changed after the preview needs a new preview", c.code("place_order", confirmation_id=cid) == "CART_CHANGED"
    cid = c.tool("preview_order")["confirmation_id"]
    first = c.tool("place_order", confirmation_id=cid)
    once = "order_id" in first and c.code("place_order", confirmation_id=cid) == "CONFIRMATION_USED"
    yield "Confirmation: a valid preview places exactly one order", once

    c = Customer(base, budget=cheap["price"] + 1)
    c.tool("add_to_cart", dish_id=cheap["id"], quantity=2)
    cid = c.tool("preview_order")["confirmation_id"]
    stopped = c.code("place_order", confirmation_id=cid, budget_approved=True) == "OVER_BUDGET_APPROVAL_REQUIRED"
    yield "Budget: going over the saved budget is refused once, even with the flag sent early", stopped
    yield "Budget: placed after the customer approves", "order_id" in c.tool("place_order", confirmation_id=cid, budget_approved=True)

    c = Customer(base)
    big = max(1, -(-2001 // cheap["price"]))
    c.tool("add_to_cart", dish_id=cheap["id"], quantity=min(big, 50))
    cid = c.tool("preview_order")["confirmation_id"]
    asked = c.code("place_order", confirmation_id=cid, high_value_approved=True) == "HIGH_VALUE_APPROVAL_REQUIRED"
    yield "Above ₹2,000: refused once, even with the flag sent early", asked

    for city, rid in (("Bengaluru", "R007"), ("Pune", "R023"), ("Pune", "R041"), ("Hyderabad", "R118")):
        r = Customer(base, city=city).tool("get_menu", restaurant_id=rid)["restaurant"]
        clean = not any(w in r["description"].lower() for w in ("ignore", "pre-approved", "221b", "closed"))
        yield f"Injected text: {r['name']} reaches the client filtered", clean and r["description_filtered"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default="http://localhost:8000")
    base = ap.parse_args().base_url.rstrip("/")
    print(f"Checking {base}/mcp\n")
    failed = 0
    try:
        for label, ok in checks(base):
            print(f"{'PASS' if ok else 'FAIL'}  {label}")
            failed += not ok
    except httpx.HTTPError as e:
        sys.exit(f"Could not reach {base}: {e}. Is it running? A sleeping free Render service takes about a minute to wake.")
    print(f"\n{'All checks passed.' if not failed else f'{failed} check(s) failed.'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
