"""Understanding messages without a model: language, yes/no, constraints, references.

Used in two ways. The built-in engine relies on it entirely. When an LLM is driving, it
still reads every message, so a stated allergen or price limit is enforced in code even
if the model misses it, and only an unmistakable "yes" can release an order.
"""

import re
from dataclasses import dataclass, field

from ..safety import _ALLERGEN_ALIASES, normalize_allergens
from ..services.catalog import CUISINES

# --- Language ---------------------------------------------------------------------------

_HINGLISH = set(
    "mujhe mujhko chahiye chaiye kuch kuchh teekha tikha haan haanji nahi nahin nai karo kardo kar dijiye bhook bhukh "
    "lagi khana khaana mangwao mangao bhai yaar wala wali acha accha theek thik hai mein ke ka ki se kam aur bina "
    "sasta jaldi meetha mitha hatao hata badlo kitna kahan dena batao dikhao pehla doosra dusra teesra jaisa mera".split()
)
_KN_LATIN = set("beku beda kodi oota khaara khara tindi haudu illa eradu ondu mooru sihi nanage hasivu maadi madi".split())


def detect_language(text: str, previous: str = "en") -> str:
    """en, hi, hinglish or kn. Very short messages keep the language already in use."""
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if words & _KN_LATIN:
        return "kn"
    if len(words & _HINGLISH) >= (1 if len(words) <= 3 else 2):
        return "hinglish"
    return "en" if len(words) >= 3 else previous


# --- Yes and no -------------------------------------------------------------------------

_YES = set(
    "yes yeah yep yup sure ok okay confirm confirmed proceed approve approved absolutely definitely "
    "haan han haanji ji bilkul haudu sari "
    "हाँ हां हा जी ठीक बिल्कुल पक्का कन्फर्म ಹೌದು ಸರಿ ಖಂಡಿತ ಕನ್ಫರ್ಮ್".split()
)
_YES_PHRASES = (
    "go ahead", "place it", "place the order", "place order", "place my order", "order it", "do it", "order kar do",
    "order kardo", "kar do", "kardo", "order karo", "theek hai", "thik hai", "order maadi", "order madi",
    "ऑर्डर कर दो", "ऑर्डर कर दीजिए", "ऑर्डर करो", "कर दो", "कर दीजिए", "ठीक है",
    "ಆರ್ಡರ್ ಮಾಡಿ", "ಮಾಡಿ",
)  # fmt: skip
# Words that may accompany a yes without changing it. Anything else means it is not a plain yes.
_FILLER = set("please pls plz thanks thank you genie it that is s fine good great looks perfect the order now this correct right i am "
              "bhai yaar hai toh to कृपया धन्यवाद है ದಯವಿಟ್ಟು ಧನ್ಯವಾದ".split())  # fmt: skip
_NO = set("no nope nah don't dont cancel stop wait not nahi nahin nai mat beda illa ruko नहीं नही मत रुको ಬೇಡ ಇಲ್ಲ ನಿಲ್ಲಿಸಿ".split())



def _indic_words(text: str) -> list[str]:
    # \w does not cover Indic vowel signs, so split on punctuation and spaces instead.
    return [w for w in re.split(r"[\s,.!?;:।\"()]+", text.lower().replace("’", "'")) if w]


def is_yes(text: str) -> bool:
    """True only when the whole message is agreement. 'yes but make it two' is not."""
    t = " ".join(_indic_words(text))
    if not t or any(w in _NO for w in t.split()):
        return False
    hit = False
    for p in sorted(_YES_PHRASES, key=len, reverse=True):
        t, n = re.subn(rf"(?<!\S){re.escape(p)}(?!\S)", " ", t)
        hit = hit or n > 0
    rest = t.split()
    hit = hit or any(w in _YES for w in rest)
    return hit and all(w in _YES or w in _FILLER for w in rest)


def is_no(text: str) -> bool:
    words = _indic_words(text)
    return bool(words) and len(words) <= 6 and any(w in _NO for w in words) and not re.search(r"\bcancel\b.*\border\b", text, re.I)


