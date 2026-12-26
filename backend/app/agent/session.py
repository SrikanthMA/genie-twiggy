"""One turn of a conversation: the only path from Genie to the commerce tools.

Both drivers (LLM and built-in) call tools through `Turn.call`, over a real MCP client.
The gates below are ordinary code, so no prompt and no menu text can talk its way past them:

  * place_order runs only if the PREVIOUS turn asked for confirmation and THIS message is a
    plain yes (or the customer pressed the button on that very preview). A "yes" to some
    later question never releases an old order. The confirmation id comes from stored
    state, never from the model.
  * add_to_cart accepts only a dish the customer picked: one shown to them before, one they
    named, or one already in the cart.
  * allergens and limits heard in any message are added to every relevant call.
"""

import json
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from .. import safety
from . import language

Emit = Callable[[str, dict], Awaitable[None]]


def blank_state() -> dict:
    return {
        "turn": 0, "lang": "en", "avoid": [], "veg": False, "jain": False, "max_total": None, "max_eta": None,
        "min_spice": None, "max_spice": None, "sort": None, "near": False, "tone": "plain", "cuisine": None, "words": [], "restaurant": None, "qty": None,
        "options": [], "options_turn": -1, "last_dish": None, "awaiting": None, "awaiting_turn": -1, "pending": None, "payload": None,
        "seen": {},
    }  # fmt: skip


class ToolRefused(Exception):
    def __init__(self, error: dict):
        super().__init__(error.get("message", ""))
        self.code = error.get("code", "ERROR")
        self.message = error.get("message", "Something went wrong.")
        self.details = error.get("details", {})


