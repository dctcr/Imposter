"""AppServices: scripted sessions, restarts, secrecy, notices and data handling (§9.6, §16.3)."""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from imposter.app import notices
from imposter.app.views import DiscussionView, HandoffView
from imposter.content.load import ContentRoot, bundled_root
from imposter.content.model import Source
from imposter.core import codes as core_codes
from imposter.core.config import CategorySelection, GameConfig
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes.base import FieldRequirement, Headline
from imposter.core.round import Phase
from imposter.persistence import codes as data_codes
from imposter.persistence.jsonstore import JsonStore
from imposter.persistence.model import AppPreferences, Theme
from imposter.shared.errors import PhaseError
from tests.app.helpers import NAMES, add_players, open_services, play_round, reveal_everyone
from tests.conftest import VALID_CONTENT


def test_first_run(data_dir: Path) -> None:
    services = open_services(data_dir)
    assert services.pending_notices() == []
    lobby = services.lobby_view()
    assert lobby.players == () and not lobby.can_start
    assert [i.code for i in lobby.check.errors] == [core_codes.TOO_FEW_PLAYERS]
    add_players(services, 4)
    lobby = services.lobby_view()
    assert lobby.active_count == 4 and lobby.can_start
    assert lobby.summary.enabled_categories == lobby.summary.total_categories == 2
    assert (data_dir / "roster.json").exists() and not (data_dir / "history.json").exists()


@pytest.mark.parametrize("mode", ["classic", "hidden"])
def test_scripted_session(data_dir: Path, mode: str) -> None:
    services = open_services(data_dir, seed=3)
    add_players(services, 5)
    services.update_config(replace(services.config, mode=mode, imposter_count=2))
    for number in range(1, 9):
        cards, discussion, result = play_round(services)
        assert len(cards) == 5 and discussion.imposter_count == 2
        assert discussion.turn_order[0] == discussion.starting_player
        assert {p.id for p in discussion.turn_order} == set(cards)
        imposters = {p.id for p in result.imposters}
        for player_id, card in cards.items():
            if mode == "classic":
                is_imposter = card.headline is Headline.YOU_ARE_IMPOSTER
                assert is_imposter is (player_id in imposters)
                assert card.main_text == ("" if is_imposter else result.secret_word)
            else:
                assert card.headline is Headline.YOUR_WORD
                expected = result.alternate_word if player_id in imposters else result.secret_word
                assert card.main_text == expected
        saved = json.loads((data_dir / "history.json").read_text())
        assert len(saved["imposter_rounds"]) == number
        services.leave_results()
    assert services.phase is None


def test_restart_restores_roster_configuration_and_history(data_dir: Path) -> None:
    services = open_services(data_dir)
    ids = add_players(services, 4)
    services.rename_player(ids[0], "Zeph")
    services.set_active(ids[3], False)
    services.add_player("Ottoline")
    config = replace(
        services.config,
        imposter_count=1,
        show_category=False,
        categories=CategorySelection(False, ("fruit",)),
    ).with_mode_option("classic", "hints", True)
    services.update_config(config)
    services.update_preferences(AppPreferences(theme=Theme.DARK))
    for _ in range(3):
        play_round(services)
    services.shutdown()
    history = services._history  # the in-memory state at exit

    again = open_services(data_dir, ids_start=1000)
    assert again.pending_notices() == []
    assert [p.name for p in again.lobby_view().players] == [
        "Zeph",
        "Quillon",
        "Marisol",
        "Thaddeus",
        "Ottoline",
    ]
    assert again.lobby_view().sitting_out_count == 1
    assert again.config == config and again.preferences.theme is Theme.DARK
    assert again._history.selection.records == history.selection.records
    assert again._history.words.bags == history.words.bags


def test_lobby_and_configuration_are_locked_during_a_round(data_dir: Path) -> None:
    services = open_services(data_dir)
    ids = add_players(services, 4)
    services.start_round()
    for call in (
        lambda: services.add_player("Late"),
        lambda: services.rename_player(ids[0], "X"),
        lambda: services.remove_player(ids[0]),
        lambda: services.move_player(ids[0], 2),
        lambda: services.set_active(ids[0], False),
        lambda: services.update_config(GameConfig()),
        lambda: services.match_custom_word("apple"),
        services.reset_all,
        services.reset_word_history,
    ):
        with pytest.raises(PhaseError):
            call()
    with pytest.raises(PhaseError):
        services.start_round()  # mid-reveal
    with pytest.raises(PhaseError):
        services.show_results()


