"""Built-in engine: a rule-based driver that needs no model and costs nothing.

It handles button presses in every mode, answers when no LLM is configured, and takes over
for a turn when the LLM provider is down or rate-limited.

Ask or act? It searches as soon as one thing narrows the menu (a dish, cuisine, taste,
limit, restaurant or meal). With nothing to go on it asks exactly one question. It never
adds a dish the customer has not picked.
"""

import re

from .language import Reading, is_no, read, wants
from .phrases import STATUS, TONE, say
from .session import ToolRefused, Turn


async def respond(t: Turn) -> str:
    TONE.set(t.s["tone"])
    try:
        return await _route(t)
    except ToolRefused as e:
        return await _refused(t, e)


async def _route(t: Turn) -> str:
    s, r, lang = t.s, t.reading, t.s["lang"]
    kind = t.action.get("type")
    if kind == "choose":
        return await _choose(t, str(t.action.get("dish_id", "")).upper(), int(t.action.get("quantity") or s["qty"] or 1))
    if kind == "preview":
        return await _preview(t)
    if kind == "confirm":
        return await _agreed(t, "confirm") if t.yes else say(lang, "changed") + "\n\n" + await _preview(t)
    if r.avoid and (odd := sorted(set(r.avoid) - _known())):
        return say(lang, "unverified", names=", ".join(odd))

    awaiting = s["awaiting"]
    if awaiting == "raise_limit" and r.max_total and not (r.dish_words or r.cuisine):
        return await _preview(t)
    if awaiting and t.yes:
        return await _agreed(t, awaiting)
    if awaiting and is_no(t.text) and not (r.dish_words or r.avoid or r.max_total or r.cuisine):
        s["awaiting"] = s["payload"] = s["pending"] = None
        return say(lang, "declined")

    want = wants(r)
    if want in ("greet", "smalltalk", "help") and r.searchable:
        want = None  # "hey, any biryani?" is a search
    if want == "smalltalk":
        return say(lang, "smalltalk")
    if want == "greet":
        return say(lang, "greet", name=t.profile["name"].split(" ")[0] if t.profile["name"] != "Eval user" else "").replace(" !", "!")
    if want == "thanks":
        return say(lang, "thanks")
    if want == "help":
        return say(lang, "clarify")
    if want == "track":
        return await _track(t)
    if want == "cancel":
        latest = await t.call("track_order", {})
        done = await t.call("cancel_order", {"order_id": latest["order_id"]})
        return say(lang, "cancelled", place=done["restaurant_name"])
    if want == "clear":
        cart = await t.call("view_cart", {})
        for i in cart["items"]:
            await t.call("add_to_cart", {"dish_id": i["dish_id"], "quantity": 0, "mode": "set"})
        return say(lang, "cleared")
    if want == "view_cart":
        cart = await t.call("view_cart", {})
        if not cart["items"]:
            return say(lang, "empty")
        return say(lang, "cart", items=_items(cart["items"]), place=cart["restaurant_name"], total=cart["total"])
    if want == "swap":
        return await _swap(t)
    if want == "remove":
        return await _remove(t)
    if want == "usual":
        return await _usual(t)
    if want == "quantity":
        return await _quantity(t, r.quantity)
    if r.dish_id:
        return await _choose(t, r.dish_id, r.quantity or s["qty"] or 1)
    if (pick := _picked(t)) is not None:
        if isinstance(pick, list):
            return say(lang, "which_option", names=", ".join(f"{o['name']} ({o['restaurant_name']})" for o in pick))
        return await _choose(t, pick["dish_id"], r.quantity or s["qty"] or 1)
    if want == "checkout" and not r.searchable:
        return await _preview(t)
    if t.yes and len(s["options"]) == 1:
        return await _choose(t, s["options"][0]["dish_id"], s["qty"] or 1)
    if t.yes and s["options"]:
        return say(lang, "which_option", names=", ".join(f"{o['name']} ({o['restaurant_name']})" for o in s["options"]))
    if r.searchable or ((r.avoid or r.veg) and (s["words"] or s["cuisine"] or s["options"])):
        return await _search(t)
    return say(lang, "clarify")


