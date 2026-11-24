import argparse
import json
from pathlib import Path
import sys

from celstudio import APP_NAME, VERSION


def cli(arguments):
    from celstudio.batch import PaletteCache, batch, discover
    from celstudio.engine import FrameCache
    from celstudio.palette import Palette
    from celstudio.settings import SCOPES, Settings

    parser = argparse.ArgumentParser(description="Process a set of cel keyframes.")
    parser.add_argument("inputs", nargs="+", help="PNG files and/or folders")
    parser.add_argument("--preset", type=Path)
    parser.add_argument("--palette", type=Path, help="Fixed ACT or JSON palette")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--shared", action="store_true")
    parser.add_argument("--act", action="store_true")
    args = parser.parse_args(arguments)
    try:
        raw = json.loads(args.preset.read_text(encoding="utf-8-sig")) if args.preset else {}
        settings = dict(raw.get("settings", raw))
        fixed = Palette.from_dict(raw["palette"]) if raw.get("palette") else None
        locked = raw.get("locked_colors")
        locked = Palette.from_dict({"colors": locked}).colors if locked else ()
        if args.shared:
            settings["scope"] = SCOPES[1]
        if args.palette:
            settings["scope"] = SCOPES[2]
            fixed = Palette.read(args.palette)
        if args.output:
            settings["output_dir"] = str(args.output.resolve())
        if args.act:
            settings["export_act"] = True
        settings = Settings.from_dict(settings)
        items = discover(args.inputs, settings.output_dir)
        if not items:
            parser.error("No PNG inputs found.")
        def notify(kind, *data):
            if kind in ("log", "phase"):
                print(data[0], flush=True)
        completed, failed, skipped, _ = batch(items, items, settings, FrameCache(),
                                              PaletteCache(), locked, fixed, notify=notify)
        print(f"{completed} completed, {failed} failed, {skipped} skipped")
        return int(bool(failed or skipped))
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        return 130


def desktop(arguments):
    from PySide6.QtCore import QSettings, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from celstudio.gui import Studio

    app = QApplication([sys.argv[0]])
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app.setWindowIcon(QIcon(str(root / "assets" / "studio.ico")))
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    smoke = len(arguments) == 3 and arguments[0] == "--smoke-test"
    preferences = (QSettings(str(Path(arguments[1]).resolve() / "smoke.ini"), QSettings.Format.IniFormat)
                   if smoke else None)
    window = Studio(preferences, use_startup_list=not arguments or smoke)
    window.show()
    if not smoke:
        window.start_layer_receiver()
    if smoke:
        from celstudio.smoke import run_smoke
        QTimer.singleShot(0, lambda: run_smoke(app, window, Path(arguments[1]), Path(arguments[2])))
    elif arguments:
        window.add_paths(arguments)
    return app.exec()


if __name__ == "__main__":
    args = sys.argv[1:]
    sys.exit(cli(args[1:]) if args[:1] == ["--cli"] else desktop(args))
