"""Applies the light or dark theme and follows the system color scheme (spec §14.2)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTemporaryDir, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from imposter.persistence.model import Theme
from imposter.ui.theme.stylesheet import (
    build_stylesheet,
    check_icon_svg,
    chevron_icon_svg,
    glyph_svgs,
)
from imposter.ui.theme.tokens import PALETTES, Palette, Scheme

BASE_STYLE = "Fusion"


class ThemeManager(QObject):
    """Owns the current scheme; re-styles the app when the preference or system changes."""

    changed = Signal(str)

    def __init__(self, app: QApplication, preference: Theme, font_family: str = "") -> None:
        super().__init__(app)
        self._app = app
        # The style sheet is drawn over Fusion on every system (spec §2). A native style
        # (Windows 11, macOS) would add its own sizes and margins, which no one reviewed.
        # Set it even if it looks set: under a style sheet, style() names no base style.
        app.setStyle(BASE_STYLE)
        self._preference = preference
        self._font_family = font_family
        self._scheme: Scheme | None = None
        self._icons = QTemporaryDir()  # generated, palette-colored icons for the stylesheet
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(self._system_scheme_changed)

    @property
    def scheme(self) -> Scheme:
        """The scheme in effect."""
        return self._scheme or self._resolve()

    @property
    def palette(self) -> Palette:
        """The palette in effect."""
        return PALETTES[self.scheme]

    def set_preference(self, preference: Theme) -> None:
        """System, light or dark."""
        self._preference = preference
        self._refresh()

    def apply(self) -> None:
        """Apply the current scheme to the whole application."""
        self._scheme = self._resolve()
        palette = PALETTES[self._scheme]
        scheme = self._scheme.value
        self._app.setStyleSheet(
            build_stylesheet(
                palette,
                font_family=self._font_family or self._app.font().family(),
                check_icon=self._write_icon(f"check-{scheme}.svg", check_icon_svg(palette)),
                chevron_icon=self._write_icon(f"chevron-{scheme}.svg", chevron_icon_svg(palette)),
                glyphs={
                    name: path
                    for name, svg in glyph_svgs(palette).items()
                    if (path := self._write_icon(f"{name}-{scheme}.svg", svg))
                },
            )
        )
        self._app.setPalette(_qt_palette(palette))
        self.changed.emit(self._scheme.value)

    def _write_icon(self, name: str, svg: str) -> str | None:
        """Write an icon next to the others; ``None`` if it can't be written."""
        if not self._icons.isValid():
            return None
        path = Path(self._icons.path()) / name
        try:
            path.write_text(svg, encoding="utf-8")
        except OSError:
            return None
        return path.as_posix()

    def _system_scheme_changed(self, _scheme: object = None) -> None:
        self._refresh()

    def _refresh(self) -> None:
        if self._resolve() != self._scheme:
            self.apply()

    def _resolve(self) -> Scheme:
        if self._preference is Theme.LIGHT:
            return Scheme.LIGHT
        if self._preference is Theme.DARK:
            return Scheme.DARK
        system = QGuiApplication.styleHints().colorScheme()
        return Scheme.DARK if system == Qt.ColorScheme.Dark else Scheme.LIGHT


def _qt_palette(p: Palette) -> QPalette:
    """A matching QPalette for the parts of Qt that ignore the stylesheet."""
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.bg,
        QPalette.ColorRole.WindowText: p.text,
        QPalette.ColorRole.Base: p.surface,
        QPalette.ColorRole.AlternateBase: p.surface_alt,
        QPalette.ColorRole.Text: p.text,
        QPalette.ColorRole.Button: p.surface,
        QPalette.ColorRole.ButtonText: p.text,
        QPalette.ColorRole.Highlight: p.primary,
        QPalette.ColorRole.HighlightedText: p.on_primary,
        QPalette.ColorRole.PlaceholderText: p.text_muted,
        QPalette.ColorRole.ToolTipBase: p.surface,
        QPalette.ColorRole.ToolTipText: p.text,
        QPalette.ColorRole.Link: p.primary,
        QPalette.ColorRole.Mid: p.hairline,  # unfilled part of the timer ring
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    return palette
