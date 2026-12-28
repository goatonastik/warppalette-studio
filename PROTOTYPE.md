# WarpPalette Studio 0.3.12

## Create a control layer

In Warp, click **New control layer**. **Blank** is selected every time. Press **Enter** to draw on a transparent layer, or choose a render mode and preview the result. Choose a single artwork layer or **Visible artwork** to combine visible layers without including existing controls. A single layer uses its artwork at full opacity, even when hidden.

| Mode | Use |
| --- | --- |
| Edges | Trace contrast and transparency changes with thin white lines. |
| Silhouette | Fill the subject using its alpha mask. For opaque images, adjust Detail to separate a simple corner-connected background. |
| Outline | Keep only the silhouette boundary. |
| Lineart | Extract dark strokes from lighter surroundings. |
| Depth | Estimate relative depth locally. Near surfaces are light by default. Invert to reverse the shading. |
| Surface normals | Estimate surface direction from depth. Adjust Detail to change relief. |

Click **Create layer** to add the result above the stack. Press **D** to draw, **E** to erase or **Ctrl+Z** to undo. The result is an editable snapshot of the warped artwork. Create another layer after changing the source. Processing uses up to 4 megapixels and 2560 pixels per side, then fits the result to the project canvas. Depth and normals are estimates and may need touch-ups on flat artwork.

Use **Options → Warp Cursor Options** to set the control brush and eraser cursors independently. The brush defaults to a crosshair and the eraser defaults to a circle sized to its stroke. Each tool has its own width, softness, and smoothing.

## Run the Windows x64 prototype

1. Extract the ZIP and open `WarpPaletteStudio.exe`. Keep the executable beside its `_internal` folder.
2. In **Palette**, import a base PNG and select it.
3. In **Warp**, open an image or a `.warp` project with the same canvas dimensions. If the project has layers, select the artwork you want to apply. Use **Add pin** and drag a pin to align the artwork.
4. Choose **Apply Warp to Selected Frame** from the top of the window. The full-resolution active artwork appears in Palette as **Warped artwork**. Applying again during the same session updates that layer where it sits, retaining its opacity and visibility.
5. In Palette, choose or import a palette and use **Process Selected** or **Process All** to export PNGs.

## Send a frame from Premiere Pro

Install the companion **WarpPalette Premiere Panel** 0.3.2 or later for Premiere Pro 2023, 2024, or 2025 on Windows. In Premiere, use **Window → Extensions → WarpPalette**, position the timeline playhead, and click **Send Frame to WarpPalette**. The frame opens at its PNG dimensions in a new WarpPalette tab. Leave WarpPalette open for immediate delivery or open it later to receive a queued frame. If automatic export fails, use **Export Frame** in Premiere’s Program Monitor, save as PNG, then click **Send exported PNG** in the panel.

To install the panel on another Windows PC, close Premiere. Move any previous `com.warppalette.premiere` folder outside `extensions`, then extract the signed panel ZIP into a fresh `%APPDATA%\Adobe\CEP\extensions\com.warppalette.premiere` folder. The manifest should be at `com.warppalette.premiere\CSXS\manifest.xml`. Keep the downloaded archive outside the installed folder. Reopen Premiere and run WarpPalette Studio on the same PC and Windows account to receive the frames.

## Project tabs

Use **+** after the last tab to start a new project. Use Open or drop an image on the tab bar to open a separate tab. Each tab has its own Warp and Palette editors. Use **Workspace → Undo Tab Action** or press **Ctrl+Alt+Z** to undo opening or closing a tab. **Workspace → Reopen Closed Tabs** restores individual tabs with their edits and editor history during the current session. **Ctrl+Z** stays assigned to editor Undo by default.

## Export locations and Palette Layers

Both editors share recent and favorite export folders. Type a folder path or click **Browse** in the export dialog. Use **Add favorite** to keep the current folder in the shared list. Palette keeps the **Preview** tab visible after receiving artwork from Warp. Its separate **Layers** panel can be moved like Warp's panel. Toggle visibility in each row and drag overlay layers to reorder them.

Leave **Custom file name** blank to use the suggested name. Text entered in **Append to file name** goes immediately before the extension. Include a space, hyphen, or underscore if you want one between the name and the appended text. The append field starts blank for each export.

Use the top-right actions in either editor to export the full image, export the selected layer, or send a layer or file to the other editor. A layer is added to the destination’s current image. A file carries its artwork layers as a separate image in Palette or opens them as a new Warp document. Warp asks before replacing unsaved Warp edits. File transfers preserve layer order, names, visibility, and opacity. Palette uses normal blending, and Warp control layers stay in Warp.

Palette’s preset chooser sits in the center of its toolbar. Drag the handle on a section in either editor. Drop on **Top** or **Bottom** to start a row, or **Left** or **Right** to start a column. Use **Add to column** or **Add to row** to join an existing group. Palette saves its layout and offers **Options → Reset Palette layout**.

Transfers append ` - warp` or ` - palette` to the receiving name. The suggested export filename uses the original stem. **Options → Open folder after export** opens the output folder after successful exports and is on by default.

