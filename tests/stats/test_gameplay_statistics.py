"""Statistics of whole games played through ``AppServices`` (M5).

The core suites test the selection and word-bag algorithms in isolation; these play complete
rounds (deal, reveal, results, commit, save) and measure what players would experience.
Seeds are fixed, so every run is identical.
"""

from __future__ import annotations

import itertools
import statistics
import tempfile
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from imposter.app.services import AppServices
from imposter.core.config import CategoryWeighting, Strategy
from imposter.core.round import Phase
from simulate_selection import chi2_sf
from tests.app.helpers import NAMES, add_players, open_services
from tests.stats_helpers import chi2_gof_p

pytestmark = pytest.mark.slow


@dataclass(frozen=True, slots=True)
class Outcome:
    imposters: frozenset[str]
    category: str
    word: str
    alternate: str | None


def play(services: AppServices, rounds: int) -> list[Outcome]:
    outcomes = []
    for _ in range(rounds):
        handoff, issues = services.start_round()
        assert handoff is not None, issues
        while services.phase is Phase.HANDOFF:
            services.reveal_current()
            services.conceal_current()
        result = services.show_results()
        outcomes.append(
            Outcome(
                frozenset(p.id for p in result.imposters),
                result.category_label,
                result.secret_word,
                result.alternate_word,
            )
        )
        services.leave_results()
    return outcomes


def game(tmp: Path, players: int, *, seed: int, **config: object) -> AppServices:
    services = open_services(Path(tempfile.mkdtemp(dir=tmp)), seed=seed)
    if players <= len(NAMES):
        add_players(services, players)
    else:
        for index in range(players):
            assert services.add_player(f"Player {index:02d}") == []
    services.update_config(replace(services.config, **config))  # type: ignore[arg-type]
    return services


# ---------------------------------------------------------------------------- roles
def role_metrics(outcomes: Sequence[Outcome], group: Sequence[str], k: int) -> dict[str, float]:
    share = k / len(group)
    repeats = sum(len(a.imposters & b.imposters) for a, b in itertools.pairwise(outcomes))
    repeat_ratio = repeats / (k * (len(outcomes) - 1)) / share
    counts = Counter(p for o in outcomes for p in o.imposters)
    expected = len(outcomes) * share
    chi2 = sum((counts[p] - expected) ** 2 / expected for p in group)
    spreads = []
    for start in range(0, len(outcomes) - 19, 20):
        block = Counter(p for o in outcomes[start : start + 20] for p in o.imposters)
        spreads.append(statistics.pstdev(block[p] for p in group))
    return {
        "repeat": repeat_ratio,
        "chi2_p": chi2_sf(chi2, len(group) - 1),
        "spread": statistics.fmean(spreads),
    }


@pytest.mark.parametrize(
    ("players", "k", "rounds", "repeat_limit"), [(5, 1, 3000, 0.65), (8, 2, 1500, 0.90)]
)
def test_roles_rotate_fairly_in_real_games(
    tmp_path: Path, players: int, k: int, rounds: int, repeat_limit: float
) -> None:
    balanced = game(tmp_path, players, seed=5, imposter_count=k)
    random_ = game(tmp_path, players, seed=5, imposter_count=k)
    random_.update_config(
        replace(
            random_.config, selection=replace(random_.config.selection, strategy=Strategy.RANDOM)
        )
    )
    group = [p.id for p in balanced.lobby_view().players]
    b = role_metrics(play(balanced, rounds), group, k)
    r = role_metrics(play(random_, rounds), group, k)
    assert b["repeat"] <= repeat_limit, b
    assert b["chi2_p"] > 0.001, b
    assert r["chi2_p"] > 0.001, r
    assert r["repeat"] == pytest.approx(1.0, abs=0.12), r  # Random is the chance reference
    assert b["spread"] <= 0.90 * r["spread"], (b, r)


# ---------------------------------------------------------------------------- words
def by_category(outcomes: Sequence[Outcome]) -> dict[str, list[str]]:
    sequences: dict[str, list[str]] = {}
    for outcome in outcomes:
        sequences.setdefault(outcome.category, []).append(outcome.word)
    return sequences


def pools(services: AppServices) -> dict[str, set[str]]:
    return {c.name: {w.word for w in c.words} for c in services.catalog.categories}


def test_words_follow_the_shuffle_bag_in_real_games(tmp_path: Path) -> None:
    services = game(tmp_path, 4, seed=8)
    outcomes = play(services, 600)
    expected = pools(services)
    for category, words in by_category(outcomes).items():
        pool = expected[category]
        assert sorted(words[: len(pool)]) == sorted(pool), "first cycle is a permutation"
        carry = min(3, len(pool) - 1)
        for index in range(1, len(words)):
            recent = words[max(0, index - carry) : index]
            assert words[index] not in recent, (category, index, words[index], recent)
    categories = Counter(o.category for o in outcomes)
    assert chi2_gof_p(categories, dict.fromkeys(expected, 1 / len(expected))) > 0.001


def test_equal_word_weighting_in_real_games(tmp_path: Path) -> None:
    services = game(tmp_path, 4, seed=9, weighting=CategoryWeighting.EQUAL_WORD)
    outcomes = play(services, 2000)
    every = {w for pool in pools(services).values() for w in pool}
    words = Counter(o.word for o in outcomes)
    assert chi2_gof_p(words, dict.fromkeys(every, 1 / len(every))) > 0.001
    sizes = {c: len(p) for c, p in pools(services).items()}
    total = sum(sizes.values())
    categories = Counter(o.category for o in outcomes)
    assert chi2_gof_p(categories, {c: n / total for c, n in sizes.items()}) > 0.001


def test_hidden_alternates_in_real_games(tmp_path: Path) -> None:
    services = game(tmp_path, 5, seed=10, mode="hidden")
    catalog = services.catalog
    for outcome in play(services, 500):
        (entry,) = [e for e in catalog.lookup(outcome.word) if e.word == outcome.word]
        related = {e.word for e in catalog.related_entries(entry)}
        assert outcome.alternate in related and outcome.alternate != outcome.word


def test_same_seed_same_games(tmp_path: Path) -> None:
    first = play(game(tmp_path, 5, seed=12, mode="hidden"), 150)
    second = play(game(tmp_path, 5, seed=12, mode="hidden"), 150)
    assert first == second
    third = play(game(tmp_path, 5, seed=13, mode="hidden"), 150)
    assert third != first
