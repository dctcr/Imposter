"""Configuration validation matrix (spec §15.2) and content compatibility (C01–C03)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from imposter.content.catalog import ContentCatalog
from imposter.content.model import Difficulty
from imposter.core import codes
from imposter.core.config import CategorySelection, GameConfig
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes import get_mode
from imposter.core.validation import category_pools, check_setup, participants_for
from tests.core.helpers import make_players


def _codes(check) -> list[str]:  # type: ignore[no-untyped-def]
    return sorted(i.code for i in check.issues)


def test_valid_default_setup(valid_catalog: ContentCatalog) -> None:
    check = check_setup(GameConfig(), make_players(5), valid_catalog)
    assert check.can_start
    assert check.participants == 5 and check.max_imposters == 2 and check.recommended_imposters == 1
    # both fixture categories are small pools (C03 info), nothing else
    assert _codes(check) == [codes.SMALL_POOL, codes.SMALL_POOL]


@pytest.mark.parametrize(
    ("players", "k", "expected"),
    [
        (2, 1, [codes.TOO_FEW_PLAYERS]),
        (21, 1, [codes.TOO_MANY_PLAYERS]),
        (5, 3, [codes.IMPOSTER_COUNT_INVALID]),
        (5, 0, [codes.IMPOSTER_COUNT_INVALID]),
        (5, 2, [codes.ABOVE_RECOMMENDATION]),
        (8, 2, []),
        (3, 1, []),
        (20, 9, [codes.ABOVE_RECOMMENDATION]),
    ],
)
def test_player_and_imposter_matrix(
    valid_catalog: ContentCatalog, players: int, k: int, expected: list[str]
) -> None:
    check = check_setup(GameConfig(imposter_count=k), make_players(players), valid_catalog)
    found = [c for c in _codes(check) if c != codes.SMALL_POOL]
    assert found == expected
    assert check.can_start is (
        not any(
            c in (codes.TOO_FEW_PLAYERS, codes.TOO_MANY_PLAYERS, codes.IMPOSTER_COUNT_INVALID)
            for c in expected
        )
    )


def test_imposter_quick_fix_is_suggested_never_clamped(valid_catalog: ContentCatalog) -> None:
    config = GameConfig(imposter_count=4)
    check = check_setup(config, make_players(6), valid_catalog)
    issue = next(i for i in check.issues if i.code == codes.IMPOSTER_COUNT_INVALID)
    assert issue.params_dict == {"count": 4, "maximum": 2, "suggested": 2}
    assert config.imposter_count == 4


def test_hidden_with_two_imposters_warns(valid_catalog: ContentCatalog) -> None:
    check = check_setup(GameConfig(mode="hidden", imposter_count=2), make_players(8), valid_catalog)
    assert codes.HIDDEN_SHARED_WORD in _codes(check) and check.can_start


def test_no_difficulty_blocks(valid_catalog: ContentCatalog) -> None:
    check = check_setup(GameConfig(difficulties=frozenset()), make_players(4), valid_catalog)
    assert _codes(check) == [codes.NO_DIFFICULTY]


def test_category_issues(valid_catalog: ContentCatalog) -> None:
    none_enabled = GameConfig(categories=CategorySelection(use_all=False))
    assert _codes(check_setup(none_enabled, make_players(4), valid_catalog)) == [
        codes.NO_CATEGORY_ENABLED
    ]
    # hard words only: fruit has 1 (plum), tools has 1 (axe) -> small pools
    hard = GameConfig(difficulties=frozenset({Difficulty.HARD}))
    check = check_setup(hard, make_players(4), valid_catalog)
    assert _codes(check) == [codes.SMALL_POOL, codes.SMALL_POOL]
    fruit = next(p for p in check.pools if p.category_id == "fruit")
    assert fruit.eligible == 1 and fruit.unrated_excluded == 1


def test_empty_category_skipped_and_all_empty_blocks() -> None:
    from imposter.content.model import Category, WordEntry

    catalog = ContentCatalog(
        [
            Category("a", "A", (WordEntry("a_x", "a", "X1"),)),
            Category("b", "B", (WordEntry("b_y", "b", "Y1", hints=("Why",)),)),
        ]
    )
    hints_on = GameConfig().with_mode_option("classic", "hints", True)
    check = check_setup(hints_on, make_players(4), catalog)
    assert _codes(check) == [codes.CATEGORY_EMPTY, codes.SMALL_POOL]
    assert check.can_start
    only_a = replace(hints_on, categories=CategorySelection(False, ("a",)))
    check = check_setup(only_a, make_players(4), catalog)
    assert _codes(check) == [codes.CATEGORY_EMPTY, codes.NO_ELIGIBLE_WORDS]
    assert not check.can_start


def test_empty_catalog_blocks_database_rounds_but_not_custom() -> None:
    empty = ContentCatalog()
    # no content at all reads as "no eligible words", not "no category enabled"
    assert _codes(check_setup(GameConfig(), make_players(4), empty)) == [codes.NO_ELIGIBLE_WORDS]
    spec = CustomWordSpec(setter=SETTER_OUTSIDE, word="Banana")
    assert check_setup(GameConfig(), make_players(4), empty, spec).can_start


def test_unknown_mode(valid_catalog: ContentCatalog) -> None:
    check = check_setup(GameConfig(mode="nope"), make_players(4), valid_catalog)
    assert _codes(check) == [codes.UNKNOWN_MODE] and not check.can_start


def test_pools_reflect_mode_rules(valid_catalog: ContentCatalog) -> None:
    hidden = get_mode("hidden")
    assert hidden is not None
    pools = category_pools(GameConfig(mode="hidden"), valid_catalog, hidden)
    assert [(p.category_id, p.eligible, p.enabled) for p in pools] == [
        ("fruit", 6, True),
        ("tools", 4, True),
    ]


# ---------------------------------------------------------------- custom words
CLASSIC_HINTS = GameConfig().with_mode_option("classic", "hints", True)


@pytest.mark.parametrize(
    ("config", "spec", "expected"),
    [
        (GameConfig(), CustomWordSpec(None, "Banana"), [codes.SETTER_MISSING]),
        (GameConfig(), CustomWordSpec("f" * 32, "Banana"), [codes.SETTER_NOT_ACTIVE]),
        (GameConfig(), CustomWordSpec(SETTER_OUTSIDE, "  "), [codes.SECRET_MISSING]),
        (GameConfig(), CustomWordSpec(SETTER_OUTSIDE, "B" * 41), [codes.SECRET_TOO_LONG]),
        (CLASSIC_HINTS, CustomWordSpec(SETTER_OUTSIDE, "Banana"), [codes.HINT_CHOICE_MISSING]),
        (CLASSIC_HINTS, CustomWordSpec(SETTER_OUTSIDE, "Banana", no_hint=True), []),
        (CLASSIC_HINTS, CustomWordSpec(SETTER_OUTSIDE, "Banana", hint="Yellow"), []),
        (
            CLASSIC_HINTS,
            CustomWordSpec(SETTER_OUTSIDE, "Banana", hint="H" * 41),
            [codes.HINT_TOO_LONG],
        ),
        (
            CLASSIC_HINTS,
            CustomWordSpec(SETTER_OUTSIDE, "Banana", hint="Banana split"),
            [codes.HINT_CONTAINS_WORD],
        ),
        # W12 (audit G-2): a hint that shares a word stem is allowed, with a warning
        (
            CLASSIC_HINTS,
            CustomWordSpec(SETTER_OUTSIDE, "Grasshopper", hint="Grass"),
            [codes.HINT_SHARES_WORD],
        ),
        (
            CLASSIC_HINTS,
            CustomWordSpec(SETTER_OUTSIDE, "Ice cream", hint="Creamy dessert"),
            [codes.HINT_SHARES_WORD],
        ),
        (CLASSIC_HINTS, CustomWordSpec(SETTER_OUTSIDE, "Ice cream", hint="Scoop"), []),
        (CLASSIC_HINTS, CustomWordSpec(SETTER_OUTSIDE, "Grasshopper", no_hint=True), []),
        (GameConfig(), CustomWordSpec(SETTER_OUTSIDE, "Banana", hint="ignored"), []),
        (GameConfig(), CustomWordSpec(SETTER_OUTSIDE, "Grasshopper", hint="Grass"), []),
        (
            GameConfig(mode="hidden"),
            CustomWordSpec(SETTER_OUTSIDE, "Banana"),
            [codes.ALTERNATE_MISSING],
        ),
        (
            GameConfig(mode="hidden"),
            CustomWordSpec(SETTER_OUTSIDE, "Banana", alternate="A" * 41),
            [codes.ALTERNATE_TOO_LONG],
        ),
        (
            GameConfig(mode="hidden"),
            CustomWordSpec(SETTER_OUTSIDE, "Banana", alternate="BANANA!"),
            [codes.ALTERNATE_EQUALS_SECRET],
        ),
        (
            GameConfig(mode="hidden"),
            CustomWordSpec(SETTER_OUTSIDE, "Banana", alternate="Plantain"),
            [],
        ),
        (
            GameConfig(),
            CustomWordSpec(SETTER_OUTSIDE, "Banana", category_label="L" * 31),
            [codes.LABEL_TOO_LONG],
        ),
    ],
)
def test_custom_word_matrix(
    valid_catalog: ContentCatalog, config: GameConfig, spec: CustomWordSpec, expected: list[str]
) -> None:
    check = check_setup(config, make_players(4), valid_catalog, spec.cleaned())
    assert _codes(check) == sorted(expected)
    if expected == [codes.HINT_SHARES_WORD]:
        assert check.can_start  # a warning, not an error


def test_setter_sits_out_and_can_drop_below_minimum(valid_catalog: ContentCatalog) -> None:
    players = make_players(3)
    spec = CustomWordSpec(players[0].id, "Banana")
    assert [p.id for p in participants_for(players, spec)] == [players[1].id, players[2].id]
    check = check_setup(GameConfig(), players, valid_catalog, spec)
    issue = next(i for i in check.issues if i.code == codes.TOO_FEW_PLAYERS)
    assert issue.param("setter_excluded") is True and issue.param("count") == 2


def test_custom_issue_params_never_contain_text(valid_catalog: ContentCatalog) -> None:
    spec = CustomWordSpec(SETTER_OUTSIDE, "Secretword", hint="Secretword clue")
    check = check_setup(CLASSIC_HINTS, make_players(4), valid_catalog, spec)
    for issue in check.issues:
        assert "Secretword" not in repr(issue)
    assert "Secretword" not in repr(spec)