def test_results_are_unreachable_during_the_reveal(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    services.start_round()
    for call in (
        services.show_results,
        services.result_view,
        services.discussion_view,
        services.end_round,
    ):
        with pytest.raises(PhaseError):
            call()
    services.reveal_current()
    with pytest.raises(PhaseError):
        services.show_results()
    with pytest.raises(PhaseError):
        services.reveal_current()  # one card at a time


def test_blocked_start_returns_issues_and_changes_nothing(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    services.update_config(replace(services.config, imposter_count=2))
    handoff, issues = services.start_round()
    assert handoff is None
    assert [(i.code, i.param("suggested")) for i in issues if i.is_error] == [
        (core_codes.IMPOSTER_COUNT_INVALID, 1)
    ]
    assert services.phase is None and not (data_dir / "history.json").exists()


def test_play_again_from_results_and_from_discussion(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    play_round(services)
    handoff, _ = services.start_round()  # from RESULTS: already committed
    assert handoff is not None and handoff.position == 1
    reveal_everyone(services)
    services.start_round()  # from DISCUSSION: closes and commits it first
    assert len(services._history.selection) == 2
    assert services.phase is Phase.HANDOFF


def test_cancel_records_only_the_word(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    services.start_round()
    services.reveal_current()
    services.cancel_round()
    saved = json.loads((data_dir / "history.json").read_text())
    assert saved["imposter_rounds"] == []
    assert sum(len(v) for v in saved["word_bags"].values()) == 1
    assert services.phase is None


def test_recheck_flow(data_dir: Path) -> None:
    services = open_services(data_dir)
    ids = add_players(services, 4)
    services.start_round()
    cards, _ = reveal_everyone(services)
    handoff = services.begin_peek(ids[2])
    assert handoff == HandoffView(handoff.player, 3, 4, peek=True)
    assert services.current_handoff() == handoff
    assert services.reveal_peek() == cards[ids[2]]
    assert isinstance(services.end_peek(), DiscussionView)
    services.begin_peek(ids[1])
    assert isinstance(services.end_peek(), DiscussionView)  # back without revealing
    services.begin_peek(ids[0])
    services.reveal_peek()
    assert isinstance(services.auto_conceal(), DiscussionView)  # focus lost during a re-check


def test_focus_loss_returns_to_the_same_handoff(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    first, _ = services.start_round()
    services.reveal_current()
    assert services.auto_conceal() == first
    assert services.phase is Phase.HANDOFF


def test_custom_word_round(data_dir: Path) -> None:
    services = open_services(data_dir)
    ids = add_players(services, 5)
    services.update_config(services.config.with_mode_option("classic", "hints", True))
    context = services.custom_word_context()
    assert context.fields.hint is FieldRequirement.REQUIRED
    assert [p.id for p in context.setters] == ids
    [match] = services.match_custom_word("  POMME ")
    assert (match.category_name, match.word) == ("Fruit", "Apple")
    assert match.hints == ("Orchard", "Crunchy") and match.related == ("Pear", "Cherry")
    missing_hint = CustomWordSpec(ids[0], "Apple", matched_entry_id=match.entry_id)
    assert [i.code for i in services.start_round(missing_hint)[1]] == [
        core_codes.HINT_CHOICE_MISSING
    ]
    spec = replace(missing_hint, hint="Orchard")
    cards, discussion, result = play_round(services, spec)
    assert ids[0] not in cards and discussion.host is not None and discussion.host.id == ids[0]
    assert ids[0] not in {p.id for p in discussion.turn_order}
    assert result.custom and result.secret_word == "Apple" and result.hint == "Orchard"
    assert result.host is not None and result.host.id == ids[0]
    saved = json.loads((data_dir / "history.json").read_text())
    assert ids[0] not in saved["imposter_rounds"][0]["participants"]
    assert saved["word_bags"] == {"fruit": ["fruit_apple"]}  # the accepted match only


def test_custom_word_from_outside_the_group(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 3)
    spec = CustomWordSpec(SETTER_OUTSIDE, "Lighthouse", category_label="Coast")
    cards, discussion, result = play_round(services, spec)
    assert len(cards) == 3 and discussion.host is None
    assert result.category_label == "Coast"
    saved = json.loads((data_dir / "history.json").read_text())
    assert saved["word_bags"] == {}  # custom words are never persisted (FR-W7)
    assert "Lighthouse" not in (data_dir / "history.json").read_text()


def test_shutdown_commits_per_phase(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    services.start_round()
    services.shutdown()  # before discussion: canceled, word only
    saved = json.loads((data_dir / "history.json").read_text())
    assert saved["imposter_rounds"] == [] and saved["word_bags"]
    services.start_round()
    reveal_everyone(services)
    services.shutdown(AppPreferences(reduced_motion=True))
    saved = json.loads((data_dir / "history.json").read_text())
    assert len(saved["imposter_rounds"]) == 1
    settings = json.loads((data_dir / "settings.json").read_text())
    assert settings["app"]["reduced_motion"] is True


def snapshot(directory: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(directory)): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file()
    }


def test_nothing_is_written_while_a_round_is_open(data_dir: Path) -> None:
    services = open_services(data_dir)
    ids = add_players(services, 4)
    play_round(services)  # history.json and backups exist from here on
    services.leave_results()
    services.start_round()
    before = snapshot(data_dir)
    services.reveal_current()
    services.auto_conceal()
    services.update_preferences(AppPreferences(theme=Theme.LIGHT))  # deferred (S6)
    reveal_everyone(services)
    services.begin_peek(ids[1])
    services.reveal_peek()
    services.end_peek()
    assert snapshot(data_dir) == before
    services.show_results()
    after = snapshot(data_dir)
    assert after["history.json"] != before["history.json"]
    assert json.loads(after["settings.json"])["app"]["theme"] == "light"


def test_secrets_never_reach_the_logs(data_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="imposter")
    roots = [bundled_root()]
    services = open_services(data_dir, seed=7, roots=roots)
    ids = add_players(services, 6)
    secrets: set[str] = set(NAMES)
    for round_number in range(24):
        mode = "hidden" if round_number % 2 else "classic"
        config = replace(services.config, mode=mode, imposter_count=1 + round_number % 2)
        services.update_config(config.with_mode_option("classic", "hints", True))
        _, _, result = play_round(services)
        secrets.update({result.secret_word, result.category_label})
        secrets.update(filter(None, (result.alternate_word, result.hint)))
        services.leave_results()
    services.update_config(replace(services.config, mode="classic", imposter_count=1))
    spec = CustomWordSpec(ids[0], "Moonstone", hint="Glow")
    _, _, result = play_round(services, spec)
    secrets.update({"Moonstone", "Glow"})
    services.leave_results()
    services.update_config(replace(services.config, mode="hidden"))
    play_round(services, CustomWordSpec(SETTER_OUTSIDE, "Sunflower", alternate="Daisy"))
    secrets.update({"Sunflower", "Daisy"})
    services.leave_results()
    services.start_round()
    services.reveal_current()
    services.cancel_round()
    services.shutdown()
    word_ids = {e.id for c in services.catalog.categories for e in c.words}
    text = caplog.text
    assert "round" in text and "dealt" in text  # the lifecycle is logged
    leaked = sorted(s for s in secrets | word_ids if s in text)
    assert leaked == []


def test_damaged_roster_is_restored_with_a_notice(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 3)
    services.add_player("Ottoline")  # a second save creates the backup
    (data_dir / "roster.json").write_text("{ broken")
    again = open_services(data_dir, ids_start=1000)
    assert [i.code for i in again.pending_notices()] == [data_codes.FILE_RESTORED]
    assert again.pending_notices() == []
    # the backup is the last good copy before the latest save
    assert [p.name for p in again.lobby_view().players] == list(NAMES[:3])


def test_unwritable_data_directory(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(JsonStore, "probe_writable", lambda self: False)

    def fail(self: JsonStore, *args: object, **kwargs: object) -> None:
        raise data_codes_error()

    from imposter.shared.errors import PersistenceError

    def data_codes_error() -> PersistenceError:
        return PersistenceError("could not write roster.json (OSError)")

    monkeypatch.setattr(JsonStore, "write", fail)
    services = open_services(data_dir)
    add_players(services, 3)
    play_round(services)
    assert [i.code for i in services.pending_notices()] == [data_codes.DATA_DIR_READ_ONLY]
    assert services.lobby_view().active_count == 3  # keeps working from memory


def test_save_failure_notice_when_directory_is_writable(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    services = open_services(data_dir)
    from imposter.shared.errors import PersistenceError

    def fail(self: JsonStore, *args: object, **kwargs: object) -> None:
        raise PersistenceError("could not write roster.json (OSError)")

    monkeypatch.setattr(JsonStore, "write", fail)
    services.add_player("Zephyrine")
    services.add_player("Quillon")
    assert [(i.code, i.param("file")) for i in services.pending_notices()] == [
        (data_codes.SAVE_FAILED, "roster")
    ]


def test_user_packs_load_after_bundled_content(data_dir: Path) -> None:
    packs = data_dir / "packs"
    packs.mkdir()
    shutil.copy(VALID_CONTENT / "fruit.json", packs / "fruit.json")  # duplicate ID: skipped
    pack = json.loads((VALID_CONTENT / "tools.json").read_text())
    pack["id"], pack["name"] = "garage", "Garage"
    for entry in pack["words"]:
        entry["id"] = entry["id"].replace("tools_", "garage_")
        entry["related"] = [r.replace("tools_", "garage_") for r in entry.get("related", [])]
    (packs / "garage.json").write_text(json.dumps(pack))
    roots = [
        ContentRoot(VALID_CONTENT, Source.BUNDLED, "bundled"),
        ContentRoot(packs, Source.USER, "user"),
    ]
    services = open_services(data_dir, roots=roots)
    assert services.catalog.category_ids == ("fruit", "tools", "garage")
    assert services.catalog.category("garage").source is Source.USER
    codes = [i.code for i in services.pending_notices()]
    assert codes == [notices.CONTENT_FILES_SKIPPED, notices.USER_PACK_ISSUES]
    overview = services.content_overview()
    assert [(r.category_id, r.source) for r in overview.rows][-1] == ("garage", Source.USER)
    assert overview.files_skipped == 1


def test_default_roots_include_the_packs_folder(data_dir: Path) -> None:
    from imposter.app.services import default_content_roots

    roots = default_content_roots(data_dir)
    assert [r.source for r in roots] == [Source.BUNDLED, Source.USER]
    assert roots[1].path == data_dir / "packs"


def test_reconciliation_drops_unknown_categories_and_words(data_dir: Path) -> None:
    (data_dir / "settings.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "game": {"categories": {"use_all": False, "selected": ["fruit", "gone"]}},
            }
        )
    )
    (data_dir / "history.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "imposter_rounds": [],
                "word_bags": {"fruit": ["fruit_apple", "fruit_gone"], "gone": ["gone_x"]},
            }
        )
    )
    services = open_services(data_dir)
    assert [(i.code, i.param("count")) for i in services.pending_notices()] == [
        (notices.CATEGORIES_REMOVED, 1)
    ]
    assert services.config.categories.selected == ("fruit",)
    saved = json.loads((data_dir / "history.json").read_text())
    assert saved["word_bags"] == {"fruit": ["fruit_apple"]}
    settings = json.loads((data_dir / "settings.json").read_text())
    assert settings["game"]["categories"]["selected"] == ["fruit"]


def test_missing_content_still_allows_custom_words(data_dir: Path) -> None:
    (data_dir / "history.json").write_text(
        json.dumps(
            {"schema_version": 1, "imposter_rounds": [], "word_bags": {"fruit": ["fruit_apple"]}}
        )
    )
    services = open_services(data_dir, roots=[])
    assert [i.code for i in services.pending_notices()] == [notices.CONTENT_MISSING]
    add_players(services, 4)
    handoff, issues = services.start_round()
    assert handoff is None and [i.code for i in issues] == [core_codes.NO_ELIGIBLE_WORDS]
    cards, _, result = play_round(services, CustomWordSpec(SETTER_OUTSIDE, "Kite"))
    assert len(cards) == 4 and result.secret_word == "Kite"
    # the stored word history was not wiped by the missing content
    assert json.loads((data_dir / "history.json").read_text())["word_bags"] == {
        "fruit": ["fruit_apple"]
    }


def test_resets(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    play_round(services)
    services.reset_imposter_history()  # allowed while results are shown
    assert json.loads((data_dir / "history.json").read_text())["imposter_rounds"] == []
    services.leave_results()
    services.reset_word_history()
    assert json.loads((data_dir / "history.json").read_text())["word_bags"] == {}
    services.update_config(replace(services.config, show_category=False))
    services.reset_players()
    assert services.lobby_view().players == ()
    assert services.config.show_category is False
    services.reset_all()
    assert services.config == GameConfig()
    assert json.loads((data_dir / "settings.json").read_text())["game"]["show_category"] is True


def test_undo_remove_and_move(data_dir: Path) -> None:
    services = open_services(data_dir)
    ids = add_players(services, 4)
    token, issues = services.remove_player(ids[1])
    assert token is not None and issues == []
    assert services.undo_remove(token) == []
    assert [p.id for p in services.lobby_view().players] == ids
    assert services.move_player(ids[0], 3) == []
    assert [p.id for p in services.lobby_view().players] == [*ids[1:], ids[0]]
    assert services.player(ids[0]) is not None and services.player("nope") is None


def test_config_view(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 5)
    view = services.config_view()
    assert [m.id for m in view.modes] == ["classic", "hidden"]
    assert (view.participants, view.max_imposters, view.recommended_imposters) == (5, 2, 1)
    assert view.total_eligible == 10
    issues = services.update_config(replace(services.config, mode="hidden"))
    assert all(i.severity.value != "error" for i in issues)


def test_abort_round_for_error_recovery(data_dir: Path) -> None:
    services = open_services(data_dir)
    add_players(services, 4)
    services.start_round()
    services.reveal_current()
    services.abort_round()  # before discussion: canceled
    assert services.phase is None and len(services._history.selection) == 0
    services.start_round()
    reveal_everyone(services)
    ids = [p.id for p in services.lobby_view().players]
    services.begin_peek(ids[0])
    services.reveal_peek()
    services.abort_round()  # from discussion on: closed and committed
    assert services.phase is None and len(services._history.selection) == 1
    services.abort_round()  # no round: no-op