def needs_question(t: Turn) -> bool:
    """True when nothing in the message narrows the menu and nothing is pending: the one case where Genie asks.
    The same test as the end of _route, so whichever engine drives, "something nice" gets one question, decided in code."""
    s, r = t.s, t.reading
    if t.action or s["awaiting"] or r.searchable or r.dish_id or t.yes or r.avoid or r.veg or r.quantity:
        return False
    if wants(r) is not None or _picked(t) is not None or s["options"] or s["words"] or s["cuisine"]:
        return False
    # Only an open request for food. Anything else ("what's in my cart?", "is it far?") is the model's to answer.
    return len(r.canon.split()) <= 8 and bool(_OPEN_ASK.search(r.canon))


_OPEN_ASK = re.compile(r"\b(?:something|anything|food|eat|hungry|starving|suggest|recommend|nice|good|tasty|order)\b")


def _known() -> frozenset:
    from ..safety import KNOWN

    return KNOWN


def _items(items: list[dict]) -> str:
    return ", ".join(f"{i['quantity']} × {i['name']}" for i in items)


# --- Finding food -----------------------------------------------------------------------


async def _search(t: Turn) -> str:
    s, r, lang = t.s, t.reading, t.s["lang"]
    if r.dish_words or r.cuisine or r.restaurant:
        s["words"], s["cuisine"], s["restaurant"] = r.dish_words, r.cuisine, r.restaurant
        s["min_spice"], s["max_spice"], s["qty"] = r.min_spice, r.max_spice, r.quantity
        s["sort"], s["near"] = r.sort, r.near
    else:
        # A refinement ("only veg", "cheaper") keeps what was asked before.
        if r.min_spice is not None or r.max_spice is not None:
            s["min_spice"], s["max_spice"] = r.min_spice, r.max_spice
        s["qty"] = r.quantity or s["qty"]
        s["sort"], s["near"] = r.sort or s["sort"], r.near or s["near"]
    if s["max_spice"] is not None and s["min_spice"] is not None:
        s["min_spice"] = None

    query = " ".join([*s["words"], *([s["restaurant"]] if s["restaurant"] else [])])
    base = {
        "query": query or None, "cuisine": s["cuisine"], "max_eta_minutes": s["max_eta"], "min_spice": s["min_spice"],
        "max_spice": s["max_spice"], "max_price": s["max_total"] // (s["qty"] or 1) if s["max_total"] else None,
        "sort_by": s["sort"] or ("distance" if s["near"] else None), "limit": 20 if s["near"] else 12,
    }  # fmt: skip
    found = await t.call("search_restaurants", dict(base))
    if found["count"]:
        key = {(True, "price"): "near_cheap", (True, None): "near", (False, "price"): "cheap"}.get((s["near"], s["sort"]), "options")
        return await _offer(t, found, say(lang, key))

    if found["excluded_for_safety"]:
        lead, tail = say(lang, "unsafe", why=found["excluded_reasons"][0]), say(lang, "instead")
        unsafe_words = {w for a in {*s["avoid"], *t.profile["allergens"]} for w in _words_for(a)}
        words = [w for w in s["words"] if w not in unsafe_words]
        tries = [{"query": " ".join(words), "cuisine": s["cuisine"]}] if words and words != s["words"] else []
    else:
        lead, tail = say(lang, "none_match", what=_what(t), city=t.profile["city"]), say(lang, "closest")
        words = s["words"]
        # The same food, slower: said plainly as "closest", never passed off as a match.
        tries = [{"max_eta_minutes": None}] if s["max_eta"] else []
    tries += [{"query": w, "cuisine": None} for w in reversed(words) if len(words) > 1 or found["excluded_for_safety"]]
    if s["cuisine"] and s["words"]:
        tries.append({"query": None})
    tries += [{"query": None, "cuisine": None}, {"query": None, "cuisine": None, "min_spice": None, "max_spice": None}]
    # Price, diet and allergens are never relaxed.
    for change in tries[:5]:
        attempt = {**base, **change}
        if attempt == base:
            continue
        alt = await t.call("search_restaurants", attempt)
        if alt["count"]:
            return await _offer(t, alt, f"{lead} {tail}")
    s["options"] = []
    return f"{lead} {say(lang, 'nothing')}"


def _words_for(allergen: str) -> tuple[str, ...]:
    return {
        "shellfish": ("prawn", "crab"), "egg": ("egg",), "peanut": ("peanut",), "dairy": ("paneer", "butter"),
        "fish": ("fish",), "soy": (), "gluten": (), "tree_nut": (),
    }.get(allergen, ())  # fmt: skip


