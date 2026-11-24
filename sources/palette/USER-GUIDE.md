# User guide

## Start a shot

Use **Add Images**, **Add Folder**, or drag files and folders onto the window. Folder adds are recursive and skip `CelFlat` subfolders. Select one row to preview it. Use Ctrl or Shift to select multiple rows for **Process Selected**. A failed input is flagged in the file list and described in the processing log.

## Generate or reuse colors

- **Per image** generates a palette independently for each frame.
- **All loaded images** samples the whole keyframe list. Preview and export use that palette even when you export only selected files.
- **Fixed palette** uses the current imported or edited palette for every image. **Lock entire palette** switches to this mode. Locking an individual swatch keeps it in generated palettes. Editing, adding, deleting, or sorting swatches makes the edited order a fixed palette. Fixed palettes can contain up to 256 entries.
- **Median Cut** partitions sampled RGB values using population-weighted ranges. **Adaptive Octree** merges lower-population branches of an RGB octree and uses weighted splitting when the tree cannot land on the target count. **CIELAB K-Means** clusters in approximate D65 CIELAB, then picks sampled representative RGB colors. Pixel mapping uses nearest RGB distance in all three modes. These are independent implementations.
- The target count covers the generated palette. Limited source colors may produce fewer entries. Unlock a fixed palette to change the target count. Protected ink and soft edges can add RGB values to the exported RGBA PNG. Enable **Use only palette colors** to limit all visible pixels to the palette, including ink and edges.

To add a color from a keyframe, click **Color Picker** in the palette panel and click a visible pixel with the crosshair. The picker samples the original pixel's exact RGB, including on partially transparent edges. A new color is added as a locked swatch and switches the palette to **Fixed palette**, just like a manual addition. Picking an existing color selects its swatch. Press Esc to cancel.

Enable **Pick on output view** to use the processed image to locate the pixel you want to recolor. The eyedropper takes the RGB from the same position in the original. The setting also applies to **A** and **B** in the Color Combiner.

Use **Color Combiner** to make a transition swatch. Click **A**, then pick a pixel from the original. Repeat for **B**. The slider sets the share of B, with an even RGB mix at **50% B**. **Live preview** tries the mix on the processed side as a provisional palette swatch. **Add Mix to Palette** commits it as a locked entry. Exports use the current palette while a mix is still provisional.
- Palette sampling ignores zero-alpha RGB. When low-alpha exclusion is enabled, it also ignores values below the sampling threshold. If all eligible samples are protected, the generator can use protected samples to produce a palette. A frame set with no eligible colors uses its reserved colors or a single black entry.

## Inspect the result

In **Compare**, drag the teal divider. The original is on the left and processed image on the right. Drag elsewhere to pan or use the mouse wheel to zoom around the pointer. **Fit**, **100%**, and **Pixel view** help inspect individual pixels. At 100%, one source pixel spans one screen pixel. **Ink Mask** visualizes protection strength weighted by the processed alpha. Checkerboard and solid backgrounds are display controls. Preview updates automatically, and F5 requests a refresh.

When you change dithering or other settings for the same image, the last processed preview stays visible until the new result is ready.

## Dither and protect linework

Open **Dithering** to choose a method and adjust its strength. **Enable** switches dithering on or off while keeping the other dither settings. The menu is grouped by method family.

| Family | Methods | What to try |
| --- | --- | --- |
| Error diffusion | Floyd–Steinberg, Atkinson, Jarvis–Judice–Ninke, Stucki, Burkes, Sierra, Two-row Sierra, Sierra Lite | Try Atkinson for a harder stipple or Jarvis and Stucki for wider error spread. Serpentine scanning alternates row direction. |
| Ordered screens | Bayer 2×2, 4×4, 8×8, and 16×16, Clustered dots, Diamond dots, Line screen, Crosshatch screen, Blue noise (void and cluster) | Try Bayer for a pixel grid, dots or lines for a print texture, and blue noise for less regular stipple. |
| Noise | Noise / Random, Gaussian noise, Triangular noise, Interleaved gradient noise | Try shared RGB for grain without added channel variation. A fixed seed keeps the noise anchored between frames. |

