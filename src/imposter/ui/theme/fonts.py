"""Bundled font loading (SIL OFL 1.1; license texts in ``assets/fonts/``)."""

from __future__ import annotations

import logging
from importlib import resources

from PySide6.QtGui import QFontDatabase

from imposter.ui.theme.tokens import FALLBACK_FAMILY, FONT_FAMILY

log = logging.getLogger(__name__)


def load_fonts() -> str:
    """Register the bundled fonts; return the family to use ("" for the system font)."""
    loaded = [family for family in (FONT_FAMILY, FALLBACK_FAMILY) if _register(family)]
    return loaded[0] if loaded else ""


def _register(family: str) -> bool:
    try:
        data = (resources.files("imposter.ui.assets") / "fonts" / f"{family}.ttf").read_bytes()
    except OSError:
        log.warning("bundled font %s missing", family)
        return False
    font_id = QFontDatabase.addApplicationFontFromData(data)
    if font_id < 0 or family not in QFontDatabase.applicationFontFamilies(font_id):
        log.warning("bundled font %s could not be registered", family)
        return False
    return True
