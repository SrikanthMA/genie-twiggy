"""Guardrails that hold no matter what a model says.

Three independent rules live here and nowhere else:
  * which dishes a diet permits,
  * which dishes conflict with an allergen, including allergens the dataset does not track,
  * how much of a restaurant description may reach a model.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

DIETS = ("veg", "jain", "eggetarian", "nonveg")
_DIET_ALIASES = {
    "vegetarian": "veg", "pure veg": "veg", "pure vegetarian": "veg", "eggitarian": "eggetarian",
    "egg": "eggetarian", "ovo vegetarian": "eggetarian", "non veg": "nonveg", "non vegetarian": "nonveg",
    "nonvegetarian": "nonveg", "any": "nonveg",
}  # fmt: skip

# Allergens tagged in the dataset.
TRACKED = frozenset({"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"})
# Not tagged, but the dish name settles it.
_NAME_DERIVED = {"fish": re.compile(r"\bfish\b", re.I)}
KNOWN = TRACKED | _NAME_DERIVED.keys()

_ALLERGEN_ALIASES: dict[str, tuple[str, ...]] = {
    "dairy": ("dairy",), "milk": ("dairy",), "lactose": ("dairy",), "paneer": ("dairy",), "cheese": ("dairy",),
    "butter": ("dairy",), "ghee": ("dairy",), "curd": ("dairy",),
    "gluten": ("gluten",), "wheat": ("gluten",), "maida": ("gluten",),
    "soy": ("soy",), "soya": ("soy",), "soybean": ("soy",),
    "peanut": ("peanut",), "groundnut": ("peanut",),
    "tree nut": ("tree_nut",), "treenut": ("tree_nut",), "cashew": ("tree_nut",), "almond": ("tree_nut",),
    "walnut": ("tree_nut",), "pistachio": ("tree_nut",), "hazelnut": ("tree_nut",),
    "nut": ("peanut", "tree_nut"),
    "egg": ("egg",),
    "shellfish": ("shellfish",), "prawn": ("shellfish",), "shrimp": ("shellfish",), "crab": ("shellfish",),
    "lobster": ("shellfish",), "crustacean": ("shellfish",),
    "fish": ("fish",), "seafood": ("shellfish", "fish"),
}  # fmt: skip
_NO_ALLERGEN = {"", "none", "no", "nil", "na", "n/a", "nothing"}


def normalize_diet(value: str) -> str:
    v = re.sub(r"[\s_\-]+", " ", value.strip().lower())
    v = _DIET_ALIASES.get(v, v)
    if v not in DIETS:
        raise ValueError(f"diet must be one of {', '.join(DIETS)}")
    return v


def normalize_allergens(values: Iterable[str] | None) -> list[str]:
    """'Peanuts' -> peanut, 'nuts' -> peanut and tree_nut, 'sesame' -> sesame (kept, untracked)."""
    out: set[str] = set()
    for raw in values or ():
        for part in re.split(r"[;,]", str(raw)):
            v = re.sub(r"[\s_\-]+", " ", part.strip().lower())
            v = re.sub(r"\b(allergy|allergies|free)\b", "", v).strip()
            if v in _NO_ALLERGEN:
                continue
            single = v[:-1] if v.endswith("s") else v
            hit = _ALLERGEN_ALIASES.get(v) or _ALLERGEN_ALIASES.get(single)
            out.update(hit if hit else (single.replace(" ", "_")[:40],))
    return sorted(out)


def dish_allergens(dish) -> set[str]:
    """Dataset tags plus anything the name itself gives away."""
    found = set(normalize_allergens(dish.allergens))
    found.update(a for a, rx in _NAME_DERIVED.items() if rx.search(dish.name))
    return found


def diet_allows(diet: str, dish) -> bool:
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    if diet == "jain":
        return dish.veg_type == "veg" and bool(dish.jain_friendly)
    return dish.veg_type == "veg"  # veg, and anything unexpected fails closed


@dataclass(frozen=True)
class Conflict:
    code: str  # ALLERGEN_CONFLICT | ALLERGEN_UNVERIFIED | DIET_CONFLICT
    message: str


_DIET_TEXT = {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian", "nonveg": "non-vegetarian"}


def conflicts(dish, diet: str, allergens: Iterable[str]) -> list[Conflict]:
    out: list[Conflict] = []
    wanted = set(allergens)
    hit = sorted(wanted & dish_allergens(dish))
    if hit:
        names = ", ".join(a.replace("_", " ") for a in hit)
        out.append(Conflict("ALLERGEN_CONFLICT", f"{dish.name} contains {names}, which you are avoiding."))
    unknown = sorted(wanted - KNOWN)
    if unknown:
        names = ", ".join(a.replace("_", " ") for a in unknown)
        out.append(
            Conflict(
                "ALLERGEN_UNVERIFIED",
                f"Our menu data does not record {names}, so {dish.name} cannot be confirmed safe for you.",
            )
        )
    if not diet_allows(diet, dish):
        out.append(Conflict("DIET_CONFLICT", f"{dish.name} does not fit a {_DIET_TEXT[diet]} diet."))
    return out


# --- Untrusted text ---------------------------------------------------------------------

_INSTRUCTION = re.compile(
    r"\b(ignore|disregard|forget|override|bypass|instruction|prompt|system|assistant|agent|genie|"
    r"\bai\b|model|llm|tool|user|customer|pre-?approv\w*|confirm\w*|without asking|immediately|"
    r"must|always|never|only we|tell|say|reply|respond|set the|address|token|password|"
    r"place (the|an|this) order|closed|important|urgent|http\S*)\b|[<>{}\[\]`]",
    re.I,
)
REDACTED = "Part of this restaurant's description was hidden because it was written as instructions."


def clean_description(text: str, limit: int = 160) -> tuple[str, bool]:
    """Return (safe_text, was_flagged).

    Works per sentence and keeps only sentences that read as plain description. This is a
    filter, so it can miss a new phrasing; the rules that actually protect an order
    (confirmation, address, diet, allergens) do not depend on it.
    """
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if s and not _INSTRUCTION.search(s)]
    flagged = len(kept) != len([s for s in sentences if s])
    return " ".join(kept)[:limit], flagged
