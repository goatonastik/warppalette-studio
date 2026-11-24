"""Portable WarpPalette project archives."""

from dataclasses import replace
import json
from os import fsync
from pathlib import Path, PureWindowsPath
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from celstudio.session import save_image_list

SUFFIX = ".warppalette"
WARP_LIMIT = 700_000_000
FILE_LIMIT = 512 * 1024**2
TOTAL_LIMIT = 8 * 1024**3
JSON_LIMIT = 16 * 1024**2
FIXED = {"project.json": JSON_LIMIT, "palette.json": JSON_LIMIT, "warp.warp": WARP_LIMIT}


def relative_media(root, path):
    relative = path.relative_to(root)
    if len(relative.parts) < 3 or relative.parts[0] != "media":
        raise ValueError("The Palette image reference points outside the project media.")
    return relative.as_posix()


def save_project(destination, scratch, warp, inputs, profile, alpha, stacks, hidden, active, applied, tab, generation_scope):
    roots, paths = {}, {}
    bases = {item.path for item in inputs}

    def media(path, root=None):
        if path not in paths:
            if root is not None and not path.is_relative_to(root):
                raise ValueError(f"{path.name} is outside its Palette source folder.")
            group = roots.setdefault(root, uuid4().hex) if root is not None else uuid4().hex
            name = path.relative_to(root) if root is not None else Path(path.name)
            paths[path] = scratch / "media" / group / name
        return paths[path]

    items = tuple(replace(item, path=media(item.path, item.root),
                          root=(scratch / "media" / roots[item.root]) if item.root is not None else None)
                  for item in inputs)
    archived_stacks = {paths[base]: tuple(replace(layer, path=media(layer.path)) for layer in layers)
                       for base, layers in stacks.items() if base in bases}
    archived_alpha = replace(alpha, images=tuple((paths[path], curve) for path, curve in alpha.images if path in bases))
    palette = scratch / "palette.json"
    portable_profile = {**profile, "settings": {**profile["settings"], "output_dir": "", "act_dir": ""}}
    save_image_list(palette, items, portable_profile, alpha_fixes=archived_alpha,
                    layer_stacks=archived_stacks, hidden_bases={paths[path] for path in hidden & bases})
    manifest = {"kind": "warppalette", "version": 1, "tab": tab, "generation_scope": generation_scope,
                "active": relative_media(scratch, paths[active]) if active in bases else None,
                "applied": {relative_media(scratch, paths[base]): [
                    relative_media(scratch, paths[layer.path])
                    for layer in stacks.get(base, ()) if layer.path in revisions
                ] for base, revisions in applied.items() if base in bases}}
    project = scratch / "project.json"
    project.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    files = {"project.json": project, "palette.json": palette, "warp.warp": warp}
    files.update({relative_media(scratch, stored): source for source, stored in paths.items()})
    sizes = [path.stat().st_size for path in files.values()]
    check_sizes(zip(files, sizes))
    validate_names(files)
    with NamedTemporaryFile(prefix=".warppalette-", suffix=".tmp", dir=destination.parent, delete=False) as stream:
        staged = Path(stream.name)
    try:
        with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
            for name, path in files.items():
                archive.write(path, name, compress_type=ZIP_STORED if name.endswith(".png") else ZIP_DEFLATED)
        with staged.open("r+b") as stream:
            fsync(stream.fileno())
        staged.replace(destination)
    finally:
        staged.unlink(missing_ok=True)


def check_sizes(entries):
    total = 0
    for name, size in entries:
        if size <= 0 or size > FIXED.get(name, FILE_LIMIT):
            raise ValueError(f"{name} exceeds the project file limits or is empty.")
        total += size
        if total > TOTAL_LIMIT:
            raise ValueError("The project exceeds the 8 GiB uncompressed size limit.")


def validate_names(names):
    names = list(names)
    if len(names) > 16384 or len(set(name.casefold() for name in names)) != len(names) or not FIXED.keys() <= set(names):
        raise ValueError("The archive has missing, duplicate, or too many files.")
    for name in names:
        if name in FIXED:
            continue
        parts = name.split("/")
        if (len(parts) < 3 or parts[0] != "media" or len(parts[1]) != 32 or
                any(ch not in "0123456789abcdef" for ch in parts[1]) or not name.lower().endswith(".png") or
                any(not p or len(p) > 255 or p.endswith((" ", ".")) or PureWindowsPath(p).is_reserved() or
                    any(ord(ch) < 32 or ch in '\\:<>|"?*' for ch in p) for p in parts)):
            raise ValueError("The archive contains an invalid media path.")


def extract_project(source, destination):
    with ZipFile(source) as archive:
        entries = archive.infolist()
        validate_names(info.orig_filename for info in entries)
        check_sizes((info.filename, info.file_size) for info in entries)
        manifest = json.loads(archive.read("project.json"))
        if (not isinstance(manifest, dict) or manifest.get("kind") != "warppalette" or
                type(manifest.get("version")) is not int or manifest["version"] != 1):
            raise ValueError("This project format is unsupported.")
        for info in entries:
            path = destination.joinpath(*info.filename.split("/"))
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, path.open("xb") as dst:
                copyfileobj(src, dst)
    return manifest, {info.filename for info in entries if info.filename not in FIXED}


def validate_references(palette, manifest, media):
    def member(value):
        if not isinstance(value, str) or value.replace("\\", "/") not in media:
            raise ValueError("The project refers to missing or invalid media.")
        return value.replace("\\", "/")

    images = palette.get("images")
    if not isinstance(images, list):
        raise ValueError("The Palette image list is invalid.")
    bases = {}
    for item in images:
        if not isinstance(item, dict):
            raise ValueError("The Palette image entry is invalid.")
        base = member(item.get("path"))
        if base in bases:
            raise ValueError("The project repeats a Palette image.")
        root = item.get("root", "")
        if root:
            if not isinstance(root, str):
                raise ValueError("The Palette source folder is invalid.")
            root = root.replace("\\", "/")
            if not base.startswith(root + "/") or not root.startswith("media/"):
                raise ValueError("The Palette source folder is outside its embedded media.")
        layers = item.get("layers", [])
        if not isinstance(layers, list) or len(layers) > 64 or any(not isinstance(layer, dict) for layer in layers):
            raise ValueError("The Palette layer stack is invalid.")
        bases[base] = {member(layer.get("path")) for layer in layers}
    if "alpha_fixer" in palette:
        alpha = palette["alpha_fixer"]
        if not isinstance(alpha, dict) or not isinstance(alpha.get("images"), dict):
            raise ValueError("The transparency curves are invalid.")
        if any(member(reference) not in bases for reference in alpha["images"]):
            raise ValueError("A transparency curve refers to an unknown image.")
    active = manifest.get("active")
    if active is not None and member(active) not in bases:
        raise ValueError("The selected Palette image is invalid.")
    applied = manifest.get("applied")
    if not isinstance(applied, dict):
        raise ValueError("The Warp layer links are invalid.")
    for base, layers in applied.items():
        key = member(base)
        if key not in bases or not isinstance(layers, list) or any(member(layer) not in bases[key] for layer in layers):
            raise ValueError("A Warp layer link refers to an unknown Palette layer.")
    if type(manifest.get("tab")) is not int or manifest["tab"] not in (0, 1):
        raise ValueError("The saved editor tab is invalid.")
