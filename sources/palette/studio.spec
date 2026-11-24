from pathlib import Path
from importlib.metadata import distribution
import sys

project = Path(SPECPATH)
notices = []
for component in ("Pillow", "numpy", "scipy", "PyInstaller"):
    installed = distribution(component)
    for file in installed.files or ():
        if "dist-info" not in file.parts[0]:
            continue
        relative = Path(*file.parts[1:])
        if relative.parts[0] == "licenses" or relative.name.startswith(("LICENSE", "COPYING")):
            notices.append((str(installed.locate_file(file)), str(Path("licenses", component, relative.parent))))
python_notice = Path(sys.base_prefix, "LICENSE.txt")
if python_notice.is_file():
    notices.append((str(python_notice), "licenses/CPython"))

a = Analysis(
    ["studio.py"], pathex=[str(project)],
    binaries=[("native/diffuse.dll", "native"), ("native/gpu.dll", "native")],
    datas=[("assets/studio.ico", "assets"), *notices],
    excludes=["pandas", "matplotlib", "tkinter", "IPython", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="CellPaletteStudio",
    icon="assets/studio.ico", console=False, upx=False, version="version_info.txt",
)
app = COLLECT(exe, a.binaries, a.datas, upx=False, name="CellPaletteStudio")
