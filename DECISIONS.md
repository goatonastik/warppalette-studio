# Decisions

## D-001 · 2026-12-25 · Accepted for 0.3.10

Image drops on the Warp canvas now add layers in the active tab by default. The first drop can populate an empty tab. All dock panels accept layer drops even if the canvas option is off. The old shared preference remains the Palette setting so the Warp fix leaves Palette preview behavior intact. Users can still open separate tabs via the tab bar. Revisit if users need different behavior for individual panels.

Evidence includes [native drop tests](test_warp_drops.py), [web drop checks](smoke_test.py) and [routing alternatives](DISAGREEMENTS.md#r-001).

## D-002 · 2026-12-25 · Accepted for 0.3.11

The user proposed holding Ctrl to rotate with Move and making the binding configurable. The [binding](keybindings.py) defaults to Ctrl + left drag unless that conflicts with an existing assignment. Shift alone retains single-axis resizing. The gesture is chosen on pointer down and ends in one undo step.

The [editor](sources/warp/studio.js) stores degrees per layer, rotates the deformed surface about the layer center in document pixels, and maps editing input back into local coordinates. This follows Claude Fable’s suggestion to share geometry across render paths. Claude Opus flagged the sign change at 180 degrees, so exact ±180 input keeps its sign. [Smoke tests](smoke_test.py) cover cursor, angle, history and cancellation. Revisit the pivot if alignment work calls for a user-defined center.

## D-003 · 2026-12-27 · Accepted for 0.3.12

New control layer opens on Blank, with Create layer focused. A single artwork layer or the visible artwork composite can generate Edges, Silhouette, Outline, Lineart, Depth or Surface normals. The [dialog](sources/warp/controls.js) uses the export renderer to align generated marks to transformed artwork. Results use the existing editable bitmap and undo path. Analysis is capped at 4 MP and 2560 pixels per side to limit memory while editing large projects.

The [depth worker](depth_control.py) runs Depth Anything V2 Small locally and shares its result with surface normals in the dialog. See [R-002](DISAGREEMENTS.md#r-002) and the [model notice](assets/Depth-Anything-NOTICE.txt). [Smoke tests](smoke_test.py) exercise all modes and undo. Reconsider the resolution cap if fine contours are lost in large projects.
