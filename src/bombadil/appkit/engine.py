"""A QML engine set up the way every Bombadil app expects.

`import Bombadil` gives the kit (share/qml/Bombadil) plus the native types registered
here; the stock QtQuick.Controls are drawn by the Bombadil.Style style, so a plain
`Button` already has the OS look. Used by both `run` and `check`, so what `check`
reports is what the real window does.
"""

import os
from pathlib import Path

from .. import paths
from .context import AppContext

STYLE = "Bombadil.Style"


def qml_dirs() -> list[Path]:
    """Where `import Bombadil` is found: this checkout first, then the installed copy."""
    local = Path(__file__).resolve().parents[3] / "share" / "qml"
    return [d for d in (local, paths.share_dir() / "share" / "qml") if d.exists()]


def reduced_motion() -> bool:
    """BOMBADIL_REDUCE_MOTION=1, the switch the shell reads too (docs/MOTION.md)."""
    return os.environ.get("BOMBADIL_REDUCE_MOTION") == "1"


def set_reduced_motion(engine) -> bool:
    """Put the switch on this engine's `Theme` (a QML singleton, one instance per engine), so a kit
    component or an app reads `Theme.reducedMotion` and `Theme.fast` honour it. The instance is made
    here, on first ask, and it lives as long as the engine: a reload does not make a new one.
    Returns whether the Theme was found (it is not when the kit is not on the import path)."""
    from PySide6.QtCore import QObject

    theme = engine.singletonInstance("Bombadil", "Theme")
    if not isinstance(theme, QObject):   # an invalid QJSValue: the module was not found
        return False
    theme.setProperty("reducedMotion", reduced_motion())
    return True


def configure(check: bool) -> None:
    """Environment that must be set before QGuiApplication exists."""
    if check:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        # The software renderer is what offscreen gets anyway; asking for it avoids GL probing.
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        # For app.py and the programs Commands run: this is a check, keep your hands off.
        os.environ["BOMBADIL_CHECK"] = "1"
    else:
        os.environ.pop("BOMBADIL_CHECK", None)
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", STYLE)
    # Qt redraws a window whose frame the compositor answered after 100 ms, and a compositor that draws in
    # software answers later than that for a big window: the window then redraws forever (see bin/bombadil-shell).
    os.environ.setdefault("QT_WAYLAND_FRAME_CALLBACK_TIMEOUT", "2000")
    # Qt's default clock for animations counts frames, and when the last animation ends every Timer jumps forward by
    # the time slow frames took: a wait of five seconds can be over after one (see bin/bombadil-shell).
    os.environ.setdefault("QSG_USE_SIMPLE_ANIMATION_DRIVER", "1")


def make_app(ctx: AppContext):
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtGui import QFont, QGuiApplication
    from PySide6.QtQuickControls2 import QQuickStyle

    configure(ctx.check)
    if ctx.check:
        # Qt's own storage (Settings, LocalStorage) goes to ~/.qttest, not the user's ~/.config.
        QStandardPaths.setTestModeEnabled(True)
    app = QGuiApplication.instance() or QGuiApplication([f"bombadil-app-{ctx.name}"])
    app.setApplicationName(ctx.title)
    app.setOrganizationName("Bombadil")
    # On Wayland this is the window's app_id: Hyprland rules and the bar match on it.
    app.setDesktopFileName(f"bombadil-app-{ctx.name}")
    font = QFont("Inter")
    font.setPixelSize(14)
    app.setFont(font)
    QQuickStyle.setStyle(STYLE)
    return app


def make_engine(ctx: AppContext):
    """Engine with import paths and native types. Call after make_app()."""
    from PySide6.QtQml import QQmlApplicationEngine

    from . import native

    native.register(ctx)
    engine = QQmlApplicationEngine()
    for d in reversed(qml_dirs()):
        engine.addImportPath(str(d))
    set_reduced_motion(engine)
    # Other .qml files next to main.qml are usable by name (EntryRow.qml -> EntryRow {}).
    engine.rootContext().setContextProperty("appDir", str(ctx.dir))
    return engine
