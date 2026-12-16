from __future__ import annotations

import json
from pathlib import Path

import pytest

import convert_legacy_content as converter
from imposter.content.parse import parse_category

LEGACY = [
    {
        "id": "pets_dog",
        "word": "Dog",
        "category": "pets",
        "difficulty": "easy",
        "hints": ["Bark", "Loyal"],
        "similarWords": ["pets_cat"],
    },
    {
        "id": "pets_cat",
        "word": "Cat",
        "category": "pets",
        "difficulty": "easy",
        "hints": ["Purr", "Aloof"],
        "similarWords": ["pets_dog"],
    },
]


def test_convert_produces_valid_v1() -> None:
    document = converter.convert(
        LEGACY, category_id="pets", name="Pets", description="Furry friends", language="en"
    )
    assert list(document) == ["schema_version", "id", "name", "description", "language", "words"]
    assert list(document["words"][0]) == ["id", "word", "difficulty", "hints", "related"]
    assert document["words"][0]["related"] == ["pets_cat"]
    result = parse_category(document, origin="pets.json", stem="pets")
    assert result.category is not None
    assert [i.code for i in result.issues] == []


def test_convert_rejects_disagreeing_categories() -> None:
    bad = [dict(LEGACY[0]), dict(LEGACY[1], category="other")]
    with pytest.raises(converter.ConversionError):
        converter.convert(bad, category_id="pets", name="Pets", description=None, language="en")
    with pytest.raises(converter.ConversionError):
        converter.convert(LEGACY, category_id="dogs", name="D", description=None, language="en")
    with pytest.raises(converter.ConversionError):
        converter.convert({}, category_id="pets", name="P", description=None, language="en")


def test_cli_in_place_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "pets.json"
    path.write_text(json.dumps(LEGACY, indent=2) + "\n", encoding="utf-8")
    assert converter.main([str(path), "--name", "Pets", "--in-place"]) == 0
    first = path.read_text(encoding="utf-8")
    assert first.endswith("}\n") and '"schema_version": 1' in first
    assert converter.main([str(path), "--name", "Pets", "--in-place"]) == 0
    assert path.read_text(encoding="utf-8") == first


def test_cli_refuses_to_overwrite(tmp_path: Path) -> None:
    source = tmp_path / "pets.json"
    source.write_text(json.dumps(LEGACY), encoding="utf-8")
    target = tmp_path / "out.json"
    assert converter.main([str(source), "--name", "Pets", "--output", str(target)]) == 0
    assert converter.main([str(source), "--name", "Pets", "--output", str(target)]) == 1
