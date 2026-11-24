from dataclasses import dataclass
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from time import monotonic

from .alpha import AlphaFixes
from .batch import Input

LIST_KIND = "cell-palette-image-list"
STARTUP_MODES = ("Start with defaults", "Use last used settings", "Load from file")


@dataclass(frozen=True)
class ImageRow:
    item: Input
    thumbnail: object
    metadata: str
    status: str


@dataclass(frozen=True)
class Layer:
    path: Path
    visible: bool = True
    opacity: int = 100
    name: str = ""


@dataclass(frozen=True)
class EditState:
    rows: tuple
    settings: object
    fixed: object
    locked: tuple
    generation_scope: str
    alpha_fixes: AlphaFixes = AlphaFixes()
    layer_stacks: tuple = ()
    hidden_bases: frozenset = frozenset()


class EditHistory:
    def __init__(self, initial):
        self.states = [initial]
        self.index = 0
        self.group = None
        self.last_edit = 0

    def record(self, state, group=None):
        if state == self.states[self.index]:
            return
        now = monotonic()
        del self.states[self.index + 1:]
        if self.index and group is not None and group == self.group and now - self.last_edit < 0.65:
            self.states[self.index] = state
            if self.states[self.index] == self.states[self.index - 1]:
                self.states.pop()
                self.index -= 1
        else:
            self.states.append(state)
            if len(self.states) > 81:
                self.states.pop(0)
            self.index = len(self.states) - 1
        self.group, self.last_edit = group, now

    def can_step(self, offset):
        return 0 <= self.index + offset < len(self.states)

    def step(self, offset):
        if not self.can_step(offset):
            return None
        self.index += offset
        self.group = None
        return self.states[self.index]


def read_document(path):
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("Expected a Cell Palette Studio JSON file.")
    return raw


def read_image_list(path, raw):
    if raw.get("kind") != LIST_KIND or raw.get("version") not in (1, 2, 3) or not isinstance(raw.get("images"), list):
        raise ValueError("Choose a Cell Palette Studio image list.")
    items = {}
    for entry in raw["images"]:
        if (not isinstance(entry, dict) or not isinstance(entry.get("path"), str)
                or not entry["path"] or not isinstance(entry.get("root", ""), str)):
            raise ValueError("The image list contains an invalid file reference.")
        image = (path.parent / entry["path"]).resolve()
        if image.suffix.lower() != ".png":
            raise ValueError("Image lists can only contain PNG references.")
        root = (path.parent / entry["root"]).resolve() if entry.get("root") else None
        if root is not None and not image.parent.is_relative_to(root):
            raise ValueError(f"Invalid source folder for {image.name}.")
        items.setdefault(image, Input(image, root))
    return tuple(items.values()), raw.get("profile")


def read_layer_stacks(path, raw):
    stacks = {}
    for entry in raw["images"]:
        items = entry.get("layers", [])
        if not isinstance(items, list) or len(items) > 64:
            raise ValueError("The image list contains an invalid layer stack.")
        if not items:
            continue
        base = (path.parent / entry["path"]).resolve()
        layers = []
        for item in items:
            if (not isinstance(item, dict) or not isinstance(item.get("path"), str)
                    or not item["path"] or type(item.get("visible")) is not bool
                    or type(item.get("opacity")) is not int or not 0 <= item["opacity"] <= 100
                    or not isinstance(item.get("name", ""), str)):
                raise ValueError("The image list contains an invalid layer.")
            source = (path.parent / item["path"]).resolve()
            if source.suffix.lower() != ".png":
                raise ValueError("Layers can only contain PNG references.")
            layers.append(Layer(source, item["visible"], item["opacity"], item.get("name", "")))
        stacks.setdefault(base, tuple(layers))
    return stacks


def read_hidden_bases(path, raw):
    hidden = set()
    for entry in raw["images"]:
        visible = entry.get("base_visible", True)
        if type(visible) is not bool:
            raise ValueError("The image list contains an invalid base visibility setting.")
        if not visible:
            hidden.add((path.parent / entry["path"]).resolve())
    return frozenset(hidden)


def save_image_list(path, inputs, profile=None, *, alpha_fixes=None, layer_stacks=None, hidden_bases=()):
    def reference(target):
        return str(target.relative_to(path.parent)) if target.is_relative_to(path.parent) else str(target)

    def layer_reference(target):
        if target.is_relative_to(path.parent) or not target.is_file():
            return reference(target)
        folder = path.with_name(path.stem + ".layers")
        folder.mkdir(exist_ok=True)
        with target.open("rb") as source:
            digest = file_digest(source, "sha256").hexdigest()
            destination = folder / (digest + ".png")
            if not destination.exists():
                source.seek(0)
                with NamedTemporaryFile(prefix=".layer-", suffix=".tmp", dir=folder, delete=False) as stream:
                    temp = Path(stream.name)
                    try:
                        copyfileobj(source, stream)
                        stream.close()
                        temp.replace(destination)
                    finally:
                        stream.close()
                        temp.unlink(missing_ok=True)
        return reference(destination)

    entries = []
    for item in inputs:
        entry = {"path": reference(item.path)}
        if item.root is not None:
            entry["root"] = reference(item.root)
        if item.path in hidden_bases:
            entry["base_visible"] = False
        layers = layer_stacks.get(item.path, ()) if layer_stacks else ()
        if layers:
            entry["layers"] = [{"path": layer_reference(layer.path), "visible": layer.visible,
                                "opacity": layer.opacity, "name": layer.name} for layer in layers]
        entries.append(entry)
    version = 3 if any("base_visible" in entry for entry in entries) else 2 if any("layers" in entry for entry in entries) else 1
    raw = {"kind": LIST_KIND, "version": version, "images": entries}
    if profile is not None:
        raw["profile"] = profile
        if alpha_fixes is not None and alpha_fixes != AlphaFixes():
            raw["alpha_fixer"] = alpha_fixes.to_list_data(path.parent)
    payload = json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
    with NamedTemporaryFile(prefix=".celstudio-list-", suffix=".tmp", dir=path.parent,
                            delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_text(payload, encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
