from dataclasses import asdict, dataclass, replace

import numpy as np


IDENTITY = ((0, 0), (255, 255))
ALPHA_SCOPES = ("Current image", "Whole set")


@dataclass(frozen=True)
class AlphaCurve:
    enabled: bool = False
    points: tuple = IDENTITY

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict) or type(raw.get("enabled")) is not bool:
            raise ValueError("Invalid Transparency Fixer settings.")
        points = raw.get("points")
        if (not isinstance(points, list) or not 2 <= len(points) <= 256
                or any(not isinstance(p, list) or len(p) != 2
                       or any(type(v) is not int or not 0 <= v <= 255 for v in p)
                       for p in points)):
            raise ValueError("Invalid transparency curve points.")
        points = tuple(map(tuple, points))
        if (points[0] != IDENTITY[0] or points[-1] != IDENTITY[-1]
                or any(x1 >= x2 or y1 > y2
                       for (x1, y1), (x2, y2) in zip(points, points[1:]))):
            raise ValueError("Invalid transparency curve points.")
        return cls(raw["enabled"], points)


def alpha_lookup(points):
    inputs, outputs = zip(*points)
    return np.rint(np.interp(np.arange(256), inputs, outputs)).astype(np.uint8)


@dataclass(frozen=True)
class AlphaFixes:
    scope: str = ALPHA_SCOPES[0]
    shared: AlphaCurve = AlphaCurve()
    images: tuple = ()

    def for_image(self, path):
        if self.scope == ALPHA_SCOPES[1]:
            return self.shared
        return next((curve for source, curve in self.images if source == path), AlphaCurve())

    def update(self, path, curve):
        if self.scope == ALPHA_SCOPES[1]:
            return replace(self, shared=curve)
        images = dict(self.images)
        if curve == AlphaCurve():
            images.pop(path, None)
        else:
            images[path] = curve
        return replace(self, images=tuple(images.items()))

    def enabled_curves(self, paths):
        candidates = ((path, self.shared) for path in paths) if self.scope == ALPHA_SCOPES[1] else self.images
        return {path: curve.points for path, curve in candidates if curve.enabled}

    def to_list_data(self, directory):
        return {"scope": self.scope, "shared": asdict(self.shared),
                "images": {str(path.relative_to(directory) if path.is_relative_to(directory) else path):
                           asdict(curve) for path, curve in self.images}}

    @classmethod
    def from_list_data(cls, raw, directory, paths):
        if (not isinstance(raw, dict) or raw.get("scope") not in ALPHA_SCOPES
                or not isinstance(raw.get("images"), dict)):
            raise ValueError("Invalid Transparency Fixer settings.")
        paths = set(paths)
        images = {}
        for reference, data in raw["images"].items():
            path = (directory / reference).resolve()
            if path in paths:
                images[path] = AlphaCurve.from_dict(data)
        return cls(raw["scope"], AlphaCurve.from_dict(raw.get("shared")), tuple(images.items()))