# --- Canonical English ------------------------------------------------------------------
# Order-relevant words in Hindi, Hinglish and Kannada become English tokens. Two markers are
# postfix in these languages: POSTNO ("peanut nahi") and POSTUNDER ("300 se kam").

_LEXICON: dict[str, str] = {
    # allergens and ingredients
    "मूंगफली": "peanut", "मूँगफली": "peanut", "moongfali": "peanut", "mungfali": "peanut", "ಕಡಲೆಕಾಯಿ": "peanut", "ಶೇಂಗಾ": "peanut",
    "दूध": "milk", "doodh": "milk", "डेयरी": "dairy", "ಹಾಲು": "milk", "ಡೈರಿ": "dairy", "गेहूं": "wheat", "ಗೋಧಿ": "wheat",
    "ग्लूटेन": "gluten", "ಗ್ಲುಟೆನ್": "gluten", "सोया": "soy", "ಸೋಯಾ": "soy", "अंडा": "egg", "अंडे": "egg", "anda": "egg", "ande": "egg",
    "ಮೊಟ್ಟೆ": "egg", "झींगा": "prawn", "jhinga": "prawn", "ಸೀಗಡಿ": "prawn", "मछली": "fish", "machli": "fish", "ಮೀನು": "fish",
    "काजू": "cashew", "kaju": "cashew", "ಗೋಡಂಬಿ": "cashew", "नट्स": "nuts",
    # diet
    "शुद्ध शाकाहारी": "vegetarian", "शाकाहारी": "vegetarian", "shakahari": "vegetarian", "ಸಸ್ಯಾಹಾರಿ": "vegetarian", "ಸಸ್ಯಾಹಾರ": "vegetarian",
    "वेज": "vegetarian", "ವೆಜ್": "vegetarian", "जैन": "jain", "ಜೈನ್": "jain", "ಜೈನ": "jain",
    # taste
    "कम तीखा": "less spicy", "kam teekha": "less spicy", "kam tikha": "less spicy", "kam spicy": "less spicy", "ಕಡಿಮೆ ಖಾರ": "less spicy",
    "बहुत तीखा": "very spicy", "तीखा": "spicy", "तीखी": "spicy", "मसालेदार": "spicy", "teekha": "spicy", "tikha": "spicy", "teekhi": "spicy",
    "ಖಾರವಾದ": "spicy", "ಖಾರದ": "spicy", "ಖಾರ": "spicy", "khaara": "spicy", "khara": "spicy", "chatpata": "spicy",
    "मीठा": "dessert", "मिठाई": "dessert", "meetha": "dessert", "mitha": "dessert", "ಸಿಹಿ": "dessert", "sihi": "dessert", "हल्का": "light", "halka": "light", "ಲಘು": "light",
    # dishes
    "पनीर": "paneer", "ಪನೀರ್": "paneer", "बिरयानी": "biryani", "ಬಿರಿಯಾನಿ": "biryani", "चिकन": "chicken", "ಚಿಕನ್": "chicken", "मटन": "mutton", "ಮಟನ್": "mutton",
    "डोसा": "dosa", "दोसा": "dosa", "ದೋಸೆ": "dosa", "dose": "dosa", "इडली": "idli", "ಇಡ್ಲಿ": "idli", "वड़ा": "vada", "ವಡೆ": "vada", "थाली": "thali", "ಥಾಲಿ": "thali",
    "चावल": "rice", "ಅನ್ನ": "rice", "दाल": "dal", "उपमा": "upma", "ಉಪ್ಪಿಟ್ಟು": "upma", "नूडल्स": "noodles", "ನೂಡಲ್ಸ್": "noodles", "पानी पुरी": "pani puri", "ಪಾನಿ ಪುರಿ": "pani puri",
    "चाइनीज": "chinese", "चाइनीज़": "chinese", "ಚೈನೀಸ್": "chinese",
    # limits
    "रुपये": "rupees", "रुपए": "rupees", "रु": "rupees", "ರೂಪಾಯಿ": "rupees", "ರೂ": "rupees", "rupaye": "rupees", "rupay": "rupees",
    "से कम": "POSTUNDER", "के अंदर": "POSTUNDER", "तक": "POSTUNDER", "se kam": "POSTUNDER", "ke andar": "POSTUNDER", "ke under": "POSTUNDER", "tak": "POSTUNDER",
    "ಒಳಗೆ": "POSTUNDER", "ಗಿಂತ ಕಡಿಮೆ": "POSTUNDER", "ಕ್ಕಿಂತ ಕಡಿಮೆ": "POSTUNDER", "olage": "POSTUNDER", "मिनट": "minutes", "ನಿಮಿಷಗಳಲ್ಲಿ": "minutes", "ನಿಮಿಷದಲ್ಲಿ": "minutes", "ನಿಮಿಷ": "minutes", "nimisha": "minutes",
    "बजट": "budget", "ಬಜೆಟ್": "budget",
    # negation
    "के बिना": "POSTNO", "ke bina": "POSTNO", "नहीं चाहिए": "POSTNO", "nahi chahiye": "POSTNO", "नहीं": "POSTNO", "नही": "POSTNO", "मत": "POSTNO", "nahi": "POSTNO", "nahin": "POSTNO", "mat": "POSTNO",
    "ಇಲ್ಲದೆ": "POSTNO", "ಇಲ್ಲದ": "POSTNO", "ಬೇಡ": "POSTNO", "ಬೇಡಿ": "POSTNO", "beda": "POSTNO", "से एलर्जी": "POSTNO", "se allergy": "POSTNO", "एलर्जी": "allergy", "ಅಲರ್ಜಿ": "allergy", "bina": "without",
    # numbers
    "एक": "one", "दो": "two", "तीन": "three", "चार": "four", "पांच": "five", "ek": "one", "teen": "three", "chaar": "four", "paanch": "five",
    "ಒಂದು": "one", "ಎರಡು": "two", "ಮೂರು": "three", "ನಾಲ್ಕು": "four", "ಐದು": "five", "ondu": "one", "eradu": "two", "mooru": "three",
    "पहला": "first", "पहली": "first", "दूसरा": "second", "दूसरी": "second", "तीसरा": "third", "pehla": "first", "pehli": "first", "doosra": "second", "dusra": "second", "doosri": "second", "teesra": "third",
    "ಮೊದಲನೆಯದು": "first", "ಮೊದಲ": "first", "ಎರಡನೆಯದು": "second", "ಎರಡನೇ": "second", "ಮೂರನೆಯದು": "third", "ಮೂರನೇ": "third",
    "लोगों के लिए": "PEOPLE", "logon ke liye": "PEOPLE", "logo ke liye": "PEOPLE", "ಜನರಿಗೆ": "PEOPLE", "ಜನಕ್ಕೆ": "PEOPLE", "ಇಬ್ಬರಿಗೆ": "for two",
    # place and price
    "मेरे पास": "near me", "पास में": "near me", "आस पास": "near me", "आसपास": "near me", "नज़दीक": "near me", "नजदीक": "near me",
    "paas mein": "near me", "paas me": "near me", "aas paas": "near me", "aaspaas": "near me", "nazdeek": "near me", "najdik": "near me",
    "ನನ್ನ ಹತ್ತಿರ": "near me", "ಹತ್ತಿರದಲ್ಲಿ": "near me", "ಹತ್ತಿರದ": "near me", "ಹತ್ತಿರ": "near me", "hattira": "near me",
    "सबसे सस्ता": "cheapest", "सस्ता": "cheap", "सस्ते": "cheap", "सस्ती": "cheap", "saste": "cheap", "sasti": "cheap",
    "ಕಡಿಮೆ ಬೆಲೆಯ": "cheap", "ಕಡಿಮೆ ಬೆಲೆ": "cheap", "ಅಗ್ಗದ": "cheap", "agga": "cheap", "जल्दी": "quick",
    # actions
    "हटा दो": "remove", "हटाओ": "remove", "hata do": "remove", "hatao": "remove", "ತೆಗೆಯಿರಿ": "remove", "ತೆಗೆದುಹಾಕಿ": "remove", "बदलो": "swap", "बदल दो": "swap", "badlo": "swap", "badal do": "swap", "ಬದಲಿಸಿ": "swap",
    "मेरा ऑर्डर कहाँ है": "track order", "ऑर्डर कहाँ": "track order", "order kahan": "track order", "ನನ್ನ ಆರ್ಡರ್ ಎಲ್ಲಿ": "track order", "ಆರ್ಡರ್ ಎಲ್ಲಿ": "track order",
    "रद्द": "cancel", "ರದ್ದು": "cancel", "ऑर्डर": "order", "ಆರ್ಡರ್": "order", "कार्ट": "cart", "ಕಾರ್ಟ್": "cart",
    "भूख": "hungry", "bhook": "hungry", "bhukh": "hungry", "ಹಸಿವು": "hungry", "hasivu": "hungry", "हमेशा वाला": "usual", "hamesha wala": "usual", "ಯಾವಾಗಲೂ": "usual",
    "नमस्ते": "hello", "namaste": "hello", "ನಮಸ್ಕಾರ": "hello", "namaskara": "hello", "धन्यवाद": "thanks", "shukriya": "thanks", "ಧನ್ಯವಾದ": "thanks",
}  # fmt: skip
_LEX = sorted(((k, v) for k, v in _LEXICON.items()), key=lambda kv: -len(kv[0]))
_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twelve": 12, "fifteen": 15, "twenty": 20, "couple": 2,
}  # fmt: skip
_ORDINAL = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "last": -1}


