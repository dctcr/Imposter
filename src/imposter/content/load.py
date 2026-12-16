"""Discover, read, parse and validate content files from content roots (spec §7, §10.3).

Roots are read in order: bundled content first, then user packs (``<data>/packs``), so a
user file can never replace a bundled category (F06). Only ``*.json`` files directly inside
a root are read, each at most 5 MB, and content is data only: it is never evaluated
(NFR-13). Nothing here raises for bad content; every problem becomes an issue.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from imposter.content.catalog import ContentCatalog
from imposter.content.codes import apply_strict
from imposter.content.model import Category, Source
from imposter.content.parse import parse_category
from imposter.content.validate import cross_validate
from imposter.shared.issues import Issue, Severity, count_by_severity, error, has_errors

MAX_FILE_BYTES = 5 * 1024 * 1024
PACKS_DIR_NAME = "packs"


@dataclass(frozen=True, slots=True)
class ContentRoot:
    """A directory searched for category files."""

    path: Traversable
    source: Source
    label: str


@dataclass(frozen=True, slots=True)
class ContentFile:
    """One discovered content file."""

    resource: Traversable
    source: Source
    origin: str
    stem: str


@dataclass(frozen=True, slots=True)
class FileReport:
    """Load outcome for one file.

    ``stem`` is the file name without ``.json`` (``None`` for an issue not tied to a
    discovered file), and ``declared_id`` the ``id`` the file's JSON declares, if it could be
    read: together they name the category a file that failed to load is meant to hold.
    """

    origin: str
    source: Source
    category_id: str | None
    category_name: str | None
    loaded: bool
    word_count: int
    issues: tuple[Issue, ...]
    stem: str | None = None
    declared_id: str | None = None


@dataclass(frozen=True, slots=True)
class ContentReport:
    """What was loaded and every issue found, per file and overall."""

    files: tuple[FileReport, ...]
    strict: bool = False

    @property
    def issues(self) -> tuple[Issue, ...]:
        """Every issue of every file."""
        return tuple(issue for report in self.files for issue in report.issues)

    @property
    def categories_loaded(self) -> int:
        """Number of categories that loaded."""
        return sum(1 for f in self.files if f.loaded)

    @property
    def words_loaded(self) -> int:
        """Number of words that loaded."""
        return sum(f.word_count for f in self.files if f.loaded)

    @property
    def skipped_files(self) -> tuple[FileReport, ...]:
        """Files that were skipped entirely."""
        return tuple(f for f in self.files if not f.loaded)

    @property
    def unavailable_category_ids(self) -> frozenset[str]:
        """Categories whose file is present but failed to load (spec §9.5 step 8).

        A pack that is broken for now (half-edited, a syntax error) is not a deleted one:
        its saved selection and word history are kept until it loads again or is removed.
        """
        ids: set[str] = set()
        for report in self.skipped_files:
            ids.update(i for i in (report.stem, report.declared_id) if i)
        return frozenset(ids)

    @property
    def has_errors(self) -> bool:
        """Whether any error was found."""
        return has_errors(self.issues)

    def counts(self) -> dict[Severity, int]:
        """Issue counts per severity."""
        return dict(count_by_severity(self.issues))


@dataclass(frozen=True, slots=True)
class LoadResult:
    """The catalog built from the loaded content, and the report."""

    catalog: ContentCatalog
    report: ContentReport


def bundled_root() -> ContentRoot:
    """The read-only content shipped inside the package (``imposter/data/categories``)."""
    return ContentRoot(
        resources.files("imposter.data").joinpath("categories"), Source.BUNDLED, "bundled"
    )


def user_packs_root(data_dir: Path) -> ContentRoot:
    """User content packs in ``<data dir>/packs`` (loaded after bundled content)."""
    return ContentRoot(data_dir / PACKS_DIR_NAME, Source.USER, "user")


def discover(root: ContentRoot) -> tuple[list[ContentFile], list[Issue]]:
    """List the ``*.json`` files directly inside a root, sorted by name.

    A missing root is not an error (there is simply nothing to load). With a filesystem
    root, a file that resolves outside the root (e.g. a symlink) is skipped (F12).
    """
    files: list[ContentFile] = []
    issues: list[Issue] = []
    try:
        if not root.path.is_dir():
            return files, issues
        children = sorted(root.path.iterdir(), key=lambda c: c.name)
    except OSError:
        return files, issues
    resolved_root = root.path.resolve() if isinstance(root.path, Path) else None
    for child in children:
        if not child.name.lower().endswith(".json") or not child.is_file():
            continue
        origin = f"{root.label}/{child.name}"
        if _escapes_root(child, resolved_root):
            issues.append(error("F12", origin))
            continue
        files.append(ContentFile(child, root.source, origin, child.name[: -len(".json")]))
    return files, issues


def _escapes_root(child: Traversable, resolved_root: Path | None) -> bool:
    """Whether a filesystem child resolves outside its root (e.g. through a symlink)."""
    if resolved_root is None or not isinstance(child, Path):
        return False
    return not child.resolve().is_relative_to(resolved_root)


def load_content(
    roots: Sequence[ContentRoot], *, strict: bool = False, verbose: bool = False
) -> LoadResult:
    """Load every content root in order and build the catalog and report."""
    files: list[ContentFile] = []
    root_issues: list[Issue] = []
    for root in roots:
        found, issues = discover(root)
        files.extend(found)
        root_issues.extend(issues)
    return load_files(files, strict=strict, verbose=verbose, extra_issues=root_issues)


def load_files(
    files: Sequence[ContentFile],
    *,
    strict: bool = False,
    verbose: bool = False,
    extra_issues: Iterable[Issue] = (),
) -> LoadResult:
    """Read, parse and validate the given files in order."""
    parsed: list[Category] = []
    file_issues: dict[str, list[Issue]] = {f.origin: [] for f in files}
    loaded_ids: dict[str, str] = {}
    declared_ids: dict[str, str] = {}
    for content_file in files:
        issues = file_issues[content_file.origin]
        data = _read_json(content_file, issues)
        if data is None:
            continue
        if isinstance(data, dict) and isinstance(data.get("id"), str) and data["id"]:
            declared_ids[content_file.origin] = data["id"]
        result = parse_category(
            data, origin=content_file.origin, stem=content_file.stem, source=content_file.source
        )
        issues.extend(result.issues)
        category = result.category
        if category is None:
            continue
        if category.id in loaded_ids:
            issues.append(error("F06", content_file.origin, other=loaded_ids[category.id]))
            continue
        loaded_ids[category.id] = content_file.origin
        parsed.append(category)

    validation = cross_validate(parsed, verbose=verbose)
    for issue in validation.issues:
        origin = (issue.location or "").split("#", 1)[0]
        file_issues.setdefault(origin, []).append(issue)
    for issue in extra_issues:
        file_issues.setdefault(issue.location or "", []).append(issue)

    by_origin = {c.origin: c for c in validation.categories}
    source_by_origin = {f.origin: f.source for f in files}
    stem_by_origin = {f.origin: f.stem for f in files}
    reports: list[FileReport] = []
    for origin, issues in file_issues.items():
        category = by_origin.get(origin)
        final_issues = apply_strict(issues) if strict else list(issues)
        reports.append(
            FileReport(
                origin=origin,
                source=source_by_origin.get(origin, Source.USER),
                category_id=category.id if category else None,
                category_name=category.name if category else None,
                loaded=category is not None,
                word_count=len(category.words) if category else 0,
                issues=tuple(final_issues),
                stem=stem_by_origin.get(origin),
                declared_id=declared_ids.get(origin),
            )
        )
    catalog = ContentCatalog(validation.categories)
    return LoadResult(catalog, ContentReport(tuple(reports), strict=strict))


def _reject_constant(name: str) -> object:
    raise ValueError(f"non-standard JSON constant {name}")


def _read_json(content_file: ContentFile, issues: list[Issue]) -> object | None:
    """Read and decode one file; return ``None`` (with an issue) if it is unusable."""
    origin = content_file.origin
    try:
        with content_file.resource.open("rb") as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        issues.append(error("F01", origin, reason="unreadable"))
        return None
    if len(raw) > MAX_FILE_BYTES:
        issues.append(error("F02", origin, limit=MAX_FILE_BYTES))
        return None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        issues.append(error("F01", origin, reason="encoding"))
        return None
    try:
        data: object = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        issues.append(error("F01", origin, reason="syntax"))
        return None
    return data