**Strength** scales propagated error, RGB perturbation, or palette-pair coverage. **0%** is identical to **None**. With **RGB perturbation**, the default range of 96 gives up to ±48 RGB levels at full strength. Gaussian and triangular noise concentrate more samples near zero. **Palette-pair blending** uses ordered thresholds to vary coverage between the two closest palette colors. It is useful for gradients between widely separated swatches, such as black and white.

**Pattern cell size**, **angle**, and **X/Y offset** control the ordered screens. Use the same phase, scale, and angle across a shot so the pattern stays aligned to canvas coordinates. **Alpha tolerance** defaults to 4 steps, so tiny alpha differences can share diffusion under the boundary barrier. A tolerance of 0 requires identical alpha. With the barrier enabled, zero-alpha pixels and excluded regions still interrupt diffusion. Dithering leaves the alpha channel unchanged.

Switch off **Interior cleanup** while evaluating dither texture. Speckle reduction can remove intentional dots.

The blue-noise tile follows [Ulichney's void-and-cluster approach](https://cv.ulichney.com/papers/1994-filter-design.pdf). The interleaved gradient method follows [Jorge Jimenez's SIGGRAPH 2014 presentation](https://www.iryoku.com/next-generation-post-processing-in-call-of-duty-advanced-warfare/). The classic filter weights are documented in [Digital Halftoning](https://carlesmitja.net/wp-content/uploads/2015/01/crockerboulaymorra_digitalhalftone.pdf).

Ink protection uses luminance. The feather range softens the cutoff above the threshold. Pure-black preservation can be enabled independently. The override tints protected ink by the effective mask amount. Alpha remains unchanged with the override. The optional cleanup modifies palette assignments only in opaque interior regions away from protected ink and the silhouette. The smoothing control makes one local neighbor pass, with a lower agreement threshold at higher settings.

## Correct faintly transparent artwork

**Lock original transparency** is on by default. Find it in **Transparency** or use **Lock alpha** below the preview. It preserves every source alpha value, including semitransparent pixels, in preview and export unless the Transparency Fixer is enabled for that image. The lock takes priority over **Double up opacity**. The preview background is display-only. A semitransparent fringe can still change color when **Use only palette colors** is enabled because that mode recolors visible RGB, including low-alpha pixels.

To increase opacity, first turn off **Lock original transparency** in **Transparency**, then enable **Double up opacity** to place a copy of the artwork directly behind the original. **Make solid from** is 75% by default, so pixels that started at 75% opacity or higher become fully opaque. Pixels below the threshold receive two-copy blending. For example, a 50%-opaque pixel becomes about 75% opaque. Set the threshold to 100% for two-copy blending alone. Fully transparent pixels stay transparent at every threshold.

Open **Transparency Fixer** above the preview to inspect the grayscale alpha mask. Black is fully transparent, white is fully opaque, and gray is partially transparent. Choose **Compare masks** to see the original on the left and adjusted mask on the right.

The fixer starts off and uses **Current image** by default. Check **Enable**, then click the curve to add a point and drag it. Move a point near the bottom left down to cut a faint fringe. Move a point near the top right up to make nearly opaque pixels solid. Both endpoints are fixed. Right-click a point to remove it or choose **Reset Curve** to restore the straight line.

**Whole set** applies one shared curve to all images. **Current image** gives each image its own curve. The two scopes keep their edits when you switch between them. An enabled curve maps the original alpha directly and takes priority over **Lock alpha** and **Double up opacity** for the images it affects. Curve and scope edits support undo and redo. Check **Save settings with list** to keep the curves with an image list.

The correction runs before palette sampling and reduction. **Compare** shows the original alpha on the left and the corrected result on the right. Review the outline before exporting if the frame has translucent shadows or highlights.

All PNG exports retain the original pixel coordinates and canvas dimensions. The app verifies the expected alpha after writing. Color reduction includes near-opaque fills and flat areas of partial transparency. Soft alpha ramps and silhouette boundaries keep their RGB by default. **Use only palette colors** also recolors those pixels. Fully transparent RGB is retained. The app calculates palettes from stored RGB values and carries embedded ICC profiles into the output. For shared palettes, use keyframes in the same color space. The app accepts still PNGs with up to eight bits per channel. Split APNGs into individual frames and convert 16-bit PNGs to 8-bit before importing.

## Export

Under **Output**, enable **Blend with original** to mix processed and source RGB. The control is off by default and starts at **100% processed**. At 0%, the image keeps the original RGB. At 50%, each RGB channel is halfway between the source and processed values. The current transparency settings determine alpha throughout. Blending can introduce RGB colors between palette entries. ACT and JSON sidecars still describe the selected palette.

**Acceleration** defaults to **Automatic**. Compatible Windows systems use DirectCompute for palette matching on images from 262,144 to 16,777,216 pixels with no dither, ordered screens, or noise. **Prefer GPU** also tries it on small images. **CPU only** uses the CPU path. Classic error diffusion stays on the CPU, and unsupported hardware or GPU errors fall back to CPU processing. The preview's **GPU** or **CPU** badge identifies the mapping path for the displayed result. Hover over it for details.

Batch processing prepares upcoming frames while the current PNG is encoded and checked. Classic diffusion can process two independent frames at once.

The default output folder is `CelFlat`. With folder structure enabled, the relative paths from each imported folder are mirrored under its `CelFlat` folder or the custom output folder. Existing names get numbered suffixes. A canceled batch retains completed files. Use **Log** to see saved paths and any errors.

Enable **Save Palette as ACT** or **Export JSON palette** in **Output**. A shared or fixed batch saves one palette per enabled format by default. The shared palette goes beside the first successful output, or to your custom ACT folder for ACT. Enable **Export a palette per image** when each image needs a sidecar. Timestamping uses the machine's local time in `YYYYMMDD_HHMMSS` format.

ACT preserves palette order. The default 772-byte format stores entry count and the optional transparency index. Use **Legacy ACT format** for 768-byte clients. A legacy import has 256 entries including any zero padding. JSON also preserves per-color locks. ACT transparency metadata is separate from the PNG alpha channel.

To check the files in Photoshop, open the original and processed PNGs as aligned layers at the same canvas position. To load ACT, open an indexed-color document and choose **Image → Mode → Color Table → Load**. Keep your exported keyframe in RGB mode to preserve its full alpha channel.

## Presets and shortcuts

Use **Save List** to save a named set of keyframes. Image lists store file paths and folder-import roots. Keep the referenced PNGs available. Files beside or below the list file use relative paths, so you can move them together. **Open List** or the **Recent image lists** dropdown switches the current set. A missing PNG stays in the list and is marked missing.

Choose **Merge Lists…** beside the image list or **File → Merge Image Lists…** to append images from one or more saved lists. New entries retain their layers, base visibility, and per-image transparency curves. If a path already appears in the current list, its existing entry wins. The current palette and processing settings apply to the combined list. Undo reverses the merge in one step. Use **Save List** to write the combined list.

**Save settings with list** is off by default. Enable it to embed the processing settings and fixed or locked palette. Opening an image-only list keeps the current settings. Opening a list that includes settings restores that profile.

Under **Settings → Startup**, choose **Start with defaults**, **Use last used settings**, or **Load from file**. A startup file can be a settings preset or an image list. A list without embedded settings starts with the processing defaults.

**Edit → Undo** and **Redo** cover image-list changes, processing settings, and palette edits. Rapid changes to a slider are grouped. History holds up to 80 edits for the current session. Exported files remain on disk and recent-list entries remain available when an edit is undone.

Use the preset dropdown for factory settings. **Master Palette — Locked** freezes the current palette. **File → Save Settings Preset** saves current options and any fixed palette to JSON. Last-used settings, theme, and window geometry persist per Windows user. Missing destinations fall back to the next-to-image defaults when settings load.

| Action | Shortcut |
| --- | --- |
| Add images | Ctrl+O |
| Add folder | Ctrl+Shift+O |
| Preview selected | F5 |
| Undo | Ctrl+Z |
| Redo | Ctrl+Y or Ctrl+Shift+Z |
| Process selected | Ctrl+Enter |
| Process all | Ctrl+Shift+Enter |
| Exit | Ctrl+Q |
