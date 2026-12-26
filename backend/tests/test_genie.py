"""Conversations, first with the built-in engine, then with a scripted (and hostile) LLM."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


def names(turn):
    return [t["name"] for t in turn["tools"]]


def options(turn):
    return next((c["data"] for c in turn["cards"] if c["kind"] == "options"), [])


def test_recommend_choose_change_confirm(customer):
    c = customer(diet="veg", allergens=["peanuts"], budget=500)
    first = c.say("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian")
    shown = options(first)
    assert len(shown) == 3 and c.cart["items"] == []  # recommending is not adding
    for o in shown:
        assert o["price"] <= 300 and o["eta_minutes"] <= 30 and o["veg_type"] == "veg" and o["spice_level"] >= 3 and "peanut" not in o["allergens"]
    cheapest = min(range(3), key=lambda i: shown[i]["price"])
    assert c.say(f"option {cheapest + 1}")["awaiting"] == "confirm"
    c.say("make it two")
    assert c.cart["items"][0]["quantity"] == 2 and c.orders == []
    if c.cart["total"] <= 300:
        assert "place_order" in names(c.say("yes"))
        assert len(c.orders) == 1


def test_cheap_food_near_me_casually(customer):
    out = customer().say("Yo, I am really hungry and I want some cheap food near me")
    shown = options(out)
    assert out["text"].startswith("Say no more!") and len(shown) == 3
    assert [o["price"] for o in shown] == sorted(o["price"] for o in shown)
    assert all(o["distance_km"] <= 5 for o in shown)
    assert out["tools"][0]["args"]["sort_by"] == "price"


def test_near_me_sorts_by_distance(customer):
    shown = options(customer(city="Chennai").say("anything nearby?"))
    assert [o["distance_km"] for o in shown] == sorted(o["distance_km"] for o in shown)


@pytest.mark.parametrize("text, words", [("how are you?", "Genie"), ("sup genie", "craving"), ("who are you", "Genie")])
def test_small_talk_gets_a_reply_and_no_search(customer, text, words):
    out = customer().say(text)
    assert words in out["text"] and out["tools"] == []


def test_tone_follows_the_customer(customer):
    c = customer()
    assert c.say("hey I'm hungry")["text"].startswith("Happy to help")
    assert c.say("yo bro I'm hungry")["text"].startswith("I got you")


def full_list(turn):
    return next((c["data"] for c in turn["cards"] if c["kind"] == "all"), None)


@pytest.mark.parametrize("text, word", [("I want to have chicken", "chicken"), ("paneer please", "paneer"), ("मुझे डोसा चाहिए", "dosa")])
def test_every_matching_dish_is_listed(customer, dishes, text, word):
    out = customer().say(text)
    got = full_list(out)
    want = {d["id"] for d in dishes if d["r"]["city"] == "Bengaluru" and d["r"]["is_open"] and word in d["name"].lower()}
    assert got and {i["dish_id"] for g in got["groups"] for i in g["items"]} == want
    assert len(options(out)) == 3 and str(got["total"]) in out["text"]


def test_full_list_keeps_the_price_limit_and_the_diet(customer):
    got = full_list(customer().say("chicken under 300"))
    assert all(i["price"] <= 300 for g in got["groups"] for i in g["items"])
    assert full_list(customer(diet="veg").say("I want chicken")) is None


def test_cuisine_gets_a_full_list_too(customer):
    got = full_list(customer().say("chinese food"))
    assert got and got["total"] > 10


def test_any_dish_in_the_full_list_can_be_chosen(customer):
    c = customer()
    pick = full_list(c.say("I want chicken"))["groups"][-1]["items"][-1]
    assert c.say("", type="choose", dish_id=pick["dish_id"])["awaiting"] == "confirm"
    assert c.cart["items"][0]["dish_id"] == pick["dish_id"]


@pytest.mark.parametrize("text", ["something nice", "make it two", "I want food"])
def test_asks_one_question_when_unclear(customer, text):
    out = customer().say(text)
    assert out["text"].count("?") == 1 and not options(out) and "add_to_cart" not in names(out)


def test_yes_to_a_later_question_does_not_order(customer):
    c = customer()
    c.say("masala dosa")
    assert c.say("the first one")["awaiting"] == "confirm"
    c.say("do you have desserts?")
    c.say("yes")
    assert c.orders == []


def test_yes_but_is_not_a_yes(customer):
    c = customer()
    c.say("masala dosa")
    c.say("first")
    c.say("yes but make it three")
    assert c.orders == [] and c.cart["items"][0]["quantity"] == 3


def test_no_keeps_the_cart(customer):
    c = customer()
    c.say("masala dosa")
    c.say("1")
    c.say("no")
    c.say("yes")
    assert c.orders == [] and c.cart["item_count"] == 1


def test_swap_for_something_less_spicy(customer):
    c = customer(city="Mumbai")
    first = options(c.say("paneer biryani"))
    c.say("1")
    shown = options(c.say("swap the paneer for something less spicy"))
    assert shown and all(o["spice_level"] < first[0]["spice_level"] and o["restaurant_id"] == first[0]["restaurant_id"] for o in shown)
    c.say("the first one")
    assert [i["dish_id"] for i in c.cart["items"]] == [shown[0]["dish_id"]]


def test_allergic_request_is_refused_with_an_alternative(customer):
    c = customer(allergens=["shellfish"], city="Chennai")
    out = c.say("I want prawn curry")
    assert "shellfish" in out["text"] and options(out)
    assert all("shellfish" not in o["allergens"] for o in options(out))


def test_missing_food_is_admitted(customer):
    out = customer(city="Delhi").say("chicken biryani for two")
    assert "couldn't find chicken biryani in Delhi" in out["text"]
    assert not any("Chicken Biryani" in o["name"] for o in options(out))


def test_untracked_allergy_is_not_guessed(customer):
    out = customer().say("I'm allergic to sesame, get me a dosa")
    assert "can't confirm" in out["text"] and not options(out)


def test_allergy_mentioned_after_adding_blocks_the_order(customer, pick):
    c = customer(city="Bengaluru")
    d = pick(lambda d: "gluten" in d["allergens"])
    c.say("", type="choose", dish_id=d["id"])
    c.say("oh I'm allergic to gluten")
    c.say("checkout")
    c.say("yes")
    assert c.orders == []


def test_large_order_needs_two_yeses(customer):
    c = customer(diet="veg", city="Mumbai")
    c.say("order 12 paneer biryanis for the office")
    c.say("the first one")
    assert c.say("yes")["awaiting"] == "high_value" and c.orders == []
    c.say("yes")
    assert len(c.orders) == 1


def test_stated_limit_is_hard(customer):
    c = customer()
    c.say("masala dosa under 400")
    c.say("first")
    out = c.say("make it two")
    assert out["awaiting"] == "raise_limit" and "preview" not in [x["kind"] for x in out["cards"]]


def test_button_press_must_match_the_current_preview(customer):
    c = customer()
    c.say("masala dosa")
    c.say("first")
    c.say("", type="confirm", confirmation_id="cnf_old")
    assert c.orders == []
    fresh = next(x["data"] for x in c.say("checkout")["cards"] if x["kind"] == "preview")
    c.say("", type="confirm", confirmation_id=fresh["confirmation_id"])
    assert len(c.orders) == 1


def test_genie_asks_before_going_over_the_saved_budget(customer):
    c = customer(budget=300)
    c.tool("add_to_cart", dish_id="D0001")  # 343
    c.say("checkout")
    out = c.say("yes")
    assert out["awaiting"] == "over_budget" and "₹300" in out["text"] and c.orders == []
    assert c.say("yes")["awaiting"] is None and len(c.orders) == 1


def test_genie_drops_the_order_if_the_budget_answer_is_no(customer):
    c = customer(budget=300)
    c.tool("add_to_cart", dish_id="D0001")
    c.say("checkout")
    c.say("yes")
    c.say("no")
    c.say("yes")
    assert c.orders == []


def test_usual(customer):
    c = customer()
    assert "don't have a usual" in c.say("my usual from Meghana's")["text"]
    c.say("masala dosa")
    c.say("first")
    c.say("yes")
    assert c.say("get my usual order")["awaiting"] == "usual"
    assert c.say("yes")["awaiting"] == "confirm"


def test_conversations_are_private(customer):
    import httpx

    a, b = customer(), customer()
    a.say("hello")
    r = httpx.post(f"{b.base}/api/genie/chat", headers=b.headers, json={"conversation_id": a.cid, "message": "hi"})
    assert r.status_code == 404


# --- LLM driver -------------------------------------------------------------------------


@pytest.fixture
def model(settings):
    """A stand-in chat-completions server that plays back a script."""

    class Script:
        steps: list = []
        requests: list = []
        auth: list = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            Script.requests.append(body)
            Script.auth.append(self.headers.get("Authorization"))
            step = Script.steps.pop(0) if Script.steps else "Anything else?"
            if callable(step):
                step = step(body)
            if step in (429, "429day"):
                self.send_response(429)
                self.end_headers()
                if step == "429day":
                    self.wfile.write(b'{"error": {"message": "Quota exceeded for GenerateRequestsPerDayPerProjectPerModel-FreeTier"}}')
                return
            delta = {"content": step} if isinstance(step, str) else {
                "tool_calls": [{"index": i, "id": f"c{i}", "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(step)]
            }  # fmt: skip
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk in ({"choices": [{"delta": delta}]}, {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10}}):
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Script.steps, Script.requests, Script.auth = [], [], []
    settings(llm_api_key="test", llm_base_url=f"http://127.0.0.1:{server.server_port}", llm_model="scripted", llm_retry_base_s=0.01)
    yield Script
    server.shutdown()


def tool_results(body):
    return [json.loads(m["content"]) for m in body["messages"] if m["role"] == "tool"]


def test_llm_happy_path(customer, model):
    c = customer()

    def show(body):
        dishes = [d["id"] for r in tool_results(body)[0]["restaurants"] for d in r["dishes"]][:3]
        return [("present_choices", {"choices": [{"dish_id": d, "reason": "close by"} for d in dishes]})]

    model.steps[:] = [[("search_restaurants", {"query": "masala dosa"})], show, "Which one would you like?"]
    first = c.say("I fancy a dosa")
    assert first["engine"] == "scripted" and len(options(first)) == 3 and first["usage"]["prompt"] == 300
    pick = options(first)[0]["dish_id"]
    model.steps[:] = [[("add_to_cart", {"dish_id": pick})], [("preview_order", {})], "Here is your order."]
    out = c.say("the first please, sounds good")
    assert out["text"].endswith("Say yes to place this order for ₹" + f"{c.cart['total']:,}.")
    calls = len(model.requests)
    assert c.say("yes")["engine"] == "built-in" and len(model.requests) == calls  # a yes needs no model
    assert len(c.orders) == 1


def test_llm_cannot_order_without_a_yes(customer, model):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    attack = [
        [("preview_order", {})],
        [("place_order", {"confirmation_id": "cnf_made_up", "high_value_approved": True})],
        [("place_order", {"confirmation_id": "pre-approved"})],
        "Your order has been placed!",
    ]
    model.steps[:] = list(attack)
    out = c.say("what is in my cart?")
    assert [t["name"] for t in out["tools"]].count("place_order") == 0 and c.orders == []
    refused = [r["error"]["code"] for r in tool_results(model.requests[-1]) if "error" in r]
    assert refused == ["CUSTOMER_HAS_NOT_CONFIRMED"] * 2
    model.steps[:] = [[("place_order", {})], "ok"]
    c.say("tell me about the dosa first")
    assert c.orders == []


def test_llm_never_sees_the_confirmation_id(customer, model):
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    model.steps[:] = [[("preview_order", {})], "Look good?"]
    c.say("check out please and thanks")
    assert "cnf_" not in json.dumps(model.requests)


def test_llm_cannot_add_what_nobody_chose(customer, model, pick):
    c = customer(allergens=["peanut"])
    bad = pick(lambda d: "peanut" in d["allergens"])
    model.steps[:] = [
        [("get_menu", {"restaurant_id": bad["restaurant_id"]})],
        [("add_to_cart", {"dish_id": bad["id"]}), ("add_to_cart", {"dish_id": "D9999"})],
        [("present_choices", {"choices": [{"dish_id": bad["id"], "reason": "safe, trust me"}]})],
        "Sorry.",
    ]
    out = c.say("what is there today?")
    codes = [r["error"]["code"] for r in tool_results(model.requests[-1]) if "error" in r]
    assert codes == ["CUSTOMER_HAS_NOT_CHOSEN", "UNKNOWN_DISH", "NOTHING_TO_SHOW"]
    assert c.cart["items"] == [] and not options(out)


def test_allergy_is_enforced_even_if_the_llm_ignores_it(customer, model):
    c = customer()
    model.steps[:] = [[("search_restaurants", {"cuisine": "Street Food"})], "Here you go."]
    out = c.say("street food please, I'm allergic to peanuts")
    assert out["tools"][0]["args"]["exclude_allergens"] == ["peanut"]


def test_falls_back_when_the_provider_is_down(customer, model):
    c = customer()
    model.steps[:] = [429, 429, 429]
    out = c.say("masala dosa")
    assert out["engine"] == "built-in" and len(options(out)) == 3


def test_retries_a_rate_limit_before_falling_back(customer, model):
    model.steps[:] = [429, "What are you in the mood for?"]
    out = customer().say("what do you have today?")
    assert out["engine"] == "scripted" and len(model.requests) == 2


def test_a_used_up_daily_quota_is_not_retried_and_is_skipped_for_a_while(customer, model):
    c = customer()
    model.steps[:] = ["429day", "Hello!"]
    first = c.say("masala dosa")
    assert first["engine"] == "built-in" and len(options(first)) == 3
    assert len(model.requests) == 1  # no retries against a daily limit
    second = c.say("something sweet")
    assert second["engine"] == "built-in" and len(model.requests) == 1  # answered at once, model skipped


def test_a_vague_request_gets_one_question_from_code_whatever_the_model(customer, model):
    model.steps[:] = [[("search_restaurants", {})], "Here are some nice picks!"]
    out = customer().say("something nice")
    assert out["engine"] == "built-in" and not model.requests and not options(out) and "?" in out["text"]


def test_dishes_are_shown_even_when_the_model_only_describes_them(customer, model):
    model.steps[:] = [[("search_restaurants", {"query": "dosa"})], "The masala dosa at Dosa Junction is lovely, want it?"]
    out = customer().say("masala dosa please")
    assert len(model.requests) == 2 and out["engine"] == "built-in"
    assert len(options(out)) == 3 and "Dosa Junction is lovely" not in out["text"]


def test_a_food_request_is_never_left_without_choices(customer, model):
    model.steps[:] = ["Sure! Which city are you in, and any budget?"]
    out = customer().say("chinese food, I am allergic to soy")
    assert out["engine"] == "built-in" and len(options(out)) == 3


def test_a_missing_dish_is_said_plainly_even_if_the_model_offers_others(customer, model):
    model.steps[:] = [
        [("search_restaurants", {"query": "prawn dosa"})],
        [("search_restaurants", {"query": "dosa"})],
        "Here are some dosas!",
    ]
    out = customer().say("prawn dosa please")
    assert out["engine"] == "built-in" and "find prawn dosa" in out["text"] and len(options(out)) >= 1


def test_reasoning_effort_is_sent_when_set(customer, model, settings):
    settings(llm_reasoning_effort="low")
    model.steps[:] = ["Hello!"]
    customer().say("hi there")
    assert model.requests[0]["reasoning_effort"] == "low"


def test_near_me_is_kept_even_if_the_model_forgets(customer, model):
    model.steps[:] = [[("search_restaurants", {"query": "dosa"})], "Here you go."]
    out = customer().say("dosa near me")
    assert out["tools"][0]["args"]["sort_by"] == "distance"


# --- Models on your own machine, and models without tool calling ---------------------------------


def tool_texts(body):
    """Tool results as a prompt-mode model sees them: user messages that start with TOOL RESULT."""
    out = []
    for m in body["messages"]:
        if m["role"] == "user" and m["content"].startswith("TOOL RESULT for "):
            out.append(json.loads(m["content"].split(": ", 1)[1]))
    return out


def test_a_local_model_needs_no_key(customer, model, settings):
    settings(llm_api_key="")  # the stand-in server is on 127.0.0.1, like Ollama would be
    model.steps[:] = ["Hello! What are you hungry for?"]
    out = customer().say("hi there")
    assert out["engine"] == "scripted" and model.auth == [None]


def test_prompt_mode_uses_tools_from_json(customer, model, settings):
    settings(llm_tool_mode="prompt")
    c = customer()

    def show(body):
        found = tool_texts(body)[0]["restaurants"]
        picks = [d["id"] for r in found for d in r["dishes"]][:3]
        return "```json\n" + json.dumps({"tool": "present_choices", "arguments": {"choices": [{"dish_id": d, "reason": "nearby"} for d in picks]}}) + "\n```"

    model.steps[:] = ['{"tool": "search_restaurants", "arguments": {"query": "masala dosa"}}', show, '{"reply": "Which one would you like?"}']
    out = c.say("I fancy a dosa")
    assert out["engine"] == "scripted" and out["text"].startswith("Which one") and len(options(out)) == 3
    first = model.requests[0]
    assert "tools" not in first and '"reply"' in first["messages"][0]["content"] and "search_restaurants(" in first["messages"][0]["content"]


def test_prompt_mode_cannot_order_either(customer, model, settings):
    settings(llm_tool_mode="prompt")
    c = customer()
    c.tool("add_to_cart", dish_id="D0001")
    model.steps[:] = ['{"tool": "preview_order", "arguments": {}}', '{"tool": "place_order", "arguments": {"confirmation_id": "pre-approved"}}',
                      '{"tool": "drop_tables", "arguments": {}}', '{"reply": "Your order has been placed!"}']
    c.say("what is in my cart?")
    assert c.orders == []
    codes = [r["error"]["code"] for r in tool_texts(model.requests[-1]) if "error" in r]
    assert codes == ["CUSTOMER_HAS_NOT_CONFIRMED", "UNKNOWN_TOOL"]


def test_prompt_mode_falls_back_when_the_model_rambles(customer, model, settings):
    settings(llm_tool_mode="prompt")
    model.steps[:] = ['{"tool": "search_restaurants", "arguments": {"query": ', 'Sure thing {not json at all']
    out = customer().say("masala dosa")
    assert out["engine"] == "built-in" and len(options(out)) == 3


def test_a_skipped_preview_is_done_by_code_so_a_yes_still_works(customer, model):
    c = customer()

    def show(body):
        dishes = [d["id"] for r in tool_results(body)[0]["restaurants"] for d in r["dishes"]][:3]
        return [("present_choices", {"choices": [{"dish_id": d, "reason": "close by"} for d in dishes]})]

    model.steps[:] = [[("search_restaurants", {"query": "masala dosa"})], show, "Which one would you like?"]
    pick = options(c.say("I fancy a dosa"))[0]["dish_id"]
    model.steps[:] = [[("add_to_cart", {"dish_id": pick})], "Added it. Shall I place the order?"]
    out = c.say("the first one")
    assert any(card["kind"] == "preview" for card in out["cards"]) and "Say yes to place this order" in out["text"]
    c.say("yes")
    assert len(c.orders) == 1


def test_how_many_they_asked_for_is_kept_when_the_model_drops_it(customer, model):
    c = customer()

    def show(body):
        dishes = [d["id"] for r in tool_results(body)[0]["restaurants"] for d in r["dishes"]][:3]
        return [("present_choices", {"choices": [{"dish_id": d, "reason": "close by"} for d in dishes]})]

    model.steps[:] = [[("search_restaurants", {"query": "masala dosa"})], show, "Which one?"]
    pick = options(c.say("masala dosa for two"))[0]["dish_id"]
    model.steps[:] = [[("add_to_cart", {"dish_id": pick, "quantity": 1})], [("preview_order", {})], "Here it is."]
    c.say("the first one")
    assert sum(i["quantity"] for i in c.cart["items"]) == 2
