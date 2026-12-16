"""Design tokens, the generated stylesheet and the theme manager (spec §14.2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from imposter.persistence.model import Theme
from imposter.ui.theme import tokens
from imposter.ui.theme.fonts import load_fonts
from imposter.ui.theme.manager import ThemeManager
from imposter.ui.theme.stylesheet import build_stylesheet, check_icon_svg, chevron_icon_svg
from imposter.ui.theme.tokens import CONTRAST_PAIRS, PALETTES, Scheme, contrast_ratio


@pytest.mark.parametrize("scheme", list(Scheme))
@pytest.mark.parametrize(("foreground", "background", "minimum"), CONTRAST_PAIRS)
def test_every_listed_pair_meets_wcag_aa(
    scheme: Scheme, foreground: str, background: str, minimum: float
) -> None:
    palette = PALETTES[scheme].as_dict()
    ratio = contrast_ratio(palette[foreground], palette[background])
    assert ratio >= minimum, f"{scheme}: {foreground} on {background} is {ratio:.2f}"


@pytest.mark.parametrize("color", tokens.AVATAR_COLORS)
def test_avatar_initials_are_readable(color: str) -> None:
    assert contrast_ratio(tokens.AVATAR_TEXT, color) >= 4.5


def test_contrast_ratio_reference_values() -> None:
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast_ratio("#777777", "#777777") == pytest.approx(1.0)
    assert contrast_ratio("#FF000000", "#FFFFFFFF") == pytest.approx(21.0)  # alpha ignored


@pytest.mark.parametrize("scheme", list(Scheme))
def test_stylesheet_uses_only_palette_colors(scheme: Scheme) -> None:
    palette = PALETTES[scheme]
    sheet = build_stylesheet(palette, font_family="Nunito", check_icon="/x/check.svg")
    assert "{" in sheet and "}" in sheet
    assert sheet.count("{") == sheet.count("}")
    assert palette.primary in sheet and palette.bg in sheet
    assert 'image: url("/x/check.svg")' in sheet or "url(/x/check.svg)" in sheet
    known = {c.upper() for c in palette.as_dict().values()} | {
        c.upper() for c in tokens.AVATAR_COLORS
    }
    import re

    for color in re.findall(r"#[0-9A-Fa-f]{6,8}\b", sheet):
        assert color.upper() in known, f"{color} is not a token"


@pytest.mark.parametrize("scheme", list(Scheme))
def test_generated_icons_use_the_palette(scheme: Scheme) -> None:
    palette = PALETTES[scheme]
    assert palette.on_primary in check_icon_svg(palette)
    assert palette.text in chevron_icon_svg(palette)


@pytest.mark.parametrize(
    ("preference", "scheme"), [(Theme.LIGHT, Scheme.LIGHT), (Theme.DARK, Scheme.DARK)]
)
def test_manager_applies_the_chosen_scheme(
    qapp: QApplication, preference: Theme, scheme: Scheme
) -> None:
    manager = ThemeManager(qapp, preference)
    seen: list[str] = []
    manager.changed.connect(seen.append)
    manager.apply()
    assert manager.scheme is scheme
    assert seen == [scheme.value]
    assert PALETTES[scheme].bg in qapp.styleSheet()
    icons = [Path(p) for p in (manager._icons.path(),)]
    assert (icons[0] / f"check-{scheme.value}.svg").is_file()
    manager.deleteLater()


def test_manager_switches_when_the_preference_changes(qapp: QApplication) -> None:
    manager = ThemeManager(qapp, Theme.LIGHT)
    manager.apply()
    seen: list[str] = []
    manager.changed.connect(seen.append)
    manager.set_preference(Theme.DARK)
    manager.set_preference(Theme.DARK)  # no change: no re-style
    assert seen == ["dark"]
    assert PALETTES[Scheme.DARK].bg in qapp.styleSheet()
    manager.deleteLater()


def test_the_style_sheet_is_drawn_over_fusion_on_every_system(qapp: QApplication) -> None:
    """Spec §2. Windows' and macOS' own styles changed sizes under the style sheet: at the
    smallest window, the Windows lobby showed no complete player row."""
    sheet = qapp.styleSheet()
    qapp.setStyleSheet("")  # under a style sheet, style() doesn't name its base style
    try:
        qapp.setStyle("Windows")
        assert qapp.style().name() == "windows"
        manager = ThemeManager(qapp, Theme.LIGHT)
        assert qapp.style().name() == "fusion"
        manager.deleteLater()
    finally:
        qapp.setStyleSheet(sheet)


def test_bundled_font_loads(qapp: QApplication) -> None:
    assert load_fonts() == tokens.FONT_FAMILY