def _what(t: Turn) -> str:
    s = t.s
    what = " ".join(s["words"]) or (s["cuisine"] or "").lower() or "something like that"
    if s["restaurant"]:
        what = f"{what} at “{s['restaurant'][:40]}”" if s["words"] else f"a restaurant called “{s['restaurant'][:40]}”"
    if s["max_total"]:
        what += f" under ₹{s['max_total']}"
    if s["max_eta"]:
        what += f" within {s['max_eta']} minutes"
    return what


async def _offer(t: Turn, found: dict, lead: str) -> str:
    s = t.s
    budget = t.profile["default_budget"] if not s["max_total"] else None
    places = found["restaurants"]
    if s["near"] and places:
        # "Near" means the closest handful, or everything within 3 km if that is more.
        kms = sorted(h["distance_km"] for h in places)
        reach = max(3.0, kms[min(4, len(kms) - 1)])
        places = [h for h in places if h["distance_km"] <= reach]
    pool = [
        {**d, "place": h["name"], "rid": h["id"], "km": h["distance_km"], "score": d["rating"] + h["rating"] - d["eta_minutes"] / 25}
        for h in places
        for d in h["dishes"]
    ]
    by = {"price": lambda d: d["price"], "eta": lambda d: d["eta_minutes"]}.get(s["sort"], (lambda d: d["km"]) if s["near"] else (lambda d: 0))
    pool.sort(key=lambda d: (bool(budget and d["price"] * (s["qty"] or 1) > budget), by(d), -d["score"]))
    picks: list[dict] = []
    # Prefer three different dishes from three kitchens, then loosen.
    for same_dish_ok, same_place_ok in ((False, False), (True, False), (False, True), (True, True)):
        for d in pool:
            name = d["name"].split(" (")[0]
            if len(picks) < 3 and d not in picks and (same_dish_ok or name not in {p["name"].split(" (")[0] for p in picks}) and (
                same_place_ok or d["rid"] not in {p["rid"] for p in picks}
            ):
                picks.append(d)
    shown = await t.present([d["id"] for d in picks])
    s["awaiting"], s["payload"] = None, None
    lines = [
        say(s["lang"], "option_line", i=i, dish=o["name"], place=o["restaurant_name"], price=o["price"], eta=o["eta_minutes"])
        for i, o in enumerate(shown, 1)
    ]
    tail = f"\n\n{say(s['lang'], 'all_line', n=s['all_count'])}" if s.get("all_count") else ""
    return lead + "\n\n" + "\n".join(lines) + tail


def _picked(t: Turn) -> dict | list | None:
    """The option this message points at, a list if it could be several, or None."""
    r, options = t.reading, t.s["options"]
    if not options:
        return None
    if r.ordinal:
        i = len(options) if r.ordinal == -1 else r.ordinal
        return options[i - 1] if i <= len(options) else None
    if not r.dish_words or re.search(r"\b(?:show|find|search|other|more|different|instead)\b", r.canon):
        return None
    hits = [o for o in options if set(r.dish_words) <= {w.rstrip("s") for w in re.findall(r"[a-z]+", o["name"].lower())} | set(re.findall(r"[a-z]+", o["name"].lower()))]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1 and len(r.canon.split()) <= 5 and not (r.quantity or r.max_total or r.max_eta):
        return hits
    return None


# --- Cart -------------------------------------------------------------------------------


async def _choose(t: Turn, dish_id: str, quantity: int, replace: bool = False) -> str:
    s = t.s
    swap = s["payload"] if s["awaiting"] == "swap" else None
    if swap:
        quantity = swap["quantity"]
    try:
        await t.call("add_to_cart", {"dish_id": dish_id, "quantity": quantity, "mode": "set", "replace_cart": replace or None})
    except ToolRefused as e:
        if e.code != "DIFFERENT_RESTAURANT":
            raise
        cart = await t.call("view_cart", {})
        name = s["seen"].get(dish_id, {}).get("name", dish_id)
        t.wait_for("replace", {"dish_id": dish_id, "quantity": quantity})
        return say(s["lang"], "replace", current=cart["restaurant_name"], dish=name)
    if swap and swap["dish_id"] != dish_id:
        await t.call("add_to_cart", {"dish_id": swap["dish_id"], "quantity": 0, "mode": "set"})
        s["last_dish"] = dish_id
    s["options"], s["payload"], s["qty"] = [], None, None
    return await _preview(t)


