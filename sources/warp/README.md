# Warp Studio 1.9.9

To export artwork aligned to a source frame, use **Bounds → Match layer frame** and choose the reference under **Set image resolution to same as**. Warp clips to the reference layer's displayed rectangle and exports at its source dimensions. The reference can stay hidden. Use **Fit original canvas** to scale the entire canvas into the selected resolution.

Warp Studio started as a self-contained HTML app. That edition remains available as a single offline file with the full warp, layer, and alignment-guide workflow.

- **Windows desktop**. Download the Windows x64 ZIP from Releases, extract it, and run **Warp Studio.exe**. It uses the Microsoft Edge WebView2 Runtime to run the same editor in a desktop window.
- **Standalone HTML**. Open **Warp Studio.html** in your browser. The complete editor is bundled in that one file.

The startup sample is Vincent van Gogh's *The Starry Night* (1889), bundled as a 1,280 × 1,013 public-domain JPEG. Reopen it with **Project → Open sample**. [Image and source credit](https://commons.wikimedia.org/wiki/File:Van_Gogh_-_Starry_Night_-_Google_Art_Project.jpg)

On Windows, **Project → Update Warp Studio** shows progress through seven steps, including checking GitHub, downloading, verifying, and installing. After you confirm, Warp Studio closes, installs the verified release, and relaunches. Sign in using GitHub CLI or Git Credential Manager with access to the private repository.

The Windows **Project** menu also keeps the last ten project files you opened or saved. Select a file under **Recent projects** to reopen it from its saved location.

For the one-time upgrade from Warp Studio 1.9.0 or earlier, close the app, download the Windows ZIP, and extract its contents into the folder containing **Warp Studio.exe**. The ZIP places the executable and its supporting files directly at the archive root.

Use **Export image → Save image** to choose the destination folder and filename. The HTML edition uses the browser’s folder picker when available and the browser’s normal download behavior otherwise.

In the desktop edition, **Export image → Add as Palette layer** sends the selected artwork on the original canvas as a full-resolution PNG. Select a same-size base in Cell Palette Studio 1.11.0 or later. **Add as Palette image** sends the artwork as its own row and can start an empty list in Cell Palette Studio 1.13.1 or later.

Both editions save display, aspect-ratio, and export preferences automatically. Use **Project → Export settings** and **Import settings** to move them between editions, browsers, or PCs. The desktop edition stores preferences in a stable local profile. For the HTML edition, keep the same browser profile and file location for automatic reuse. Use **Save project** separately to store artwork and edits.

## Using a second PC

The self-contained **release/Warp Studio.html** runs by double-clicking it in File Explorer. You can copy this single file by USB or through a synced folder. The app version appears in the browser tab and toolbar.

For recurring updates, start OneDrive on both PCs and sign in to the same account. On the development PC, run **Publish Warp Studio to OneDrive.cmd** after an update. It rebuilds the portable app and writes **Codex Releases/Warp Studio/Warp Studio.html** in the personal OneDrive folder, or the default OneDrive folder if a personal folder is unavailable. Other apps can use their own subfolders under **Codex Releases**. On the other PC, open that file from File Explorer. A shortcut to that file will keep working for future releases. Save any open edits as a .warp project before refreshing the browser to load an update.

To rebuild the local copy alone, run **Build-Portable.ps1**. Projects you want on both PCs can be saved separately in your synced folder.

To build the Windows ZIP, extract Microsoft.Web.WebView2 SDK version 1.0.3719.77 from NuGet and pass its extracted directory to **Build-Desktop.ps1 -WebView2Sdk**. The build uses the Windows x64 .NET Framework C# compiler.

## Aligning EbSynth keyframes

Open the original video frame first, then import the stylized keyframe. Under **Selected layer → Alignment guides**, choose **Broad contours** on the original and the keyframe. The default cyan and magenta lines let you see the offset between corresponding features. **Fine edges** picks up weaker details. Guides draw above the artwork even when you hide or fade their source layer, and follow its position, size and warp. Use **Show guides over artwork** to inspect the clean result.

Move and resize the keyframe until the eyes and jaw are approximately aligned. Use local pins for the eyelids, mouth corners and facial silhouette. With the keyframe selected, export **Active artwork only · full opacity** as PNG using **Original canvas** and Layer 1 resolution. **Active outline only** produces a separate guide for Photoshop. Guide extraction works locally at up to 4 megapixels and 2,560 pixels per side. Project files retain the guide settings.

Open **Open Warp Studio.cmd** on Windows or open **index.html** in a recent browser. The editor runs locally and needs no installation or connection.

## Layers and output

Press **M** to move or resize the active layer. Drag any side or corner handle to preserve the aspect ratio. Hold **Shift** to resize one axis. A side handle uses its own axis, and a corner uses the dominant direction of the drag. The **Selected layer** panel shows **Width** and **Height** in pixels and accepts exact dimensions. Use **Scale current size (%)** to resize proportionally by a percentage. Enter 125 for a 25% increase or 75 for a 25% decrease.

