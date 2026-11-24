NONE = "None"
FLOYD = "Floyd–Steinberg"
ATKINSON = "Atkinson"
JARVIS = "Jarvis–Judice–Ninke"
BAYER = {"Bayer 2×2": 2, "Bayer 4×4": 4, "Bayer 8×8": 8, "Bayer 16×16": 16}
WHITE_NOISE = "Noise / Random"
GAUSSIAN_NOISE = "Gaussian noise"
TRIANGULAR_NOISE = "Triangular noise"
GRADIENT_NOISE = "Interleaved gradient noise"
BLUE_NOISE = "Blue noise (void and cluster)"
DOTS = "Clustered dots"
DIAMONDS = "Diamond dots"
LINE = "Line screen"
CROSSHATCH = "Crosshatch screen"

KERNELS = {
    FLOYD: (16, ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1))),
    ATKINSON: (8, ((1, 0, 1), (2, 0, 1), (-1, 1, 1), (0, 1, 1),
                   (1, 1, 1), (0, 2, 1))),
    JARVIS: (48, ((1, 0, 7), (2, 0, 5), (-2, 1, 3), (-1, 1, 5),
                   (0, 1, 7), (1, 1, 5), (2, 1, 3), (-2, 2, 1),
                   (-1, 2, 3), (0, 2, 5), (1, 2, 3), (2, 2, 1))),
    "Stucki": (42, ((1, 0, 8), (2, 0, 4), (-2, 1, 2), (-1, 1, 4),
                      (0, 1, 8), (1, 1, 4), (2, 1, 2), (-2, 2, 1),
                      (-1, 2, 2), (0, 2, 4), (1, 2, 2), (2, 2, 1))),
    "Burkes": (32, ((1, 0, 8), (2, 0, 4), (-2, 1, 2), (-1, 1, 4),
                      (0, 1, 8), (1, 1, 4), (2, 1, 2))),
    "Sierra": (32, ((1, 0, 5), (2, 0, 3), (-2, 1, 2), (-1, 1, 4),
                      (0, 1, 5), (1, 1, 4), (2, 1, 2), (-1, 2, 2),
                      (0, 2, 3), (1, 2, 2))),
    "Two-row Sierra": (16, ((1, 0, 4), (2, 0, 3), (-2, 1, 1), (-1, 1, 2),
                              (0, 1, 3), (1, 1, 2), (2, 1, 1))),
    "Sierra Lite": (4, ((1, 0, 2), (-1, 1, 1), (0, 1, 1))),
}
PATTERNS = (*BAYER, DOTS, DIAMONDS, LINE, CROSSHATCH, BLUE_NOISE)
NOISE = (WHITE_NOISE, GAUSSIAN_NOISE, TRIANGULAR_NOISE, GRADIENT_NOISE)
DITHER_GROUPS = ((NONE,), tuple(KERNELS), PATTERNS, NOISE)
PATTERN_MAPPING = ("RGB perturbation", "Palette-pair blending")
PATTERN_ANGLES = ("0°", "45°", "90°", "135°", "180°", "225°", "270°", "315°")
NOISE_CHANNELS = ("Independent RGB", "Shared RGB")

# Keep existing profile names, including the original smoke-test indices.
DITHERS = (NONE, FLOYD, ATKINSON, JARVIS, *tuple(BAYER)[:3], WHITE_NOISE,
           *tuple(KERNELS)[3:], *PATTERNS[3:], *NOISE[1:])
