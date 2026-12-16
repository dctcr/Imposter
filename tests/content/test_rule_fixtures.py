"""Every validation code in spec §10.3 is demonstrated by a fixture that yields exactly it."""

from __future__ import annotations

from pathlib import Path

import pytest

from imposter.content.codes import CODES
from imposter.content.load import ContentRoot, load_content
from imposter.content.model import Source
from tests.conftest import RULE_FIXTURES

# Codes demonstrated in code rather than by a committed file (see test_load / test_validate):
#   F02 needs a >5 MB file, F12 needs a symlink, R05 cannot arise from files because E06
#   skips colliding entries first.
IN_CODE = {"F02", "F12", "R05"}


def _roots(directory: Path) -> list[ContentRoot]:
    if (directory / "bundled").is_dir():
        return [
            ContentRoot(directory / "bundled", Source.BUNDLED, "bundled"),
            ContentRoot(directory / "user", Source.USER, "user"),
        ]
    return [ContentRoot(directory, Source.BUNDLED, "bundled")]


FIXTURE_CODES = sorted(p.name for p in RULE_FIXTURES.iterdir() if p.is_dir())


def test_every_code_has_a_fixture_or_in_code_test() -> None:
    assert set(FIXTURE_CODES) | IN_CODE == set(CODES)


@pytest.mark.parametrize("code", FIXTURE_CODES)
def test_fixture_yields_exactly_its_code(code: str) -> None:
    result = load_content(_roots(RULE_FIXTURES / code), verbose=code == "R08")
    assert [issue.code for issue in result.report.issues] == [code]


@pytest.mark.parametrize("code", FIXTURE_CODES)
def test_strict_mode_applies_registry_severity(code: str) -> None:
    result = load_content(_roots(RULE_FIXTURES / code), strict=True, verbose=code == "R08")
    (issue,) = result.report.issues
    expected = CODES[code].strict
    if expected is not None and code != "F07":
        assert issue.severity is expected
