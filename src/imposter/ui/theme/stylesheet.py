"""QSS generated from the design tokens (spec §14.2): screens never hard-code colors.

Widgets opt into styles through dynamic properties: ``role`` on labels and frames
(``display``, ``title``, ``subtitle``, ``muted``, ``error``, ``card``, ``section``…),
``variant`` on buttons (``primary``, ``danger``, ``ghost``, ``chip``, ``icon``…), ``glyph``
on icon buttons and labels, and ``ground`` on screens: ``stage`` while only one person should
look, ``finale`` for the results. Labels and buttons that sit directly on the stage use the
``stage-`` roles and variants.
"""

from __future__ import annotations

from collections.abc import Mapping

from imposter.ui.theme import tokens
from imposter.ui.theme.tokens import Palette


def check_icon_svg(p: Palette) -> str:
    """The checkbox tick, drawn in ``on_primary`` (written to a file by the theme manager)."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="{p.on_primary}" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )


def chevron_icon_svg(p: Palette) -> str:
    """The combo-box arrow, drawn in ``text``."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path d="M6 9l6 6 6-6" fill="none" stroke="{p.text}" '
        'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )


_GLYPHS = {
    "pencil": "M4 20l1-4.5L16 4.5l3.5 3.5L8.5 19zM13.5 7l3.5 3.5",
    "trash": "M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5M10.5 11v5M13.5 11v5",
    "save": "M5 12.5l4.5 4.5L19 7.5",
    "grip": "M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01",
}


