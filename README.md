# WarpPalette Studio

WarpPalette Studio combines image warping and palette editing in a single Windows app. Work in either editor and save both sets of edits in a portable `.warppalette` project.

Download the Windows x64 ZIP from [GitHub Releases](https://github.com/goatonastik/warppalette-studio/releases), extract it, and run `WarpPaletteStudio.exe`. The in-app updater checks the synced OneDrive release folder.

[Usage and build notes](PROTOTYPE.md)

## Initial project plan

23 November 2026 · First prototype target 0.1.0

Version 0.2.0 adds `.warppalette` projects. A project holds one editable Warp canvas and the Palette workspace, with the source images and applied layers embedded. Reopening restores the link between a Palette frame and its last applied Warp layer.

WarpPalette Studio will let you open a shot, align a keyframe in Warp, apply a palette, and reopen both sets of edits in one Windows window. This workspace contains the implementation plan, the two source baselines, the published apps for comparison, and the materials for the first prototype.

## The editing workflow

1. Open an original frame and its painted keyframe. The shot list keeps the same frame selected as you switch between **Warp** and **Palette**.
2. In Warp, align the painting with guides and pins. **Apply warp** puts the full-resolution artwork into a named layer on that frame. Applying a later adjustment updates the same layer in place, preserving its opacity, visibility, and stack position.
3. In Palette, inspect the composited result, choose a per-frame or shared palette, and export the selected frame or the shot. The default preserves alpha. A palette change can be previewed without rerunning the warp.
4. Save the project, move it to another folder, and reopen it. The original artwork, editable pins, layers, transparency curves, and palette settings travel together.

## Integration design

Use the existing Palette Qt window as the first host. It already owns the shot list, layers, workers, preview, and batch exporter. Embed Warp’s local HTML/JavaScript editor in a Qt WebEngine view. This keeps Warp’s mesh renderer, guides, PSD support, and controls, and lets Palette use its existing Python and native processing code. Confirm the choice with a packaged prototype before migrating the rest of the UI.

| Component | Starting point | Required change |
| --- | --- | --- |
| Window and commands | `sources/palette/studio.py`, `celstudio/gui.py`, `workspace.py` | One active frame and project, two editing views. Route shortcuts to the focused editor. Coordinate save, undo, and close across both. |
| Warp editor | `sources/warp/studio.js`, `warp.js`, `layers.js`, `guides.js`, `brush.js` | Load local assets from disk. Adapt the desktop calls currently implemented by `desktop/Program.cs` and `RecentProjects.cs`, including recent files, save confirmation, and dirty state. Keep the renderer and project reader. |
| Applying a warp | Warp’s PNG export and Palette’s `LayerTools.add_layers` | The current named pipe sends to the first listening Palette window. Bind the new action to a project, frame, layer, and warp revision. Keep the dimension and layer-limit checks. A selection change, retry, or late result must never attach artwork to the wrong frame. |
| Pixels and processing | `celstudio/engine.py`, `batch.py`, `palette.py`, `alpha.py`, `native/` | Use the host bridge for commands and acknowledgments. Stage full-resolution lossless RGBA in a project-owned file with a fresh revision path. Existing path-based caches then see changed pixels. Background jobs consume a consistent revision. |
| Document storage | Warp project reader and Palette’s `celstudio/session.py` | Introduce a versioned project container with stable frame/layer IDs, embedded sources, editable Warp state, Palette layer order, base visibility, shared and per-frame settings, and rendered revisions. Use the existing readers to import older files. |

Use original-canvas coordinates for applying a warp. Show the target frame dimensions before committing and report mismatches without resizing or partially changing the stack. Keep alignment guides out of the applied artwork by default. Preserve an existing render until its replacement is complete. A save must include pending Warp edits even when the displayed Palette layer still represents the last applied warp. Track those revisions separately and indicate unapplied changes on reopen.

For existing Palette image lists, resolve relative and absolute references and sibling `.layers` files from the list’s original location. Let the user relink missing artwork. Copy resolved sources into the combined project on save. Write a complete temporary project beside the destination, validate it, and replace the previous save only after success. Keep the combined app’s preferences, recent files, and release identity distinct from both originals.

## Delivery sequence

| Milestone | Work | Acceptance check |
| --- | --- | --- |
| 1 · One-window prototype, 0.1.0 | Open the bundled editor in a Qt tab beside the existing Palette workflow. Move one pin on a transparent keyframe, apply it, and export with a fixed palette. Bundle the prototype early. | An extracted Windows x64 package completes the workflow offline. Check canvas dimensions, transparency and partially transparent edges against standalone Warp followed by standalone Palette. Exercise WebGL and software rendering. Record launch time, memory, and package size. |
| 2 · Editable project | Implement stable IDs, applied revisions, save/open, dirty-state acknowledgment and undo of an apply. | Save with unapplied edits, move the project, reopen, adjust the same pin, and reapply to the same layer. Test two open projects, switching frames during processing, canceling a save, and retrying an interrupted apply. |
| 3 · Compatibility and shot processing | Import Warp schemas 1 and 2, Palette image-list versions 1–3, PNGs, supported raster PSDs, ACT/JSON palettes, and presets. Connect shared palettes, locked colors, alpha curves, and batch export. | Compare outputs with the reference apps using identical inputs, settings, and rendering backends. Test layer order and visibility, a hidden base, PSD export, PNG dimensions and alpha, palette order, and shot-wide output naming. |
| 4 · First release, target 1.0.0 | Finish menus and shortcuts, help, recovery, version metadata, dependencies, notices, and clean-machine packaging. Resolve a combined update channel before enabling either inherited updater. | Claude reviews the changed code. Verify fixes, run regressions and an offline Windows x64 launch, extract and test the final ZIP, then publish it under `C:\Users\Laptop\OneDrive\Codex Releases\WarpPalette Studio\`. Compare the published and tested hashes. The executable and supporting files sit at the ZIP root. |

The first technical decision is whether the packaged Qt host reproduces the existing renderer’s output and desktop file behavior. Qt WebChannel calls are asynchronous, so save and close need explicit success or failure replies. Qt WebEngine also needs its helper executable, resources, and locales in the package. If the Qt host fails those checks, evaluate the existing WebView2 host with a local Palette worker and a Palette UI inside that same window before committing to a renderer change. [Qt WebChannel API](https://doc.qt.io/qt-6/qtwebchannel-javascript.html) · [Qt WebEngine deployment](https://doc.qt.io/qt-6/qtwebengine-deploying.html)

## Materials gathered for the prototype

The entries under `reference/` describe local comparison materials. The build uses the editor source and assets under `sources/`.

| Location in this project | Contents and provenance |
| --- | --- |
| [Warp source](sources/warp/README.md) | Warp Studio **1.9.3** from `C:\WarpTool`. The tracked file set matches the local release checkout at `b5b7d1820f8c09c134c5c3d81915b73b7026071f`. Includes the web and Windows hosts, build scripts, embedded sample, ag-psd bundle, and notice. |
| [Palette source](sources/palette/README.md) and [user guide](sources/palette/USER-GUIDE.md) | Cell Palette Studio **1.13.0** from `C:\Image Palette App`. The tracked file set matches the local release checkout at `ecf8a4064cac04a020d8a5ca2fab2cdcd0d400f0`. Includes native source, both release-matched DLLs, tests, GUI smoke runner, examples, packaging, and notices. |
| `reference/releases/` | Both original Windows x64 ZIPs. Each local SHA-256 matches the corresponding published OneDrive ZIP. Extract into separate folders to compare behavior. |
| `reference/fixtures/` and [Palette examples](sources/palette/examples/) | Editable Warp files in both schemas, a two-layer raster PSD, Palette lists v1–3 with their PNGs, a transparent sample keyframe, expected output, ACT/JSON palettes, and presets. The v3 list hides the base and keeps a partially opaque overlay. |
| `reference/sdk/` | Original Microsoft WebView2 SDK 1.0.3719.77 and the Windows x64 PySide6-Addons 6.8.3 wheel for the Qt host. Verified the wheel’s SHA-256 against PyPI and inspected it for WebEngine, WebChannel, helper, and resources. [PyPI release files](https://pypi.org/project/PySide6-Addons/6.8.3/#files) |
| `reference/inventory.csv` | Project-relative path, byte count, SHA-256, and origin for each gathered source, package, and fixture. |

The verified Python interpreter on this PC is `C:\Users\Laptop\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe` (3.12.14). The existing Palette dependencies are in `C:\Image Palette App\.deps`. Visual Studio 2022 Build Tools with the x64 C++ toolset is installed. For the prototype, put Essentials, Addons and Shiboken 6.8.3 in one isolated Python environment. Keep the existing NumPy 2.5.5, SciPy 1.18.1, Pillow 13.0.0 and PyInstaller 6.22.3 versions for the first comparison.

## Baseline verification

- All **32** Palette processing and session tests passed from the gathered source, including the DirectCompute comparison and CPU fallback tests.
- Building the portable Warp editor from the gathered source reproduced the published desktop package’s `app/index.html` byte for byte. This verifies the editor bundle. Interactive rendering in the proposed Qt host is the first prototype test.
- The Palette 1.13.0 executable and the gathered source produced identical decoded RGBA for the sample keyframe using the settings in `tools/make_examples.py`. The older bundled `Sample-Cel.png` differs at **60 RGB pixels**, with identical alpha. Use [the verified 1.13.0 output](reference/fixtures/palette/baseline-cel-1.13.0.png) for regression comparisons. The generated ACT matched the bundled ACT byte for byte.
- The new v2 and v3 list fixtures round-tripped through the original Palette reader/writer. The PSD fixture’s dimensions and layer names round-tripped through Warp’s bundled ag-psd library.
- Claude reviewed the proposed architecture. The prototype checks above incorporate its findings on asynchronous save completion, stable IDs, cached renders, and differences between the two browser hosts. The combined application and its release are future milestones.