async def _preview(t: Turn) -> str:
    lang = t.s["lang"]
    try:
        p = await t.call("preview_order", {})
    except ToolRefused as e:
        if e.code == "CART_EMPTY":
            return say(lang, "empty")
        if e.code != "OVER_LIMIT":
            raise
        t.wait_for("raise_limit", {"to": e.details["total"]})
        return say(lang, "over_limit", total=e.details["total"], limit=e.details["max_total"])
    warn = say(lang, "over_budget", budget=p["cart"]["budget"]) if p["cart"]["over_budget"] else ""
    return say(
        lang, "preview", items=_items(p["cart"]["items"]), place=p["cart"]["restaurant_name"], total=p["total"],
        eta=p["eta_minutes"], address=p["delivery_address"], warn=warn,
    )  # fmt: skip


async def _agreed(t: Turn, awaiting: str) -> str:
    s, lang, payload = t.s, t.s["lang"], t.s["payload"] or {}
    if awaiting in ("confirm", "high_value", "over_budget"):
        try:
            o = await t.call("place_order", {})
        except ToolRefused as e:
            if e.code == "OVER_BUDGET_APPROVAL_REQUIRED":
                s["pending"] = {**s["pending"], "asked_budget": True, "turn": s["turn"]}
                t.wait_for("over_budget")
                await t.card("high_value", {"total": e.details["total"], "confirmation_id": s["pending"]["id"], "budget": e.details["budget"]})
                return say(lang, "budget_check", total=e.details["total"], budget=e.details["budget"])
            if e.code == "HIGH_VALUE_APPROVAL_REQUIRED":
                s["pending"] = {**s["pending"], "asked_high": True, "turn": s["turn"]}
                t.wait_for("high_value")
                await t.card("high_value", {"total": e.details["total"], "confirmation_id": s["pending"]["id"]})
                return say(lang, "high_value", total=e.details["total"])
            if e.code in ("CART_CHANGED", "CONFIRMATION_EXPIRED"):
                return say(lang, "changed") + "\n\n" + await _preview(t)
            raise
        return say(lang, "placed", place=o["restaurant_name"], total=o["total"], eta=o["eta_minutes"])
    if awaiting == "replace":
        s["awaiting"] = None
        return await _choose(t, payload["dish_id"], payload["quantity"], replace=True)
    if awaiting == "raise_limit":
        s["max_total"], s["awaiting"], s["payload"] = payload["to"], None, None
        return await _preview(t)
    if awaiting == "usual":
        s["awaiting"] = None
        for n, i in enumerate(payload["items"]):
            await t.call("add_to_cart", {"dish_id": i["dish_id"], "quantity": i["quantity"], "mode": "set", "replace_cart": n == 0 or None})
        s["payload"] = None
        return await _preview(t)
    if awaiting == "swap":
        if len(s["options"]) == 1:
            return await _choose(t, s["options"][0]["dish_id"], payload["quantity"])
        return say(lang, "which_option", names=", ".join(o["name"] for o in s["options"]))
    return say(lang, "clarify")


def _find(items: list[dict], words: list[str]) -> list[dict]:
    if not words:
        return []
    return [i for i in items if set(words) <= {w for w in re.findall(r"[a-z]+", i["name"].lower())}] or [
        i for i in items if set(words) & {w for w in re.findall(r"[a-z]+", i["name"].lower())}
    ]


async def _quantity(t: Turn, n: int | None) -> str:
    s, lang = t.s, t.s["lang"]
    cart = await t.call("view_cart", {})
    if not cart["items"]:
        if s["options"]:
            s["qty"] = n
            return say(lang, "which_option", names=", ".join(f"{o['name']} ({o['restaurant_name']})" for o in s["options"]))
        return say(lang, "quantity_of_what", n=n)
    items = cart["items"]
    target = items[0] if len(items) == 1 else next((i for i in items if i["dish_id"] == s["last_dish"]), None)
    if target is None:
        return say(lang, "which_item", names=", ".join(i["name"] for i in items))
    more = bool(re.search(r"\bmore\b", t.reading.canon))
    await t.call("add_to_cart", {"dish_id": target["dish_id"], "quantity": n, "mode": "add" if more else "set"})
    return await _preview(t)


async def _remove(t: Turn) -> str:
    lang = t.s["lang"]
    cart = await t.call("view_cart", {})
    items = cart["items"]
    if not items:
        return say(lang, "empty")
    hits = _find(items, t.reading.dish_words)
    if not hits and not t.reading.dish_words and re.search(r"\b(?:it|that|this)\b", t.reading.canon):
        hits = items if len(items) == 1 else [i for i in items if i["dish_id"] == t.s["last_dish"]]
    if len(hits) != 1:
        key = "which_item" if hits else "not_in_cart"
        return say(lang, key, names=", ".join(i["name"] for i in (hits or items)))
    await t.call("add_to_cart", {"dish_id": hits[0]["dish_id"], "quantity": 0, "mode": "set"})
    done = say(lang, "removed", dish=hits[0]["name"])
    return f"{done} " + (await _preview(t) if len(items) > 1 else say(lang, "empty"))