def glyph_svgs(p: Palette) -> dict[str, str]:
    """The line icons, one stroke weight, drawn in ``text_muted``."""
    return {
        name: (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            f'<path d="{path}" fill="none" stroke="{p.text_muted}" '
            f'stroke-width="{3 if name == "grip" else 2}" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
        for name, path in _GLYPHS.items()
    }


def build_stylesheet(
    p: Palette,
    *,
    font_family: str = tokens.FONT_FAMILY,
    check_icon: str | None = None,
    chevron_icon: str | None = None,
    glyphs: Mapping[str, str] | None = None,
) -> str:
    """The application stylesheet for one palette.

    Only the window, dialogs, screens with a ground and styled frames paint a background:
    every other widget is transparent, so containers inside cards show the card's surface
    and button variants keep their own colors wherever they are.

    Args:
        p: The palette.
        font_family: The font family for every widget.
        check_icon: Path of the checkbox tick image (``None``: a filled box marks "checked").
        chevron_icon: Path of the combo-box arrow image (``None``: the platform arrow).
        glyphs: Icon name → path for the ``glyph`` property.
    """
    t = tokens.TYPE_SCALE
    rc, rk = tokens.RADIUS_CONTROL, tokens.RADIUS_CARD
    tick = f'image: url("{check_icon}");' if check_icon else ""
    chevron = (
        f'QComboBox::down-arrow {{ image: url("{chevron_icon}"); width: 16px; height: 16px; }}'
        if chevron_icon
        else ""
    )
    icons = "\n".join(
        f'*[glyph="{name}"] {{ image: url("{path}"); }}' for name, path in (glyphs or {}).items()
    )
    return f"""
* {{ font-family: "{font_family}", "{tokens.FALLBACK_FAMILY}"; }}
QWidget {{ color: {p.text}; font-size: {t["body"]}px; }}
QMainWindow, QWidget#Root, QDialog {{ background: {p.bg}; }}
QWidget[ground="stage"] {{ background: {p.stage}; }}
QWidget[ground="finale"] {{ background: {p.finale}; }}
QToolTip {{ background: {p.surface}; color: {p.text}; border: 1px solid {p.border};
    padding: 4px 8px; }}

QLabel {{ background: transparent; }}
QLabel[role="display"] {{ font-size: {t["display"]}px; font-weight: 700; }}
QLabel[role="heading"] {{ font-size: {t["heading"]}px; font-weight: 700; }}
QLabel[role="title"] {{ font-size: {t["title"]}px; font-weight: 700; }}
QLabel[role="subtitle"] {{ font-size: {t["subtitle"]}px; font-weight: 600; }}
QLabel[role="caption"] {{ font-size: {t["caption"]}px; color: {p.text_muted}; }}
QLabel[role="muted"] {{ color: {p.text_muted}; }}
QLabel[role="error"] {{ color: {p.danger}; font-weight: 600; }}
QLabel[role="warning"] {{ color: {p.warning}; }}
QLabel[role="accent"] {{ color: {p.accent}; font-size: {t["subtitle"]}px; font-weight: 700; }}
QLabel[role="headline"] {{ font-size: {t["subtitle"]}px; color: {p.text_muted}; }}
QLabel[role="detail"] {{ font-size: {t["subtitle"]}px; color: {p.text_muted}; }}
QLabel[role="word"] {{ font-weight: 800; color: {p.text}; }}
QLabel[role="timer"] {{ font-size: {t["display"] - 8}px; font-weight: 700; }}
QLabel[role="mode-title"] {{ font-size: {t["subtitle"]}px; font-weight: 700; }}
QLabel[role="stepper"] {{ font-size: {t["subtitle"]}px; font-weight: 700; }}
QLabel[role="wordmark"] {{ font-size: {t["wordmark"]}px; font-weight: 800; color: {p.on_stage}; }}
QLabel[role="wordmark-odd"] {{ font-size: {t["wordmark"]}px; font-weight: 800; color: {p.spot}; }}
QLabel[role="stage-title"] {{ font-size: {t["title"]}px; font-weight: 700; color: {p.on_stage}; }}
QLabel[role="stage-name"] {{ font-weight: 800; color: {p.on_stage}; }}
QLabel[role="stage-text"] {{ font-size: {t["subtitle"]}px; color: {p.stage_muted}; }}
QWidget#dots {{ color: {p.on_stage}; }}

QFrame[role="card"] {{ background: {p.surface}; border: 1px solid {p.hairline};
    border-radius: {rk}px; }}
QFrame[role="reveal-card"] {{ background: {p.surface}; border: none; border-radius: {rk}px; }}
QFrame[role="banner"] {{ background: {p.surface_alt}; border: none; border-radius: {rc}px; }}
QFrame[role="section"] {{ background: transparent; border: none;
    border-top: 1px solid {p.hairline}; border-radius: 0; }}
QWidget[role="issue-panel"] {{ background: {p.surface}; border-radius: {rc}px; }}
QFrame[role="toast"] {{ background: {p.text}; border-radius: {rc}px; }}
QFrame[role="toast"] QLabel {{ color: {p.bg}; background: transparent; }}
QFrame[role="toast"] QPushButton {{ color: {p.bg}; background: transparent;
    border: 1px solid {p.bg}; }}
QWidget#PauseOverlay {{ background: {p.overlay}; }}
QFrame[role="overlay-panel"] {{ background: {p.surface}; border-radius: {rk}px; border: none; }}

QPushButton {{ min-height: {tokens.CONTROL_HEIGHT}px; padding: 0 18px; border-radius: {rc}px;
    border: 2px solid {p.surface_alt}; background: {p.surface_alt}; color: {p.text};
    font-weight: 600; }}
QPushButton:hover {{ border-color: {p.border}; }}
QPushButton:pressed {{ background: {p.hairline}; }}
QPushButton:focus {{ border-color: {p.focus}; }}
QPushButton:disabled {{ color: {p.text_muted}; background: transparent;
    border-color: {p.hairline}; }}
QPushButton[variant="primary"] {{ min-height: {tokens.PRIMARY_BUTTON_HEIGHT}px;
    background: {p.primary}; color: {p.on_primary}; border: 3px solid {p.primary};
    font-size: 19px; font-weight: 700; }}
QPushButton[variant="primary"]:hover, QPushButton[variant="primary"]:pressed {{
    background: {p.primary_hover}; border-color: {p.primary_hover}; }}
QPushButton[variant="primary"]:focus {{ border-color: {p.focus}; }}
QPushButton[variant="primary"]:disabled {{ background: {p.surface_alt}; color: {p.text_muted};
    border-color: {p.surface_alt}; }}
QPushButton[variant="danger"] {{ background: {p.danger}; color: {p.on_danger};
    border-color: {p.danger}; }}
QPushButton[variant="danger"]:hover {{ border-color: {p.text}; }}
QPushButton[variant="danger"]:focus {{ border-color: {p.text}; }}
QPushButton[variant="ghost"] {{ background: transparent; border-color: transparent;
    padding: 0 12px;
    color: {p.primary}; }}
QPushButton[variant="ghost"]:hover {{ background: {p.surface_alt}; }}
QPushButton[variant="ghost"]:focus {{ border-color: {p.focus}; }}
QPushButton[variant="icon"] {{ background: transparent; border-color: transparent;
    min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px; padding: 10px; }}
QPushButton[variant="icon"]:hover {{ background: {p.surface_alt}; }}
QPushButton[variant="icon"]:focus {{ border-color: {p.focus}; }}
QPushButton[variant="stage-primary"] {{ min-height: {tokens.PRIMARY_BUTTON_HEIGHT}px;
    background: {p.spot}; color: {p.on_spot}; border: 3px solid {p.spot}; font-size: 19px;
    font-weight: 700; }}
QPushButton[variant="stage-primary"]:hover, QPushButton[variant="stage-primary"]:pressed {{
    background: {p.spot_hover}; border-color: {p.spot_hover}; }}
QPushButton[variant="stage-primary"]:focus {{ border-color: {p.on_stage}; }}
QPushButton[variant="stage-primary"]:disabled {{ background: {p.stage_deep};
    color: {p.stage_muted}; border-color: {p.stage_deep}; }}
QPushButton[variant="stage"] {{ background: {p.stage_deep}; color: {p.on_stage};
    border-color: {p.stage_deep}; }}
QPushButton[variant="stage"]:hover {{ border-color: {p.stage_muted}; }}
QPushButton[variant="stage"]:focus {{ border-color: {p.spot}; }}
QPushButton[variant="stage-ghost"] {{ background: transparent; border-color: transparent;
    color: {p.on_stage}; }}
QPushButton[variant="stage-ghost"]:hover {{ background: {p.stage_deep}; }}
QPushButton[variant="stage-ghost"]:focus {{ border-color: {p.spot}; }}
QPushButton[variant="chip"] {{ background: {p.surface}; border-color: {p.border};
    padding: 0 16px; }}
QPushButton[variant="chip"]:hover {{ background: {p.surface_alt}; }}
QPushButton[variant="chip"]:checked {{ background: {p.primary}; color: {p.on_primary};
    border-color: {p.primary}; }}
QPushButton[variant="chip"]:focus {{ border: 3px solid {p.focus}; }}
QPushButton[variant="chip"]:disabled {{ background: transparent; color: {p.text_muted};
    border-color: {p.hairline}; }}
QPushButton[variant="chip"]:checked:disabled {{ background: {p.surface_alt}; color: {p.text};
    border-color: {p.surface_alt}; }}
QPushButton[variant="mode"] {{ min-height: 96px; border-radius: {rc}px; padding: 0;
    background: {p.surface}; border-color: {p.hairline}; }}
QPushButton[variant="mode"]:hover {{ border-color: {p.border}; }}
QPushButton[variant="mode"]:checked {{ border: 3px solid {p.primary}; }}
QPushButton[variant="mode"]:focus {{ border: 3px solid {p.focus}; }}

QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{ min-height: {tokens.CONTROL_HEIGHT}px;
    border: 2px solid {p.border}; border-radius: {rc}px; background: {p.surface};
    color: {p.text}; padding: 0 12px; selection-background-color: {p.primary};
    selection-color: {p.on_primary}; }}
QPlainTextEdit {{ padding: 8px 12px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {p.focus}; }}
QLineEdit:disabled, QComboBox:disabled {{ background: transparent; color: {p.text_muted};
    border-color: {p.hairline}; }}
QComboBox QLineEdit {{ border: none; padding: 0; min-height: 0; background: transparent; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 36px; border: none; background: transparent; }}
{chevron}
QComboBox QAbstractItemView {{ background: {p.surface}; color: {p.text};
    selection-background-color: {p.primary}; selection-color: {p.on_primary}; }}
QCheckBox, QRadioButton {{ min-height: {tokens.CONTROL_HEIGHT}px; spacing: 10px;
    background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 20px; height: 20px;
    border: 2px solid {p.border}; background: {p.surface}; }}
QCheckBox::indicator {{ border-radius: 6px; }}
QRadioButton::indicator {{ border-radius: 12px; }}
QCheckBox::indicator:checked {{ background: {p.primary}; border-color: {p.primary}; {tick} }}
QRadioButton::indicator:checked {{ border-color: {p.primary}; background: qradialgradient(
    cx: 0.5, cy: 0.5, radius: 0.5, fx: 0.5, fy: 0.5, stop: 0 {p.primary},
    stop: 0.5 {p.primary}, stop: 0.56 {p.surface}, stop: 1 {p.surface}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{
    border-color: {p.hairline}; background: {p.surface_alt}; }}
QCheckBox::indicator:focus, QRadioButton::indicator:focus {{ border-color: {p.focus}; }}
QCheckBox:focus, QRadioButton:focus {{ color: {p.focus}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {p.text_muted}; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: none; border-bottom: 1px solid {p.hairline}; }}
QListWidget::item:selected {{ background: {p.surface_alt}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 4px; min-height: 32px;
    margin: 2px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QTextBrowser {{ background: transparent; border: none; }}
QTableWidget {{ background: transparent; border: none; }}
QTableWidget::item {{ border-bottom: 1px solid {p.hairline}; padding: 0 6px; }}
QHeaderView, QHeaderView::section {{ background: transparent; color: {p.text_muted};
    border: none; }}
QHeaderView::section {{ padding: 6px; border-bottom: 2px solid {p.hairline}; font-weight: 600; }}
QMessageBox {{ background: {p.surface}; }}
QMessageBox QLabel {{ color: {p.text}; }}
{icons}
"""
