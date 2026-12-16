"""Text normalization used wherever names, words and hints are compared (spec §10.1).

* ``clean_display``: what is stored and shown (NFC, trimmed, single spaces).
* ``match_key``: loose identity for words, aliases and hints (letters and digits only).
* ``tokens``: word tokens of three or more characters, for leak and overlap checks.
* ``name_key``: identity for player names (case-insensitive, punctuation and accents kept).
"""

from __future__ import annotations

import re
import unicodedata

_WHITESPACE = re.compile(r"\s+")
_INVISIBLE_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zs", "Zl", "Zp"})

MIN_TOKEN_LENGTH = 3


def clean_display(text: str) -> str:
    """Return ``text`` NFC-normalized, trimmed, with internal whitespace collapsed."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", text)).strip()


def _fold(text: str) -> str:
    """NFKC, casefold, then strip diacritics (combining marks)."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    decomposed = unicodedata.normalize("NFKD", folded)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def match_key(text: str) -> str:
    """Return the loose comparison key: folded text keeping only letters and digits.

    Examples: ``"Spider-Man"`` → ``"spiderman"``, ``"Crème Brûlée"`` → ``"cremebrulee"``.
    """
    return "".join(ch for ch in _fold(text) if ch.isalnum())


def tokens(text: str) -> frozenset[str]:
    """Return the folded alphanumeric tokens of ``text`` that have at least 3 characters."""
    result: set[str] = set()
    current: list[str] = []
    for ch in _fold(text) + " ":
        if ch.isalnum():
            current.append(ch)
            continue
        if len(current) >= MIN_TOKEN_LENGTH:
            result.add("".join(current))
        current = []
    return frozenset(result)


def name_key(text: str) -> str:
    """Return the identity key for player names: NFKC, casefold, collapsed whitespace."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip()


def has_control_characters(text: str) -> bool:
    """Return True if ``text`` contains a control character (Unicode category Cc)."""
    return any(unicodedata.category(ch) == "Cc" for ch in text)


def has_visible_character(text: str) -> bool:
    """Return True if ``text`` contains at least one visible, non-mark character."""
    for ch in text:
        category = unicodedata.category(ch)
        if category in _INVISIBLE_CATEGORIES or category.startswith("M"):
            continue
        return True
    return False


def shares_prefix_stem(a: frozenset[str], b: frozenset[str]) -> bool:
    """Return True if any token in ``a`` is a prefix of a token in ``b`` or vice versa.

    Used by the hint-leak lint (H04): "Bedroom" leaks *Bed*, "Grass" leaks *Grasshopper*.
    """
    return any(x.startswith(y) or y.startswith(x) for x in a for y in b)