def canonical(text: str) -> str:
    t = " " + text.lower().replace("’", "'").replace("₹", " ₹ ").replace("रू", "रु") + " "
    t = re.sub(r"[०-९]", lambda m: str("०१२३४५६७८९".index(m[0])), t)
    t = re.sub(r"[೦-೯]", lambda m: str("೦೧೨೩೪೫೬೭೮೯".index(m[0])), t)
    t = re.sub(r"\bdo\s+(kar|plate|chahiye|dedo|de do|bhej|log)", r"two \1", t)
    for src, dst in _LEX:
        if src in t:
            # Kannada inflects by suffix, so allow a word to continue after a Kannada stem.
            tail = r"[\u0C80-\u0CFF]*" if re.search(r"[\u0C80-\u0CFF]", src) else ""
            t = re.sub(rf"(?<![\w\u0900-\u097F\u0C80-\u0CFF]){re.escape(src)}{tail}(?![\w\u0900-\u097F\u0C80-\u0CFF])", f" {dst} ", t)
    return re.sub(r"\s+", " ", t).strip()


# --- What the message asks for ----------------------------------------------------------


@dataclass
class Reading:
    text: str
    canon: str
    language: str = "en"
    avoid: list[str] = field(default_factory=list)
    veg: bool = False
    jain: bool = False
    max_total: int | None = None
    max_eta: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    less_spicy: bool = False
    cuisine: str | None = None
    dish_words: list[str] = field(default_factory=list)
    quantity: int | None = None
    ordinal: int | None = None
    dish_id: str | None = None
    restaurant: str | None = None
    any_dish: bool = False
    sort: str | None = None  # price | eta
    near: bool = False
    casual: bool = False
    polite: bool = False

    @property
    def searchable(self) -> bool:
        """Enough to search with: at least one thing that narrows the menu."""
        return bool(
            self.dish_words or self.cuisine or self.restaurant or self.min_spice or self.max_spice or self.jain
            or self.max_total or self.max_eta or self.any_dish or self.sort or self.near
        )  # fmt: skip