Select a layer by clicking its name in the **Layers** stack. Drag its name above or below another row to change the stacking order. Use **Ctrl+Z** to undo a reorder. Scroll inside the stack to browse layers, and drag the grip below the list to adjust its height. You can also focus the grip and use the up and down arrow keys. Warp Studio remembers the height. Each row has controls for visibility, locking, duplication, and deletion. Locking protects the layer's settings and edits and is saved in .warp projects. A duplicate appears above the source with its own editable mesh. Drop images or PSDs onto the stack to add layers. Drop a file on the canvas to open it as a new document.

Use **New control layer** to draw your own alignment marks. The brush tool opens automatically. Press **D** to return to it, and set its color, width in pixels, softness, and smoothing strength in **Selected layer**. Set softness and smoothing to zero for a crisp, immediate pen stroke. Each stroke is one undo step. Control layers are saved with the project. Use **Include control layers** in the export dialog to include them in a composite or layered PSD, or select the control layer and export **Active artwork only** as a transparent PNG.

With smoothing enabled, the stroke ends where the mark has reached when you release the pointer. This applies to both the pen and eraser.

Select an editable control layer and press **E** or choose **Control eraser** in the toolbar to erase marks. The eraser shares the brush’s width, softness, and smoothing settings. Press **Ctrl+Z** to undo an eraser stroke.

## Workspace layout

Drag a panel by the dotted handle in its header. Drop it on a labeled edge of the canvas to dock it, or drop it before or after another panel in an existing dock. Side docks stack panels vertically, and top and bottom docks arrange them horizontally. Click a handle for move options, and click the chevron to collapse or expand the panel. Warp Studio saves panel placement, order, and collapsed state in its settings. Use **Project → Reset workspace layout** to restore the original arrangement.

- **Open image or PSD** opens a document. **Import layer** adds an image or selected raster layers from another PSD above the current stack. Use the **Layers** dropdown to switch which layer you edit. Layer 1 is the bottommost imported raster layer.
- Each layer has its own warp grid, pins, size, position, and visibility. Width and height are in document pixels. **Link width and height fields** applies to dimensions you type. Use **M** and drag inside the layer to move it.
- Use **Blend mode** and **Opacity** to control how the active layer combines with those beneath it. Both settings carry into editable projects and layered PSD exports.
- **Set image resolution to same as** uses the chosen layer's original pixel dimensions. It defaults to Layer 1. The selected frame is scaled proportionally and centered in those dimensions. If aspect ratios differ, the export adds transparent margins, or white margins for JPEG. Choose **Native frame dimensions** to export the document or fitted bounds without scaling.
- **Project → Save project** saves source images, layer settings, and editable meshes to a .warp file. Projects from version 1.0 can still be opened. **Layered PSD** exports each transformed layer as an individual raster layer, including hidden layers. PNG, JPEG and WebP export the composite.

## Warp controls

- **Apply grid** sets the number of rows and columns. Select any corner by name in the node dropdown. **Strength** scales its offset. **Neighbor influence**, **Influence radius**, and **Falloff** control how nearby mesh points respond.
- Expand **Directional influence** to stretch or narrow the influence perpendicular to its primary axis, then rotate that axis with **Influence angle**. **Warp amount** scales the entire active layer's deformation without clearing individual node settings.
- **Anchor image edges** holds the perimeter. Lock an individual grid node to hold its position. Lock a free pin to prevent editing its own offset. Turn on **Show mesh overlap** to mark locally folded triangles. Shift-drag constrains a movement to one axis.
- Press **P** to add free pins, **B** to compare the active layer with its unwarped state, **G** for the grid, **F** to fit, and Space and drag to pan. The question-mark button lists shortcuts.

## Supported files and quality

Warp Studio imports 8-bit RGB and grayscale PSDs as raster layers. It keeps source placement, opacity, visibility, common blend modes and basic raster masks. It uses available raster previews for text and smart objects. Photoshop adjustment layers, live effects, some masks and blending, and group isolation may render differently. PSB and editable Photoshop constructs are outside this raster workflow. For the original Photoshop document structure, keep the source PSD separately.

WebGL 2 uses bicubic sampling for enlarged warps, mipmapped sampling for reduced detail, and anisotropic filtering where available. Software warps use premultiplied-alpha sampling and filtered downscaling. Resizing and warping use original layer pixels at export. The current browser pipeline works in 8-bit canvas color. Limits are 48 megapixels and 16,384 px per image or output, with up to 64 layers and 96 megapixels across sources and layered output.

PSD support uses ag-psd 31.0.0. See ag-psd-LICENSE.txt.

