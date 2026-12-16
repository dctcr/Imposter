"""Convert a legacy (v0) category file into the schema v1 envelope (spec §10.2).

v0 is a bare JSON array of entries that each repeat ``category`` and use ``similarWords``.
v1 states the category once in an envelope with ``schema_version``, ``id``, ``name``,
``description`` and ``language``, and renames ``similarWords`` to ``related``.

Usage::

    python tools/convert_legacy_content.py INPUT --name NAME [--description TEXT]
        [--id ID] [--language en] [--output OUT | --in-place]

Without ``--output`` or ``--in-place`` the result is printed to stdout. The tool refuses to
overwrite an existing file unless ``--in-place`` is given, prints entry counts before and
after, and is idempotent: a v1 input is left unchanged. Only the standard library is used.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ENTRY_KEY_ORDER = ("id", "word", "difficulty", "hints", "related", "aliases", "tags")
RENAMED_KEYS = {"similarWords": "related"}
DROPPED_KEYS = frozenset({"category"})


class ConversionError(Exception):
    """The input cannot be converted safely."""


def convert(
    data: object, *, category_id: str, name: str, description: str | None, language: str
) -> dict[str, Any]:
    """Return the v1 document for a decoded v0 array.

    Raises:
        ConversionError: If the input is not a v0 array or its entries disagree on the
            category.
    """
    if not isinstance(data, list):
        raise ConversionError("input is not a legacy v0 array")
    categories = {e.get("category") for e in data if isinstance(e, dict)}
    categories.discard(None)
    if len(categories) > 1:
        raise ConversionError(f"entries disagree on the category: {sorted(map(str, categories))}")
    if categories and categories != {category_id}:
        raise ConversionError(
            f"entries say category {next(iter(categories))!r}, expected {category_id!r}"
        )
    words = [_convert_entry(entry) for entry in data]
    document: dict[str, Any] = {"schema_version": 1, "id": category_id, "name": name}
    if description:
        document["description"] = description
    document["language"] = language
    document["words"] = words
    return document


def _convert_entry(entry: object) -> object:
    if not isinstance(entry, dict):
        return entry  # left for the validator to report (E01)
    renamed = {
        RENAMED_KEYS.get(str(k), str(k)): v for k, v in entry.items() if k not in DROPPED_KEYS
    }
    ordered = {k: renamed[k] for k in ENTRY_KEY_ORDER if k in renamed}
    ordered.update({k: v for k, v in renamed.items() if k not in ordered})
    return ordered


def dumps(document: object) -> str:
    """Serialize in the diff-friendly content format: 2-space indent, UTF-8, newline."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert a v0 category file to schema v1.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--name", required=True, help="display name of the category")
    parser.add_argument("--description", default=None)
    parser.add_argument("--id", dest="category_id", default=None, help="default: file stem")
    parser.add_argument("--language", default="en")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--output", type=Path, default=None)
    target.add_argument("--in-place", action="store_true")
    args = parser.parse_args(argv)

    source: Path = args.input
    data = json.loads(source.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "schema_version" in data:
        print(f"{source}: already schema v{data['schema_version']}; unchanged", file=sys.stderr)
        if not args.in_place and args.output is None:
            sys.stdout.write(source.read_text(encoding="utf-8"))
        return 0

    category_id = args.category_id or source.stem
    try:
        document = convert(
            data,
            category_id=category_id,
            name=args.name,
            description=args.description,
            language=args.language,
        )
    except ConversionError as exc:
        print(f"{source}: {exc}", file=sys.stderr)
        return 1

    before = len(data) if isinstance(data, list) else 0
    after = len(document["words"])
    text = dumps(document)
    if args.in_place:
        source.write_text(text, encoding="utf-8", newline="\n")
    elif args.output is not None:
        if args.output.exists():
            print(f"{args.output}: exists; refusing to overwrite", file=sys.stderr)
            return 1
        args.output.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    print(f"{source}: {before} entries in, {after} entries out", file=sys.stderr)
    return 0 if before == after else 1


if __name__ == "__main__":
    sys.exit(main())