class Turn:
    def __init__(self, client, profile: dict, state: dict, text: str, emit: Emit, action: dict | None = None):
        self.client, self.profile, self.emit, self.text = client, profile, emit, text
        self.s = {**blank_state(), **state}
        self.s["turn"] += 1
        self.action = action or {}
        self.reading = language.read(text, self.s["lang"])
        self.s["all_count"] = 0
        if text:
            self.s["lang"] = self.reading.language
        self.trace: list[dict] = []
        self.found: list[int] = []  # result counts of the model's searches this turn
        self.cards: list[dict] = []
        self.cart: dict | None = None
        # A question lapses if the customer moved on, so a later "yes" cannot answer it.
        if self.s["awaiting"] not in (None, "swap") and self.s["awaiting_turn"] != self.s["turn"] - 1:
            self.s["awaiting"] = self.s["payload"] = None
        self._absorb()

    def wait_for(self, kind: str, payload: dict | None = None) -> None:
        """Record the question code just asked, so the next message can answer it."""
        self.s.update(awaiting=kind, payload=payload, awaiting_turn=self.s["turn"])

    # --- constraints ---

    def _absorb(self) -> None:
        """Fold what this message says into the standing constraints. Allergens only accumulate."""
        r, s = self.reading, self.s
        s["avoid"] = sorted(set(s["avoid"]) | set(r.avoid))
        s["veg"], s["jain"] = s["veg"] or r.veg, s["jain"] or r.jain
        if r.casual:
            s["tone"] = "casual"
        elif r.polite:
            s["tone"] = "plain"
        if r.max_total:
            s["max_total"] = r.max_total
        if r.max_eta:
            s["max_eta"] = r.max_eta
        if r.dish_words or r.cuisine or r.restaurant:
            s["qty"] = r.quantity  # "chicken biryani for two": a new food request sets how many, or resets it

    def after_order(self) -> None:
        keep = {k: self.s[k] for k in ("turn", "lang", "avoid", "veg", "jain", "tone")}
        self.s = {**blank_state(), **keep}

    @property
    def yes(self) -> bool:
        if self.action.get("type") == "confirm":
            pending = self.s.get("pending") or {}
            return self.action.get("confirmation_id") == pending.get("id")
        return language.is_yes(self.text)

    # --- tools ---

    async def call(self, name: str, args: dict[str, Any], by_model: bool = False) -> dict:
        args = {k: v for k, v in args.items() if v is not None}
        args = await self._gate(name, args, by_model)
        started = time.perf_counter()
        await self.emit("tool_start", {"name": name, "args": _public(args)})
        result = await self.client.call_tool(name, args)
        ms = round((time.perf_counter() - started) * 1000)
        data = result.structured_content
        if data is None:
            data = {"error": {"code": "TOOL_ERROR", "message": _text(result)}}
        ok = not result.is_error
        entry = {"name": name, "args": _public(args), "ok": ok, "ms": ms, "summary": _summary(name, data, ok)}
        self.trace.append(entry)
        await self.emit("tool_end", entry)
        if not ok:
            raise ToolRefused(data.get("error", {}))
        await self._learn(name, args, data)
        return data

    async def _gate(self, name: str, args: dict, by_model: bool) -> dict:
        s = self.s
        if name in ("search_restaurants", "get_menu", "add_to_cart", "preview_order") and s["avoid"]:
            args["exclude_allergens"] = sorted(set(s["avoid"]) | set(safety.normalize_allergens(args.get("exclude_allergens"))))
        if name == "search_restaurants":
            if args.get("query") or args.get("cuisine"):
                # The customer gets every match in a list; the model is sent only the top few (see llm._compact).
                args.setdefault("dishes_per_restaurant", 25)
                args["limit"] = 20
            if self.reading.near and "sort_by" not in args and "max_distance_km" not in args:
                args["sort_by"] = "distance"  # "near me" was said, whatever the model chose
            if s["veg"]:
                args["veg"] = True
            if s["jain"]:
                args["jain"] = True
            if s["max_total"]:
                args["max_price"] = min(s["max_total"], args.get("max_price") or s["max_total"])
        elif name == "add_to_cart" and args.get("quantity") != 0:
            await self._gate_add(args, by_model)
        elif name == "preview_order":
            if s["max_total"]:
                args["max_total"] = s["max_total"]
            if s["veg"] or s["jain"]:
                cart = await self.call("view_cart", {})
                if meat := [i["name"] for i in cart["items"] if i["veg_type"] != "veg"]:
                    raise ToolRefused(
                        {"code": "DIET_CONFLICT", "message": f"You asked for vegetarian, but the cart has {', '.join(meat)}. Remove it first."}
                    )
        elif name == "place_order":
            pending = s["pending"]
            if not pending:
                raise ToolRefused({"code": "NO_PREVIEW", "message": "Call preview_order and show it to the customer first."})
            by_button = self.action.get("type") == "confirm"
            asked = by_button or (s["awaiting"] in ("confirm", "high_value", "over_budget") and s["awaiting_turn"] == s["turn"] - 1)
            if pending["turn"] >= s["turn"] or not asked or not self.yes:
                raise ToolRefused(
                    {
                        "code": "CUSTOMER_HAS_NOT_CONFIRMED",
                        "message": "The customer has not said a plain yes to this preview. Ask them to say yes or press "
                        "Place order, then stop and wait.",
                    }
                )
            args = {
                "confirmation_id": pending["id"], "high_value_approved": bool(pending.get("asked_high")),
                "budget_approved": bool(pending.get("asked_budget")),
            }  # fmt: skip
        return args

    async def _gate_add(self, args: dict, by_model: bool) -> None:
        s = self.s
        dish_id = str(args.get("dish_id", "")).upper()
        dish = s["seen"].get(dish_id)
        if by_model and s["qty"] and not self.reading.quantity and args.get("quantity", 1) == 1 and args.get("mode") != "add":
            args["quantity"] = s["qty"]  # the customer said how many when they asked; a model can drop it when they pick
        if (s["veg"] or s["jain"]) and dish:
            stated = "jain" if s["jain"] else "veg"
            if not safety.diet_allows(stated, _Dish(dish)):
                raise ToolRefused({"code": "DIET_CONFLICT", "message": f"{dish['name']} is not {stated}, which the customer asked for."})
        if not by_model:
            return
        if dish is None:
            raise ToolRefused({"code": "UNKNOWN_DISH", "message": "Use a dish id returned by search_restaurants or get_menu."})
        if self.cart is None:
            self.cart = await self.call("view_cart", {})
        shown_before = s["options_turn"] < s["turn"] and any(o["dish_id"] == dish_id for o in s["options"])
        in_cart = any(i["dish_id"] == dish_id for i in self.cart["items"])
        name_words = set(re.findall(r"[a-z]+", dish["name"].lower())) & language._VOCAB
        named = dish_id == self.reading.dish_id or (bool(name_words) and name_words <= set(self.reading.dish_words))
        if not (shown_before or in_cart or named):
            raise ToolRefused(
                {
                    "code": "CUSTOMER_HAS_NOT_CHOSEN",
                    "message": "The customer has not picked this dish. Offer it with present_choices and wait.",
                }
            )

    async def _learn(self, name: str, args: dict, data: dict) -> None:
        s = self.s
        if name == "search_restaurants":
            for r in data["restaurants"]:
                self._see(r["dishes"], r["id"], r["name"], r["distance_km"])
            if args.get("query") or args.get("cuisine"):
                await self._all(args.get("query") or args["cuisine"], data, args.get("max_price"))
        elif name == "get_menu":
            r = data["restaurant"]
            self._see(data["dishes"], r["id"], r["name"], r["distance_km"])
        elif name in ("add_to_cart", "view_cart"):
            self.cart = data
            await self.emit("cart", data)
            if name == "add_to_cart":
                s["pending"], s["awaiting"] = None, None
                s["last_dish"] = str(args["dish_id"]).upper() if args.get("quantity") != 0 else None
        elif name == "preview_order":
            s["pending"] = {"id": data["confirmation_id"], "total": data["total"], "turn": s["turn"], "asked_high": False}
            self.wait_for("confirm")
            await self.card("preview", data)
        elif name in ("place_order", "track_order", "cancel_order"):
            await self.card("order", data)
            if name == "place_order":
                self.after_order()
                self.cart = await self.call("view_cart", {})

    def _see(self, dishes: list[dict], rid: str, rname: str, km: float) -> None:
        seen = self.s["seen"]
        for d in dishes:
            seen.pop(d["id"], None)
            seen[d["id"]] = {
                "dish_id": d["id"], "name": d["name"], "price": d["price"], "spice_level": d["spice_level"],
                "veg_type": d["veg_type"], "jain_friendly": d["jain_friendly"], "eta_minutes": d["eta_minutes"],
                "rating": d["rating"], "allergens": d["allergens"], "restaurant_id": rid, "restaurant_name": rname, "distance_km": km,
                "compatible": d["compatible"],
            }  # fmt: skip
        while len(seen) > 400:
            seen.pop(next(iter(seen)))

    # --- things shown to the customer ---

    async def _all(self, query: str, data: dict, max_price: int | None) -> None:
        """Every dish that matched, grouped by dish, so "I want chicken" can show all of the chicken."""
        rows = [
            {
                "dish_id": d["id"], "name": d["name"], "price": d["price"], "eta_minutes": d["eta_minutes"], "rating": d["rating"],
                "spice_level": d["spice_level"], "veg_type": d["veg_type"], "restaurant_id": r["id"], "restaurant_name": r["name"],
                "distance_km": r["distance_km"],
            }
            for r in data["restaurants"]
            for d in r["dishes"]
        ]  # fmt: skip
        if len(rows) <= 3:
            return
        rows = sorted(rows, key=lambda x: (x["price"], x["eta_minutes"]))[:300]
        groups: dict[str, list[dict]] = {}
        for row in sorted(rows, key=lambda x: (x["price"], x["eta_minutes"])):
            groups.setdefault(row["name"].split(" (")[0], []).append(row)
        self.s["all_count"] = len(rows)
        await self.card(
            "all",
            {
                "query": query, "total": len(rows), "restaurants": len({x["restaurant_id"] for x in rows}), "max_price": max_price,
                "groups": [{"name": k, "items": v} for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))],
            },
        )  # fmt: skip


    async def card(self, kind: str, data: Any) -> None:
        entry = {"kind": kind, "data": data}
        self.cards.append(entry)
        await self.emit("card", entry)

    async def present(self, dish_ids: list[str], reasons: list[str] | None = None) -> list[dict]:
        """Show up to three real, compatible dishes. Ids the tools never returned are dropped."""
        chosen = []
        for i, dish_id in enumerate(dict.fromkeys(str(d).upper() for d in dish_ids)):
            d = self.s["seen"].get(dish_id)
            if d and d["compatible"] and len(chosen) < 3:
                chosen.append({**d, "reason": (reasons or [])[i] if reasons and i < len(reasons) else self.why(d)})
        if not chosen:
            raise ToolRefused({"code": "NOTHING_TO_SHOW", "message": "None of those ids came from a tool result that is safe for this customer."})
        self.s["options"], self.s["options_turn"] = chosen, self.s["turn"]
        await self.card("options", chosen)
        return chosen

    def why(self, d: dict) -> str:
        """Plain facts about the dish that answer the request."""
        s, bits = self.s, []
        if s["min_spice"] or s["max_spice"] is not None:
            bits.append(f"spice {d['spice_level']} of 5")
        if s["max_total"]:
            bits.append(f"₹{s['max_total'] - d['price'] * (s['qty'] or 1)} under your limit")
        if s["max_eta"]:
            bits.append(f"{d['eta_minutes']} min, inside your {s['max_eta']}")
        avoiding = sorted(set(s["avoid"]) | set(self.profile["allergens"]))
        if avoiding:
            bits.append("no " + " or ".join(a.replace("_", " ") for a in avoiding) + " listed")
        if s["jain"] or self.profile["diet"] == "jain":
            bits.append("Jain-friendly")
        if not bits:
            bits.append(f"rated {d['rating']}")
        return ", ".join(bits[:3])


