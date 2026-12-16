"""Updating the app keeps everything the players made (spec §8.3 *Updating*, §10.9).

An update replaces the app folder, so the bundled content changes while the data folder
stays. These tests open one data folder with an "old" bundle, then with a "new" one.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from imposter.app import notices as content_codes
from imposter.app.services import AppServices
from imposter.content.load import ContentRoot
from imposter.content.model import Source
from imposter.core.config import CategorySelection
from imposter.persistence.model import Theme
from tests.app.helpers import open_services
from tests.scenarios.helpers import add, bundled, deal, entry, finish, write_category


def snapshot(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def old_bundle(root: Path) -> Path:
    animals = ("Otter", "Heron", "Badger", "Falcon")
    write_category(root, "animals", "Animals", [entry("animals", w) for w in animals])
    write_category(root, "tools", "Tools", [entry("tools", w) for w in ("Hammer", "Saw")])
    return root


def new_bundle(root: Path) -> Path:
    """The next version: Tools is gone, Animals lost a word and gained two, Food is new."""
    animals = ("Otter", "Heron", "Falcon", "Gecko", "Lynx")
    write_category(root, "animals", "Animals", [entry("animals", w) for w in animals])
    write_category(root, "food", "Food", [entry("food", w) for w in ("Bread", "Soup")])
    return root


def open_with(data_dir: Path, bundle: Path, seed: int, ids_start: int = 1) -> AppServices:
    packs = ContentRoot(data_dir / "packs", Source.USER, "packs")
    return open_services(data_dir, seed=seed, roots=[bundled(bundle), packs], ids_start=ids_start)


def state(services: AppServices) -> tuple[object, ...]:
    view = services.lobby_view()
    return ([(p.id, p.name, p.active) for p in view.players], services.preferences)


def test_an_update_keeps_players_options_history_and_packs(data_dir: Path, tmp_path: Path) -> None:
    write_category(
        data_dir / "packs", "mine", "Mine", [entry("mine", w) for w in ("Kazoo", "Banjo")]
    )
    packs_before = snapshot(data_dir / "packs")

    services = open_with(data_dir, old_bundle(tmp_path / "v1"), seed=3)
    ids = add(services, 5)
    services.set_active(ids[4], False)
    selection = CategorySelection(use_all=False, selected=("animals", "tools", "mine"))
    services.update_config(replace(services.config, categories=selection, show_category=False))
    services.update_preferences(replace(services.preferences, theme=Theme.DARK))
    for _ in range(6):
        deal(services)
        finish(services)
    before = state(services)
    imposter_rounds = json.loads((data_dir / "history.json").read_text())["imposter_rounds"]
    services.shutdown()

    services = open_with(data_dir, new_bundle(tmp_path / "v2"), seed=4, ids_start=100)
    assert state(services) == before
    assert services.config.show_category is False
    # The vanished category leaves the selection, with a notice; the others stay.
    assert services.config.categories.selected == ("animals", "mine")
    notices = {i.code: dict(i.params) for i in services.pending_notices()}
    assert notices == {content_codes.CATEGORIES_REMOVED: {"count": 1}}
    # Imposter history carries over, so fairness continues where it left off.
    history = json.loads((data_dir / "history.json").read_text())
    assert history["imposter_rounds"] == imposter_rounds
    # Rounds play at once from the new bundle and the user's own pack.
    words = set()
    for _ in range(12):
        deal(services)
        words.add(finish(services).secret_word)
    assert words <= {"Otter", "Heron", "Falcon", "Gecko", "Lynx", "Kazoo", "Banjo"}
    assert {"Gecko", "Lynx"} & words or {"Kazoo", "Banjo"} & words
    services.shutdown()
    # The app never writes into the user's packs.
    assert snapshot(data_dir / "packs") == packs_before


def test_a_broken_update_cannot_wipe_stored_data(data_dir: Path, tmp_path: Path) -> None:
    """A new version whose bundled content fails to load leaves the stored data alone."""
    services = open_with(data_dir, old_bundle(tmp_path / "v1"), seed=3)
    add(services, 4)
    selection = CategorySelection(use_all=False, selected=("tools",))
    services.update_config(replace(services.config, categories=selection))
    for _ in range(3):
        deal(services)
        finish(services)
    services.shutdown()
    files_before = {n: (data_dir / f"{n}.json").read_bytes() for n in ("settings", "history")}

    empty = tmp_path / "broken-bundle"
    empty.mkdir()
    services = open_with(data_dir, empty, seed=5)
    assert {i.code for i in services.pending_notices()} == {content_codes.CONTENT_MISSING}
    assert len(services.lobby_view().players) == 4
    services.shutdown()
    for name, raw in files_before.items():
        assert (data_dir / f"{name}.json").read_bytes() == raw, name

    services = open_with(data_dir, old_bundle(tmp_path / "v1-again"), seed=6)
    assert services.config.categories.selected == ("tools",)
    assert services.pending_notices() == []
