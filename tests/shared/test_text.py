import pytest

from imposter.shared.text import (
    clean_display,
    has_control_characters,
    has_visible_character,
    match_key,
    name_key,
    shares_prefix_stem,
    tokens,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  Ice   Cream ", "Ice Cream"), ("a\tb\nc", "a b c"), ("", ""), ("Café", "Café")],
)
def test_clean_display_normalizes_and_collapses(raw: str, expected: str) -> None:
    assert clean_display(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Spider-Man", "spiderman"),
        ("Crème Brûlée", "cremebrulee"),
        ("X-23", "x23"),
        ("Ms. Marvel", "msmarvel"),
        ("\uff26\uff35\uff2c\uff2c width", "fullwidth"),  # fullwidth letters
        ("!!!", ""),
    ],
)
def test_match_key_examples(raw: str, expected: str) -> None:
    assert match_key(raw) == expected


def test_tokens_keep_three_or_more_characters() -> None:
    assert tokens("Kang the Conqueror") == {"kang", "the", "conqueror"}
    assert tokens("X-23 is ok") == set()
    assert tokens("Crème-Brûlée") == {"creme", "brulee"}


def test_name_key_collisions() -> None:
    assert name_key("ALEX") == name_key("alex")
    assert name_key("  Alex   Smith ") == name_key("alex smith")
    assert name_key("José") != name_key("Jose")
    assert name_key("Al-ex") != name_key("Alex")


def test_control_and_visible_characters() -> None:
    assert has_control_characters("a\x00b")
    assert has_control_characters("tab\there")
    assert not has_control_characters("Zoë 🎉")
    assert has_visible_character("🎉")
    assert not has_visible_character("​‍")
    assert not has_visible_character("́")
    assert not has_visible_character("   ")


def test_shares_prefix_stem_both_directions() -> None:
    assert shares_prefix_stem(tokens("Bedroom"), tokens("Bed"))
    assert shares_prefix_stem(tokens("Grass"), tokens("Grasshopper"))
    assert not shares_prefix_stem(tokens("Giant"), tokens("Ant"))
    assert not shares_prefix_stem(frozenset(), tokens("Bed"))
