from dataclasses import dataclass, fields, replace
from pathlib import Path
import re

from .dither_modes import DITHERS, NOISE_CHANNELS, PATTERN_ANGLES, PATTERN_MAPPING
from .gpu import ACCELERATION

ALGORITHMS = ("Median Cut", "Adaptive Octree", "CIELAB K-Means")
SCOPES = ("Per image", "All loaded images", "Fixed palette")

@dataclass(frozen=True)
class Settings:
    colors: int = 12
    algorithm: str = ALGORITHMS[0]
    scope: str = SCOPES[0]
    frequent: bool = True
    strict_palette: bool = False
    force_black: bool = False
    force_white: bool = False
    preserve_black: bool = True
    min_alpha: int = 192
    exclude_low_alpha: bool = True
    lock_alpha: bool = True
    double_opacity: bool = False
    solid_from: int = 75
    dither_enabled: bool = True
    dither: str = DITHERS[0]
    strength: int = 0
    seed: int = 0
    perturbation_range: int = 96
    pattern_mapping: str = PATTERN_MAPPING[0]
    pattern_scale: int = 1
    pattern_angle: str = PATTERN_ANGLES[0]
    pattern_x: int = 0
    pattern_y: int = 0
    noise_channels: str = NOISE_CHANNELS[0]
    serpentine: bool = True
    colored_only: bool = False
    exclude_ink: bool = True
    exclude_transparent: bool = True
    edge_barrier: bool = True
    alpha_tolerance: int = 4
    protect_ink: bool = True
    threshold: int = 46
    feather: int = 24
    ink_strength: int = 100
    ink_override: str = ""
    cleanup: bool = False
    min_region: int = 4
    speckles: int = 70
    smoothing: int = 0
    acceleration: str = ACCELERATION[0]
    blend_original: bool = False
    processed_mix: int = 100
    output_dir: str = ""
    relative: bool = True
    suffix: str = "_cel"
    export_act: bool = False
    export_json: bool = False
    act_dir: str = ""
    act_base: str = "MasterPalette"
    act_timestamp: bool = False
    per_image_palette: bool = False
    act_legacy: bool = False

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            raise ValueError("Settings must be a JSON object.")
        defaults = cls()
        values = {}
        limits = {"colors": (2, 256), "min_alpha": (1, 255), "solid_from": (1, 100),
                  "strength": (0, 100),
                  "seed": (0, 2**31-1), "perturbation_range": (1, 255),
                  "pattern_scale": (1, 16), "pattern_x": (-4096, 4096),
                  "pattern_y": (-4096, 4096), "alpha_tolerance": (0, 255),
                  "threshold": (0, 254), "feather": (0, 100),
                  "ink_strength": (0, 100), "min_region": (1, 4096),
                  "speckles": (0, 100), "smoothing": (0, 100), "processed_mix": (0, 100)}
        choices = {"algorithm": ALGORITHMS, "scope": SCOPES, "dither": DITHERS,
                   "pattern_mapping": PATTERN_MAPPING, "pattern_angle": PATTERN_ANGLES,
                   "noise_channels": NOISE_CHANNELS, "acceleration": ACCELERATION}
        for field in fields(cls):
            name = field.name
            default = getattr(defaults, name)
            v = raw.get(name, default)
            if type(v) is not type(default):
                raise ValueError(f"Invalid value for {name}.")
            if name in limits and not limits[name][0] <= v <= limits[name][1]:
                raise ValueError(f"{name} is outside its allowed range.")
            if name in choices and v not in choices[name]:
                raise ValueError(f"Unknown {name}.")
            values[name] = v
        if values["ink_override"] and not re.fullmatch(r"#[0-9a-fA-F]{6}", values["ink_override"]):
            raise ValueError("Ink override must be a hex RGB value such as #19151D.")
        for name in ("act_base", "suffix"):
            v = values[name]
            if re.search(r'[<>:"/\\|?*\x00-\x1f]', v) or len(v) > 100:
                raise ValueError(f"{name} contains invalid filename characters or is too long.")
        if not values["act_base"].strip(" ."):
            raise ValueError("Enter an ACT base filename.")
        return cls(**values)

    def available_directories(self):
        return replace(self, **{key: "" for key in ("output_dir", "act_dir")
                                if getattr(self, key) and not Path(getattr(self, key)).is_dir()})

    @property
    def adjusts_alpha(self):
        return self.double_opacity and not self.lock_alpha

    @property
    def active_dither_strength(self):
        return self.strength if self.dither_enabled else 0

    def palette_key(self):
        return (self.colors, self.algorithm, self.scope, self.frequent, self.force_black,
                self.force_white, self.min_alpha, self.exclude_low_alpha, self.protect_ink,
                self.threshold, self.feather, self.ink_strength, self.ink_override,
                self.preserve_black, self.strict_palette,
                self.solid_from if self.adjusts_alpha else None)

FACTORY = {
    "Flat Cel — No Dither": {},
    "Flat Cel — Minimal Dither": {"dither": DITHERS[4], "strength": 18},
    "Soft Cel — Diffusion": {"dither": DITHERS[1], "strength": 52},
    "Limited Palette — 8 Colors": {"colors": 8},
    "Master Palette — Locked": {"scope": SCOPES[2]},
    "Custom": None,
}
