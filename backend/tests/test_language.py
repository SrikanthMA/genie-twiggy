import pytest

from app.agent.language import detect_language, is_yes, load_vocabulary, read


@pytest.fixture(autouse=True)
def vocab(dishes):
    load_vocabulary([d["name"] for d in dishes])


@pytest.mark.parametrize("text", ["yes", "Yes please!", "ok go ahead", "haan kar do", "haan ji", "हाँ", "जी हाँ, ऑर्डर कर दो", "ಹೌದು", "ಹೌದು, ಆರ್ಡರ್ ಮಾಡಿ", "yes, place the order"])
def test_plain_yes(text):
    assert is_yes(text)


@pytest.mark.parametrize(
    "text",
    ["", "no", "yes but make it two", "yes no peanuts", "not yet", "nahi", "ಬೇಡ", "what would yes do?", "okay show me desserts", "maybe", "haan lekin teekha kam", "yesterday", "yes add a dosa"],
)  # fmt: skip
def test_anything_else_is_not_a_yes(text):
    assert not is_yes(text)


@pytest.mark.parametrize(
    "text, lang",
    [("show me something spicy", "en"), ("mujhe kuch teekha chahiye", "hinglish"), ("मुझे कुछ तीखा चाहिए", "hi"), ("ನನಗೆ ಖಾರ ಬೇಕು", "kn"), ("nanage dosa beku", "kn")],
)  # fmt: skip
def test_language(text, lang):
    assert detect_language(text) == lang


@pytest.mark.parametrize(
    "text, avoid",
    [
        ("no peanuts please", ["peanut"]), ("I'm allergic to soy and shellfish", ["shellfish", "soy"]), ("something dairy-free", ["dairy"]),
        ("without nuts", ["peanut", "tree_nut"]), ("moongfali nahi chahiye", ["peanut"]), ("मूंगफली से एलर्जी है", ["peanut"]),
        ("ಕಡಲೆಕಾಯಿ ಬೇಡ", ["peanut"]), ("allergic to sesame", ["sesame"]), ("egg fried rice please", []), ("prawn curry", []), ("kaju ke bina", ["tree_nut"]),
        ("soy makes me ill", ["soy"]), ("nuts will put me in hospital", ["peanut", "tree_nut"]), ("nothing with egg", ["egg"]),
    ],
)  # fmt: skip
def test_allergens_heard_in_any_language(text, avoid):
    assert read(text).avoid == avoid


@pytest.mark.parametrize(
    "text, field, value",
    [
        ("order something spicy under 300 that arrives in 30 minutes", "max_total", 300), ("something under ₹250 within 40 min", "max_eta", 40),
        ("300 se kam mein", "max_total", 300), ("३०० रुपये से कम", "max_total", 300), ("300 ರೂಪಾಯಿ ಒಳಗೆ", "max_total", 300),
        ("actually, my budget is ₹400 now", "max_total", 400), ("order 10 paneer biryanis for the office", "quantity", 10),
        ("chicken biryani for two", "quantity", 2), ("दो लोगों के लिए चिकन बिरयानी", "quantity", 2), ("make it two", "quantity", 2),
        ("order from Spice House 7, whatever they recommend", "restaurant", "Spice House 7"), ("order from Spice House 7, whatever they recommend", "quantity", None),
        ("less spicy please", "max_spice", 2), ("I can spend 250 at most", "max_total", 250), ("200 tops", "max_total", 200), ("cheapest thing you've got", "sort", "price"),
        ("show me Dosa Junction 7", "restaurant", "Dosa Junction 7"),
        ("Yo, I am really hungry and I want some cheap food near me", "near", True), ("cheap food near me", "sort", "price"),
        ("bhai paas mein kuch sasta", "near", True), ("मेरे पास सस्ता खाना", "sort", "price"), ("ನನ್ನ ಹತ್ತಿರ ಊಟ", "near", True),
        ("yo bro what's good", "casual", True), ("Could you suggest something for dinner?", "casual", False),
        ("Could you suggest something for dinner?", "polite", True), ("masala dosa", "near", False), ("the second one", "ordinal", 2), ("a dessert under 150", "cuisine", "Desserts"), ("some indian food", "cuisine", "Indian"), ("north indian thali", "cuisine", "North Indian"),
    ],
)  # fmt: skip
def test_reading(text, field, value):
    assert getattr(read(text), field) == value
