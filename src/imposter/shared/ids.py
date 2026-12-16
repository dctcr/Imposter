"""Identifier factories (spec §6.2: the ID factory is injected, never global)."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable

type IdFactory = Callable[[], str]
"""A zero-argument callable returning a new unique identifier."""

_HEX32 = re.compile(r"[0-9a-f]{32}")


def uuid4_hex() -> str:
    """Return a new random UUID4 as 32 lowercase hex characters."""
    return uuid.uuid4().hex


def is_hex_id(value: object) -> bool:
    """Return True if ``value`` is a 32-character lowercase hex string."""
    return isinstance(value, str) and _HEX32.fullmatch(value) is not None


class SequentialIds:
    """Deterministic ID factory for tests and simulations: 32-hex-digit counters."""

    def __init__(self, start: int = 1) -> None:
        self._next = start

    def __call__(self) -> str:
        """Return the next identifier."""
        value = f"{self._next:032x}"
        self._next += 1
        return value
