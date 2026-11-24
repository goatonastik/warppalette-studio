# Cell Palette Studio

In version 1.13.3, **Settings → Check for Updates** shows a progress window while it checks, downloads, verifies, installs, and relaunches the app.

In version 1.13.2, adding images or merging lists selects and scrolls to the first usable new image. Adding a Warp image also focuses its new row.

In version 1.13.1, Warp Studio can send selected artwork as an independent Palette image, including into an empty image list. Use **Export image → Add as Palette image** in Warp Studio 1.9.4. For an overlay, choose **Add as Palette layer** with a same-size base selected in Palette.

In version 1.13.0, use **Merge Lists** to append one or more saved image lists to your current list. New images keep their layer stacks, base visibility, and per-image transparency curves. Existing images and the current processing settings are kept. Use **Save List** to save the combined list.

In version 1.12.0, use **File → Import as New Images** to add PNGs to the image list, or use **File → Import as Layers on Current Image** to add matching-size PNGs to the selected image. You can also drop PNGs directly onto the Layers tab or the image list. Select the base row and toggle **Visible** to hide or show it. Overlay layers can also be reordered, removed, and given independent opacity. The editor applies the palette to the composited image. Saving the image list preserves base visibility, the layer stack, and links to the original PNG files.

For a live handoff, open this app, select the base image, then in the Warp Studio Windows app use **Export image → Send to Cell Palette Studio**. The rendered PNG is added as the top layer. Keep the output dimensions equal to the base image. The first receiving window handles the transfer.

On Windows, **Settings → Check for Updates** verifies the latest GitHub release ZIP before closing, updating, and relaunching the app. Sign in using GitHub CLI or Git Credential Manager with access to the private repository.

A local, portable Windows 10 x64 desktop application for reducing PNG animation keyframes to reusable cel palettes. It preserves frame alignment and locks the original alpha by default. Use **Transparency Fixer** to inspect the alpha mask and adjust opacity per image or across the set. Preview and export use the same full-resolution engine.

## Launch

Extract the Windows x64 ZIP into a folder and double-click **CellPaletteStudio.exe**. Keep the executable and its `_internal` folder together. No Python installation is required. The build targets Windows 10 version 1809 or later on x64.

1. Add PNGs or drop a shot folder into the window.
2. Select **All loaded images** in **Palette scope** to generate one palette for a shot.
3. Adjust the color count, ink protection, and dithering while inspecting the comparison.
4. To reuse the palette in another shot, lock the entire palette or save it as ACT or JSON.
5. Choose **Process Selected** or **Process All**. Results default to a `CelFlat` folder.

See [User Guide](USER-GUIDE.md) for details. The `examples` folder includes an original keyframe, its processed counterpart, ACT and JSON palettes, and reusable settings presets.

## Build from source

Use x64 Python 3.12 or 3.13 and Microsoft Visual Studio 2022 Build Tools with the x64 C++ toolset. In PowerShell from the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build.ps1 -Python .\.venv\Scripts\python.exe -Zip
```

The build compiles `native/diffuse.dll`, uses PyInstaller to bundle the Qt and Python runtimes, and writes the portable folder and ZIP under `dist`. The tested build uses Python 3.12.14, PySide6 Essentials 6.8.3, Pillow 13.0.0, NumPy 2.5.5, SciPy 1.18.1, and PyInstaller 6.22.3.

For source development and verification:

```powershell
.\build-native.cmd
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe studio.py
```

The optional source CLI accepts PNGs and folders. Add `--shared` for a palette across the inputs, `--palette path.act` for a fixed palette, or `--preset path.json` for stored settings.

```powershell
.\.venv\Scripts\python.exe studio.py --cli "D:\Shots\Shot01" --shared --act
```

For GUI verification, run `studio.py --smoke-test <new-work-folder> examples/Sample-Keyframe.png` with Python, or pass the same arguments to the packaged executable. The test runs the actual window, asynchronous preview, and batch export and records the result and a screenshot in the work folder. Use a fresh work folder each time.

On a machine with Photoshop installed, run `.\tools\test-photoshop.ps1 -Python .\.venv\Scripts\python.exe` to verify that Photoshop preserves the sample PNG's alpha channel and imports both ACT variants in palette order.

See [Third-party components](THIRD-PARTY.md) for dependency notices.
