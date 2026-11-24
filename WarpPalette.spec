from importlib.metadata import distribution
from pathlib import Path
import re
import sys

root = Path(SPECPATH)
warp = root / "sources" / "warp"
palette = root / "sources" / "palette"
icon = root / "assets" / "warppalette.ico"
version = re.search(r'^VERSION = "(\d+\.\d+\.\d+)"', (root / "warppalette.py").read_text(),
                    re.MULTILINE)[1]
name = "WarpPaletteStudio"
version_file = Path(workpath) / "windows-version.txt"
file_version = tuple(map(int, version.split("."))) + (0,)
version_file.write_text(f"""
VSVersionInfo(
    ffi=FixedFileInfo(filevers={file_version}, prodvers={file_version},
                      mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904b0', [
        StringStruct('FileDescription', 'WarpPalette Studio'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('ProductName', 'WarpPalette Studio'),
        StringStruct('ProductVersion', '{version}'),
        StringStruct('OriginalFilename', '{name}.exe')])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")

data = [(str(file), "sources/warp") for file in warp.iterdir()
        if file.suffix in (".js", ".html", ".css", ".ico") or file.name == "ag-psd-LICENSE.txt"]
data += [(str(icon), "assets"),
         (str(palette / "examples"), "sources/palette/examples")]
for package in ("Pillow", "numpy", "scipy", "PyInstaller", "PySide6-Addons"):
    installed = distribution(package)
    for file in installed.files or ():
        if "dist-info" in file.parts[0]:
            relative = Path(*file.parts[1:])
            if relative.parts[0] == "licenses" or relative.name.startswith(("LICENSE", "License", "COPYING")):
                data.append((str(installed.locate_file(file)), str(Path("licenses", package, relative.parent))))
python_notice = Path(sys.base_prefix, "LICENSE.txt")
if python_notice.is_file():
    data.append((str(python_notice), "licenses/CPython"))

a = Analysis(
    [str(root / "warppalette.py")], pathex=[str(palette)],
    binaries=[(str(palette / "native" / file), "native") for file in ("diffuse.dll", "gpu.dll")],
    datas=data,
    excludes=["pandas", "matplotlib", "tkinter", "IPython", "pytest", "__main__"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name,
          icon=str(icon), console=False, upx=False, version=str(version_file))
app = COLLECT(exe, a.binaries, a.datas, upx=False, name=name)