async def _swap(t: Turn) -> str:
    s, lang = t.s, t.s["lang"]
    cart = await t.call("view_cart", {})
    items = cart["items"]
    if not items:
        return say(lang, "empty")
    parts = re.split(r"\b(?:for|with|to|by|into)\b", t.reading.canon, maxsplit=1)
    old = read(parts[0]).dish_words if len(parts) == 2 else t.reading.dish_words
    new: Reading = read(parts[1]) if len(parts) == 2 else t.reading
    hits = _find(items, old) or (items if len(items) == 1 else [i for i in items if i["dish_id"] == s["last_dish"] and not old])
    if len(hits) != 1:
        return say(lang, "which_item" if hits else "not_in_cart", names=", ".join(i["name"] for i in (hits or items)))
    target = hits[0]
    menu = await t.call("get_menu", {"restaurant_id": cart["restaurant_id"], "only_compatible": True, "max_price": s["max_total"]})
    want = [w for w in new.dish_words if len(parts) == 2]
    base = target["name"].split(" (")[0]
    pool = [d for d in menu["dishes"] if d["name"].split(" (")[0] != base and set(want) <= set(re.findall(r"[a-z]+", d["name"].lower()))]
    if new.less_spicy or t.reading.less_spicy:
        pool = [d for d in pool if d["spice_level"] < target["spice_level"]]
    elif new.max_spice is not None:
        pool = [d for d in pool if d["spice_level"] <= new.max_spice]
    elif new.min_spice is not None:
        pool = [d for d in pool if d["spice_level"] >= max(new.min_spice, target["spice_level"])]
    if new.veg:
        pool = [d for d in pool if d["veg_type"] == "veg"]
    if not pool:
        return say(lang, "swap_none", place=cart["restaurant_name"], dish=target["name"])
    # Closest in kind first (same diet type, similar price), then rating.
    pool.sort(key=lambda d: (d["veg_type"] != target["veg_type"], abs(d["price"] - target["unit_price"]) > 100, -d["rating"]))
    picks, names = [], set()
    for d in pool:
        if d["name"].split(" (")[0] not in names:
            names.add(d["name"].split(" (")[0])
            picks.append(d["id"])
    shown = await t.present(picks[:3], [f"spice {t.s['seen'][p]['spice_level']} of 5, yours was {target['spice_level']}" for p in picks[:3]])
    t.wait_for("swap", {"dish_id": target["dish_id"], "quantity": target["quantity"]})
    lines = [
        say(lang, "option_line", i=i, dish=o["name"], place=o["restaurant_name"], price=o["price"], eta=o["eta_minutes"])
        for i, o in enumerate(shown, 1)
    ]
    return say(lang, "swap_options", dish=target["name"], place=cart["restaurant_name"]) + "\n\n" + "\n".join(lines)


# --- Orders and memory ------------------------------------------------------------------


async def _track(t: Turn) -> str:
    lang = t.s["lang"]
    o = await t.call("track_order", {})
    return say(lang, "status", place=o["restaurant_name"], status=STATUS[o["status"]][lang])


async def _usual(t: Turn) -> str:
    lang = t.s["lang"]
    place = t.reading.restaurant
    known = t.profile["usuals"]
    if place:
        key = re.sub(r"[^a-z0-9]", "", place.lower().replace("'s", ""))
        known = [u for u in known if key and key in re.sub(r"[^a-z0-9]", "", u["restaurant_name"].lower())]
    if not known:
        return say(lang, "no_usual", place=f" ({place[:40]})" if place else "")
    u = known[0]
    t.wait_for("usual", {"items": u["items"]})
    return say(lang, "usual", place=u["restaurant_name"], items=_items(u["items"]))


async def _refused(t: Turn, e: ToolRefused) -> str:
    lang = t.s["lang"]
    if e.code == "ORDER_NOT_FOUND":
        return say(lang, "no_orders")
    if e.code in ("ALLERGEN_CONFLICT", "DIET_CONFLICT"):
        return say(lang, "unsafe", why=e.message)
    # Every service error message is written for the customer.
    return e.message
