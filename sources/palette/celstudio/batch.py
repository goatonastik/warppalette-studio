from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

import numpy as np
from PIL import Image

from .engine import Cancelled, check_cancel, generate, process
from .dither_modes import KERNELS
from .settings import SCOPES

@dataclass(frozen=True)
class Input:
    path: Path
    root: Path | None = None

def discover(paths, custom_output=None, event=None):
    found = {}
    excluded = Path(custom_output).resolve() if custom_output else None
    for item in paths:
        path = Path(item).resolve()
        if path.is_file() and path.suffix.lower() == ".png":
            found.setdefault(path, Input(path))
        elif path.is_dir():
            for folder, dirs, files in os.walk(path):
                check_cancel(event)
                root = Path(folder)
                dirs[:] = sorted((d for d in dirs
                                  if d.casefold() != "celflat" and root / d != excluded),
                                 key=str.casefold)
                for name in sorted(files, key=str.casefold):
                    if Path(name).suffix.lower() == ".png":
                        candidate = (root / name).resolve()
                        found.setdefault(candidate, Input(candidate, path if candidate.is_relative_to(path) else None))
    return list(found.values())

def export_dir(item, settings):
    if settings.output_dir:
        base = Path(settings.output_dir)
    else:
        base = (item.root if settings.relative and item.root else item.path.parent) / "CelFlat"
    if settings.relative and item.root:
        base = base / item.path.parent.relative_to(item.root)
    return base

def atomic_unique(target, writer, event=None, protected=()):
    check_cancel(event)
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix=".celstudio-", suffix=".tmp",
                            dir=target.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        writer(temp)
        for index in range(100000):
            check_cancel(event)
            candidate = (target if index == 0
                         else target.with_name(f"{target.stem}_{index+1}{target.suffix}"))
            if candidate.resolve() in protected:
                continue
            try:
                if os.name == "nt":
                    # Windows rename fails if another process already claimed the name.
                    os.rename(temp, candidate)
                else:
                    os.link(temp, candidate)
                return candidate
            except FileExistsError:
                pass
        raise OSError("Could not find an unused output filename.")
    finally:
        temp.unlink(missing_ok=True)

def save_png(target, rgba, metadata, event=None, protected=()):
    def writer(temp):
        Image.fromarray(rgba).save(temp, format="PNG", **metadata)
        with Image.open(temp) as saved:
            if saved.mode != "RGBA" or saved.size != (rgba.shape[1], rgba.shape[0]):
                raise RuntimeError("The saved PNG failed the dimensions or RGBA check.")
            if not np.array_equal(np.asarray(saved.getchannel("A")), rgba[..., 3]):
                raise RuntimeError("The saved PNG failed the alpha integrity check.")

    return atomic_unique(target, writer, event, protected)

class PaletteCache:
    def __init__(self):
        self.items = OrderedDict()
        self.lock = Lock()

    def get(self, paths, settings, frames, locked=(), fixed=None, event=None, warn=None, *, alpha_curves=None):
        if settings.scope == SCOPES[2]:
            return generate((), settings, frames, locked, fixed, event)
        keys, usable = [], []
        for source in paths:
            check_cancel(event)
            try:
                signature = frames.key(source)
            except (OSError, ValueError, Image.DecompressionBombError) as error:
                if warn is None:
                    raise
                warn(source, error)
                continue
            keys.append(signature)
            usable.append(source)
        if not usable:
            raise ValueError("No readable PNGs for palette generation.")
        curves = tuple(alpha_curves.get(path) for path in usable) if alpha_curves else ()
        key = (tuple(keys), settings.palette_key(), locked, curves)
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        palette = generate(usable, settings, frames, locked, fixed, event, warn, alpha_curves=alpha_curves)
        with self.lock:
            self.items[key] = palette
            while len(self.items) > 32:
                self.items.popitem(last=False)
        return palette

def batch(items, loaded, settings, frames, palettes, locked=(), fixed=None,
          event=None, notify=lambda *args: None, *, alpha_curves=None, image_target=None):
    protected = {item.path for item in loaded}
    shared = settings.scope != SCOPES[0]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    completed = failed = skipped = 0
    folder = None
    exported = set()
    shared_palette = None
    invalid = set()
    executor = None

    def warn(source, error):
        invalid.add(source)
        notify("log", f"{source.name}: {error}")

    def prepare(item):
        check_cancel(event)
        if item.path in invalid:
            raise ValueError("PNG could not be read during palette generation.")
        frame = frames.load(item.path)
        palette = shared_palette or palettes.get([item.path], settings, frames, locked, fixed,
                                                 event, alpha_curves=alpha_curves)
        curve = alpha_curves.get(item.path) if alpha_curves else None
        return frame.metadata, palette, process(frame, palette, settings, event,
                                                details=False, alpha_curve=curve)

    try:
        if shared:
            notify("phase", "Preparing shared palette…")
            shared_palette = palettes.get([item.path for item in loaded], settings, frames,
                                          locked, fixed, event, warn, alpha_curves=alpha_curves)
        # Compute the next frame while the current PNG is encoded and checked.
        # Classic diffusion benefits from two independent CPU frames in flight.
        worker_count = 2 if settings.active_dither_strength and settings.dither in KERNELS else 1
        executor = ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="cel-render")
        upcoming = {i: executor.submit(prepare, items[i])
                    for i in range(min(worker_count, len(items)))}
        for index, item in enumerate(items, 1):
            check_cancel(event)
            notify("status", item.path, "Processing", index-1)
            future = upcoming.pop(index-1)
            ahead = index-1 + worker_count
            if ahead < len(items):
                upcoming[ahead] = executor.submit(prepare, items[ahead])
            try:
                metadata, palette, result = future.result()
                target = image_target(item) if image_target else export_dir(item, settings) / (
                    item.path.stem + settings.suffix + ".png")
                saved = save_png(target, result.rgba, metadata, event, protected)
            except (OSError, ValueError, RuntimeError, Image.DecompressionBombError) as error:
                failed += 1
                notify("status", item.path, "Failed", index)
                notify("log", f"{item.path.name}: {error}")
                continue

            folder = saved.parent
            completed += 1
            notify("status", item.path, "Completed", index)
            notify("log", f"Saved {saved} ({result.backend})")
            per_file = settings.per_image_palette or not shared
            prefix = (saved.stem + "_" if per_file else "") + settings.act_base
            basename = f"{prefix}_{len(palette.colors)}colors"
            if settings.act_timestamp:
                basename += f"_{stamp}"
            for extension, enabled, destination, data in (
                ("act", settings.export_act, Path(settings.act_dir) if settings.act_dir else folder,
                 lambda: palette.act(settings.act_legacy)),
                ("json", settings.export_json, folder, palette.json_bytes),
            ):
                if not enabled or (not per_file and extension in exported):
                    continue
                try:
                    saved_palette = atomic_unique(destination / f"{basename}.{extension}",
                                                  lambda tmp: tmp.write_bytes(data()), event)
                except OSError as error:
                    notify("log", f"{extension.upper()} export for {saved.name}: {error}")
                else:
                    exported.add(extension)
                    notify("log", f"Saved {saved_palette}")
    except Cancelled:
        skipped = len(items) - completed - failed
    except (OSError, ValueError, RuntimeError) as error:
        notify("log", str(error))
        skipped = len(items) - completed - failed
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)

    if skipped:
        for item in items[completed+failed:]:
            notify("status", item.path, "Skipped", None)
    return completed, failed, skipped, folder