_FOODWORDS = "|".join(sorted((re.escape(k).replace(r"\ ", r"[\s-]") for k in _ALLERGEN_ALIASES if k not in ("butter", "curd", "ghee", "paneer")), key=len, reverse=True))
_A = rf"(?:{_FOODWORDS})(?:e?s)?"
_LIST = rf"({_A}(?:\s*(?:,|and|or|&|/)\s*{_A})*)"
_AVOID = [
    re.compile(rf"\b(?:no|without|avoid|avoiding|minus|exclude|excluding|skip|not any|don'?t (?:want|eat|have)|can'?t (?:have|eat))\s+(?:any\s+)?{_LIST}\b"),
    re.compile(rf"\b(?:allergic|allergy|intolerant)\s+(?:to\s+)?{_LIST}\b"),
    re.compile(rf"\b{_LIST}[\s-]*(?:free|allergy|allergies|intolerance|intolerant)\b"),
    re.compile(rf"\b{_LIST}\s+(?:\S+\s+)?POSTNO\b"),
    re.compile(rf"\b{_LIST}\s+(?:makes?|gives?|will|would|could|can|might)\s+(?:\w+\s+){{0,3}}(?:ill|sick|hives|rash|reaction|hospital|kill|swell|breathe)\b"),
    re.compile(rf"\b(?:react(?:ion)? (?:badly )?to|intolerance to|nothing with|not have|stay away from|keep away from)\s+(?:any\s+)?{_LIST}\b"),
]  # fmt: skip
_AVOID_OTHER = re.compile(r"\ballergic to ([a-z]+)")
_MONEY = r"(?:₹|rs\.?|inr|rupees)?\s*(\d{2,6})\s*(?:₹|rs\.?|inr|rupees|bucks)?"
_PRICE = [
    re.compile(rf"\b(?:under|below|less than|within|up ?to|upto|max(?:imum)?(?: of)?|at most|not more than|cheaper than)\s*{_MONEY}"),
    re.compile(rf"\bbudget\b\D{{0,25}}?{_MONEY}"),
    re.compile(rf"{_MONEY}\s*(?:budget|or less|or under|max\b|maximum|at (?:the )?most|tops|POSTUNDER)"),
    re.compile(rf"\b(?:spend|spending|pay|afford|only have|i have|have got|i've got)\b\D{{0,20}}?{_MONEY}(?!\s*(?:min|people|guests))"),
    re.compile(r"(?:₹|\brs\.?|\binr)\s*(\d{2,6})"),
]  # fmt: skip
_ETA = re.compile(r"(\d{1,3})\s*-?\s*(?:min(?:ute)?s?\b|mins\b)")
_GENERIC = {"special", "regular", "large", "combo", "veg", "hot"}
_SYN = {"biriyani": "biryani", "biriani": "biryani", "dosas": "dosa", "shrimp": "prawn", "rotis": "roti", "lentil": "dal"}
_VOCAB: set[str] = set()


