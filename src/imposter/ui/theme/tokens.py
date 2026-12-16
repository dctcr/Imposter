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

    def as_dict(self) -> dict[str, str]:
        """Role name → color."""
        return {f.name: getattr(self, f.name) for f in fields(self)}


LIGHT = Palette(
    bg="#FAF7F2",
    surface="#FFFFFF",
    surface_alt="#F1ECE4",
    border="#8A8375",
    text="#1F1B16",
    text_muted="#5C554B",
    primary="#6D28D9",
    primary_hover="#5B21B6",
    on_primary="#FFFFFF",
    accent="#B45309",
    success="#166534",
    warning="#92400E",
    danger="#B91C1C",
    on_danger="#FFFFFF",
    focus="#1D4ED8",
    overlay="#B31F1B16",
)

DARK = Palette(
    bg="#0F1220",
    surface="#181C2E",
    surface_alt="#232843",
    border="#7A809F",
    text="#F3F1EC",
    text_muted="#B8B5C6",
    primary="#A78BFA",
    primary_hover="#C4B5FD",
    on_primary="#170B33",
    accent="#FBBF24",
    success="#4ADE80",
    warning="#FBBF24",
    danger="#F87171",
    on_danger="#1F0606",
    focus="#7DB3FF",
    overlay="#CC05060C",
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
)

RADIUS_CONTROL = 10
RADIUS_CARD = 20

FONT_FAMILY = "Nunito"
TYPE_SCALE = {"caption": 13, "body": 16, "subtitle": 20, "title": 28, "display": 44}
REVEAL_WORD_MAX = 96
REVEAL_WORD_MIN = 32

CONTENT_MAX_WIDTH = 760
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
