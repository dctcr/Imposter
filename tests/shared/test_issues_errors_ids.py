import pytest

from imposter.shared.errors import PhaseError, ValidationError
from imposter.shared.ids import SequentialIds, is_hex_id, uuid4_hex
from imposter.shared.issues import (
    Issue,
    Severity,
    count_by_severity,
    error,
    has_errors,
    info,
    sort_issues,
    warning,
)


def test_issue_params_are_sorted_and_queryable() -> None:
    issue = Issue.make("G03", Severity.ERROR, "lobby", maximum=2, current=3)
    assert issue.params == (("current", 3), ("maximum", 2))
    assert issue.param("maximum") == 2
    assert issue.param("missing", "x") == "x"
    assert issue.params_dict == {"current": 3, "maximum": 2}
    assert issue.is_error
    assert not issue.with_severity(Severity.WARNING).is_error


def test_issue_helpers() -> None:
    issues = [info("H06"), warning("H04", "b"), error("F01", "a"), warning("E05", "a")]
    assert has_errors(issues)
    assert not has_errors(issues[:2])
    assert count_by_severity(issues) == {Severity.ERROR: 1, Severity.WARNING: 2, Severity.INFO: 1}
    assert [i.code for i in sort_issues(issues)] == ["F01", "E05", "H04", "H06"]


def test_issues_are_hashable_values() -> None:
    assert error("F01", "a") == error("F01", "a")
    assert len({error("F01", "a"), error("F01", "a")}) == 1


def test_errors_carry_no_secret_values() -> None:
    exc = ValidationError([error("W01"), error("G03", current=3)])
    assert str(exc) == "validation failed: W01, G03"
    assert exc.issues[1].code == "G03"
    phase = PhaseError("reveal", "DISCUSSION")
    assert "reveal" in str(phase) and phase.phase == "DISCUSSION"


def test_ids() -> None:
    value = uuid4_hex()
    assert is_hex_id(value)
    assert not is_hex_id(value.upper())
    assert not is_hex_id(42)
    ids = SequentialIds()
    first, second = ids(), ids()
    assert first == "0" * 31 + "1" and second == "0" * 31 + "2"
    assert is_hex_id(first)


@pytest.mark.parametrize("bad", ["", "abc", "g" * 32, "A" * 32])
def test_is_hex_id_rejects(bad: str) -> None:
    assert not is_hex_id(bad)