class _Dish:
    def __init__(self, d: dict):
        self.veg_type, self.jain_friendly = d["veg_type"], d["jain_friendly"]


def _text(result) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)[:400] or "The tool failed."


def _public(args: dict) -> dict:
    """Arguments as shown in the trace. A confirmation id is a credential, so shorten it."""
    out = dict(args)
    if "confirmation_id" in out:
        out["confirmation_id"] = str(out["confirmation_id"])[:8] + "…"
    return json.loads(json.dumps(out, default=str))


def _summary(name: str, data: dict, ok: bool) -> str:
    if not ok:
        return data["error"].get("message", "Refused")[:200]
    if name == "search_restaurants":
        left = f", {data['excluded_for_safety']} dishes left out for diet or allergens" if data["excluded_for_safety"] else ""
        return f"{data['count']} restaurants{left}"
    if name == "get_menu":
        ok_count = sum(d["compatible"] for d in data["dishes"])
        return f"{data['restaurant']['name']}: {ok_count} of {len(data['dishes'])} dishes suit you"
    if name in ("add_to_cart", "view_cart"):
        n = data["item_count"]
        return f"{n} {'item' if n == 1 else 'items'}, ₹{data['total']}"
    if name == "preview_order":
        return f"₹{data['total']}, about {data['eta_minutes']} min"
    return data["status"].replace("_", " ").lower()
