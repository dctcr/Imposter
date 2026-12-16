"""Missing hints and related words, category selections, pool exhaustion, restarts, and
malformed content and user data (M5 scenarios)."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import pytest

from imposter.app import notices as content_codes
from imposter.app.services import AppServices
from imposter.content.load import ContentRoot
from imposter.content.model import Source
from imposter.core import codes
from imposter.core.config import CategorySelection
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.rules import HISTORY_WINDOW, POOL_RESET_CARRY_OVER
from imposter.persistence import codes as data_codes
from tests.app.helpers import open_services
from tests.scenarios.helpers import add, bundled, deal, entry, finish, write_category


def restricted(services: AppServices, *categories: str, **changes: object) -> None:
    """Select only ``categories`` and apply other configuration changes."""
    selection = CategorySelection(use_all=False, selected=tuple(categories))
    services.update_config(replace(services.config, categories=selection, **changes))  # type: ignore[arg-type]


def hints_on(services: AppServices, value: bool = True) -> None:
    services.update_config(services.config.with_mode_option("classic", "hints", value))


def error_codes(services: AppServices) -> set[str]:
    return {i.code for i in services.setup_check().errors}


@pytest.fixture
def wild(tmp_path: Path) -> Path:
    """Animals with every combination of hints and related words, plus two lopsided
    categories: one with no hints at all and one with no related words at all."""
    root = tmp_path / "content"
    write_category(
        root,
        "animals",
        "Animals",
        [
            entry("animals", "Otter", hints=["River", "Playful"], related=["Beaver"]),
            entry("animals", "Beaver", hints=["Dam"], related=["Otter", "Badger"]),
            entry("animals", "Heron"),
            entry("animals", "Badger", related=["Otter"]),
            entry("animals", "Falcon", hints=["Swoop"]),
        ],
    )
    write_category(
        root,
        "plain",
        "Plain",
        [entry("plain", w, related=[r]) for w, r in (("Table", "Chair"), ("Chair", "Table"))],
    )
    write_category(
        root,
        "lonely",
        "Lonely",
        [entry("lonely", w, hints=["Solo"]) for w in ("Island", "Lighthouse", "Comet")],
    )
    return root


def open_wild(data_dir: Path, root: Path, seed: int = 5) -> AppServices:
    services = open_services(data_dir, seed=seed, roots=[bundled(root)])
    add(services, 5)
    return services


# ------------------------------------------------------------------ missing hints / related
def test_words_without_hints_never_reach_classic_with_hints(data_dir: Path, wild: Path) -> None:
    services = open_wild(data_dir, wild)
    restricted(services, "animals")
    hints_on(services)
    pool = {p.category_id: p.eligible for p in services.config_view().pools}
    assert pool["animals"] == 3
    drawn = set()
    for _ in range(30):
        deal(services)
        result = finish(services)
        drawn.add(result.secret_word)
        assert result.hint is not None
    assert drawn == {"Otter", "Beaver", "Falcon"}
    hints_on(services, False)  # with hints off every word plays
    drawn.clear()
    for _ in range(30):
        deal(services)
        drawn.add(finish(services).secret_word)
    assert drawn == {"Otter", "Beaver", "Heron", "Badger", "Falcon"}


def test_words_without_related_words_never_reach_hidden(data_dir: Path, wild: Path) -> None:
    services = open_wild(data_dir, wild)
    restricted(services, "animals", mode="hidden")
    pairs = set()
    for _ in range(40):
        deal(services)
        result = finish(services)
        pairs.add((result.secret_word, result.alternate_word))
    related = {"Otter": {"Beaver"}, "Beaver": {"Otter", "Badger"}, "Badger": {"Otter"}}
    assert {word for word, _ in pairs} == set(related)
    assert all(alternate in related[word] for word, alternate in pairs)


def test_a_category_without_hints_is_explained_and_skipped(data_dir: Path, wild: Path) -> None:
    services = open_wild(data_dir, wild)
    restricted(services, "plain")
    hints_on(services)
    check = services.setup_check()
    assert {i.code for i in check.issues} >= {codes.CATEGORY_EMPTY, codes.NO_ELIGIBLE_WORDS}
    handoff, issues = services.start_round()
    assert handoff is None and codes.NO_ELIGIBLE_WORDS in {i.code for i in issues}
    restricted(services, "plain", "animals")  # an empty category next to a usable one
    assert services.setup_check().can_start
    for _ in range(10):
        deal(services)
        assert finish(services).category_label == "Animals"
    hints_on(services, False)
    restricted(services, "plain")
    deal(services)
    assert finish(services).category_label == "Plain"


def test_a_category_without_related_words_is_skipped_by_hidden(data_dir: Path, wild: Path) -> None:
    services = open_wild(data_dir, wild)
    restricted(services, "lonely", mode="hidden")
    assert codes.NO_ELIGIBLE_WORDS in error_codes(services)
    restricted(services, "lonely", mode="classic")
    hints_on(services)
    deal(services)
    assert finish(services).hint == "Solo"


def test_custom_words_need_no_content(data_dir: Path, wild: Path) -> None:
    services = open_wild(data_dir, wild)
    restricted(services, "lonely", mode="hidden")
    assert not services.setup_check().can_start
    spec = CustomWordSpec(SETTER_OUTSIDE, "Volcano", alternate="Geyser")
    assert services.setup_check(spec).can_start
    deal(services, spec)
    assert finish(services).alternate_word == "Geyser"


# ------------------------------------------------------------------ category selections
def test_empty_and_invalid_category_selections(data_dir: Path) -> None:
    services = open_services(data_dir, seed=2)
    add(services, 4)
    restricted(services)
    assert codes.NO_CATEGORY_ENABLED in error_codes(services)
    restricted(services, "fruit")
    everything = services.config.difficulties
    services.update_config(replace(services.config, difficulties=frozenset()))
    assert codes.NO_DIFFICULTY in error_codes(services)
    services.update_config(replace(services.config, difficulties=everything))
    assert services.setup_check().can_start
    services.shutdown()
    settings = json.loads((data_dir / "settings.json").read_text())
    settings["game"]["categories"] = {"use_all": False, "selected": ["dinosaurs", "planets"]}
    (data_dir / "settings.json").write_text(json.dumps(settings))
    again = open_services(data_dir, seed=2)
    notices = {i.code: dict(i.params) for i in again.pending_notices()}
    assert notices == {content_codes.CATEGORIES_REMOVED: {"count": 2}}
    assert again.config.categories == CategorySelection(use_all=False, selected=())
    assert codes.NO_CATEGORY_ENABLED in error_codes(again)  # explained, never guessed
    restricted(again, "tools")
    deal(again)
    assert finish(again).category_label == "Tools"


def test_use_all_follows_new_content(data_dir: Path, wild: Path) -> None:
    services = open_wild(data_dir, wild)
    assert services.config.categories.use_all
    labels = set()
    for _ in range(40):
        deal(services)
        labels.add(finish(services).category_label)
    assert labels == {"Animals", "Plain", "Lonely"}


# ------------------------------------------------------------------ pool exhaustion
def draw_sequence(services: AppServices, rounds: int) -> list[str]:
    words = []
    for _ in range(rounds):
        deal(services)
        words.append(finish(services).secret_word)
    return words


@pytest.mark.parametrize("size", [1, 2, 3, 4, 7])
def test_small_pools_cycle_forever(data_dir: Path, tmp_path: Path, size: int) -> None:
    root = tmp_path / "content"
    names = ["Anchor", "Bucket", "Candle", "Doormat", "Easel", "Funnel", "Goblet"][:size]
    write_category(root, "props", "Props", [entry("props", n) for n in names])
    services = open_services(data_dir, seed=size, roots=[bundled(root)])
    add(services, 4)
    info_codes = {i.code for i in services.setup_check().issues}
    assert codes.SMALL_POOL in info_codes
    words = draw_sequence(services, 12 * size + 5)
    assert sorted(words[:size]) == sorted(names)  # the first cycle uses every word once
    carry = min(POOL_RESET_CARRY_OVER, size - 1)
    for index, word in enumerate(words):
        assert word not in words[max(0, index - carry) : index]


def test_hidden_exhausts_secrets_and_alternates_without_dead_ends(
    data_dir: Path, tmp_path: Path
) -> None:
    root = tmp_path / "content"
    ring = ["Ruby", "Opal", "Jade"]
    write_category(
        root,
        "gems",
        "Gems",
        [entry("gems", w, related=[r for r in ring if r != w]) for w in ring],
    )
    services = open_services(data_dir, seed=9, roots=[bundled(root)])
    add(services, 4)
    services.update_config(replace(services.config, mode="hidden"))
    for _ in range(50):
        deal(services)
        result = finish(services)
        assert result.alternate_word in ring and result.alternate_word != result.secret_word


def test_pool_exhaustion_continues_across_restarts(data_dir: Path, tmp_path: Path) -> None:
    root = tmp_path / "content"
    names = ["Kettle", "Ladle", "Mortar", "Napkin", "Oven", "Pestle"]
    write_category(root, "kitchen", "Kitchen", [entry("kitchen", n) for n in names])
    words: list[str] = []
    for session in range(9):
        services = open_services(data_dir, seed=100 + session, roots=[bundled(root)])
        if not services.lobby_view().players:
            add(services, 3)
        words += draw_sequence(services, 2)  # restart in the middle of every cycle
        services.shutdown()
    assert sorted(words[:6]) == sorted(names)
    for index, word in enumerate(words):
        assert word not in words[max(0, index - 3) : index]


# ------------------------------------------------------------------ restarts
def test_everything_survives_many_restarts(data_dir: Path) -> None:
    total_rounds = 0
    draws: dict[str, list[str]] = defaultdict(list)
    expected: tuple[object, ...] | None = None
    for session in range(6):
        services = open_services(data_dir, seed=40 + session, ids_start=100 * session + 1)
        assert services.pending_notices() == []
        view = services.lobby_view()
        state = (
            [(p.id, p.name, p.active) for p in view.players],
            services.config,
            services.preferences,
        )
        if expected is not None:
            assert state == expected
        if session == 0:
            add(services, 6)
        ids = [p.id for p in services.lobby_view().players]
        services.rename_player(ids[session], f"Renamed {session}")
        services.set_active(ids[(session + 2) % 6], session % 2 == 0)
        services.update_config(
            replace(services.config, show_category=bool(session % 2), imposter_count=1)
        )
        services.update_preferences(replace(services.preferences, reduced_motion=bool(session % 2)))
        for _ in range(7):
            deal(services)
            result = finish(services)
            draws[result.category_label].append(result.secret_word)
            total_rounds += 1
        history = json.loads((data_dir / "history.json").read_text())
        assert len(history["imposter_rounds"]) == min(total_rounds, HISTORY_WINDOW)
        view = services.lobby_view()
        expected = (
            [(p.id, p.name, p.active) for p in view.players],
            services.config,
            services.preferences,
        )
        services.shutdown()
    for words in draws.values():  # word bags continue across every restart
        for index, word in enumerate(words):
            assert word not in words[max(0, index - 3) : index]


def test_resets_survive_restarts(data_dir: Path) -> None:
    services = open_services(data_dir, seed=4)
    add(services, 5)
    for _ in range(5):
        deal(services)
        finish(services)
    services.reset_imposter_history()
    services.reset_word_history()
    services.shutdown()
    history = json.loads((data_dir / "history.json").read_text())
    assert history["imposter_rounds"] == [] and history["word_bags"] == {}
    again = open_services(data_dir, seed=4)
    again.reset_all()
    again.shutdown()
    last = open_services(data_dir, seed=4)
    assert last.lobby_view().players == () and last.config == type(last.config)()


# ------------------------------------------------------------------ malformed content
def test_broken_content_files_are_skipped_and_the_rest_plays(
    data_dir: Path, tmp_path: Path, wild: Path
) -> None:
    root = tmp_path / "mixed"
    write_category(root, "animals", "Animals", [entry("animals", w) for w in ("Otter", "Heron")])
    (root / "broken.json").write_text('{"schema_version": 1, "id": "broken", "na', "utf-8")
    (root / "legacy.json").write_text('["Apple", "Pear"]', "utf-8")
    (root / "future.json").write_text(
        json.dumps({"schema_version": 99, "id": "future", "name": "Future", "words": []})
    )
    (root / "empty.json").write_text(
        json.dumps({"schema_version": 1, "id": "empty", "name": "Empty", "words": []})
    )
    write_category(root, "lamps", "Lamps", [entry("lamps", "Lantern")]).rename(root / "stray.json")
    partial = write_category(root, "partial", "Partial", [entry("partial", "Rope")])
    document = json.loads(partial.read_text())
    document["words"] += [17, {"id": "partial_knot"}, {"id": "bad id!", "word": "Knot"}]
    partial.write_text(json.dumps(document))
    pack = tmp_path / "packs"
    write_category(pack, "animals", "Animals Again", [entry("animals", "Gecko")])  # F06
    roots = [bundled(root), ContentRoot(pack, Source.USER, "packs")]
    services = open_services(data_dir, seed=8, roots=roots)
    notices = {i.code: dict(i.params) for i in services.pending_notices()}
    assert notices[content_codes.CONTENT_FILES_SKIPPED] == {"count": 5}
    assert content_codes.USER_PACK_ISSUES in notices
    overview = services.content_overview()
    assert overview.files_loaded == 3 and overview.files_skipped == 5
    found = {i.code for i in overview.issues}
    assert {"F01", "F03", "F04", "F06", "F08", "F09", "E01", "E04"} <= found
    add(services, 4)
    seen = set()
    for _ in range(25):
        deal(services)
        seen.add(finish(services).secret_word)
    # Bundled wins over the pack; a misnamed file still loads (F09 is a warning at runtime);
    # broken entries never play.
    assert seen == {"Otter", "Heron", "Rope", "Lantern"}


def test_no_usable_content_still_allows_custom_words(data_dir: Path, tmp_path: Path) -> None:
    root = tmp_path / "content"
    root.mkdir()
    (root / "broken.json").write_text("not json at all", "utf-8")
    services = open_services(data_dir, seed=8, roots=[bundled(root)])
    found = {i.code for i in services.pending_notices()}
    assert content_codes.CONTENT_MISSING in found
    ids = add(services, 4)
    assert codes.NO_ELIGIBLE_WORDS in error_codes(services)
    spec = CustomWordSpec(ids[0], "Harbor", hint="Boats")
    cards = deal(services, spec)
    assert len(cards) == 3 and finish(services).secret_word == "Harbor"
    services.shutdown()
    assert json.loads((data_dir / "history.json").read_text())["imposter_rounds"]


# ------------------------------------------------------------------ malformed user data
def test_malformed_settings_are_repaired_field_by_field(data_dir: Path) -> None:
    (data_dir / "settings.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "app": {"theme": "neon", "reduced_motion": True},
                "game": {
                    "mode": "chess",
                    "imposter_count": "two",
                    "categories": {"use_all": False, "selected": ["fruit", "dinosaurs", 7]},
                    "difficulties": ["easy", "legendary"],
                    "show_category": False,
                    "mode_options": {"classic": {"hints": "maybe"}, "hidden": []},
                    "discussion_timer": {"enabled": True, "seconds": 45},
                },
            }
        )
    )
    services = open_services(data_dir, seed=6)
    notices = services.pending_notices()
    reverted = {dict(i.params)["field"] for i in notices if i.code == data_codes.FIELD_REVERTED}
    assert reverted == {
        "app.theme",
        "game.mode",
        "game.imposter_count",
        "game.categories.selected",
        "game.difficulties",
        "game.mode_options.classic.hints",
        "game.mode_options.hidden",
        "game.discussion_timer.seconds",
    }
    assert content_codes.CATEGORIES_REMOVED in {i.code for i in notices}
    config = services.config
    assert services.preferences.reduced_motion  # valid fields are kept
    assert config.show_category is False and config.timer.enabled
    assert config.categories.selected == ("fruit",)
    assert {d.value for d in config.difficulties} == {"easy"}
    add(services, 4)
    deal(services)
    assert finish(services).category_label == "Fruit"
    services.shutdown()
    assert open_services(data_dir, seed=6).pending_notices() == []  # repaired on disk


@pytest.mark.parametrize("name", ["settings", "roster", "history"])
def test_unreadable_files_without_backups_start_fresh(data_dir: Path, name: str) -> None:
    (data_dir / f"{name}.json").write_bytes(b"\xff\xfe garbage")
    services = open_services(data_dir, seed=1)
    found = [(i.code, dict(i.params).get("file")) for i in services.pending_notices()]
    assert found == [(data_codes.FILE_RESET, name)]
    assert list((data_dir / "backups").glob(f"{name}.corrupt-*.json"))  # kept for inspection
    add(services, 3)
    deal(services)
    finish(services)
    services.shutdown()
    assert open_services(data_dir, seed=1).pending_notices() == []


def test_damaged_history_is_restored_from_its_last_good_copy(data_dir: Path) -> None:
    services = open_services(data_dir, seed=12)
    add(services, 4)
    for _ in range(3):
        deal(services)
        finish(services)
    services.shutdown()
    (data_dir / "history.json").write_text('{"schema_version": 1, "imposter_rounds": [', "utf-8")
    again = open_services(data_dir, seed=12)
    assert [i.code for i in again.pending_notices()] == [data_codes.FILE_RESTORED]
    deal(again)
    finish(again)
    again.shutdown()
    history = json.loads((data_dir / "history.json").read_text())
    assert len(history["imposter_rounds"]) == 3  # one save behind, then this round


def test_files_from_a_newer_version_are_never_overwritten(data_dir: Path) -> None:
    newer = {"schema_version": 99, "app": {"theme": "dark"}, "future": {"flying": True}}
    (data_dir / "settings.json").write_text(json.dumps(newer))
    before = (data_dir / "settings.json").read_bytes()
    services = open_services(data_dir, seed=1)
    found = [(i.code, dict(i.params).get("file")) for i in services.pending_notices()]
    assert found == [(data_codes.FILE_NEWER, "settings")]
    add(services, 3)
    services.update_config(replace(services.config, mode="hidden"))
    deal(services)
    finish(services)
    services.shutdown()
    assert (data_dir / "settings.json").read_bytes() == before
    assert (data_dir / "roster.json").is_file() and (data_dir / "history.json").is_file()


# ------------------------------------------------------------------ broken packs (D-56)
def test_a_broken_pack_keeps_its_selection_and_history_until_fixed_or_removed(
    data_dir: Path, wild: Path
) -> None:
    packs = data_dir / "packs"
    space = [entry("space", w, hints=["Sky"]) for w in ("Comet", "Nebula", "Quasar", "Pulsar")]
    write_category(packs, "space", "Space", space)
    roots = [bundled(wild), ContentRoot(packs, Source.USER, "user")]

    services = open_services(data_dir, seed=4, roots=roots)
    add(services, 4)
    restricted(services, "space")
    deal(services)
    assert finish(services).category_label == "Space"
    services.shutdown()
    history = (data_dir / "history.json").read_text()
    assert "space" in json.loads(history)["word_bags"]

    # Half-edited: the file is there but invalid. Nothing is forgotten.
    (packs / "space.json").write_text('{"schema_version": 1, "id": "space", "words": [', "utf-8")
    broken = open_services(data_dir, seed=4, roots=roots)
    notices = {i.code for i in broken.pending_notices()}
    assert content_codes.CONTENT_FILES_SKIPPED in notices
    assert content_codes.CATEGORIES_REMOVED not in notices
    assert broken.config.categories.selected == ("space",)
    assert codes.NO_CATEGORY_ENABLED in error_codes(broken)  # explained, never guessed
    broken.shutdown()
    assert (data_dir / "history.json").read_text() == history

    # Fixed again: the selection and the history are back as they were.
    write_category(packs, "space", "Space", space)
    fixed = open_services(data_dir, seed=4, roots=roots)
    assert fixed.pending_notices() == []
    assert fixed.config.categories.selected == ("space",)
    assert fixed.setup_check().can_start
    fixed.shutdown()
    assert json.loads((data_dir / "history.json").read_text())["word_bags"]["space"]

    # Removed: now it is gone, with the usual notice.
    (packs / "space.json").unlink()
    removed = open_services(data_dir, seed=4, roots=roots)
    notices = {i.code: dict(i.params) for i in removed.pending_notices()}
    assert notices == {content_codes.CATEGORIES_REMOVED: {"count": 1}}
    assert removed.config.categories.selected == ()
    removed.shutdown()
    assert "space" not in json.loads((data_dir / "history.json").read_text())["word_bags"]
