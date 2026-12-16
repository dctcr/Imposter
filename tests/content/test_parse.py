from __future__ import annotations

from typing import Any

from imposter.content.model import Difficulty, Source
from imposter.content.parse import parse_category


def _doc(words: list[Any], **extra: Any) -> dict[str, Any]:
    data: dict[str, Any] = {"schema_version": 1, "id": "cat", "name": "Cat", "words": words}
    data.update(extra)
    return data


def _codes(result: Any) -> list[str]:
    return [i.code for i in result.issues]


def test_minimal_entry_is_valid_but_has_no_hints_or_related() -> None:
    result = parse_category(_doc([{"id": "cat_axolotl", "word": "Axolotl"}]), origin="x")
    assert result.category is not None
    (entry,) = result.category.words
    assert entry.difficulty is None and entry.hints == () and entry.related == ()
    assert _codes(result) == ["H06"]


def test_envelope_defaults_and_metadata() -> None:
    result = parse_category(
        _doc([{"id": "cat_a", "word": "A1"}], description="  Some   text ", language="pt-BR"),
        origin="user/cat.json",
        stem="cat",
        source=Source.USER,
    )
    category = result.category
    assert category is not None
    assert category.description == "Some text"
    assert category.language == "pt-BR"
    assert category.source is Source.USER
    assert category.origin == "user/cat.json"


def test_long_name_is_truncated_with_warning() -> None:
    result = parse_category(_doc([{"id": "cat_a", "word": "A1"}], name="N" * 45), origin="x")
    assert result.category is not None and len(result.category.name) == 40
    issue = next(i for i in result.issues if i.code == "F07")
    assert issue.severity.value == "warning"


def test_word_is_cleaned_and_hints_filtered() -> None:
    entry_data = {
        "id": "cat_ice_cream",
        "word": "  Ice   Cream ",
        "difficulty": "easy",
        "hints": ["Cold", " cold ", "Ice cream", "Creamy", "", "Sundae", 7],
        "aliases": ["Gelato", "gelato", "ICE CREAM"],
        "related": ["cat_ice_cream", "cat_x", "cat_x"],
        "tags": ["dessert", "Bad Tag", "dessert"],
    }
    result = parse_category(_doc([entry_data]), origin="x")
    assert result.category is not None
    (entry,) = result.category.words
    assert entry.word == "Ice Cream"
    assert entry.difficulty is Difficulty.EASY
    assert entry.hints == ("Cold", "Creamy", "Sundae")
    assert entry.aliases == ("Gelato",)
    assert entry.related == ("cat_x",)
    assert entry.tags == ("dessert",)
    assert sorted(_codes(result)) == sorted(
        ["E09", "H02", "H03", "H04", "H01", "A01", "A01", "R02", "R04", "T01", "T01"]
    )


def test_hint_equal_to_alias_is_dropped() -> None:
    entry = {"id": "cat_dog", "word": "Dog", "aliases": ["Hound"], "hints": ["hound", "Bark"]}
    result = parse_category(_doc([entry]), origin="x")
    assert result.category is not None
    assert result.category.words[0].hints == ("Bark",)
    assert "H03" in _codes(result)


def test_null_optional_fields_mean_absent() -> None:
    entry = {"id": "cat_a", "word": "A1", "difficulty": None, "hints": None, "related": None}
    result = parse_category(_doc([entry]), origin="x")
    assert result.category is not None
    assert result.category.words[0].difficulty is None
    assert _codes(result) == ["H06"]


def test_punctuation_only_word_is_rejected() -> None:
    result = parse_category(
        _doc([{"id": "cat_a", "word": "!!!"}, {"id": "cat_b", "word": "B"}]), origin="x"
    )
    assert "E04" in _codes(result)
    assert result.category is not None and len(result.category.words) == 1


def test_word_length_limits() -> None:
    words = [
        {"id": "cat_long", "word": "W" * 41},
        {"id": "cat_too_long", "word": "W" * 101},
    ]
    result = parse_category(_doc(words), origin="x")
    assert result.category is not None
    assert [w.id for w in result.category.words] == ["cat_long"]
    assert "E05" in _codes(result) and "E04" in _codes(result)


def test_invalid_schema_versions() -> None:
    assert _codes(parse_category(_doc([], schema_version="1"), origin="x")) == ["F03"]
    assert _codes(parse_category(_doc([], schema_version=True), origin="x")) == ["F03"]
    assert _codes(parse_category(_doc([], schema_version=0), origin="x")) == ["F03"]
    assert parse_category([], origin="x").issues[0].param("legacy") is True


def test_invalid_language_and_long_description() -> None:
    result = parse_category(
        _doc([{"id": "cat_a", "word": "A1"}], language="english!", description="d" * 201),
        origin="x",
    )
    assert result.category is not None
    assert result.category.language == "en" and result.category.description == ""
    assert _codes(result).count("F11") == 2


def test_words_not_an_array() -> None:
    result = parse_category(_doc("nope"), origin="x")  # type: ignore[arg-type]
    assert result.category is None and _codes(result) == ["F08"]
