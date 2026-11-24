from dataclasses import dataclass, replace
import json
import struct

@dataclass(frozen=True)
class Palette:
    colors: tuple
    locked: tuple = ()
    transparent: int | None = None

    def __post_init__(self):
        if not 1 <= len(self.colors) <= 256:
            raise ValueError("A palette must contain 1–256 entries.")
        for rgb in self.colors:
            if len(rgb) != 3 or any(type(c) is not int or not 0 <= c <= 255 for c in rgb):
                raise ValueError("Invalid palette RGB entry.")
        if not self.locked:
            object.__setattr__(self, "locked", (False,) * len(self.colors))
        if len(self.locked) != len(self.colors) or any(type(v) is not bool for v in self.locked):
            raise ValueError("Invalid palette locks.")
        t = self.transparent
        if t is not None and (type(t) is not int or not 0 <= t < len(self.colors)):
            raise ValueError("Invalid transparency index.")

    @classmethod
    def from_dict(cls, raw):
        if isinstance(raw, list):
            raw = {"colors": raw}
        if not isinstance(raw, dict) or not isinstance(raw.get("colors"), list):
            raise ValueError("Palette JSON must include a colors array.")
        return cls(tuple(tuple(rgb) for rgb in raw["colors"]),
                   tuple(raw.get("locked", ())), raw.get("transparent_index"))

    def to_dict(self):
        return {"version": 1, "colors": self.colors, "locked": self.locked,
                "transparent_index": self.transparent}

    def reordered(self, indices):
        positions = list(indices)
        t = positions.index(self.transparent) if self.transparent in positions else None
        return Palette(tuple(self.colors[i] for i in positions),
                       tuple(self.locked[i] for i in positions), t)

    def with_locked_color(self, rgb):
        return replace(self, colors=(*self.colors, rgb), locked=(*self.locked, True))

    def act(self, legacy=False):
        body = bytes(c for rgb in self.colors for c in rgb).ljust(768, b"\0")
        if legacy:
            return body
        return body + struct.pack(">HH", len(self.colors),
                                  65535 if self.transparent is None else self.transparent)

    @classmethod
    def from_act(cls, data):
        if len(data) not in (768, 772):
            raise ValueError("An ACT file must be 768 or 772 bytes.")
        count, t = struct.unpack(">HH", data[768:]) if len(data) == 772 else (256, 65535)
        if not 1 <= count <= 256:
            raise ValueError("The ACT color count must be 1–256.")
        return cls(tuple(tuple(data[i:i+3]) for i in range(0, count*3, 3)),
                   transparent=None if t == 65535 else t)

    @classmethod
    def read(cls, path):
        if path.suffix.lower() == ".act":
            return cls.from_act(path.read_bytes())
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8-sig")))

    def json_bytes(self):
        return (json.dumps(self.to_dict(), indent=2) + "\n").encode("utf-8")
