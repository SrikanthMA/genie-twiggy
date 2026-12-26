import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from app import geo


def account(base, **kw):
    c = httpx.Client(base_url=base, headers={"Origin": base})
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    r = c.post("/api/auth/signup", json={"email": email, "password": "correct horse", "name": "Asha Rao", "city": "Pune", **kw})
    return c, email, r


def test_signup_login_profile_logout(base):
    c, email, r = account(base)
    assert r.status_code == 201 and "password" not in r.text
    assert "HttpOnly" in r.headers["set-cookie"]
    assert account(base, email=email)[2].json()["error"]["code"] == "EMAIL_TAKEN"
    me = c.patch("/api/me", json={"diet": "Jain", "allergens": ["Peanuts", "sesame"], "default_budget": 400}).json()
    assert (me["diet"], me["allergens"], me["untracked_allergens"], me["default_budget"]) == ("jain", ["peanut", "sesame"], ["sesame"], 400)
    assert httpx.post(f"{base}/api/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    assert httpx.post(f"{base}/api/auth/login", json={"email": email, "password": "correct horse"}).status_code == 200
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/me").status_code == 401


def test_cookie_cannot_be_used_from_another_site(base):
    c, _, _ = account(base)
    r = c.patch("/api/me", json={"name": "Mallory"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 401
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 401


def test_address_must_be_in_the_city(base):
    c, _, _ = account(base)
    r = c.patch("/api/me", json={"address_line": "Somewhere", "lat": 12.97, "lng": 77.6})
    assert r.json()["error"]["code"] == "ADDRESS_OUTSIDE_CITY"
    assert c.get("/api/me").json()["address_line"] == "Shivajinagar, Pune"


def test_eval_token_contract(base):
    r = httpx.post(f"{base}/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500})
    assert r.status_code == 200 and set(r.json()) == {"token"}
    assert httpx.post(f"{base}/api/eval/token", json={"diet": "carnivore", "city": "Bengaluru"}).status_code == 422
    assert httpx.post(f"{base}/api/eval/token", json={"diet": "veg", "city": "Atlantis"}).status_code == 422


def test_filters_match_the_dataset_exactly(base, dishes):
    q = {"city": "Delhi", "cuisine": "North Indian", "max_price": 250, "min_rating": 3.8, "veg": True, "max_eta_minutes": 45, "limit": 20}
    got = httpx.get(f"{base}/api/restaurants", params=q).json()
    _, lat, lng = geo.default_location("Delhi")
    want = {}
    for d in dishes:
        r = d["r"]
        eta = d["prep_minutes"] + geo.travel_minutes(geo.distance_km(lat, lng, r["lat"], r["lng"]))
        if (r["city"], r["cuisine"], r["is_open"], d["veg_type"]) == ("Delhi", "North Indian", True, "veg") and (
            d["price"] <= 250 and r["rating"] >= 3.8 and eta <= 45
        ):
            want[r["id"]] = want.get(r["id"], 0) + 1
    assert want and {h["id"]: h["matching_dish_count"] for h in got["restaurants"]} == want


def test_indian_groups_four_kitchens(base):
    got = httpx.get(f"{base}/api/restaurants", params={"city": "Bengaluru", "cuisine": "Indian", "limit": 20}).json()["restaurants"]
    kinds = {h["cuisine"] for h in got}
    assert kinds and kinds <= {"North Indian", "South Indian", "Biryani", "Street Food"} and len(kinds) > 1


def _find(base, city, **params):
    return httpx.get(f"{base}/api/restaurants", params={"city": city, **params}).json()


def test_search_forgives_typos_but_not_dishes_that_do_not_exist(base):
    got = _find(base, "Mumbai", query="chikn biryni")
    assert got["count"] and got["note"] == "Showing results for “chicken biryani”."
    assert all("Biryani" in d["name"] for h in got["restaurants"] for d in h["dishes"])
    for missing in ("pizza", "pasta", "prawn dosa"):
        assert _find(base, "Bengaluru", query=missing)["count"] == 0


def test_search_reads_kannada_and_hindi_dish_names_and_never_returns_everything(base):
    kannada = _find(base, "Bengaluru", query="ಮಸಾಲೆ ದೋಸೆ")
    assert kannada["count"] and all("Dosa" in d["name"] for h in kannada["restaurants"] for d in h["dishes"])
    assert _find(base, "Delhi", query="पनीर")["count"]
    unknown = _find(base, "Bengaluru", query="ಏನಾದರೂ ಬೇಕು")
    assert unknown["count"] == 0 and "Ask Genie" in unknown["note"]


def test_an_empty_search_says_which_cities_have_it(base):
    dish = _find(base, "Bengaluru", query="biryani")
    assert dish["count"] == 0 and "Hyderabad" in dish["note"]
    kitchen = _find(base, "Bengaluru", cuisine="Biryani")
    assert kitchen["count"] == 0 and kitchen["note"].startswith("Twiggy has no Biryani restaurants in Bengaluru")
    assert "Biryani" not in httpx.get(f"{base}/api/cities").json()["cuisines_by_city"]["Bengaluru"]


def test_restaurants_in_another_city_say_they_do_not_deliver(customer):
    c = customer()
    there = c.tool("search_restaurants", city="Hyderabad", query="biryani")
    assert there["restaurants"] and not any(h["delivers"] for h in there["restaurants"])
    assert "Twiggy delivers within a city" in there["note"]
    assert all(h["delivers"] for h in c.tool("search_restaurants", query="dosa")["restaurants"])


def test_distance_sort_and_radius(base):
    near = httpx.get(f"{base}/api/restaurants", params={"city": "Pune", "sort_by": "distance", "limit": 20}).json()["restaurants"]
    kms = [h["distance_km"] for h in near]
    assert kms == sorted(kms) and len(kms) > 3
    inside = httpx.get(f"{base}/api/restaurants", params={"city": "Pune", "max_distance_km": kms[2], "limit": 20}).json()["restaurants"]
    assert inside and all(h["distance_km"] <= kms[2] for h in inside)


def test_lifecycle_runs_in_order_without_anyone_reading(customer, pick):
    c = customer()
    c.tool("add_to_cart", dish_id=pick(lambda d: True)["id"])
    order = c.tool("place_order", confirmation_id=c.tool("preview_order")["confirmation_id"])
    assert order["status"] == "PLACED"
    time.sleep(5)
    done = c.tool("track_order", order_id=order["order_id"])
    assert [e["status"] for e in done["timeline"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    stamps = [e["at"] for e in done["timeline"]]
    assert stamps == sorted(stamps)


def test_cancel_only_before_cooking(customer, pick):
    c = customer()
    dish = pick(lambda d: True)["id"]

    def order():
        c.tool("add_to_cart", dish_id=dish)
        return c.tool("place_order", confirmation_id=c.tool("preview_order")["confirmation_id"])["order_id"]

    first = order()
    assert c.tool("cancel_order", order_id=first)["status"] == "CANCELLED"
    assert c.code("cancel_order", order_id=first) == "NOT_CANCELLABLE"
    second = order()
    time.sleep(2.4)
    assert c.code("cancel_order", order_id=second) == "NOT_CANCELLABLE"


def test_order_stream_pushes_each_status(customer, pick):
    c = customer()
    c.tool("add_to_cart", dish_id=pick(lambda d: True)["id"])
    oid = c.tool("place_order", confirmation_id=c.tool("preview_order")["confirmation_id"])["order_id"]
    with httpx.stream("GET", f"{c.base}/api/orders/{oid}/stream", headers=c.headers, timeout=15) as r:
        seen = [line.split('"status":"')[1].split('"')[0] for line in r.iter_lines() if line.startswith("data:")]
    assert seen[-1] == "DELIVERED" and len(seen) >= 3


def test_simultaneous_place_calls_make_one_order(customer, pick):
    c = customer()
    c.tool("add_to_cart", dish_id=pick(lambda d: True)["id"])
    cid = c.tool("preview_order")["confirmation_id"]
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: c.code("place_order", confirmation_id=cid), range(8)))
    assert codes.count(None) == 1, codes
    assert len(c.orders) == 1


def test_group_order(customer, base, pick, dishes):
    host = customer(diet="veg", allergens=["peanut"])
    first = pick(lambda d: d["veg_type"] == "veg" and "peanut" not in d["allergens"])
    assert httpx.post(f"{base}/api/group", headers=host.headers).json()["error"]["code"] == "CART_EMPTY"
    host.tool("add_to_cart", dish_id=first["id"])
    stale = host.tool("preview_order")["confirmation_id"]
    code = httpx.post(f"{base}/api/group", headers=host.headers).json()["code"]

    page = httpx.get(f"{base}/api/group/{code}")
    assert page.status_code == 200
    for private in ("MG Road", "allergens_avoided", "budget", "email", "confirmation"):
        assert private not in page.text
    other = next(d for d in page.json()["dishes"] if d["id"] != first["id"] and d["fits"])
    r = httpx.post(f"{base}/api/group/{code}/items", json={"guest_name": "Ravi", "dish_id": other["id"], "quantity": 2})
    assert r.status_code == 200 and r.json()["items"][1]["added_by"] == {"Ravi": 2}
    # The host previewed before Ravi joined, so that confirmation no longer works.
    assert host.code("place_order", confirmation_id=stale) == "CART_CHANGED"
    # The host's rules cover guests too, without saying what they are.
    bad = next((d for d in dishes if d["restaurant_id"] == first["restaurant_id"] and "peanut" in d["allergens"]), None)
    if bad:
        r = httpx.post(f"{base}/api/group/{code}/items", json={"guest_name": "Ravi", "dish_id": bad["id"]})
        assert r.json()["error"]["code"] == "NOT_ALLOWED_HERE" and "peanut" not in r.text
    host.tool("place_order", confirmation_id=host.tool("preview_order")["confirmation_id"])
    assert httpx.get(f"{base}/api/group/{code}").status_code == 404


def test_memory_can_be_seen_paused_and_forgotten(customer, base, pick):
    c = customer()
    c.tool("add_to_cart", dish_id=pick(lambda d: True)["id"])
    c.tool("place_order", confirmation_id=c.tool("preview_order")["confirmation_id"])
    assert len(c.get("/api/memory").json()["usuals"]) == 1
    httpx.patch(f"{base}/api/me", headers=c.headers, json={"memory_enabled": False})
    assert c.get("/api/memory").json()["usuals"] == []
    httpx.patch(f"{base}/api/me", headers=c.headers, json={"memory_enabled": True})
    httpx.delete(f"{base}/api/memory", headers=c.headers)
    assert c.get("/api/memory").json()["usuals"] == []


def _group_with(host, base, dish_id) -> str:
    host.tool("add_to_cart", dish_id=dish_id)
    return httpx.post(f"{base}/api/group", headers=host.headers).json()["code"]


def test_a_friend_can_order_what_the_host_is_allergic_to(customer, base, dishes):
    # Host avoids dairy; Ravi does not. Ravi's paneer is checked against Ravi, and the host is told at preview.
    home = next(d for d in dishes if d["r"]["city"] == "Bengaluru" and d["r"]["is_open"] and "dairy" in d["allergens"]
                and d["veg_type"] == "veg" and any(o["restaurant_id"] == d["restaurant_id"] and "dairy" not in o["allergens"]
                and o["veg_type"] == "veg" for o in dishes))  # fmt: skip
    mine = next(o for o in dishes if o["restaurant_id"] == home["restaurant_id"] and "dairy" not in o["allergens"] and o["veg_type"] == "veg")
    host = customer(diet="veg", allergens=["dairy"])
    code = _group_with(host, base, mine["id"])
    ravi = {"guest_name": "Ravi", "diet": "veg", "allergens": []}

    page = httpx.get(f"{base}/api/group/{code}", params={"diet": "veg"}).json()
    assert next(d for d in page["dishes"] if d["id"] == home["id"])["fits"]
    r = httpx.post(f"{base}/api/group/{code}/items", json={**ravi, "dish_id": home["id"]})
    assert r.status_code == 200, r.text

    preview = host.tool("preview_order")
    assert any("For Ravi, not you" in w and "dairy" in w for w in preview["warnings"])
    # The host still can't have it themselves, through the cart, MCP or Genie.
    assert host.code("add_to_cart", dish_id=home["id"]) == "ALLERGEN_CONFLICT"
    assert host.code("add_to_cart", dish_id=home["id"], quantity=1, mode="set") == "ALLERGEN_CONFLICT"
    order = host.tool("place_order", confirmation_id=host.tool("preview_order")["confirmation_id"])
    assert {i["dish_id"] for i in order["items"]} == {mine["id"], home["id"]}


def test_a_friends_own_allergy_is_enforced_and_explained(customer, base, dishes):
    nut = next(d for d in dishes if d["r"]["city"] == "Bengaluru" and d["r"]["is_open"] and "peanut" in d["allergens"])
    safe = next(o for o in dishes if o["restaurant_id"] == nut["restaurant_id"] and not o["allergens"] and o["veg_type"] == "veg")
    host = customer()
    code = _group_with(host, base, safe["id"])
    r = httpx.post(f"{base}/api/group/{code}/items", json={"guest_name": "Asha", "diet": "nonveg", "allergens": ["peanuts"], "dish_id": nut["id"]})
    assert r.json()["error"]["code"] == "ALLERGEN_CONFLICT" and "peanut" in r.json()["error"]["message"]
    # Asha adds something safe, then says she avoids it after all: refused, her dish was checked again.
    ok = httpx.post(f"{base}/api/group/{code}/items", json={"guest_name": "Asha", "diet": "nonveg", "allergens": [], "dish_id": nut["id"]})
    assert ok.status_code == 200
    r = httpx.post(f"{base}/api/group/{code}/items", json={"guest_name": "Asha", "diet": "nonveg", "allergens": ["peanut"], "dish_id": safe["id"]})
    assert r.json()["error"]["code"] == "ALLERGEN_CONFLICT"


def test_a_friend_who_states_nothing_gets_the_hosts_rules(customer, base, dishes):
    nut = next(d for d in dishes if d["r"]["city"] == "Bengaluru" and d["r"]["is_open"] and "peanut" in d["allergens"])
    safe = next(o for o in dishes if o["restaurant_id"] == nut["restaurant_id"] and not o["allergens"] and o["veg_type"] == "veg")
    host = customer(allergens=["peanut"])
    code = _group_with(host, base, safe["id"])
    page = httpx.get(f"{base}/api/group/{code}").json()
    shown = next(d for d in page["dishes"] if d["id"] == nut["id"])
    assert not shown["fits"] and "peanut" not in shown["why"]
    r = httpx.post(f"{base}/api/group/{code}/items", json={"guest_name": "Ravi", "dish_id": nut["id"]})
    assert r.json()["error"]["code"] == "NOT_ALLOWED_HERE" and "peanut" not in r.text
