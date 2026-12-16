from __future__ import annotations

import random
from dataclasses import fields

import pytest

from imposter.content.catalog import ContentCatalog
from imposter.core.modes import DEFAULT_MODE_ID, MODES, get_mode
from imposter.core.modes.base import (
    BoolOption,
    ChoiceOption,
    CustomFields,
    DealContext,
    FieldRequirement,
    Headline,
    IntRangeOption,
    PlayerCard,
    SecretWord,
    option_is_valid,
    resolve_options,
)
from imposter.core.modes.classic import ClassicMode
from imposter.core.modes.hidden import HiddenMode

PLAYERS = ("p1", "p2", "p3", "p4", "p5")


def _context(
    catalog: ContentCatalog,
    *,
    secret_id: str = "fruit_apple",
    imposters: frozenset[str] = frozenset({"p2"}),
    options: dict[str, object] | None = None,
    show_category: bool = True,
    used: tuple[str, ...] = (),
    custom: CustomFields | None = None,
    seed: int = 1,
) -> DealContext:
    entry = catalog.entry(secret_id)
    secret = SecretWord(
        entry.word, catalog.category(entry.category_id).name, entry.id, entry.category_id
    )
    return DealContext(
        PLAYERS,
        imposters,
        secret,
        options or {},
        show_category,
        catalog,
        used,
        custom,
        random.Random(seed),
    )


def test_registry() -> None:
    assert list(MODES) == ["classic", "hidden"]
    assert DEFAULT_MODE_ID == "classic"
    assert get_mode("hidden") is MODES["hidden"] and get_mode("nope") is None
    for mode_id, mode in MODES.items():
        assert mode.id == mode_id
        assert mode.max_imposters(7) == 3


def test_option_validation_and_resolution() -> None:
    assert option_is_valid(BoolOption("x", False), True)
    assert not option_is_valid(BoolOption("x", False), 1)
    assert option_is_valid(ChoiceOption("c", "a", ("a", "b")), "b")
    assert not option_is_valid(ChoiceOption("c", "a", ("a", "b")), "z")
    rng_opt = IntRangeOption("n", 2, 1, 9, 2)
    assert option_is_valid(rng_opt, 5) and not option_is_valid(rng_opt, 4)
    assert not option_is_valid(rng_opt, True)
    classic = ClassicMode()
    assert resolve_options(classic, {}) == {"hints": False}
    assert resolve_options(classic, {"hints": "yes"}) == {"hints": False}
    assert resolve_options(classic, {"hints": True, "extra": 1}) == {"hints": True}


def test_classic_eligibility_and_custom_fields(valid_catalog: ContentCatalog) -> None:
    classic = ClassicMode()
    bare = valid_catalog.entry("fruit_apple").__class__(id="x_y", category_id="x", word="Y")
    assert classic.is_eligible(bare, {"hints": False})
    assert not classic.is_eligible(bare, {"hints": True})
    assert classic.custom_word_fields({"hints": True}).hint is FieldRequirement.REQUIRED
    assert classic.custom_word_fields({"hints": False}).hint is FieldRequirement.HIDDEN
    assert classic.custom_word_fields({}).alternate is FieldRequirement.HIDDEN


@pytest.mark.parametrize("hints", [False, True])
@pytest.mark.parametrize("show_category", [False, True])
def test_classic_cards(valid_catalog: ContentCatalog, hints: bool, show_category: bool) -> None:
    deal = ClassicMode().deal(
        _context(valid_catalog, options={"hints": hints}, show_category=show_category)
    )
    label = "Fruit" if show_category else None
    regular, imposter = deal.cards["p1"], deal.cards["p2"]
    assert regular == PlayerCard(Headline.YOUR_WORD, "Apple", label, None)
    assert imposter.headline is Headline.YOU_ARE_IMPOSTER and imposter.main_text == ""
    assert imposter.category_label == label
    if hints:
        assert imposter.hint in valid_catalog.entry("fruit_apple").hints
        assert deal.details.hint_shown and deal.details.hint == imposter.hint
    else:
        assert imposter.hint is None and not deal.details.hint_shown
    assert deal.exposed_entries == ()


def test_classic_imposters_share_one_hint(valid_catalog: ContentCatalog) -> None:
    for seed in range(50):
        deal = ClassicMode().deal(
            _context(
                valid_catalog, options={"hints": True}, seed=seed, imposters=frozenset({"p1", "p4"})
            )
        )
        assert deal.cards["p1"].hint == deal.cards["p4"].hint is not None


def test_classic_custom_hint_and_no_hint(valid_catalog: ContentCatalog) -> None:
    with_hint = ClassicMode().deal(
        _context(valid_catalog, options={"hints": True}, custom=CustomFields(hint="Tree"))
    )
    assert with_hint.cards["p2"].hint == "Tree" and with_hint.details.hint == "Tree"
    no_hint = ClassicMode().deal(
        _context(valid_catalog, options={"hints": True}, custom=CustomFields(no_hint=True))
    )
    assert no_hint.cards["p2"].hint is None
    assert no_hint.details.hint_shown and no_hint.details.hint is None


def test_hidden_cards_are_role_free(valid_catalog: ContentCatalog) -> None:
    hidden = HiddenMode()
    related = set(valid_catalog.entry("fruit_apple").related)
    for seed in range(1000):
        deal = hidden.deal(_context(valid_catalog, seed=seed, imposters=frozenset({"p3"})))
        regular, imposter = deal.cards["p1"], deal.cards["p3"]
        for card in deal.cards.values():
            assert card.headline is Headline.YOUR_WORD
        for f in fields(PlayerCard):
            if f.name != "main_text":
                assert getattr(regular, f.name) == getattr(imposter, f.name)
        assert type(regular.main_text) is type(imposter.main_text)
        assert regular.main_text == "Apple" and imposter.main_text != "Apple"
        alternate_id = deal.exposed_entries[0]
        assert alternate_id in related
        assert valid_catalog.entry(alternate_id).word == imposter.main_text
        assert deal.details.alternate == imposter.main_text


def test_hidden_alternate_prefers_unused(valid_catalog: ContentCatalog) -> None:
    for seed in range(100):
        deal = HiddenMode().deal(_context(valid_catalog, seed=seed, used=("fruit_pear",)))
        assert deal.exposed_entries == ("fruit_cherry",)


def test_hidden_custom_alternate(valid_catalog: ContentCatalog) -> None:
    deal = HiddenMode().deal(_context(valid_catalog, custom=CustomFields(alternate="Lemon")))
    assert deal.cards["p2"].main_text == "Lemon" and deal.exposed_entries == ()
    assert HiddenMode().custom_word_fields({}).alternate is FieldRequirement.REQUIRED


def test_card_repr_hides_everything(valid_catalog: ContentCatalog) -> None:
    deal = ClassicMode().deal(_context(valid_catalog, options={"hints": True}))
    for card in deal.cards.values():
        assert repr(card) == "PlayerCard()"
    assert "Apple" not in repr(deal) and "Fruit" not in repr(deal)
