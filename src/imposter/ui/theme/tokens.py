"""Design tokens: the single source of colors, spacing, radii and type (spec §14.2).

Screens never hard-code colors; the stylesheet is generated from these values. The
contrast of every foreground/background pair in :data:`CONTRAST_PAIRS` is unit-tested
against WCAG 2.1 AA.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from enum import StrEnum


class Scheme(StrEnum):
    """A concrete color scheme."""

    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True, slots=True)
class Palette:
    """Color roles of one scheme (hex strings)."""

    bg: str
    surface: str
    surface_alt: str
    border: str
    """Outline of a control (3:1)."""
    hairline: str
    """Decorative divider and panel edge; never the only sign of a control."""
    text: str
    text_muted: str
    primary: str
    primary_hover: str
    on_primary: str
    accent: str
    success: str
    warning: str
    danger: str
    on_danger: str
    focus: str
    overlay: str
    """Translucent scrim behind the pause overlay (#AARRGGBB)."""
    stage: str
    """Ground of the private moments: the table can tell that only one person should look."""
    stage_deep: str
    on_stage: str
    stage_muted: str
    spot: str
    """The one action on the stage."""
    spot_hover: str
    on_spot: str
    finale: str
    """Ground of the results."""

    def as_dict(self) -> dict[str, str]:
        """Role name → color."""
        return {f.name: getattr(self, f.name) for f in fields(self)}


LIGHT = Palette(
    bg="#F2F5F2",
    surface="#FFFFFF",
    surface_alt="#E1E9E4",
    border="#6E7F77",
    hairline="#CDD8D1",
    text="#10231C",
    text_muted="#475A51",
    primary="#0B5D4A",
    primary_hover="#084637",
    on_primary="#FFFFFF",
    accent="#B02E63",
    success="#166534",
    warning="#8A3F0C",
    danger="#B3191F",
    on_danger="#FFFFFF",
    focus="#B02E63",
    overlay="#B310231C",
    stage="#0B5D4A",
    stage_deep="#084637",
    on_stage="#FFFFFF",
    stage_muted="#C3E2D6",
    spot="#FFB8CB",
    spot_hover="#FFD0DC",
    on_spot="#10231C",
    finale="#FFB8CB",
)

DARK = Palette(
    bg="#101815",
    surface="#19241F",
    surface_alt="#26342E",
    border="#75897F",
    hairline="#2E3E37",
    text="#EDF4F0",
    text_muted="#AEBFB7",
    primary="#FFB8CB",
    primary_hover="#FFD0DC",
    on_primary="#10231C",
    accent="#FF9DB8",
    success="#5FD3A0",
    warning="#F5B968",
    danger="#FF8F8F",
    on_danger="#2A0708",
    focus="#7FE0BE",
    overlay="#CC050807",
    stage="#0A4A3B",
    stage_deep="#07382D",
    on_stage="#FFFFFF",
    stage_muted="#B4D6C9",
    spot="#FFB8CB",
    spot_hover="#FFD0DC",
    on_spot="#10231C",
    finale="#6B1F3F",
)

PALETTES = {Scheme.LIGHT: LIGHT, Scheme.DARK: DARK}

AVATAR_COLORS: tuple[str, ...] = (
    "#B91C1C",
    "#C2410C",
    "#A16207",
    "#4D7C0F",
    "#15803D",
    "#0F766E",
    "#0E7490",
    "#1D4ED8",
    "#4338CA",
    "#7E22CE",
    "#A21CAF",
    "#BE185D",
)
"""12 avatar colors (spec §14.2); white initials meet 4.5:1 on each, in both themes."""

AVATAR_TEXT = "#FFFFFF"

# (foreground, background, minimum ratio): body text 4.5, large text and UI components 3.0
CONTRAST_PAIRS: tuple[tuple[str, str, float], ...] = (
    ("text", "bg", 4.5),
    ("text", "surface", 4.5),
    ("text", "surface_alt", 4.5),
    ("text_muted", "bg", 4.5),
    ("text_muted", "surface", 4.5),
    ("text_muted", "surface_alt", 4.5),
    ("on_primary", "primary", 4.5),
    ("on_primary", "primary_hover", 4.5),
    ("on_danger", "danger", 4.5),
    ("primary", "bg", 4.5),
    ("primary", "surface", 4.5),
    ("danger", "surface", 4.5),
    ("danger", "bg", 4.5),
    ("warning", "surface", 4.5),
    ("success", "surface", 4.5),
    ("accent", "bg", 3.0),
    ("accent", "surface", 3.0),
    ("border", "bg", 3.0),
    ("border", "surface", 3.0),
    ("focus", "bg", 3.0),
    ("focus", "surface", 3.0),
    ("on_stage", "stage", 4.5),
    ("on_stage", "stage_deep", 4.5),
    ("stage_muted", "stage", 4.5),
    ("stage_muted", "stage_deep", 4.5),
    ("on_spot", "spot", 4.5),
    ("on_spot", "spot_hover", 4.5),
    ("spot", "stage", 3.0),
    ("text", "finale", 4.5),
    ("primary", "finale", 4.5),
)

RADIUS_CONTROL = 12
RADIUS_CARD = 20

FONT_FAMILY = "Gabarito"
FALLBACK_FAMILY = "Nunito"
"""Covers the scripts Gabarito lacks (Cyrillic, Vietnamese) in names and custom words."""
TYPE_SCALE = {
    "caption": 14,
    "body": 17,
    "subtitle": 21,
    "title": 32,
    "heading": 44,
    "display": 56,
    "wordmark": 92,
}
REVEAL_WORD_MAX = 96
REVEAL_WORD_MIN = 32

CONTENT_MAX_WIDTH = 760
WIDE_MAX_WIDTH = 1040
"""Two-pane screens: the main menu, the lobby, the discussion and the results."""
SETTINGS_WIDTH = 880
SIDE_PANEL_WIDTH = 268
SECTION_LABEL_WIDTH = 190
PAGE_MARGIN = 32
PRIMARY_BUTTON_HEIGHT = 52
CONTROL_HEIGHT = 44

WINDOW_MINIMUM = (720, 540)

SCREEN_FADE_MS = 180
REVEAL_FADE_MS = 220
RESULTS_STAGGER_MS = 150


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    """WCAG relative luminance of ``#RRGGBB`` (or ``#AARRGGBB``, alpha ignored)."""
    hex_digits = color.lstrip("#")[-6:]
    r, g, b = (int(hex_digits[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two opaque colors (1 to 21)."""
    a, b = relative_luminance(foreground), relative_luminance(background)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)
