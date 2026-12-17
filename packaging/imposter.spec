# PyInstaller spec: one-folder, windowed build of Imposter Game (spec §8.3, D-29).
#
# Build from the repository root with the build dependency group installed:
#
#     uv sync --locked --group build
#     uv run pyinstaller packaging/imposter.spec --noconfirm --clean
#
# Output: dist/ImposterGame/ (Windows, Linux) or dist/ImposterGame.app (macOS), for the
# architecture of the Python that runs PyInstaller (macOS builds are thinned to it).
# Check it with:  <executable> --self-test   and   <executable> --gui-smoke-test

import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 (SPECPATH is set by PyInstaller)
sys.path.insert(0, str(ROOT / "src"))

from imposter import APP_DISPLAY_NAME, APP_ID, __version__  # noqa: E402

# The oldest macOS the app supports (spec §8.3, D-55): Qt 6.12's frameworks are built for
# 14.4. tools/inspect_bundle.py fails the build if any other binary needs a newer system.
# The PySide6 bindings declare macOS 26.0, but import nothing macOS 14.4 lacks (audit R-2)
# and run on macOS 15 in CI.
MACOS_MINIMUM = "14.4"

LICENSES = [
    (str(ROOT / "LICENSE"), "licenses"),  # Apache-2.0, this application
    (str(ROOT / "packaging" / "licenses" / "LGPL-3.0.txt"), "licenses"),  # Qt, PySide6
    (str(ROOT / "src" / "imposter" / "ui" / "assets" / "fonts" / "OFL.txt"), "licenses"),
    (str(ROOT / "src" / "imposter" / "ui" / "assets" / "fonts" / "OFL-Gabarito.txt"), "licenses"),
]

# Category files, the font and the help text, at their package paths, so that
# importlib.resources finds them exactly as it does in development.
datas = collect_data_files("imposter", excludes=["**/__pycache__/**"]) + LICENSES

# Only QtCore, QtGui and QtWidgets are used (§8.3: leave the rest of Qt out).
excludes = [
    "tkinter",
    "unittest",
    "pydoc",
    "PySide6.QtNetwork",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPrintSupport",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtConcurrent",
    "PySide6.QtDBus",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    "PySide6.QtXml",
]

# Linux: Qt plugins a desktop game doesn't use are never collected, so neither are the
# libraries only they need (spec §8.3, D-63). PyInstaller has no option for this, hence
# the wrapped collector, which its Qt hooks call during Analysis.
# - The GTK 3 theme would bring the build machine's GTK, Pango and Cairo, which can clash
#   with a newer desktop's own GTK modules. Qt's built-in GNOME and KDE themes still
#   follow the system's light or dark mode, through the desktop portal.
# - The embedded-device platforms (EGLFS, LinuxFB, VNC, ...) and their input plugins run
#   without a desktop. Kept: xcb, wayland, offscreen (--self-test) and minimal.
LINUX_LEFT_OUT_PLUGINS = {
    "platformthemes": ("libqgtk3.so",),
    "platforms": (
        "libqeglfs.so",
        "libqlinuxfb.so",
        "libqminimalegl.so",
        "libqvkkhrdisplay.so",
        "libqvnc.so",
    ),
    "egldeviceintegrations": ("*",),
    "generic": ("*",),
}

if sys.platform.startswith("linux"):
    from fnmatch import fnmatch

    from PyInstaller.utils.hooks import qt as qt_hooks

    _collect_plugins = qt_hooks.QtLibraryInfo.collect_plugins

    def _collect_wanted_plugins(self, plugin_type):
        left_out = LINUX_LEFT_OUT_PLUGINS.get(plugin_type, ())
        return [
            (source, target)
            for source, target in _collect_plugins(self, plugin_type)
            if not any(fnmatch(Path(source).name, pattern) for pattern in left_out)
        ]

    qt_hooks.QtLibraryInfo.collect_plugins = _collect_wanted_plugins

a = Analysis(  # noqa: F821
    [str(ROOT / "src" / "imposter" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    excludes=excludes,
    noarchive=False,
    optimize=0,  # keep asserts: they guard invariants (audit T-5)
)

# Qt's own translations: the app installs no QTranslator (English only), so they are
# 7 MB of dead weight (NFR-12, the 150 MB budget).
a.datas = [d for d in a.datas if "/Qt/translations/" not in d[0].replace("\\", "/")]

# Strip debug symbols on Linux only: the bundled libpython is not stripped (about 20 MB
# of symbols). macOS signatures and Windows binaries must stay as they are.
STRIP = sys.platform.startswith("linux")

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_ID,
    console=False,  # windowed: --self-test reports through its exit code
    debug=False,
    strip=STRIP,
    upx=False,  # UPX slows start-up and upsets virus scanners
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    name=APP_ID,
    strip=STRIP,
    upx=False,
)

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name=f"{APP_ID}.app",
        bundle_identifier=f"io.github.dctcr.{APP_ID}",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": APP_DISPLAY_NAME,
            "CFBundleShortVersionString": __version__,
            "LSMinimumSystemVersion": MACOS_MINIMUM,
            "NSHighResolutionCapable": True,
        },
    )
else:
    # Also put the license texts next to the executable, where people look for them.
    target = Path(DISTPATH) / APP_ID / "licenses"  # noqa: F821
    target.mkdir(parents=True, exist_ok=True)
    for source, _folder in LICENSES:
        shutil.copy2(source, target / Path(source).name)
