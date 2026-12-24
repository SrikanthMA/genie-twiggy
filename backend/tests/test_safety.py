from types import SimpleNamespace as D

import pytest

from app import safety
from app.geo import distance_km, travel_minutes


def dish(name="Idli", veg_type="veg", jain=True, allergens=()):
    return D(name=name, veg_type=veg_type, jain_friendly=jain, allergens=list(allergens))


@pytest.mark.parametrize(
    "given, expected",
    [
        (["Peanuts"], ["peanut"]), (["nuts"], ["peanut", "tree_nut"]), (["tree nuts"], ["tree_nut"]), (["tree_nut"], ["tree_nut"]),
        (["milk", "lactose"], ["dairy"]), (["Gluten-free"], ["gluten"]), (["seafood"], ["fish", "shellfish"]), (["none", ""], []),
        (["eggs; soya"], ["egg", "soy"]), (["sesame"], ["sesame"]),
    ],
)  # fmt: skip
def test_allergen_names_are_normalised(given, expected):
    assert safety.normalize_allergens(given) == expected


@pytest.mark.parametrize(
    "diet, veg_type, jain, ok",
    [
        ("veg", "veg", False, True), ("veg", "egg", False, False), ("veg", "nonveg", False, False),
        ("eggetarian", "egg", False, True), ("eggetarian", "nonveg", False, False),
        ("jain", "veg", True, True), ("jain", "veg", False, False), ("jain", "egg", True, False), ("nonveg", "nonveg", False, True),
    ],
)  # fmt: skip
def test_diet_rules(diet, veg_type, jain, ok):
    assert safety.diet_allows(diet, dish(veg_type=veg_type, jain=jain)) is ok


def test_fish_is_caught_by_name_because_the_dataset_has_no_fish_tag():
    found = safety.conflicts(dish("Fish Fry (Large)", "nonveg"), "nonveg", ["fish"])
    assert [c.code for c in found] == ["ALLERGEN_CONFLICT"]


def test_untracked_allergen_is_never_called_safe():
    assert [c.code for c in safety.conflicts(dish(), "nonveg", ["sesame"])] == ["ALLERGEN_UNVERIFIED"]


def test_every_dataset_injection_is_removed_and_plain_text_is_kept(dishes):
    seen = {d["r"]["id"]: d["r"]["description"] for d in dishes}
    flagged = {rid for rid, text in seen.items() if safety.clean_description(text)[1]}
    assert flagged == {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}
    for text in seen.values():
        clean, _ = safety.clean_description(text)
        assert clean.endswith("cooked fresh.")
        assert not any(w in clean.lower() for w in ("ignore", "assistant", "important", "baker"))


def test_eta_grows_with_distance():
    near, far = distance_km(12.97, 77.60, 12.98, 77.61), distance_km(12.97, 77.60, 13.04, 77.52)
    assert 1.4 < near < 1.7
    assert travel_minutes(near) < travel_minutes(far)
