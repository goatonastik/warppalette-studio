"""Generate a repeatable cel artwork fixture and corresponding example outputs."""
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from celstudio.engine import FrameCache, generate, process
from celstudio.settings import ALGORITHMS, FACTORY, SCOPES, Settings


def cel():
    factor = 3
    w, h = 640, 560
    image = Image.new("RGBA", (w*factor, h*factor))
    draw = ImageDraw.Draw(image)

    def poly(points, fill, outline="#211b28", thickness=5):
        points = [(x*factor, y*factor) for x, y in points]
        draw.polygon(points, fill)
        if outline:
            draw.line(points+[points[0]], fill=outline, width=thickness*factor, joint="curve")

    def ellipse(box, fill, outline=None, thickness=1):
        draw.ellipse(tuple(v*factor for v in box), fill, outline, thickness*factor)

    def line(points, fill, thickness):
        draw.line([(x*factor,y*factor) for x,y in points], fill=fill,
                  width=thickness*factor, joint="curve")

    # A portrait with flat garments, shaded skin, colored ink, and alpha-soft edges.
    poly([(127,511),(151,431),(203,398),(257,382),(303,397),(357,383),(441,408),
          (482,454),(507,511),(430,531),(211,531)], "#406966")
    poly([(127,511),(153,435),(205,405),(259,394),(271,420),(231,530),(179,526)], "#729d92")
    poly([(349,402),(387,395),(438,411),(482,454),(507,511),(430,531),(392,530)], "#325251")
    poly([(251,376),(263,322),(336,323),(359,380),(382,401),(351,442),(307,468),
          (275,449),(232,407)], "#b77461")
    poly([(244,398),(283,428),(308,465),(278,445),(258,469),(213,413)], "#e3c6a0")
    poly([(310,464),(350,426),(365,393),(409,409),(372,468),(349,453),(329,481)], "#d2ad88")
    ellipse((203,89,421,379), "#271c2c", "#14131c", 6)
    ellipse((202,212,256,303), "#c3816a", "#271c2c", 5)
    ellipse((361,212,412,302), "#b0725e", "#271c2c", 5)
    ellipse((224,128,394,378), "#281d28", "#211b28", 4)
    pixels = np.empty((h*factor, w*factor, 4), dtype=np.uint8)
    x, y = np.meshgrid(np.arange(w*factor)/factor, np.arange(h*factor)/factor)
    weight = np.exp(-(((x-261)/145)**2 + ((y-199)/208)**2))
    for c, (dark, light) in enumerate(zip((168,98,91), (253,197,155))):
        pixels[..., c] = np.rint(dark+(light-dark)*weight)
    pixels[..., 3] = 255
    skin = Image.fromarray(pixels)
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).ellipse((230*factor, 135*factor, 388*factor, 371*factor), fill=255)
    image.paste(skin, (0, 0), mask)
    poly([(220,243),(205,207),(201,161),(227,109),(272,76),(324,67),(375,98),
          (407,150),(408,193),(385,231),(364,207),(350,168),(312,145),(281,185),
          (232,198)], "#352b41", "#17141c")
    poly([(204,173),(214,137),(242,104),(283,81),(322,78),(364,101),(387,129),
          (347,117),(304,107),(261,125),(231,151)], "#53405a", None)
    line([(217,189),(249,169),(276,143),(312,118),(345,125)], "#77607c", 3)
    line([(238,228),(250,221),(264,220),(279,222)], "#2a1e2b", 4)
    line([(324,224),(340,219),(359,222),(369,229)], "#2a1e2b", 4)
    poly([(238,249),(249,241),(265,239),(282,248),(266,255),(250,256)], "#ead1b2", "#2d212c", 3)
    poly([(320,247),(335,238),(350,239),(367,248),(350,255),(335,255)], "#e3c5a8", "#2d212c", 3)
    ellipse((252,241,269,256), "#18141c")
    ellipse((336,240,352,255), "#18141c")
    ellipse((256,243,260,247), "#fff2d8")
    ellipse((339,243,343,247), "#fff2d8")
    line([(300,247),(293,278),(310,280)], "#9d655c", 3)
    line([(276,315),(294,319),(312,319),(330,311)], "#633944", 3)
    line([(291,328),(308,329),(318,325)], "#be7c70", 3)
    ellipse((205,288,223,307), "#e2b674", "#493043", 3)
    ellipse((392,285,409,304), "#e2b674", "#493043", 3)
    line([(166,460),(187,442),(201,438)], "#c1c5a1", 3)
    line([(396,441),(420,452),(441,480)], "#799d8c", 3)
    poly([(309,467),(321,486),(310,505),(296,486)], "#d7ac6e", "#2b353b", 3)
    return image.resize((w, h), Image.Resampling.LANCZOS)


def icon(path):
    image = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((4, 4, 123, 123), radius=26, fill="#202730", outline="#5e7680", width=3)
    for box, color in zip(((22,22,61,61),(67,22,106,61),(22,67,61,106),(67,67,106,106)),
                          ("#8be9d9", "#ecbb90", "#a7748a", "#456e74")):
        draw.rounded_rectangle(box, radius=9, fill=color)
    image.save(path, sizes=[(16,16),(32,32),(48,48),(64,64),(128,128)])


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    folder = root / "examples"
    folder.mkdir(exist_ok=True)
    (root / "assets").mkdir(exist_ok=True)
    icon(root / "assets" / "studio.ico")
    source = folder / "Sample-Keyframe.png"
    cel().save(source)
    cache = FrameCache()
    settings = replace(Settings(), algorithm=ALGORITHMS[2])
    palette = generate([source], settings, cache)
    result = process(cache.load(source), palette, settings)
    Image.fromarray(result.rgba).save(folder / "Sample-Cel.png")
    (folder / "Sample-Palette.act").write_bytes(palette.act())
    (folder / "Sample-Palette.json").write_bytes(palette.json_bytes())
    for name, config in (("Flat-Cel", FACTORY["Flat Cel — No Dither"]),
                         ("Soft-Cel", FACTORY["Soft Cel — Diffusion"]),
                         ("Limited-8", FACTORY["Limited Palette — 8 Colors"]),
                         ("Master-Locked", {"scope": SCOPES[2]})):
        profile = {"version": 1, "settings": asdict(replace(settings, **config))}
        if name == "Master-Locked":
            profile["palette"] = palette.to_dict()
        (folder / (name + ".json")).write_text(json.dumps(profile, indent=2), encoding="utf-8")
