from __future__ import annotations

import re
from pathlib import Path

import pytest

import release_notes as rn

README = """\
# Imposter

Intro paragraph.

## System requirements

| System | Download |
|---|---|
| Windows | `ImposterGame-<version>-windows-x64.zip` |
| Linux | `ImposterGame-<version>-linux-x64.tar.gz` |

## Installing a release build

Unpack it. Details in [the audit](docs/AUDIT.md#known-issues), [Qt](https://www.qt.io/)
and [below](#trademarks).

### Linux troubleshooting

```bash
# Not a heading: a shell comment inside a code block
QT_DEBUG_PLUGINS=1 ./ImposterGame/ImposterGame
```

## Requirements (running from source)

Python.

## Trademarks

Not affiliated with anyone.
"""

CHANGELOG = """\
# Changelog

## [Unreleased]

### Added

- Something new.

## [0.2.0] - 2027-01-02

### Added

- Round timer sounds.

## [0.1.0] - 2026-12-16

### Added

- Rounds.
"""


def notes(version: str = "0.2.0", repo: str | None = None) -> str:
    return rn.release_notes(README, CHANGELOG, version, repo)


def test_notes_hold_the_versions_changes_and_the_readme_sections() -> None:
    text = notes()
    assert text.startswith("Imposter Game 0.2.0, released 2027-01-02.")
    assert "## What's new in 0.2.0\n\n### Added\n\n- Round timer sounds." in text
    assert "Something new" not in text  # the unreleased changes
    assert "- Rounds." not in text  # an older release
    for title in rn.README_SECTIONS:
        assert f"## {title}\n" in text
    assert "Intro paragraph" not in text
    assert "Requirements (running from source)" not in text


def test_a_section_runs_to_the_next_heading_of_its_level() -> None:
    text = notes()
    assert "### Linux troubleshooting" in text  # a subsection stays with its section
    assert "# Not a heading: a shell comment inside a code block" in text
    assert "QT_DEBUG_PLUGINS=1 ./ImposterGame/ImposterGame" in text


def test_the_version_replaces_the_placeholder() -> None:
    text = notes()
    assert "ImposterGame-0.2.0-windows-x64.zip" in text
    assert "<version>" not in text


def test_repository_links_point_at_the_versions_tag() -> None:
    text = notes(repo="owner/name")
    assert "(https://github.com/owner/name/blob/v0.2.0/docs/AUDIT.md#known-issues)" in text
    assert "(https://www.qt.io/)" in text  # already absolute
    assert "(#trademarks)" in text  # an anchor on the same page
    assert "(docs/AUDIT.md" in notes()  # left alone without a repository


def test_a_version_missing_from_the_changelog_is_an_error() -> None:
    with pytest.raises(rn.NotesError, match=r'no "## \[0\.3\.0\] - YYYY-MM-DD" section'):
        notes("0.3.0")


def test_an_undated_heading_is_not_a_release() -> None:
    changelog = "# Changelog\n\n## [0.3.0]\n\n- Not dated yet.\n"
    with pytest.raises(rn.NotesError, match="date the release"):
        rn.release_notes(README, changelog, "0.3.0")


def test_an_empty_release_section_is_an_error() -> None:
    changelog = "## [0.3.0] - 2027-02-01\n\n## [0.2.0] - 2027-01-02\n\n- x\n"
    with pytest.raises(rn.NotesError, match="empty"):
        rn.release_notes(README, changelog, "0.3.0")


def test_a_missing_readme_section_is_an_error() -> None:
    readme = README.replace("## Trademarks", "## Legal")
    with pytest.raises(rn.NotesError, match='no "## Trademarks" section'):
        rn.release_notes(readme, CHANGELOG, "0.2.0")


def write_project(root: Path) -> None:
    (root / "README.md").write_text(README, encoding="utf-8")
    (root / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")


def test_cli_prints_the_notes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_project(tmp_path)
    assert rn.main(["0.1.0", "--repo", "owner/name"], root=tmp_path) == 0
    out = capsys.readouterr().out
    assert out.startswith("Imposter Game 0.1.0, released 2026-12-16.")
    assert out.endswith("Not affiliated with anyone.\n")


def test_cli_checks_that_every_asset_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path)
    assets = tmp_path / "release"
    assets.mkdir()
    for name in ("ImposterGame-0.2.0-windows-x64.zip", "ImposterGame-0.2.0-linux-x64.tar.gz"):
        (assets / name).write_bytes(b"archive")
    (assets / "SHA256SUMS.txt").write_text("sums\n", encoding="utf-8")
    args = ["0.2.0", "--check-assets", str(assets)]
    assert rn.main(args, root=tmp_path) == 0
    capsys.readouterr()

    (assets / "ImposterGame-0.2.0-macos-arm64.zip").write_bytes(b"archive")
    assert rn.main(args, root=tmp_path) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "don't name ImposterGame-0.2.0-macos-arm64.zip" in captured.err


def test_cli_refuses_an_empty_asset_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path)
    (tmp_path / "release").mkdir()
    assert rn.main(["0.2.0", "--check-assets", str(tmp_path / "release")], root=tmp_path) == 1
    assert "holds no release files" in capsys.readouterr().err


def test_cli_reports_a_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert rn.main(["0.1.0"], root=tmp_path) == 1
    assert "README.md" in capsys.readouterr().err


def test_the_repositorys_own_notes_name_every_release_archive() -> None:
    """The real README and changelog, for the newest release the changelog dates."""
    changelog = (rn.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    readme = (rn.ROOT / "README.md").read_text(encoding="utf-8")
    released = re.search(r"^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}$", changelog, re.M)
    assert released, "CHANGELOG.md dates no release"
    version = released.group(1)
    text = rn.release_notes(readme, changelog, version, "owner/name")
    for label in ("windows-x64.zip", "macos-arm64.zip", "macos-x64.zip", "linux-x64.tar.gz"):
        assert f"ImposterGame-{version}-{label}" in text
    assert "](docs/" not in text
