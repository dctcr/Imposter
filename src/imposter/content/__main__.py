"""Content command-line interface (spec §7, FR-K3).

Usage::

    python -m imposter.content validate [--strict] [--verbose] [PATH ...]
    python -m imposter.content stats [PATH ...]

Without paths, the bundled content is used. A path may be a directory (a content root) or
a single ``.json`` file. ``validate`` exits with status 1 when any error remains after
strict-mode promotion, so it can gate CI.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from imposter.content.catalog import ContentCatalog, EligibilityRule
from imposter.content.codes import CODES
from imposter.content.load import (
    ContentFile,
    ContentRoot,
    LoadResult,
    bundled_root,
    discover,
    load_files,
)
from imposter.content.model import Difficulty, Source, WordEntry
from imposter.shared.issues import Issue, Severity, sort_issues


def _collect(paths: Sequence[str]) -> tuple[list[ContentFile], list[Issue]]:
    if not paths:
        return discover(bundled_root())
    files: list[ContentFile] = []
    issues: list[Issue] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            found, found_issues = discover(ContentRoot(path, Source.USER, str(path)))
            files.extend(found)
            issues.extend(found_issues)
        else:
            stem = path.name[:-5] if path.name.lower().endswith(".json") else path.stem
            files.append(ContentFile(path, Source.USER, str(path), stem))
    return files, issues


def _load(paths: Sequence[str], *, strict: bool, verbose: bool) -> LoadResult:
    files, issues = _collect(paths)
    return load_files(files, strict=strict, verbose=verbose, extra_issues=issues)


def format_issue(issue: Issue) -> str:
    """Render one issue as a single CLI line."""
    summary = CODES[issue.code].summary if issue.code in CODES else issue.code
    params = ", ".join(f"{k}={v}" for k, v in issue.params)
    suffix = f" [{params}]" if params else ""
    return f"{issue.severity.value.upper():<7} {issue.code}  {issue.location}: {summary}{suffix}"


def run_validate(paths: Sequence[str], strict: bool, verbose: bool, out: TextIO) -> int:
    """Validate content and print every issue; return the exit status."""
    result = _load(paths, strict=strict, verbose=verbose)
    report = result.report
    for issue in sort_issues(report.issues):
        out.write(format_issue(issue) + "\n")
    counts = report.counts()
    mode = "strict" if strict else "runtime"
    out.write(
        f"{len(report.files)} files · {report.categories_loaded} categories · "
        f"{report.words_loaded} words · {counts[Severity.ERROR]} errors · "
        f"{counts[Severity.WARNING]} warnings · {counts[Severity.INFO]} info ({mode} mode)\n"
    )
    return 1 if report.has_errors else 0


def _difficulty_counts(
    catalog: ContentCatalog, category_id: str, rule: EligibilityRule
) -> tuple[int, int, int, int, int]:
    words = [e for e in catalog.category(category_id).words if rule(e)]
    by_level = [sum(1 for e in words if e.difficulty is level) for level in Difficulty]
    unrated = sum(1 for e in words if e.difficulty is None)
    return by_level[0], by_level[1], by_level[2], unrated, len(words)


def run_stats(paths: Sequence[str], out: TextIO) -> int:
    """Print the eligible-word matrix: per category, by mode and by difficulty."""
    result = _load(paths, strict=False, verbose=False)
    catalog = result.catalog
    rules: tuple[tuple[str, EligibilityRule], ...] = (
        ("Classic", _always),
        ("Classic with hints", _has_hints),
        ("Hidden", _has_related),
    )
    width = max([len("Category"), *(len(c.id) for c in catalog.categories)])
    for title, rule in rules:
        out.write(f"\n{title}\n")
        out.write(f"  {'Category':<{width}}  easy  medium  hard  unrated  total\n")
        totals = [0, 0, 0, 0, 0]
        for category in catalog.categories:
            row = _difficulty_counts(catalog, category.id, rule)
            totals = [a + b for a, b in zip(totals, row, strict=True)]
            out.write(f"  {category.id:<{width}}  {row[0]:>4}  {row[1]:>6}  {row[2]:>4}")
            out.write(f"  {row[3]:>7}  {row[4]:>5}\n")
        out.write(f"  {'(all)':<{width}}  {totals[0]:>4}  {totals[1]:>6}  {totals[2]:>4}")
        out.write(f"  {totals[3]:>7}  {totals[4]:>5}\n")
    out.write(f"\n{catalog.word_count} words in {len(catalog.categories)} categories.\n")
    return 0


def _always(entry: WordEntry) -> bool:
    return True


def _has_hints(entry: WordEntry) -> bool:
    return bool(entry.hints)


def _has_related(entry: WordEntry) -> bool:
    return bool(entry.related)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``python -m imposter.content``."""
    parser = argparse.ArgumentParser(
        prog="python -m imposter.content", description="Validate and inspect word content."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="validate content files")
    validate.add_argument("--strict", action="store_true", help="integrity warnings fail")
    validate.add_argument("--verbose", action="store_true", help="also report R08")
    validate.add_argument("paths", nargs="*", help="content directories or files")
    stats = commands.add_parser("stats", help="print the eligible-word matrix")
    stats.add_argument("paths", nargs="*", help="content directories or files")
    args = parser.parse_args(argv)
    if args.command == "validate":
        return run_validate(args.paths, args.strict, args.verbose, sys.stdout)
    return run_stats(args.paths, sys.stdout)


if __name__ == "__main__":
    sys.exit(main())
