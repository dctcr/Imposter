"""QSS generated from the design tokens (spec §14.2): screens never hard-code colors.

Widgets opt into styles through dynamic properties: ``role`` on labels and frames
(``display``, ``title``, ``subtitle``, ``caption``, ``muted``, ``error``, ``warning``,
``card``, ``banner``, ``reveal-card``…) and ``variant`` on buttons (``primary``,
``secondary``, ``danger``, ``ghost``, ``chip``).
"""

from __future__ import annotations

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


def build_stylesheet(
    p: Palette,
    *,
    font_family: str = tokens.FONT_FAMILY,
    check_icon: str | None = None,
    chevron_icon: str | None = None,
) -> str:
    """The application stylesheet for one palette.

    Only the window, dialogs and styled frames paint a background: every other widget is
    transparent, so containers inside cards show the card's surface and button variants
    keep their own colors wherever they are.

    Args:
        p: The palette.
        font_family: The font family for every widget.
        check_icon: Path of the checkbox tick image (``None``: a filled box marks "checked").
        chevron_icon: Path of the combo-box arrow image (``None``: the platform arrow).
    """
    t = tokens.TYPE_SCALE
    rc, rk = tokens.RADIUS_CONTROL, tokens.RADIUS_CARD
    tick = f'image: url("{check_icon}");' if check_icon else ""
    chevron = (
        f'QComboBox::down-arrow {{ image: url("{chevron_icon}"); width: 16px; height: 16px; }}'
        if chevron_icon
        else ""
    )
    return f"""
* {{ font-family: "{font_family}"; }}
QWidget {{ color: {p.text}; font-size: {t["body"]}px; }}
QMainWindow, QWidget#Root, QDialog {{ background: {p.bg}; }}
QToolTip {{ background: {p.surface}; color: {p.text}; border: 1px solid {p.border}; }}

QLabel {{ background: transparent; }}
QLabel[role="display"] {{ font-size: {t["display"]}px; font-weight: 800; }}
QLabel[role="title"] {{ font-size: {t["title"]}px; font-weight: 800; }}
QLabel[role="subtitle"] {{ font-size: {t["subtitle"]}px; font-weight: 700; }}
QLabel[role="caption"] {{ font-size: {t["caption"]}px; color: {p.text_muted}; }}
QLabel[role="muted"] {{ color: {p.text_muted}; }}
QLabel[role="error"] {{ color: {p.danger}; font-weight: 700; }}
QLabel[role="warning"] {{ color: {p.warning}; }}
QLabel[role="accent"] {{ color: {p.accent}; font-weight: 800; }}
QLabel[role="headline"] {{ font-size: {t["subtitle"]}px; font-weight: 700; color: {p.text_muted}; }}
QLabel[role="detail"] {{ font-size: {t["subtitle"]}px; color: {p.text_muted}; }}
QLabel[role="word"] {{ font-weight: 800; color: {p.text}; }}
QLabel[role="timer"] {{ font-size: {t["display"]}px; font-weight: 800; }}

QFrame[role="card"] {{ background: {p.surface}; border: 1px solid {p.border};
    border-radius: {rk}px; }}
QFrame[role="reveal-card"] {{ background: {p.surface}; border: 2px solid {p.border};
    border-radius: {rk}px; }}
QFrame[role="banner"] {{ background: {p.surface_alt}; border: 1px solid {p.border};
    border-radius: {rc}px; }}
QFrame[role="toast"] {{ background: {p.text}; border-radius: {rc}px; }}
QFrame[role="toast"] QLabel {{ color: {p.bg}; background: transparent; }}
QFrame[role="toast"] QPushButton {{ color: {p.bg}; background: transparent;
    border: 1px solid {p.bg}; }}
QFrame[role="row"] {{ background: {p.surface}; border: 1px solid {p.border};
    border-radius: {rc}px; }}
QWidget#PauseOverlay {{ background: {p.overlay}; }}
QLabel[role="mode-title"] {{ font-size: {t["subtitle"]}px; font-weight: 800; }}
QLabel[role="stepper"] {{ font-size: {t["subtitle"]}px; font-weight: 800; }}
QFrame[role="overlay-panel"] {{ background: {p.surface}; border-radius: {rk}px;
    border: 1px solid {p.border}; }}

QPushButton {{ min-height: {tokens.CONTROL_HEIGHT}px; padding: 0 18px; border-radius: {rc}px;
    border: 1px solid {p.border}; background: {p.surface}; color: {p.text}; font-weight: 700; }}
QPushButton:hover {{ background: {p.surface_alt}; }}
QPushButton:focus {{ border: 2px solid {p.focus}; }}
QPushButton:disabled {{ color: {p.text_muted}; background: {p.surface_alt}; }}
QPushButton[variant="primary"] {{ min-height: {tokens.PRIMARY_BUTTON_HEIGHT}px;
    background: {p.primary}; color: {p.on_primary}; border: 2px solid {p.primary};
    font-size: 18px; }}
QPushButton[variant="primary"]:hover {{ background: {p.primary_hover};
    border-color: {p.primary_hover}; }}
QPushButton[variant="primary"]:focus {{ border: 3px solid {p.focus}; }}
QPushButton[variant="primary"]:disabled {{ background: {p.surface_alt}; color: {p.text_muted};
    border: 2px solid {p.border}; }}
QPushButton[variant="danger"] {{ background: {p.danger}; color: {p.on_danger};
    border: 2px solid {p.danger}; }}
QPushButton[variant="danger"]:focus {{ border: 3px solid {p.focus}; }}
QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent;
    color: {p.primary}; }}
QPushButton[variant="ghost"]:hover {{ background: {p.surface_alt}; }}
QPushButton[variant="ghost"]:focus {{ border: 2px solid {p.focus}; }}
QPushButton[variant="chip"] {{ border-radius: 22px; padding: 0 16px; font-weight: 600; }}
QPushButton[variant="chip"]:checked {{ background: {p.primary}; color: {p.on_primary};
    border: 2px solid {p.primary}; }}
QPushButton[variant="chip"]:checked:focus {{ border: 3px solid {p.focus}; }}
QPushButton[variant="mode"] {{ min-height: 96px; border-radius: {rk}px; padding: 0; }}
QPushButton[variant="mode"]:checked {{ border: 3px solid {p.primary};
    background: {p.surface_alt}; }}

QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{ min-height: {tokens.CONTROL_HEIGHT}px;
    border: 1px solid {p.border}; border-radius: {rc}px; background: {p.surface};
    color: {p.text}; padding: 0 12px; selection-background-color: {p.primary};
    selection-color: {p.on_primary}; }}
QPlainTextEdit {{ padding: 8px 12px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border: 2px solid {p.focus}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 36px; border: none; background: transparent; }}
{chevron}
QComboBox QAbstractItemView {{ background: {p.surface}; color: {p.text};
    selection-background-color: {p.primary}; selection-color: {p.on_primary}; }}
QCheckBox, QRadioButton {{ min-height: {tokens.CONTROL_HEIGHT}px; spacing: 10px;
    background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 20px; height: 20px;
    border: 2px solid {p.text_muted}; background: {p.surface}; }}
QCheckBox::indicator {{ border-radius: 6px; }}
QRadioButton::indicator {{ border-radius: 12px; }}
QCheckBox::indicator:checked {{ background: {p.primary}; border-color: {p.primary}; {tick} }}
QRadioButton::indicator:checked {{ border-color: {p.primary}; background: qradialgradient(
    cx: 0.5, cy: 0.5, radius: 0.5, fx: 0.5, fy: 0.5, stop: 0 {p.primary},
    stop: 0.5 {p.primary}, stop: 0.56 {p.surface}, stop: 1 {p.surface}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{
    border-color: {p.border}; background: {p.surface_alt}; }}
QCheckBox:focus, QRadioButton:focus {{ color: {p.focus}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {p.text_muted}; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: none; padding: 2px 0; }}
QListWidget::item:selected {{ background: transparent; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: {p.bg}; width: 12px; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 6px; min-height: 32px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QTextBrowser {{ background: {p.surface}; border: 1px solid {p.border};
    border-radius: {rk}px; padding: 16px 24px; }}
QTableWidget {{ background: {p.surface}; gridline-color: {p.border};
    border: 1px solid {p.border}; border-radius: {rc}px; }}
QHeaderView::section {{ background: {p.surface_alt}; color: {p.text}; border: none;
    padding: 6px; font-weight: 700; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: {p.surface_alt}; color: {p.text}; min-height: 40px;
    padding: 0 18px; border-radius: {rc}px; margin-right: 6px; }}
QTabBar::tab:selected {{ background: {p.primary}; color: {p.on_primary}; }}
QMessageBox {{ background: {p.surface}; }}
QMessageBox QLabel {{ color: {p.text}; }}
"""
