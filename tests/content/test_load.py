from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from imposter.content import load as load_module
from imposter.content.load import ContentRoot, bundled_root, load_content, user_packs_root
from imposter.content.model import Source
from tests.conftest import VALID_CONTENT


def _root(path: Path, source: Source = Source.BUNDLED) -> ContentRoot:
    return ContentRoot(path, source, source.value)


def _write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_valid_set_loads_without_issues() -> None:
    result = load_content([_root(VALID_CONTENT)], strict=True, verbose=True)
    assert result.report.issues == ()
    assert result.catalog.category_ids == ("fruit", "tools")
    assert result.catalog.word_count == 10
    assert result.report.categories_loaded == 2 and result.report.words_loaded == 10


def test_dropping_a_new_file_adds_a_category(tmp_path: Path) -> None:
    """AC-08: a new valid category file needs no code change."""
    root = tmp_path / "content"
    shutil.copytree(VALID_CONTENT, root)
    before = load_content([_root(root)]).catalog
    _write(
        root / "birds.json",
        {
            "schema_version": 1,
            "id": "birds",
            "name": "Birds",
            "words": [
                {"id": "birds_owl", "word": "Owl", "hints": ["Night"], "related": ["birds_hawk"]},
                {"id": "birds_hawk", "word": "Hawk", "hints": ["Talons"], "related": ["birds_owl"]},
            ],
        },
    )
    after = load_content([_root(root)]).catalog
    assert "birds" not in before.category_ids
    assert after.category_ids == ("birds", "fruit", "tools")
    assert after.entry("birds_owl").related == ("birds_hawk",)


def test_file_size_limit(tmp_path: Path) -> None:
    big = tmp_path / "big.json"
    big.write_bytes(b" " * (load_module.MAX_FILE_BYTES + 1))
    result = load_content([_root(tmp_path)])
    assert [i.code for i in result.report.issues] == ["F02"]
    assert result.catalog.is_empty


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlink support")
def test_symlink_outside_root_is_not_read(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    target = shutil.copy(VALID_CONTENT / "fruit.json", outside / "fruit.json")
    root = tmp_path / "root"
    root.mkdir()
    try:
        (root / "fruit.json").symlink_to(target)
    except OSError:
        pytest.skip("symlinks not permitted")
    result = load_content([_root(root)])
    assert [i.code for i in result.report.issues] == ["F12"]
    assert result.catalog.is_empty


def test_unreadable_encoding_and_constants(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "b.json").write_text('{"schema_version": NaN}', encoding="utf-8")
    deep = "[" * 100_000 + "]" * 100_000
    (tmp_path / "c.json").write_text(deep, encoding="utf-8")
    result = load_content([_root(tmp_path)])
    assert [(i.code, i.param("reason")) for i in result.report.issues] == [
        ("F01", "encoding"),
        ("F01", "syntax"),
        ("F01", "syntax"),
    ]


def test_utf8_bom_is_accepted(tmp_path: Path) -> None:
    text = (VALID_CONTENT / "tools.json").read_text(encoding="utf-8")
    (tmp_path / "tools.json").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    assert load_content([_root(tmp_path)]).catalog.has_category("tools")


def test_non_json_files_and_directories_are_ignored(tmp_path: Path) -> None:
    shutil.copy(VALID_CONTENT / "tools.json", tmp_path / "tools.json")
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "nested.json").mkdir()
    result = load_content([_root(tmp_path)])
    assert [f.origin for f in result.report.files] == ["bundled/tools.json"]


def test_missing_roots_load_nothing(tmp_path: Path) -> None:
    result = load_content([_root(tmp_path / "nope"), user_packs_root(tmp_path)])
    assert result.catalog.is_empty and result.report.files == ()


def test_bundled_wins_over_user_pack_with_same_id(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    packs.mkdir()
    data = json.loads((VALID_CONTENT / "fruit.json").read_text(encoding="utf-8"))
    data["name"] = "Impostor Fruit"
    _write(packs / "fruit.json", data)
    result = load_content([_root(VALID_CONTENT), user_packs_root(tmp_path)])
    assert result.catalog.category("fruit").name == "Fruit"
    user_report = next(f for f in result.report.files if f.source is Source.USER)
    assert not user_report.loaded
    assert [i.code for i in user_report.issues] == ["F06"]


def test_user_pack_is_tagged_and_loaded_after_bundled(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    packs.mkdir()
    _write(
        packs / "aaa.json",
        {
            "schema_version": 1,
            "id": "aaa",
            "name": "Aaa",
            "words": [
                {"id": "aaa_one", "word": "One", "hints": ["Single"], "related": ["aaa_two"]},
                {"id": "aaa_two", "word": "Two", "hints": ["Pair"], "related": ["aaa_one"]},
            ],
        },
    )
    result = load_content([_root(VALID_CONTENT), user_packs_root(tmp_path)])
    assert result.catalog.category_ids == ("fruit", "tools", "aaa")
    assert result.catalog.category("aaa").source is Source.USER


def test_strict_mode_promotes_integrity_warnings(tmp_path: Path) -> None:
    _write(
        tmp_path / "x.json",
        {
            "schema_version": 1,
            "id": "y",
            "name": "Y",
            "words": [
                {
                    "id": "y_one",
                    "word": "One",
                    "hints": ["Oneself"],
                    "related": ["y_two"],
                    "extra": 1,
                },
                {"id": "y_two", "word": "Two", "hints": ["Twice"], "related": ["y_one"]},
            ],
        },
    )
    relaxed = load_content([_root(tmp_path)]).report
    strict = load_content([_root(tmp_path)], strict=True).report
    assert {(i.code, i.severity.value) for i in relaxed.issues} == {
        ("F09", "warning"),
        ("E10", "warning"),
        ("H04", "warning"),
    }
    assert {(i.code, i.severity.value) for i in strict.issues} == {
        ("F09", "error"),
        ("E10", "error"),
        ("H04", "warning"),
    }
    assert strict.has_errors and not relaxed.has_errors


def test_bundled_root_points_at_package_data() -> None:
    root = bundled_root()
    assert root.source is Source.BUNDLED
    assert root.path.joinpath("animals.json").is_file()


def test_files_that_fail_to_load_name_their_category(tmp_path: Path) -> None:
    root = tmp_path / "content"
    shutil.copytree(VALID_CONTENT, root)
    (root / "broken.json").write_text("{ not json", encoding="utf-8")
    _write(root / "pack.json", {"schema_version": 1, "id": "space", "name": "Space", "words": 7})
    report = load_content([_root(root)]).report
    by_origin = {f.origin: f for f in report.files}
    assert (
        by_origin["bundled/broken.json"].stem,
        by_origin["bundled/broken.json"].declared_id,
    ) == (
        "broken",
        None,
    )
    assert (by_origin["bundled/pack.json"].stem, by_origin["bundled/pack.json"].declared_id) == (
        "pack",
        "space",
    )
    assert by_origin["bundled/fruit.json"].stem == "fruit"
    # A file that is present but broken is unavailable for now, not gone.
    assert report.unavailable_category_ids == frozenset({"broken", "pack", "space"})