For an aligned Warp export, use **Bounds → Match layer frame** and select the reference under **Set image resolution to same as**. Warp clips to that layer's displayed rectangle at its source dimensions, even if the project canvas is larger. **Fit original canvas** scales the entire project canvas into the selected resolution.

Use **Options → Transfer Focus** to choose **Always** (the default), **Never**, **Layer only**, or **File only**. This controls whether the transferred item becomes the selection when Palette opens.

Drop a PNG onto Palette's main preview to open a new project tab in Palette. Drop onto the image list to add images to the current project. Dropping onto either editor's Layers panel imports layers into the current tab. In Warp, drop images onto the canvas or anywhere in the side panels to add layers to the current tab. Turn off **Options → Warp Canvas Drops Add as Layers** to open canvas drops in new tabs. The side panels still add layers. **Options → Palette Preview Drops Add as Layers** controls matching PNG drops in Palette separately and defaults to off.

Open **Options → Keybindings** to set a **Primary** and **Secondary** shortcut for Undo, Redo, project saves, Warp tools, or Palette preview and processing. Either slot accepts a keyboard shortcut or mouse button. Undo and Redo apply to the active editor. Mouse bindings work over the Warp canvas or Palette preview area. The left mouse button requires a modifier. Use **Unassign** in the capture dialog to clear either slot, or **Restore defaults** to reset the list. Changes take effect when you click **Save**.

When importing images or merging lists, Palette selects and scrolls to the first usable new image. A new row from Warp also becomes the active image.

In Warp, select a control layer and press **E** to erase its marks. The eraser shares the control pen’s width, softness, and smoothing. Press **D** to draw again or **Ctrl+Z** to undo a stroke.

With smoothing enabled, releasing the pointer ends the stroke at the smoothed position.

In Warp’s **Move** tool (**M**), hold **Ctrl** and drag around the layer center to rotate. Change the shortcut in **Options → Keybindings → Rotate with Move** by holding a modifier and clicking the left mouse button. Enter an exact angle in **Selected layer → Rotation** or enter **0** to reset it. Press **Esc** to cancel a drag. To resize, drag any side or corner handle to preserve the aspect ratio. Hold **Shift** to resize only one axis.

In Warp’s **Layers** list, drag a layer name above or below another row to change the stacking order. Use **Ctrl+Z** to undo the reorder.

## Save a shared project

**Workspace → Recent Projects** lists the ten most recently opened or saved WarpPalette projects. Warp and Palette dialogs share a remembered open folder and a separate remembered save folder across launches.

Use **Workspace → Save WarpPalette Project** or **Ctrl+S** to save a portable `.warppalette` file. It contains the current editable Warp canvas, all Palette rows and their PNGs, layer visibility and opacity, transparency curves, and palette settings. Use **Workspace → Open WarpPalette Project** to restore both editors. You can move the file without moving the source PNGs.

Warp edits you save before applying them remain editable. Palette keeps the last applied render until you apply the Warp artwork again. Reapplying to the same Palette frame updates the saved Warp layer in place, including after reopening the project.

The shared file holds one editable Warp canvas and a Palette list of any number of frames within the archive limits. On reopen, exports default to a `CelFlat` folder beside the project. The separate Warp and Palette save commands are still available.

## Update the app

For a first installation, extract the release ZIP. Use **Workspace → Check for Updates** to check the synced OneDrive release folder, verify the new ZIP, and watch installation progress.

In version 0.2.6 and later, **Options → Keep current project when updating** is on by default. After you confirm an update, WarpPalette saves both editors to a temporary recovery copy in local app data, closes, installs the update, and restores the project on launch. Existing project files stay intact and restored unsaved edits still need to be saved. If the recovery copy cannot be saved, the update stops and the current project stays open.

## Build from source

Use x64 CPython 3.12 with the Palette requirements and PySide6-Addons 6.8.3 installed in the same environment as Essentials and Shiboken. The prototype uses the supplied release-matched `diffuse.dll` and `gpu.dll` from `sources/palette/native`. From the project root, run `./Build-WarpPalette.ps1 -Python <path-to-python.exe> -Zip`.

Run `WarpPaletteStudio.exe --smoke-test <new-work-folder>` to import the bundled sample, drag a pin, apply and reapply the result, and check alpha preservation after a fixed-palette export. A successful run records `result.json` in the work folder. Set `QTWEBENGINE_CHROMIUM_FLAGS=--disable-webgl` in the launching shell to exercise the software renderer.

The prototype passed the smoke workflow with WebGL 2 and the CPU fallback on this PC. For one 640 × 560 sample, reopening the saved Warp project in the original 1.9.3 editor under Edge produced the same dimensions. The CPU render had 59 RGB differences and identical alpha. The WebGL comparison had 2,887 differing pixels, including 139 with alpha differences. For both prototype renders, the Palette export preserved the applied image’s alpha and matched the standalone Palette 1.13.0 export pixel for pixel with the same fixed palette.

The portable build includes Qt WebEngine 6.8.3 and its Chromium resources. The Warp editor bundles ag-psd, with its license alongside the editor assets in `_internal/sources/warp`. See `THIRD-PARTY.md` and the bundled license files for Palette dependencies. [Qt WebEngine third-party licenses](https://doc.qt.io/qt-6.8/qtwebengine-licensing.html)
