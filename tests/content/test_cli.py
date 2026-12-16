from __future__ import annotations

import io
import json
from pathlib import Path

from imposter.content.__main__ import main, run_stats, run_validate
from tests.conftest import RULE_FIXTURES, VALID_CONTENT


def test_validate_bundled_strict_succeeds() -> None:
    out = io.StringIO()
    assert run_validate([], strict=True, verbose=False, out=out) == 0
    assert "602 words" in out.getvalue() and "0 errors" in out.getvalue()


def test_validate_reports_errors_and_fails() -> None:
    out = io.StringIO()
    assert run_validate([str(RULE_FIXTURES / "F03")], strict=False, verbose=False, out=out) == 1
    assert "F03" in out.getvalue() and "convert_legacy_content" in out.getvalue()


def test_validate_single_file_strict(tmp_path: Path) -> None:
    path = tmp_path / "mismatch.json"
    data = json.loads((VALID_CONTENT / "tools.json").read_text(encoding="utf-8"))
    path.write_text(json.dumps(data), encoding="utf-8")
    out = io.StringIO()
    assert run_validate([str(path)], strict=False, verbose=False, out=out) == 0
    assert run_validate([str(path)], strict=True, verbose=False, out=io.StringIO()) == 1
    assert "F09" in out.getvalue()


def test_stats_prints_matrix() -> None:
    out = io.StringIO()
    assert run_stats([str(VALID_CONTENT)], out=out) == 0
    text = out.getvalue()
    assert "Classic with hints" in text and "Hidden" in text
    assert "fruit" in text and "10 words in 2 categories" in text


def test_main_dispatch(capsys: object) -> None:
    assert main(["validate", str(VALID_CONTENT)]) == 0
    assert main(["stats", str(VALID_CONTENT)]) == 0
