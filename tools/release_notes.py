"""Write a version's release notes from the README and the changelog (spec §8.3).

The notes are the README's "System requirements", "Installing a release build" and
"Trademarks" sections and the version's CHANGELOG section. Nothing in them is written by
hand: to change the notes, edit the README or the changelog.

    python tools/release_notes.py 0.1.0 --repo owner/name --check-assets release > notes.md

``<version>`` in the README becomes the version. With ``--repo``, links to files in the
repository point at the version's tag on GitHub, since a release page has no folder to
resolve them in. ``--check-assets`` fails unless the notes name every file in the folder
(the archives a release ships), so the README's download table can't fall behind.

Exit code 0 with the notes on standard output, 1 if something they need is missing (for
example, a changelog with no "## [0.1.0] - YYYY-MM-DD" heading yet). The standard
library only, so it runs before anything is installed.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README_SECTIONS = ("System requirements", "Installing a release build", "Trademarks")
PLACEHOLDER = "<version>"
CHECKSUMS = "SHA256SUMS.txt"

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
RELEASE = re.compile(r"^\[(?P<version>[^\]]+)\] - (?P<date>\d{4}-\d{2}-\d{2})$")
# A markdown link or image target that is a path in the repository: not a URL, an anchor
# on the same page or an e-mail address.
RELATIVE_LINK = re.compile(r"(\]\()(?![a-zA-Z][a-zA-Z0-9+.-]*:|#|/)([^)\s]+)(\))")


class NotesError(Exception):
    """Something the notes need is missing."""


def headings(lines: Sequence[str]) -> Iterator[tuple[int, int, str]]:
    """Each heading outside code blocks: its line index, level and title."""
    fence: str | None = None
    for index, line in enumerate(lines):
        marker = FENCE.match(line)
        if marker:
            if fence is None:
                fence = marker.group(1)
            elif marker.group(1) == fence:
                fence = None
            continue
        if fence is None and (match := HEADING.match(line)):
            yield index, len(match.group(1)), match.group(2)


def section(text: str, wanted: Callable[[int, str], bool]) -> tuple[str, str] | None:
    """The first heading ``wanted(level, title)`` accepts: its title and the text under it.

    The text runs to the next heading of the same or a higher level (fewer ``#``).
    """
    lines = text.splitlines()
    start: tuple[int, int, str] | None = None
    for index, level, title in headings(lines):
        if start is None:
            if wanted(level, title):
                start = (index, level, title)
        elif level <= start[1]:
            return start[2], "\n".join(lines[start[0] + 1 : index]).strip()
    if start is None:
        return None
    return start[2], "\n".join(lines[start[0] + 1 :]).strip()


def changelog_entry(changelog: str, version: str) -> tuple[str, str]:
    """The release date and the changes listed under ``## [version] - YYYY-MM-DD``."""
    dates: dict[int, str] = {}

    def wanted(level: int, title: str) -> bool:
        match = RELEASE.match(title)
        if level == 2 and match and match.group("version") == version:
            dates[0] = match.group("date")
            return True
        return False

    found = section(changelog, wanted)
    if found is None:
        raise NotesError(
            f'CHANGELOG.md has no "## [{version}] - YYYY-MM-DD" section: '
            "date the release in the changelog first"
        )
    if not found[1]:
        raise NotesError(f"the CHANGELOG.md section for {version} is empty")
    return dates[0], found[1]


def readme_section(readme: str, title: str) -> str:
    """The text under the README's ``## title`` heading."""
    found = section(readme, lambda level, heading: level == 2 and heading == title)
    if found is None or not found[1]:
        raise NotesError(f'README.md has no "## {title}" section')
    return found[1]


def absolute_links(text: str, repo: str, version: str) -> str:
    """Point links to files in the repository at the version's tag on GitHub."""
    base = f"https://github.com/{repo}/blob/v{version}/"
    return RELATIVE_LINK.sub(lambda m: f"{m.group(1)}{base}{m.group(2)}{m.group(3)}", text)


def release_notes(readme: str, changelog: str, version: str, repo: str | None = None) -> str:
    """The release notes for ``version``, in markdown."""
    date, changes = changelog_entry(changelog, version)
    parts = {title: readme_section(readme, title) for title in README_SECTIONS}
    blocks = [
        f"Imposter Game {version}, released {date}. The archives below need no Python: "
        "download the one for your system and unpack it anywhere.",
        "## System requirements\n\n" + parts["System requirements"],
        "## Installing a release build\n\n" + parts["Installing a release build"],
        f"## What's new in {version}\n\n" + changes,
        "## Trademarks\n\n" + parts["Trademarks"],
    ]
    notes = "\n\n".join(blocks).replace(PLACEHOLDER, version)
    if repo:
        notes = absolute_links(notes, repo, version)
    return notes + "\n"


def unnamed_assets(notes: str, folder: Path) -> list[str]:
    """The files in ``folder`` (except the checksum list) that the notes never name."""
    names = sorted(p.name for p in folder.iterdir() if p.is_file() and p.name != CHECKSUMS)
    if not names:
        raise NotesError(f"{folder} holds no release files")
    return [name for name in names if name not in notes]


def main(argv: Sequence[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("version", help="the version to write the notes for, e.g. 0.1.0")
    parser.add_argument("--repo", help="OWNER/NAME on GitHub, to make file links absolute")
    parser.add_argument(
        "--check-assets", type=Path, metavar="FOLDER", help="fail unless every file is named"
    )
    args = parser.parse_args(argv)
    try:
        notes = release_notes(
            (root / "README.md").read_text(encoding="utf-8"),
            (root / "CHANGELOG.md").read_text(encoding="utf-8"),
            args.version,
            args.repo,
        )
        if args.check_assets is not None:
            missing = unnamed_assets(notes, args.check_assets)
            if missing:
                raise NotesError(
                    "the README's system requirements don't name " + ", ".join(missing)
                )
    except (NotesError, OSError) as exc:
        print(f"release_notes: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
