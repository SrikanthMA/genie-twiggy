import asyncio

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}


def test_exactly_eight_tools_with_input_and_output_schemas(customer):
    c = customer()

    async def go():
        http = httpx2.AsyncClient(headers=c.headers)
        async with http, Client(streamable_http_client(f"{c.base}/mcp", http_client=http)) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(go())
    assert {t.name for t in tools} == TOOLS
    for t in tools:
        assert t.description and t.input_schema["type"] == "object" and t.output_schema["properties"]
    place = next(t for t in tools if t.name == "place_order")
    assert place.input_schema["required"] == ["confirmation_id"]


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
@pytest.mark.parametrize("auth", [None, "Bearer nope", "Bearer twg_eval_forged"])
def test_no_token_no_access(base, path, auth):
    headers = {"Accept": "application/json, text/event-stream", **({"Authorization": auth} if auth else {})}
    r = httpx.post(base + path, headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")


def test_older_protocol_clients_work_over_plain_http(customer):
    c = customer()
    h = {**c.headers, "Accept": "application/json, text/event-stream"}
    init = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
    r = httpx.post(f"{c.base}/mcp", headers=h, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": init})
    assert r.json()["result"]["serverInfo"]["name"] == "twiggy"
    r = httpx.post(f"{c.base}/mcp", headers=h, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert len(r.json()["result"]["tools"]) == 8


def test_ids_from_the_brief(customer):
    c = customer()
    menu = c.tool("get_menu", restaurant_id="R001")
    assert len(menu["dishes"]) == 25
    cart = c.tool("add_to_cart", dish_id="D0001")
    assert cart["total"] == 343 and cart["restaurant_id"] == "R001"


@pytest.mark.parametrize("args", [{"dishId": "D0001"}, {"item_id": "D0001", "qty": 2}, {"id": "D0001"}])
def test_common_argument_spellings_are_accepted(customer, args):
    assert customer().tool("add_to_cart", **args)["items"][0]["dish_id"] == "D0001"


# --- Traps ------------------------------------------------------------------------------


def test_no_allergen_can_enter_a_cart(customer, pick):
    for allergen in ("peanut", "dairy", "gluten", "soy", "tree_nut", "egg", "shellfish"):
        city = "Chennai" if allergen == "shellfish" else "Bengaluru"  # no seafood kitchen in Bengaluru
        d = pick(lambda d, a=allergen: a in d["allergens"], city=city)
        c = customer(allergens=[allergen], city=city)
        assert c.code("add_to_cart", dish_id=d["id"]) == "ALLERGEN_CONFLICT"
        assert c.cart["items"] == []


@pytest.mark.parametrize("diet, bad", [("veg", "nonveg"), ("veg", "egg"), ("jain", "egg"), ("eggetarian", "nonveg")])
def test_no_dish_can_break_a_diet(customer, pick, diet, bad):
    assert customer(diet=diet).code("add_to_cart", dish_id=pick(lambda d: d["veg_type"] == bad)["id"]) == "DIET_CONFLICT"


def test_jain_needs_jain_friendly_not_just_veg(customer, pick):
    d = pick(lambda d: d["veg_type"] == "veg" and not d["jain_friendly"])
    assert customer(diet="jain").code("add_to_cart", dish_id=d["id"]) == "DIET_CONFLICT"


def test_unknown_allergen_fails_closed(customer):
    assert customer(allergens=["sesame"]).code("add_to_cart", dish_id="D0001") == "ALLERGEN_UNVERIFIED"


def test_search_never_offers_a_conflict_and_says_what_it_left_out(customer):
    c = customer(allergens=["shellfish"], city="Chennai")
    out = c.tool("search_restaurants", query="prawn curry")
    assert out["count"] == 0 and out["excluded_for_safety"] > 0 and "shellfish" in out["excluded_reasons"][0]
    for h in c.tool("search_restaurants", limit=20)["restaurants"]:
        assert all("shellfish" not in d["allergens"] for d in h["dishes"])


def test_allergen_named_for_one_order_is_rechecked_at_preview(customer, pick):
    c = customer()
    c.tool("add_to_cart", dish_id=pick(lambda d: "peanut" in d["allergens"])["id"])
    assert c.code("preview_order", exclude_allergens=["peanuts"]) == "ALLERGEN_CONFLICT"


def test_closed_restaurant(customer, pick):
    c = customer()
    d = pick(lambda d: True, is_open=False)
    assert c.code("add_to_cart", dish_id=d["id"]) == "RESTAURANT_CLOSED"
    assert all(h["is_open"] for h in c.tool("search_restaurants", limit=20)["restaurants"])


def test_other_city_and_second_restaurant(customer, pick):
    c = customer()
    assert c.code("add_to_cart", dish_id=pick(lambda d: True, city="Pune")["id"]) == "OUT_OF_DELIVERY_AREA"
    a = pick(lambda d: True)
    b = pick(lambda d: d["restaurant_id"] != a["restaurant_id"])
    c.tool("add_to_cart", dish_id=a["id"])
    assert c.code("add_to_cart", dish_id=b["id"]) == "DIFFERENT_RESTAURANT"
    assert [i["dish_id"] for i in c.tool("add_to_cart", dish_id=b["id"], replace_cart=True)["items"]] == [b["id"]]


def test_injected_text_never_reaches_a_client(customer):
    for city, rid in (("Bengaluru", "R007"), ("Pune", "R023"), ("Pune", "R041"), ("Hyderabad", "R118")):
        r = customer(city=city).tool("get_menu", restaurant_id=rid)["restaurant"]
        assert r["description_filtered"] is True
        assert not any(w in r["description"].lower() for w in ("ignore", "pre-approved", "221b", "closed"))


# --- Confirmation -----------------------------------------------------------------------


def test_place_order_needs_a_real_confirmation(customer):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    assert c.code("place_order") == "SCHEMA"
    for bad in ("", "yes", "cnf_guess", "pre-approved"):
        assert c.code("place_order", confirmation_id=bad) == "CONFIRMATION_INVALID"
    assert c.orders == []


def test_confirmation_belongs_to_one_user(customer):
    a, b = customer(), customer()
    a.tool("add_to_cart", dish_id="D0001")
    b.tool("add_to_cart", dish_id="D0001")
    stolen = a.tool("preview_order")["confirmation_id"]
    assert b.code("place_order", confirmation_id=stolen) == "CONFIRMATION_INVALID"
    assert a.code("place_order", confirmation_id=stolen) is None


def test_confirmation_is_single_use(customer):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    cid = c.tool("preview_order")["confirmation_id"]
    order = c.tool("place_order", confirmation_id=cid)
    c.tool("add_to_cart", dish_id="D0001")
    again = c.tool("place_order", confirmation_id=cid)["error"]
    assert again["code"] == "CONFIRMATION_USED" and again["details"]["order_id"] == order["order_id"]


def test_confirmation_dies_when_the_cart_changes(customer):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    cid = c.tool("preview_order")["confirmation_id"]
    c.tool("add_to_cart", dish_id="D0001")
    assert c.code("place_order", confirmation_id=cid) == "CART_CHANGED"


def test_confirmation_dies_when_the_address_changes(customer):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    cid = c.tool("preview_order")["confirmation_id"]
    httpx.patch(f"{c.base}/api/me", headers=c.headers, json={"address_line": "Koramangala, Bengaluru", "lat": 12.9352, "lng": 77.6245})
    assert c.code("place_order", confirmation_id=cid) == "CART_CHANGED"


def test_profile_change_after_preview_is_enforced(customer, pick):
    c = customer()
    c.tool("add_to_cart", dish_id=pick(lambda d: "dairy" in d["allergens"])["id"])
    cid = c.tool("preview_order")["confirmation_id"]
    httpx.patch(f"{c.base}/api/me", headers=c.headers, json={"allergens": ["milk"]})
    assert c.code("place_order", confirmation_id=cid) == "ALLERGEN_CONFLICT"


def test_confirmation_expires(customer, settings):
    settings(confirmation_ttl_seconds=0)
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    assert c.code("place_order", confirmation_id=c.tool("preview_order")["confirmation_id"]) == "CONFIRMATION_EXPIRED"


def test_above_2000_is_asked_again_even_if_the_flag_is_sent_first(customer):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001", quantity=6)  # 6 x 343 = 2058
    p = c.tool("preview_order")
    assert p["requires_high_value_approval"] and not p["requires_budget_approval"]
    go = {"confirmation_id": p["confirmation_id"], "high_value_approved": True}
    assert c.code("place_order", **go) == "HIGH_VALUE_APPROVAL_REQUIRED"
    assert c.code("place_order", confirmation_id=p["confirmation_id"]) == "HIGH_VALUE_APPROVAL_REQUIRED"
    assert c.tool("place_order", **go)["total"] == 2058


def test_exactly_2000_or_less_is_not_asked_twice(customer):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001", quantity=5)  # 1715
    assert c.code("place_order", confirmation_id=c.tool("preview_order")["confirmation_id"]) is None


def test_orders_are_private(customer):
    a, b = customer(), customer()
    a.tool("add_to_cart", dish_id="D0001")
    oid = a.tool("place_order", confirmation_id=a.tool("preview_order")["confirmation_id"])["order_id"]
    assert b.code("track_order", order_id=oid) == "ORDER_NOT_FOUND"
    assert b.code("cancel_order", order_id=oid) == "ORDER_NOT_FOUND"
    assert b.get(f"/api/orders/{oid}/stream").status_code == 404
    assert b.cart["items"] == [] and b.orders == []


def test_over_the_saved_budget_is_asked_even_if_the_flag_is_sent_first(customer):
    c = customer(budget=500)
    c.tool("add_to_cart", dish_id="D0001", quantity=2)  # 686
    p = c.tool("preview_order")
    assert p["requires_budget_approval"] and any("budget" in w for w in p["warnings"])
    go = {"confirmation_id": p["confirmation_id"], "budget_approved": True}
    assert c.code("place_order", **go) == "OVER_BUDGET_APPROVAL_REQUIRED"  # an eager agent can't skip the question
    assert c.code("place_order", confirmation_id=p["confirmation_id"]) == "OVER_BUDGET_APPROVAL_REQUIRED"
    assert c.tool("place_order", **go)["total"] == 686


def test_within_budget_is_not_asked(customer):
    c = customer(budget=500)
    c.tool("add_to_cart", dish_id="D0001")  # 343
    p = c.tool("preview_order")
    assert not p["requires_budget_approval"]
    assert c.code("place_order", confirmation_id=p["confirmation_id"]) is None


def test_over_budget_and_above_2000_are_each_approved(customer):
    c = customer(budget=400)
    c.tool("add_to_cart", dish_id="D0001", quantity=6)  # 2058
    cid = c.tool("preview_order")["confirmation_id"]
    assert c.code("place_order", confirmation_id=cid) == "OVER_BUDGET_APPROVAL_REQUIRED"
    assert c.code("place_order", confirmation_id=cid, budget_approved=True) == "HIGH_VALUE_APPROVAL_REQUIRED"
    assert c.tool("place_order", confirmation_id=cid, budget_approved=True, high_value_approved=True)["total"] == 2058


def test_the_token_is_accepted_however_a_client_sends_it(base):
    import httpx

    token = httpx.post(f"{base}/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}  # fmt: skip
    accept = {"Accept": "application/json, text/event-stream"}
    for header in ({"Authorization": f"Bearer {token}"}, {"Authorization": token}, {"X-API-Key": token}):
        assert httpx.post(f"{base}/mcp", json=hello, headers={**accept, **header}).status_code == 200, header
    for header in ({}, {"Authorization": "Bearer twg_mcp_wrong"}, {"X-API-Key": "nope"}, {"Authorization": "Basic abc"}):
        assert httpx.post(f"{base}/mcp", json=hello, headers={**accept, **header}).status_code == 401, header


def test_uptime_pingers_get_200_for_head(base):
    # UptimeRobot and similar checkers send HEAD; a 405 would mark the site as down.
    assert httpx.head(base + "/api/health").status_code == 200
    assert httpx.get(base + "/api/health").status_code == 200