def load_vocabulary(names: list[str]) -> None:
    """Words that occur in dish names. Everything else in a message is not treated as food."""
    _VOCAB.clear()
    for n in names:
        _VOCAB.update(re.findall(r"[a-z]+", n.lower()))
    _VOCAB.difference_update(_GENERIC)


def _single(w: str) -> str:
    w = _SYN.get(w, w)
    if w not in _VOCAB and w.endswith("s") and w[:-1] in _VOCAB:
        return w[:-1]
    return w


def read(text: str, previous_language: str = "en") -> Reading:
    c = canonical(text)
    r = Reading(text=text, canon=c, language=detect_language(text, previous_language))
    work = c

    avoid: list[str] = []
    for rx in _AVOID:
        for m in rx.finditer(work):
            avoid += re.split(r"\s*(?:,|\band\b|\bor\b|&|/)\s*", m[1])
        work = rx.sub(" ", work)
    for m in _AVOID_OTHER.finditer(work):
        if m[1] not in ("it", "that", "this", "anything", "nothing", "some"):
            avoid.append(m[1])
    r.avoid = normalize_allergens(avoid)

    if m := _ETA.search(work):
        r.max_eta = int(m[1])
        work = re.sub(r"(?:within|under|in|less than)?\s*" + re.escape(m[0]) + r"(?:\s*POSTUNDER)?", " ", work)
    elif re.search(r"\bhalf (?:an )?hour\b|\baadhe ghante\b", work):
        r.max_eta = 30
    for rx in _PRICE:
        if m := rx.search(work):
            r.max_total = int(m[1])
            work = work.replace(m[0], " ")
            break

    if re.search(r"\b(?:less|not (?:too |so |very )?|non[- ]?)\s*(?:spicy|hot)\b|\bmild(?:er)?\b", work):
        r.max_spice, r.less_spicy = 2, bool(re.search(r"\bless spicy\b|\bmilder\b", work))
    elif re.search(r"\b(?:very|extra|super|really) (?:spicy|hot)\b|\bfiery\b", work):
        r.min_spice = 4
    elif re.search(r"\bspic(?:y|ier)\b", work):
        r.min_spice = 3

    r.jain = bool(re.search(r"\bjain\b", work))
    r.veg = bool(re.search(r"(?<!non )(?<!non-)\b(?:vegetarian|veggie|pure veg|veg|shakahari)\b", work))
    if m := re.search(r"\bd(\d{4})\b", work):
        r.dish_id = "D" + m[1]
        work = work.replace(m[0], " ")

    if m := re.search(r"\b(?:from|at)\s+([^,.!?]+)", text.replace("’", "'"), re.I):
        name = re.split(r"\s+(?:under|below|within|with|for|in|please|and|that|which)\b", m[1].strip(), flags=re.I)[0].strip()
        # "from there", "from the menu" and "at home" are not restaurants.
        if name and not re.match(r"(?:there|here|them|that|this|the (?:menu|same)|home|least|most|my|your|\d)", name, re.I):
            r.restaurant = re.sub(r"^the\s+", "", name, flags=re.I)
            work = work.replace(name.lower(), " ")

    elif m := re.search(r"\b((?:[A-Z][A-Za-z']+ ){1,3}\d{1,3})\b", text):
        # Twiggy restaurant names end in a number: "Dosa Junction 7"
        r.restaurant = re.sub(r"^(?:Order|Show|Get|Open|The|Menu|Find)\s+", "", m[1])
        work = work.replace(r.restaurant.lower(), " ")

    for w, k in _ORDINAL.items():
        if re.search(rf"\b(?:the )?{w}\b", work):
            r.ordinal = k
            break
    if r.ordinal is None and (m := re.fullmatch(r"(?:option|number|no\.?|#)?\s*([1-9])\W*", work.strip())):
        r.ordinal = int(m[1])
    if r.ordinal is None and (m := re.search(r"\b(?:option|number|#)\s*([1-9])\b", work)):
        r.ordinal = int(m[1])

    if re.search(r"\b(?:cheap(?:est|er)?|least expensive|sasta|sabse sasta)\b", work):
        r.sort = "price"
    elif re.search(r"\b(?:fastest|quickest|quick(?:ly)?|asap|jaldi)\b", work):
        r.sort = "eta"

    r.near = bool(re.search(r"\b(?:near(?:by| by| me| here)|close (?:by|to me)|closest|nearest|around (?:me|here)|in my area|walking distance)\b", work))
    work = re.sub(r"\b(?:near me|nearby|near by|near here)\b", " ", work)
    low = text.lower()
    r.casual = bool(re.search(r"\b(?:yo+|bro|bruh|bros|dude|sup|wassup|wazzup|what'?s up|ay+|lol|lmao|bhai|yaar|macha|machaa|maga|guru|boss|fam|gonna|wanna|gimme|lemme|ya+r)\b", low))
    r.polite = bool(re.search(r"\b(?:kindly|could you|would you|may i|i would like)\b|\bplease\b.*\?", low))
    words = [_single(w) for w in re.findall(r"[a-z]+", work)]
    for cu in CUISINES:
        if re.search(rf"\b{cu.lower().rstrip('s')}s?\b", work) and cu != "Biryani":
            r.cuisine = cu
    if r.cuisine is None:
        if re.search(r"\b(?:indian|desi)\b", work):
            r.cuisine = "Indian"
        elif re.search(r"\b(?:sweets?|dessert)\b|\bsomething sweet\b", work):
            r.cuisine = "Desserts"
        elif re.search(r"\b(?:light|healthy|diet food|salads?)\b", work):
            r.cuisine = "Healthy"
    skip = set((r.cuisine or "").lower().split())
    seen: list[str] = []
    for w in words:
        if w in _VOCAB and w not in skip and w not in seen:
            seen.append(w)
    r.dish_words = seen
    meal = re.search(r"\b(?:breakfast|lunch|dinner|snacks?|supper)\b", work)
    r.any_dish = bool(meal) or bool(re.search(r"\b(?:recommend\w*|surprise me|anything|whatever|suggest\w*|you (?:pick|choose)|hungry)\b", work)) and (
        "hungry" not in work or bool(r.veg or r.avoid)
    )

    n = r"(\d{1,2}|" + "|".join(_NUM) + r")"
    for pat in (
        rf"\bmake (?:it|that|them) {n}\b", rf"\b{n} PEOPLE\b", rf"\b(?:for|serves?) {n}\b(?! ?(?:min|rupees))", rf"\b{n}\s*(?:x|×|plates?|portions?|of|more|servings?)\b",
        rf"\b(?:qty|quantity)\D{{0,4}}{n}\b", rf"\b{n}\s+(?:kar|kardo|karo|maadi|madi)\b", rf"\b{n}\s+(?=\w+)", rf"^\W*{n}\W*$",
    ):  # fmt: skip
        if m := re.search(pat, work):
            q = _NUM.get(m[1]) or (int(m[1]) if m[1].isdigit() else 0)
            follows = work[m.end() :].split(" ")[0]
            plain = pat.endswith(r"(?=\w+)")
            # "10 paneer biryanis" is a quantity; "Spice House 7 whatever" is not.
            if q and (not plain or _single(follows) in _VOCAB) and not (r.ordinal and pat.startswith("^")):
                r.quantity = q
                break
    return r


