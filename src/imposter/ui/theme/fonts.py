"""Bundled font loading (Nunito, SIL OFL 1.1; license in ``assets/fonts/OFL.txt``)."""

from __future__ import annotations

import logging
from importlib import resources

from PySide6.QtGui import QFontDatabase

from imposter.ui.theme.tokens import FONT_FAMILY

log = logging.getLogger(__name__)


def load_fonts() -> str:
    """Register the bundled font; return the family to use (a system font as fallback)."""
    try:
        data = (resources.files("imposter.ui.assets") / "fonts" / "Nunito.ttf").read_bytes()
    except OSError:
        log.warning("bundled font missing; using the system font")
        return ""
    font_id = QFontDatabase.addApplicationFontFromData(data)
    families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    if FONT_FAMILY not in families:
        log.warning("bundled font could not be registered; using the system font")
        return ""
    return FONT_FAMILY