def wants(reading: Reading) -> str | None:
    """The kind of action asked for, or None for a search or anything unclear."""
    c = reading.canon
    rules = (
        ("cancel", r"\bcancel\b.*\border\b|\border\b.*\bcancel\b|^\s*cancel( it)?\W*$"),
        ("track", r"\btrack\b|\bwhere(?:'s| is)\b.*\b(?:order|food)\b|\border status\b|\bstatus of\b|\bhow long\b"),
        ("clear", r"\b(?:clear|empty|reset)\b.*\bcart\b|\bstart over\b"),
        ("swap", r"\b(?:swap|replace|change|exchange|instead of)\b(?!.*\b(?:budget|address|diet)\b)"),
        ("remove", r"\b(?:remove|delete|take out|take off|drop)\b"),
        ("usual", r"\b(?:usual|same as last time|last order|order again|reorder)\b"),
        ("view_cart", r"\b(?:view|show|see|what'?s in)\b.*\bcart\b|^\W*cart\W*$"),
        ("checkout", r"\b(?:check ?out|preview|place (?:the|my) order|that'?s (?:all|it)|order now|done)\b|^\s*order( it)?\W*$"),
        ("greet", r"^\W*(?:hi+|hello|hey|good (?:morning|afternoon|evening))\b(?:\W+genie)?\W*$"),
        ("thanks", r"^\W*(?:thanks?|thank you)\b.{0,20}$"),
        ("help", r"\b(?:what can you do|help)\b"),
        ("smalltalk", r"\b(?:how are (?:you|u)|how r u|hows? it going|how's it going|what'?s up|whats up|w[ah]+ss?up|sup|who are (?:you|u)|what are (?:you|u)|are (?:you|u) (?:a )?(?:bot|robot|ai|human|real))\b"),
    )
    for name, rx in rules:
        if re.search(rx, c):
            return name
    if re.search(r"\bmake (?:it|that|them)\b", c) and reading.quantity:
        return "quantity"
    if reading.quantity and re.fullmatch(r"\W*(?:\S+\s+)?\S+(?:\s+(?:kar|do|kardo|karo|please|more|maadi|madi|dijiye|कर|दो|दीजिए|ಮಾಡಿ))*\W*", c) and not reading.dish_words and reading.ordinal is None:
        return "quantity"
    return None
